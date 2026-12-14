"""Quality report for live-model extraction (see briefready/model_eval.py).

    python scripts/evaluate_model.py --simulated             # no API key: checks the evidence rules with a scripted model
    python scripts/evaluate_model.py --live --write          # needs ANTHROPIC_API_KEY (or AI_PROVIDER=openai with AI_BASE_URL, AI_API_KEY, AI_MODEL); records answers and writes the report
    python scripts/evaluate_model.py --replay FILE --write   # rebuild the report from recorded answers
    python scripts/evaluate_model.py --live --limit 10       # try a few requests first

--write saves docs/model-evaluation.md. Live runs append every answer to
evaluation-runs/<model>-<date>.jsonl so the report can be replayed and audited.
A live run calls the model once per request (66 requests at the time of writing).
"""
import argparse
import datetime
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from briefready import __version__, ai, model_eval  # noqa: E402


def _load(name):
    with open(os.path.join(ROOT, "tests", name), encoding="utf-8") as fh:
        return json.load(fh)


def _patient(transport, tries=8):
    """Retry a rate-limited call (HTTP 429), waiting longer each time. Free API tiers limit tokens per minute."""
    def call(payload):
        for attempt in range(1, tries + 1):
            try:
                return transport(payload)
            except ai.AIError as exc:
                if "HTTP 429" not in str(exc) or attempt == tries:
                    raise
                wait = min(10 * attempt, 60)
                print("Rate limited; waiting %d s (attempt %d of %d)" % (wait, attempt, tries), file=sys.stderr)
                time.sleep(wait)
    return call


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--live", action="store_true", help="call the configured model (ANTHROPIC_API_KEY, or AI_PROVIDER=openai with AI_BASE_URL, AI_API_KEY and AI_MODEL)")
    src.add_argument("--replay", metavar="FILE", help="use answers recorded by an earlier live run")
    src.add_argument("--simulated", action="store_true", help="use the scripted stand-in model (no network)")
    ap.add_argument("--limit", type=int, help="only evaluate the first N requests")
    ap.add_argument("--write", action="store_true", help="save the report as docs/model-evaluation.md")
    args = ap.parse_args(argv)

    cases = _load("golden_corpus.json") + _load("eval_corpus.json")["requests"]
    if args.limit:
        cases = cases[:args.limit]
    today = datetime.date.today().isoformat()
    model = ai.model_name()
    if args.live:
        if not ai.is_available():
            print("No model is configured, so nothing was sent. Set ANTHROPIC_API_KEY, or AI_PROVIDER=openai with an https "
                  "AI_BASE_URL, AI_API_KEY and AI_MODEL. Or use --simulated.", file=sys.stderr)
            return 2
        os.makedirs(os.path.join(ROOT, "evaluation-runs"), exist_ok=True)
        record = os.path.join(ROOT, "evaluation-runs", "%s-%s.jsonl" % (re.sub(r"[^A-Za-z0-9._-]+", "_", model), today))
        transport, source = model_eval.Recorder(_patient(ai._http_transport), record), "live"
        if os.path.exists(record):  # resume: answers already recorded today are reused, not requested again
            transport.answers.update(model_eval.Replay(record).answers)
        print("Calling %s for %d requests (%d already recorded); answers are saved to %s"
              % (model, len(cases), len(transport.answers), record), file=sys.stderr)
    elif args.replay:
        transport, source = model_eval.Replay(args.replay), "replay"
        with open(args.replay, encoding="utf-8") as fh:
            first = next((json.loads(line) for line in fh if line.strip()), {})
        if first.get("model") and first["model"] != model:
            print("These answers were recorded with model %s, but the current settings select %s, so no request "
                  "would match. Set the same model (ANTHROPIC_MODEL, or AI_PROVIDER=openai with AI_MODEL) and run "
                  "again." % (first["model"], model), file=sys.stderr)
            return 2
    else:
        transport, source, model = model_eval.simulated_model, "simulated", "simulated"

    results = model_eval.run(cases, transport)
    report = model_eval.build_report(results, source, model, today, __version__, len(cases))
    print(report)
    if args.write:
        with open(os.path.join(ROOT, "docs", "model-evaluation.md"), "w", encoding="utf-8") as fh:
            fh.write(report)
    integ = results["integrity"]
    return 0 if integ["confirmed_exact"] == integ["confirmed"] and integ["reverify_clean"] == integ["requests"] else 1


if __name__ == "__main__":
    sys.exit(main())
