"""Fixed decision taxonomy.

Every project request is compared against this list. A decision is reported as
*Missing* only if it applies to the detected project type(s) and nothing in the
request (confirmed or unclear) touches it. The taxonomy is plain data so it can
be configured and tested (see ``validate_taxonomy``).
"""

SOFTWARE = ["website", "ecommerce", "mobile_app", "web_app", "app"]
PRIORITIES = ["critical", "high", "medium", "low"]
PRIORITY_RANK = {p: i for i, p in enumerate(PRIORITIES)}

DECISIONS = [
    {
        "id": "project_objective", "label": "Project objective", "priority": "high",
        "applies_to": "all",
        "why": "Without a goal, nobody can judge whether the finished work is right for the audience or the business.",
        "question": "What is the main goal of this project - who is it for and what should it help you achieve?",
    },
    {
        "id": "deliverables", "label": "Deliverables", "priority": "critical",
        "applies_to": "all",
        "why": "The request does not name a concrete thing to produce, so the work cannot be scoped at all.",
        "question": "Could you list exactly what you would like delivered at the end of this project?",
    },
    {
        "id": "pages_screens", "label": "Pages or screens", "priority": "high",
        "applies_to": ["website", "ecommerce", "mobile_app", "web_app", "app"],
        "why": "The number and type of pages or screens is the biggest driver of design and build effort.",
        "question": "Which pages (or screens) do you need, and roughly how many?",
        "question_by_type": {"mobile_app": "Which screens does the app need, and roughly how many?"},
    },
    {
        "id": "features", "label": "Features and functionality", "priority": "high",
        "applies_to": ["website", "ecommerce", "mobile_app", "web_app", "app"],
        "priority_by_type": {"ecommerce": "critical", "mobile_app": "critical", "web_app": "critical", "app": "critical"},
        "why": "Features decide what is built. 'A website' or 'an app' can mean anything from a single page to a full platform.",
        "question": "Which specific features must be included (for example contact form, login, payments, search, admin area)?",
        "question_by_type": {
            "ecommerce": "Which shop features do you need (for example product search, discount codes, customer accounts, order emails)?",
        },
    },
    {
        "id": "design_branding", "label": "Design and branding", "priority": "medium",
        "applies_to": "all",
        "priority_by_type": {"logo": "high", "design": "high"},
        "why": "Style direction is subjective. Without colours, references or brand rules, the first draft is a guess.",
        "question": "Do you have brand guidelines (colours, fonts, existing logo) or examples of designs you like that we should follow?",
        "question_by_type": {
            "logo": "Do you have preferred colours, styles or example logos you like, and where will the logo be used?",
            "video": "Is there a reference video or style (pace, music, titles, colours) you would like the edit to follow?",
        },
    },
    {
        "id": "content_ownership", "label": "Content ownership", "priority": "medium",
        "applies_to": ["website", "ecommerce", "mobile_app", "web_app", "app", "video", "content", "seo", "design"],
        "why": "Text, photos, footage and brand assets take time to produce. Unclear ownership is a common cause of delay.",
        "question": "Who will provide the content (text, images, videos, brand assets), and in what form?",
        "question_by_type": {
            "video": "Who will supply the raw footage, music and brand assets, and how will they be shared?",
            "seo": "Who will provide access to the site and approve content changes?",
        },
    },
    {
        "id": "technical_requirements", "label": "Technical requirements", "priority": "medium",
        "applies_to": ["website", "ecommerce", "mobile_app", "web_app", "app", "video"],
        "why": "Required technologies, formats or device support limit how the work can be done.",
        "question": "Are there any technical requirements - for example a required technology, an existing system, or browser/device support?",
        "question_by_type": {"video": "What output format, length and resolution do you need for the final video(s)?"},
    },
    {
        "id": "platform_deployment", "label": "Platform and deployment", "priority": "medium",
        "applies_to": ["website", "ecommerce", "mobile_app", "web_app", "app"],
        "why": "Where the product runs and who publishes it affects the build approach and the final handover.",
        "question": "Where should this be published or hosted, and do you already have a domain, hosting or app-store account?",
        "question_by_type": {"mobile_app": "Should the app run on iOS, Android or both, and who will handle app-store publishing?"},
    },
    {
        "id": "integrations", "label": "Integrations", "priority": "medium",
        "applies_to": ["website", "ecommerce", "mobile_app", "web_app", "app"],
        "priority_by_type": {"ecommerce": "high"},
        "why": "Connections to payments, email or other services add effort and sometimes extra accounts or fees.",
        "question": "Do you need to connect any outside services (for example payments, email marketing, analytics, shipping)?",
        "question_by_type": {"ecommerce": "Which payment providers and shipping options should the shop connect to?"},
    },
    {
        "id": "deadline_milestones", "label": "Deadline and milestones", "priority": "high",
        "applies_to": "all",
        "why": "No date means no schedule: the work cannot be planned against other commitments, and 'urgent' cannot be measured.",
        "question": "What date do you need the final delivery by, and are there earlier review dates or milestones?",
    },
    {
        "id": "budget", "label": "Budget", "priority": "high",
        "applies_to": "all",
        "why": "Budget determines which approach is realistic. It is never assumed by BriefReady.",
        "question": "Do you have a budget or budget range in mind for this project?",
    },
    {
        "id": "responsibilities", "label": "Responsibilities", "priority": "medium",
        "applies_to": "all",
        "why": "Unstated responsibilities (who approves, who supplies what) cause delays and disputes later.",
        "question": "What will you provide or handle on your side, and who will review and approve the work?",
    },
    {
        "id": "dependencies", "label": "Dependencies", "priority": "low",
        "applies_to": "all",
        "why": "Anything outside the freelancer's control (approvals, accounts, other vendors) can block progress.",
        "question": "Does this work depend on anything else - approvals, third-party accounts or other deliveries?",
    },
    {
        "id": "acceptance_criteria", "label": "Acceptance criteria", "priority": "medium",
        "applies_to": "all",
        "why": "Without checkable criteria (and a revision limit) 'finished' is whatever the client feels later.",
        "question": "How will you decide the work is acceptable, and how many rounds of revisions do you expect?",
    },
    {
        "id": "definition_of_done", "label": "Definition of done", "priority": "low",
        "applies_to": "all",
        "why": "Handover items (source files, accounts, documentation) are often forgotten until the end.",
        "question": "What should be handed over when the project is complete (final files, source files, accounts, training)?",
    },
]

