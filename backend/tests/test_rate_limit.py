"""Each endpoint has its own rate-limit window per client. Before 2026-12-05
the windows were shared, so calls to one endpoint used up another's limit."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

import app.main as m


def _reset():
    m._hits.clear()
    m.GEMINI_KEY = "fake-key-for-test"
    m._gemini_call_count = 0


def test_buckets_are_independent():
    _reset()
    for _ in range(30):
        assert m.rate_ok("1.2.3.4", "interview", limit=30, window_s=3600)
    assert not m.rate_ok("1.2.3.4", "interview", limit=30, window_s=3600)
    # A full interview window must not block the study guide or resume report.
    assert m.rate_ok("1.2.3.4", "guide", limit=10, window_s=3600)
    assert m.rate_ok("1.2.3.4", "resume", limit=10, window_s=3600)
    # Another client is unaffected.
    assert m.rate_ok("5.6.7.8", "interview", limit=30, window_s=3600)


def test_guide_still_works_after_ten_interview_turns(monkeypatch):
    _reset()
    monkeypatch.setattr(
        m, "gemini_generate",
        lambda prompt, max_tokens=512, json_mode=False, _retried=False:
            '{"message": "Next question?", "is_followup": false, "scorecard": null}'
            if json_mode else "# Study guide\n\nPractice outer joins.",
    )
    client = TestClient(m.app)
    for _ in range(10):
        r = client.post("/api/interview", json={
            "track_title": "Data Analyst", "topics": ["SQL joins"], "transcript": [],
        })
        assert r.json().get("reason") != "rate-limited"
    r = client.post("/api/guide", json={
        "track_title": "Data Analyst",
        "subtopics": [{"title": "SQL joins", "mastery": 50, "concepts": []}],
    })
    assert r.json()["ok"] is True, r.json()


def test_guide_limit_still_applies():
    _reset()
    for _ in range(10):
        assert m.rate_ok("9.9.9.9", "guide", limit=10, window_s=3600)
    assert not m.rate_ok("9.9.9.9", "guide", limit=10, window_s=3600)
