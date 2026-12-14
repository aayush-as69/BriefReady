"""Expanded evaluation corpus (tests/eval_corpus.json): 44 requests and 8 client replies.

Covers currencies (INR lakhs, EUR separators, GBP ranges, no currency), ambiguous and partial dates,
quarters and holidays, hyphenated and vague counts, bullet lists, e-mail signatures, chat-style text,
exclusions, existing systems, named integrations, contradictions, non-native English, very short and
fully vague requests, early romanised Hinglish, and answer-back negatives, corrections, retractions and vague replies.
Synthetic text: this measures rule behaviour, not real-world accuracy.
"""
import json
import os

import pytest

from briefready import evaluation

HERE = os.path.dirname(__file__)
with open(os.path.join(HERE, "eval_corpus.json"), encoding="utf-8") as fh:
    CORPUS = json.load(fh)
with open(os.path.join(HERE, "golden_corpus.json"), encoding="utf-8") as fh:
    GOLDEN = json.load(fh)


def test_corpus_is_broad():
    assert len(CORPUS["requests"]) >= 36 and len(CORPUS["replies"]) >= 6
    assert len({c["category"] for c in CORPUS["requests"]}) >= 20
    ids = [c["id"] for c in CORPUS["requests"]] + [c["id"] for c in CORPUS["replies"]] + [c["id"] for c in GOLDEN]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("case", CORPUS["requests"], ids=[c["id"] for c in CORPUS["requests"]])
def test_request_expectations(case):
    failed = [(n, d) for n, ok, d in evaluation.check_request(case) if not ok]
    assert not failed, failed


@pytest.mark.parametrize("case", CORPUS["replies"], ids=[c["id"] for c in CORPUS["replies"]])
def test_reply_expectations(case):
    failed = [(n, d) for n, ok, d in evaluation.check_reply(case) if not ok]
    assert not failed, failed


def test_golden_corpus_passes_the_same_checker():
    failed = [(c["id"], n) for c in GOLDEN for n, ok, _ in evaluation.check_request(c) if not ok]
    assert not failed, failed


def test_checker_is_not_vacuous():
    """A wrong expectation must fail, or a passing corpus would prove nothing."""
    case = {"text": "I need a logo. Budget €1.500.", "expect": {
        "confirmed": ["website"], "not_confirmed": ["logo"], "unclear": ["\u20ac1.500"], "missing": ["deliverables"]}}
    results = {n: ok for n, ok, _ in evaluation.check_request(case)}
    assert results["finds confirmed: website"] is False
    assert results["never confirms: logo"] is False
    assert results["reports missing: deliverables"] is False
    assert results["flags unclear: \u20ac1.500"] is True  # €1.500 is asked about, never read as 1.5
