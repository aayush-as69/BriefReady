"""Clarification e-mail: deterministic, grouped, client-friendly, and never includes answered questions."""
from briefready import email_draft, service

BAKERY = ("Hi! I need a modern website for my bakery. Something simple but nice, ASAP if possible. "
          "It should have a contact form and an online menu. Let me know the price. Thanks, Sara")


def _questions():
    return service.analyze(BAKERY)["questions"]


def test_email_has_subject_intro_grouped_numbered_questions_and_closing():
    qs = _questions()
    e = email_draft.build_email(qs, "website", "Sara", "Aayush")
    assert e["subject"] == "A few questions before we start on your website"
    body = e["body"]
    assert body.startswith("Hi Sara,\n\nThanks for sending over the details about your website.")
    assert "%d quick questions" % len(qs) in body and body.rstrip().endswith("Thanks,\nAayush")
    for g in ("What you need", "Budget and timing", "Look, feel and content"):
        assert "\n" + g + "\n" in body
    for i in range(1, len(qs) + 1):
        assert "\n%d. " % i in body
    assert e["count"] == len(qs)


def test_every_question_keeps_its_wording():
    qs = _questions()
    body = email_draft.build_email(qs)["body"]
    for q in qs:
        assert q["text"] in body


def test_budget_and_timing_are_grouped_together():
    e = email_draft.build_email(_questions())
    timing = next(g for g in e["groups"] if g["id"] == "money_time")
    assert any("budget" in q.lower() for q in timing["questions"]) and any("date" in q.lower() for q in timing["questions"])


def test_answered_empty_and_duplicate_questions_are_left_out():
    qs = [{"text": "What is your budget?", "category": "budget", "priority": "high"},
          {"text": "  what is your budget ?  ", "category": "budget"},
          {"text": "Which pages do you need?", "category": "pages_screens", "answered": True},
          {"text": "   ", "category": "features"}, "not a dict", None]
    e = email_draft.build_email(qs)
    assert e["count"] == 1 and "Which pages" not in e["body"] and "one quick question" in e["body"]


def test_no_open_questions_gives_a_short_follow_up_not_an_empty_list():
    e = email_draft.build_email([{"text": "Done?", "answered": True}], "logo")
    assert e["count"] == 0 and "1." not in e["body"] and e["subject"] == "Next steps for your logo"


def test_user_and_tension_questions_go_last():
    qs = [{"text": "Can we use your photos?", "category": ""},
          {"text": "Simple or complex?", "category": "tension", "priority": "critical"},
          {"text": "What is your budget?", "category": "budget", "priority": "high"}]
    ids = [g["id"] for g in email_draft.build_email(qs)["groups"]]
    assert ids == ["money_time", "check", "other"]


def test_question_mark_added_and_names_cleaned():
    e = email_draft.build_email([{"text": "Tell me the deadline", "category": "deadline_milestones"}],
                                "a very long deliverable name that should not appear in a subject line",
                                "Sara\r\nBcc: x@y.z", "<script>")
    assert "1. Tell me the deadline?" in e["body"] and "your project" in e["subject"]
    # line breaks are collapsed, so a name can never start a new line or header
    assert e["body"].split("\n")[0] == "Hi Sara Bcc: x@y.z," and "\r" not in e["body"] and "<" not in e["body"]


def test_email_is_deterministic():
    qs = _questions()
    assert email_draft.build_email(qs, "website") == email_draft.build_email(qs, "website")


def test_email_endpoint_validates_and_never_sends():
    import app as flask_app

    c = flask_app.app.test_client()
    h = {"Content-Type": "application/json", "X-BriefReady": "1"}
    r = c.post("/api/email", headers=h, json={"questions": _questions(), "deliverable": "website", "client_name": "Sara"})
    assert r.status_code == 200 and r.get_json()["subject"].startswith("A few questions")
    assert c.post("/api/email", headers=h, json={"questions": "nope"}).status_code == 400
    assert c.post("/api/email", headers=h, json={"questions": [{"text": 5}]}).status_code == 400
    assert c.post("/api/email", headers=h, json={"questions": [{"text": "x?"}] * 51}).status_code == 400
    assert c.post("/api/email", json={"questions": []}).status_code == 403  # CSRF header required
