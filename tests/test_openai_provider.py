"""OpenAI-compatible provider (AI_PROVIDER=openai): same request, same checks, answers mapped back."""
import io
import json

import pytest

from briefready import ai, diagnostics, model_eval, service

TEXT = "I run a bakery in Leeds. I need a website with an online menu. Budget $500. It should feel modern."
KEY = "bc_test_key_that_must_never_leak_0123456789"


@pytest.fixture
def openai_env(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("AI_PROVIDER", "openai")
    monkeypatch.setenv("AI_BASE_URL", "https://llm.example/api/v1/")
    monkeypatch.setenv("AI_API_KEY", KEY)
    monkeypatch.setenv("AI_MODEL", "example-model")


def _chat(items, finish="tool_calls", arguments=None):
    args = arguments if arguments is not None else json.dumps({"items": items})
    return {"model": "example-model", "usage": {"prompt_tokens": 410, "completion_tokens": 120},
            "choices": [{"finish_reason": finish, "message": {"role": "assistant", "content": None,
                         "tool_calls": [{"id": "c1", "type": "function",
                                         "function": {"name": "report_items", "arguments": args}}]}}]}


class _FakeHTTP:
    def __init__(self, answer):
        self.answer, self.requests = answer, []

    def __call__(self, req, timeout=None):
        self.requests.append(req)
        return io.BytesIO(json.dumps(self.answer).encode("utf-8"))


def test_needs_key_https_base_and_model(monkeypatch, openai_env):
    assert ai.provider() == "openai" and ai.is_available() and ai.model_name() == "example-model"
    monkeypatch.setenv("AI_BASE_URL", "http://llm.example/v1")
    assert not ai.is_available()
    monkeypatch.setenv("AI_BASE_URL", "https://llm.example/v1")
    monkeypatch.delenv("AI_MODEL")
    assert not ai.is_available()


def test_default_provider_is_still_anthropic(monkeypatch):
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.setenv("AI_API_KEY", KEY)
    assert ai.provider() == "anthropic"
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert not ai.is_available()


def test_request_is_chat_completions_with_one_forced_tool(monkeypatch, openai_env):
    fake = _FakeHTTP(_chat([]))
    monkeypatch.setattr(ai.urllib.request, "urlopen", fake)
    ai.propose_items(TEXT, purpose="extract")
    req = fake.requests[0]
    assert req.full_url == "https://llm.example/api/v1/chat/completions"
    assert req.get_header("Authorization") == "Bearer " + KEY
    assert req.get_header("User-agent").startswith("BriefReady/")  # gateways may 403 the default Python-urllib agent
    body = json.loads(req.data)
    assert body["model"] == "example-model"
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert "<client_request>" in body["messages"][1]["content"]
    assert body["tools"][0]["function"]["parameters"] == ai.TOOL["input_schema"]
    assert body["tool_choice"] == {"type": "function", "function": {"name": "report_items"}}
    assert "fallbacks" not in body and "output_config" not in body


def test_contact_details_are_masked_before_sending(monkeypatch, openai_env):
    fake = _FakeHTTP(_chat([]))
    monkeypatch.setattr(ai.urllib.request, "urlopen", fake)
    ai.propose_items(TEXT + " Mail me at jo@bakery.example", purpose="extract")
    assert "jo@bakery.example" not in fake.requests[0].data.decode("utf-8")


def test_answers_go_through_the_same_quote_checks(monkeypatch, openai_env):
    items = [{"label": "confirmed", "category": "features", "text": "Online menu", "quote": "online menu"},
             {"label": "confirmed", "category": "budget", "text": "Budget $900", "quote": "Budget $900"}]
    monkeypatch.setattr(ai.urllib.request, "urlopen", _FakeHTTP(_chat(items)))
    r = service.analyze(TEXT, mode="model")
    assert r["mode"] == "model"
    assert [x["quote"] for x in r["model_report"]["rejected"]] == ["Budget $900"]
    assert all(TEXT[i["start"]:i["end"]] == i["quote"] for i in r["items"] if i["label"] == "confirmed")


@pytest.mark.parametrize("answer, reason", [
    (_chat([], finish="length"), "cut off"),
    (_chat([], arguments="{not json"), "exactly one report_items"),
    ({"choices": []}, "Malformed"),
    ({"choices": [{"finish_reason": "stop", "message": {"content": "Sorry, no.", "refusal": "no"}}]}, "declined"),
])
def test_bad_answers_raise_and_fall_back(monkeypatch, openai_env, answer, reason):
    monkeypatch.setattr(ai.urllib.request, "urlopen", _FakeHTTP(answer))
    with pytest.raises(ai.AIError, match=reason):
        ai.propose_items(TEXT, purpose="extract")
    assert service.analyze(TEXT, mode="model")["mode"] == "rules_fallback"


def test_usage_is_mapped_for_the_report(openai_env):
    raw = ai.from_openai(_chat([]))
    assert raw["usage"] == {"input_tokens": 410, "output_tokens": 120} and raw["stop_reason"] == "tool_use"


def test_report_names_the_host_but_never_the_key(openai_env):
    results = model_eval.run([{"id": "t1", "text": TEXT, "expect": {}}],
                             lambda p: ai.from_openai(_chat([{"label": "confirmed", "category": "features",
                                                               "text": "Online menu", "quote": "online menu"}])))
    report = model_eval.build_report(results, "live", "example-model", "2026-12-14", "1.0.0", 1)
    assert "llm.example" in report and KEY not in report


def test_settings_check_explains_a_bad_openai_setup():
    probs = diagnostics.config_problems({"AI_PROVIDER": "openai", "AI_BASE_URL": "http://x.example/v1"})
    names = {n for _, n, _ in probs}
    assert {"AI_BASE_URL", "AI_API_KEY", "AI_MODEL"} <= names
    assert not any(KEY in m for _, _, m in diagnostics.config_problems({"AI_PROVIDER": "openai", "AI_API_KEY": KEY}))


def test_eval_script_retries_rate_limits_only(monkeypatch):
    from scripts import evaluate_model
    monkeypatch.setattr(evaluate_model.time, "sleep", lambda s: None)
    calls = []

    def limited(payload):
        calls.append(1)
        if len(calls) < 3:
            raise ai.AIError("AI request failed (HTTP 429).")
        return "ok"
    assert evaluate_model._patient(limited)({}) == "ok" and len(calls) == 3

    def broken(payload):
        calls.append(1)
        raise ai.AIError("AI request failed (HTTP 500).")
    calls.clear()
    with pytest.raises(ai.AIError):
        evaluate_model._patient(broken)({})
    assert len(calls) == 1