DECISION_BY_ID = {d["id"]: d for d in DECISIONS}
DECISION_ORDER = {d["id"]: i for i, d in enumerate(DECISIONS)}


def label_for(category):
    d = DECISION_BY_ID.get(category)
    if d:
        return d["label"]
    return {"context": "Context"}.get(category, str(category))


def applies(decision, types):
    """Does this decision apply to the detected project type(s)?"""
    scope = decision["applies_to"]
    if scope == "all":
        return True
    return bool(set(scope) & set(types))


def priority_for(decision, types):
    best = decision["priority"]
    for t in types:
        p = decision.get("priority_by_type", {}).get(t)
        if p and PRIORITY_RANK[p] < PRIORITY_RANK[best]:
            best = p
    return best


def question_for(decision, types):
    for t in types:
        q = decision.get("question_by_type", {}).get(t)
        if q:
            return q
    return decision["question"]


def validate_taxonomy(decisions=None):
    """Return a list of problems (empty if the taxonomy is well formed)."""
    problems, seen = [], set()
    for d in decisions or DECISIONS:
        for key in ("id", "label", "priority", "applies_to", "why", "question"):
            if key not in d:
                problems.append("%s missing %s" % (d.get("id", "?"), key))
        if d.get("id") in seen:
            problems.append("duplicate id %s" % d.get("id"))
        seen.add(d.get("id"))
        if d.get("priority") not in PRIORITIES:
            problems.append("%s has invalid priority" % d.get("id"))
    return problems
