"""Quality report for live-model extraction.

Runs every request in the evaluation corpora three ways and compares them check by check:

* **rules**: the deterministic engine (the baseline, and the default mode);
* **model + rules**: live-model extraction with the rules as a safety net (what the app runs);
* **model alone**: the model's items only, to show what the model contributes by itself.

The model is called once per request; the other model variant reuses that answer. Every
answer can be recorded to a JSONL file and replayed later, so a report made from a live run
can be rebuilt and audited without calling the model again.

Three sources of model answers:

* ``live``: the configured model (Anthropic, or an OpenAI-compatible API with ``AI_PROVIDER=openai``);
* ``replay``: answers recorded by an earlier live run;
* ``simulated``: a scripted stand-in that misbehaves on purpose (paraphrased quotes,
  invented numbers, a fabricated budget, missed items). It proves that the evidence rules
  catch these mistakes. It says nothing about how good a real model is.
"""
import hashlib
import json
import os
import statistics
import urllib.parse
from collections import defaultdict

from . import ai, engine, evaluation, service, verifier

# USD per million tokens (input, output), from Anthropic's published price list.
PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}

CONFIGS = (("rules", "Rules engine (default)"), ("model", "Live model + rules safety net"), ("model_only", "Live model alone"))


def payload_key(payload):
    """A stable key for a request payload: the model, the prompt and the (masked) request."""
    blob = json.dumps([payload["model"], payload["system"], payload["messages"]], sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class Recorder:
    """Wraps a transport, keeps every answer in memory and optionally appends it to a JSONL file."""

    def __init__(self, transport, path=None):
        self.transport, self.path, self.answers = transport, path, {}

    def __call__(self, payload):
        key = payload_key(payload)
        if key not in self.answers:
            raw = self.transport(payload)
            self.answers[key] = raw
            if self.path:
                with open(self.path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"key": key, "model": payload["model"], "response": raw}) + "\n")
        return self.answers[key]


class Replay:
    """Answers recorded by ``Recorder``. A request that was not recorded is an error, never a guess."""

    def __init__(self, path):
        self.answers = {}
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    rec = json.loads(line)
                    self.answers[rec["key"]] = rec["response"]

    def __call__(self, payload):
        try:
            return self.answers[payload_key(payload)]
        except KeyError:
            raise ai.AIError("No recorded answer for this request (the corpus, prompt or model changed).") from None


