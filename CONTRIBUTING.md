# Contributing

Thanks for helping make briefs more honest.

## Ground rules

1. **No assumptions presented as facts.** A Confirmed item needs an exact quotation; a Missing item must never have one.
2. **The verifier decides.** Don’t add code paths that skip `verifier.verify_items` or promote an item.
3. **Python + vanilla JS only.** No TypeScript in the product, no front-end frameworks, no database, no required accounts or keys.
4. **Render text as text.** Use `h()` / `textContent`; never `innerHTML`.
5. **Don’t log or store request text.**

## Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python app.py        # http://127.0.0.1:5000
python -m pytest
```

## Common changes

- **New vague term**: add it to a family in `briefready/lexicon.py` (or a new `_e(...)` entry). Entries need an explanation, a
  “why it matters” and a question. Add a case to `tests/golden_corpus.json`.
- **New decision**: add it to `briefready/taxonomy.py` (`applies_to`, `priority`, `why`, `question`), then to the brief section
  map in `briefready/brief.py`. `test_taxonomy_is_valid_and_complete` guards the structure (update the expected count).
- **New extraction rule**: add it in `engine.py`; the quote must be a slice of the input. Add positive *and* negative tests.
- **New tension pair**: add to `PAIRS` in `briefready/tension.py`; it must be a direct opposition (`contradiction`) or a soft one (`potential_tension`).

## Pull requests

- Keep changes focused; update the README, `docs/` (user guide, API, configuration, limitations), ARCHITECTURE and TESTING
  when behaviour changes. Document what actually exists.
- If you change the UI, run `python scripts/screenshots.py` so the screenshots in `docs/screenshots/` still match.
- All tests must pass: `python -m pytest`. If you touch the UI, run `tests/e2e` (or the jsdom smoke test).
- Don’t claim accuracy numbers from the synthetic corpus.