def simulated_model(payload):
    """A deterministic stand-in for the model that makes the mistakes real models make.

    It reads the masked request with the rules engine, then: drops every 5th item (missed
    coverage), paraphrases every 6th quote (must be rejected), reads the opening words of every
    3rd request as a confirmed "12 pages" claim (an invented number: must be demoted), and
    invents a budget quote in every 4th request (must be rejected).
    """
    content = payload["messages"][0]["content"]
    text = content.split("<client_request>\n", 1)[1].rsplit("\n</client_request>", 1)[0]
    items, _, _ = engine.extract_items(text, "request", None)
    out = []
    for n, it in enumerate(i for i in items if i["label"] in ("confirmed", "unclear")):
        if n % 5 == 4:
            continue
        quote, claim = it["quote"], it.get("text") or it["quote"]
        if n % 6 == 5 and len(quote) > 4:
            quote = quote.lower().replace(" a ", " the ", 1) + " please"
        out.append({"label": it["label"], "category": it["category"], "text": claim[:240], "quote": quote[:300]})
    seed = int(hashlib.sha256(text.encode("utf-8")).hexdigest(), 16)
    opening = text.split("\n")[0][:24].strip()
    if seed % 3 == 0 and len(opening) >= 2:
        out.append({"label": "confirmed", "category": "features", "text": "Website with 12 pages", "quote": opening})
    if seed % 4 == 0:
        out.append({"label": "confirmed", "category": "budget", "text": "Budget of $9,999", "quote": "budget is $9,999"})
    return {"model": "simulated", "stop_reason": "tool_use", "usage": {"input_tokens": len(content) // 4, "output_tokens": 40 * len(out)},
            "content": [{"type": "tool_use", "name": "report_items", "input": {"items": out}}]}


def _pct(a, b):
    return "%.1f%%" % (100.0 * a / b) if b else "n/a"


def run(cases, transport):
    """Evaluate ``cases`` (request cases from the corpora) and return the raw results."""
    if not isinstance(transport, (Recorder, Replay)):
        transport = Recorder(transport)  # both model variants reuse one answer per request
    results = {"checks": {c: defaultdict(lambda: [0, 0]) for c, _ in CONFIGS}, "by_case": [], "calls": [], "errors": [],
               "integrity": defaultdict(int), "rejections": []}
    for case in cases:
        text, per = case["text"], {}
        meta_box = {}

        def model_analyze(t, safety_net=True):
            r = service.analyze(t, mode="model", ai_transport=transport, safety_net=safety_net)
            meta_box["r"] = r
            return r

        per["rules"] = evaluation.check_request(case)
        try:
            per["model"] = evaluation.check_request(case, model_analyze)
            first = meta_box["r"]
            if first["mode"] != "model":
                raise ai.AIError(first["mode_note"])
            per["model_only"] = evaluation.check_request(case, lambda t: model_analyze(t, safety_net=False))
        except ai.AIError as exc:
            results["errors"].append((case["id"], str(exc)))
            continue
        rep = first["model_report"]
        results["calls"].append(rep)
        integ = results["integrity"]
        integ["proposed"] += rep.get("proposed", 0)
        integ["rejected"] += len(rep["rejected"])
        integ["demoted"] += rep["demoted"]
        integ["agreed"] += rep["agreed_with_rules"]
        integ["model_only"] += rep["model_only"]
        integ["safety_net"] += rep["rules_safety_net"]
        integ["veto"] += rep.get("rules_veto", 0)
        confirmed = [i for i in first["items"] if i["label"] == "confirmed"]
        integ["confirmed"] += len(confirmed)
        integ["confirmed_exact"] += sum(1 for i in confirmed if text[i["start"]:i["end"]] == i["quote"] and i["verified"] is True)
        integ["reverify_clean"] += int(verifier.verify_items(text, first["items"])[1]["ok"])
        integ["requests"] += 1
        results["rejections"] += [(case["id"], r["quote"], r["reason"]) for r in rep["rejected"]]
        for cfg, checks in per.items():
            for name, ok, _ in checks:
                bucket = results["checks"][cfg][evaluation.check_kind(name)]
                bucket[0] += ok
                bucket[1] += 1
        rules_ok = {n: ok for n, ok, _ in per["rules"]}
        model_ok = {n: ok for n, ok, _ in per["model"]}
        results["by_case"].append((case["id"], [n for n in rules_ok if rules_ok[n] and not model_ok.get(n, False)],
                                   [n for n in model_ok if model_ok[n] and not rules_ok.get(n, False)]))
    return results


def _totals(bucket):
    return sum(v[0] for v in bucket.values()), sum(v[1] for v in bucket.values())


def _via():
    """Where a live run was sent: the API host for an OpenAI-compatible provider (never the key)."""
    if ai.provider() != "openai":
        return " (Anthropic API)"
    host = urllib.parse.urlsplit(ai._openai_settings()[0]).hostname or "unknown host"
    return " (OpenAI-compatible API at %s)" % host


def build_report(results, source, model, date, version, n_cases):
    """Markdown report. ``source`` is "live", "replay" or "simulated"."""
    calls = results["calls"]
    integ = results["integrity"]
    head = {
        "live": "Results from a **live run** against `%s`%s on %s." % (model, _via(), date),
        "replay": "Results **replayed** from answers `%s` gave in an earlier live run (recorded responses, rebuilt on %s)." % (model, date),
        "simulated": ("**No live model was used for this report.** These numbers come from a scripted stand-in that makes "
                      "deliberate mistakes, to show that the evidence rules catch them. They say nothing about a real "
                      "model's accuracy. Run `python scripts/evaluate_model.py --live --write` with an API key to replace this report."),
    }[source]
    lines = ["# Live-model extraction: quality report", "",
             "Generated by `python scripts/evaluate_model.py` (BriefReady %s, source: %s)." % (version, source), "",
             "> " + head, "",
             "%d of %d corpus requests evaluated. Client replies are not part of this report because answer-back always uses "
             "the rules engine." % (integ["requests"], n_cases), ""]
    lines += ["## Checks passed", "", "| Mode | Passed | Total | Rate |", "|---|---:|---:|---:|"]
    for cfg, label in CONFIGS:
        p, t = _totals(results["checks"][cfg])
        lines.append("| %s | %d | %d | %s |" % (label, p, t, _pct(p, t)))
    kinds = sorted({k for cfg, _ in CONFIGS for k in results["checks"][cfg]})
    lines += ["", "## By kind of check", "", "| Check | Rules | Model + rules | Model alone |", "|---|---:|---:|---:|"]
    for k in kinds:
        cells = []
        for cfg, _ in CONFIGS:
            p, t = results["checks"][cfg].get(k, [0, 0])
            cells.append("%d/%d" % (p, t))
        lines.append("| %s | %s |" % (k, " | ".join(cells)))
    lines += ["", "## Evidence integrity", "",
              "These must hold whatever the model does. A single failure here would be a bug in BriefReady, not in the model.", "",
              "| Measure | Value |", "|---|---:|",
              "| Items the model proposed | %d |" % integ["proposed"],
              "| Dropped before verification (quote not word for word, or invalid) | %d (%s) |" % (integ["rejected"], _pct(integ["rejected"], integ["proposed"])),
              "| Demoted to Unclear: claim not supported by its quote | %d |" % integ["demoted"],
              "| Agreed with the rules engine (same text, same reading) | %d |" % integ["agreed"],
              "| Found only by the model | %d |" % integ["model_only"],
              "| Filled in by the rules safety net | %d |" % integ["safety_net"],
              "| Kept Unclear by the rules veto (model said Confirmed, rules read it as ambiguous) | %d |" % integ["veto"],
              "| Confirmed items with an exact, verified quote | %d of %d |" % (integ["confirmed_exact"], integ["confirmed"]),
              "| Requests where re-verification found nothing to fix | %d of %d |" % (integ["reverify_clean"], integ["requests"])]
    lat = [c["latency_ms"] for c in calls if c.get("latency_ms") is not None]
    tin = sum(c.get("input_tokens") or 0 for c in calls)
    tout = sum(c.get("output_tokens") or 0 for c in calls)
    lines += ["", "## Cost and speed", ""]
    if source == "live" and lat:
        price = PRICES.get(model)
        cost = "$%.2f" % ((tin * price[0] + tout * price[1]) / 1e6) if price else "unknown for this model"
        lines += ["| Measure | Value |", "|---|---:|",
                  "| Median latency | %.1f s |" % (statistics.median(lat) / 1000),
                  "| Slowest request | %.1f s |" % (max(lat) / 1000),
                  "| Tokens in / out | %d / %d |" % (tin, tout), "| Cost of this run | %s |" % cost]
    else:
        lines += ["Not measured: latency and cost are only reported for a live run."]
    lines += ["", "## Where the model did worse than the rules", ""]
    worse = [(cid, n) for cid, lost, _ in results["by_case"] for n in lost]
    lines += ["- `%s`: %s" % w for w in worse[:40]] or ["None."]
    if len(worse) > 40:
        lines.append("- … and %d more." % (len(worse) - 40))
    lines += ["", "## Where the model did better than the rules", ""]
    better = [(cid, n) for cid, _, won in results["by_case"] for n in won]
    lines += ["- `%s`: %s" % b for b in better[:40]] or ["None."]
    lines += ["", "## Dropped proposals (first 25)", ""]
    lines += ["- `%s`: “%s”. %s" % r for r in results["rejections"][:25]] or ["None."]
    if results["errors"]:
        lines += ["", "## Requests that failed", ""]
        lines += ["- `%s`: %s" % e for e in results["errors"]]
    lines += ["", "## How to read this", "",
              "- The corpus is synthetic and was written to exercise the rules engine, so it favours the rules. "
              "Gains for the model show up mostly as items the rules miss.",
              "- \"Model + rules\" is what the app runs in live-model mode. Rules mode stays the default because it is "
              "deterministic, free and needs no network.",
              "- Every request sent to the model has contact details masked first (see [privacy](privacy.md)).", "",
              "## How to run it", "", "```bash",
              "export ANTHROPIC_API_KEY=...   # on the machine that runs the script, or for an OpenAI-compatible API:",
              "# export AI_PROVIDER=openai AI_BASE_URL=https://... AI_API_KEY=... AI_MODEL=...",
              "python scripts/evaluate_model.py --live --limit 5     # a cheap trial",
              "python scripts/evaluate_model.py --live --write       # every request; writes this file",
              "python scripts/evaluate_model.py --replay evaluation-runs/<file>.jsonl --write   # rebuild from recorded answers",
              "```", "",
              "A live run calls the model once per request and saves every answer in `evaluation-runs/`, so anyone can replay "
              "the report without a key and check it against the answers. Set `ANTHROPIC_MODEL` to evaluate another model.", ""]
    return "\n".join(lines)

