import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from claudestats_core.history import group_history_by_session, history_messages
from tests.fixture_utils import (assistant_line, patched_sources, user_line,
                                 write_jsonl)


def _ms(iso):
    return int(datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).timestamp() * 1000)


def _entry(session_id, iso, display="do the thing", project="/home/u/work/repo"):
    return {"display": display, "timestamp": _ms(iso),
            "project": project, "sessionId": session_id}


HISTORY = [
    _entry("S1", "2026-06-10T10:00:00"),
    _entry("GONE", "2026-06-11T09:30:00", display="second prompt"),
    _entry("GONE", "2026-06-11T09:00:00", display="first prompt"),
    _entry("GONE", "2026-06-11T09:10:00", display="/clear"),
    _entry("", "2026-06-11T09:20:00", display="legacy entry"),
]


def _build(history):
    tmp = Path(tempfile.mkdtemp(prefix="cs-hist-"))
    pd = tmp / "projects"
    write_jsonl(pd / "proj1" / "S1.jsonl", [user_line(), assistant_line()])
    with patched_sources(pd) as es:
        sessions = es.parse_session_transcripts()
        return es.build_dashboard_data(sessions, {}, {}, history)


class HistoryBackfillTest(unittest.TestCase):
    def setUp(self):
        self.data = _build(HISTORY)
        self.by_id = {s["session_id"]: s for s in self.data["sessions"]}

    def test_history_only_session_is_added(self):
        self.assertEqual(set(self.by_id), {"S1", "GONE"})
        gone = self.by_id["GONE"]
        self.assertTrue(gone["from_history"])
        self.assertFalse(self.by_id["S1"]["from_history"])
        self.assertEqual(gone["messages"], 2)
        self.assertEqual(gone["user_messages"], 2)
        self.assertEqual(gone["cost"], 0)
        self.assertEqual(gone["first_prompt"], "first prompt")
        self.assertEqual(gone["project"], "work/repo")
        self.assertEqual(gone["date"], "2026-06-11")
        self.assertEqual(gone["duration_min"], 30.0)

    def test_history_only_session_feeds_aggregates(self):
        kpi = self.data["kpi"]
        self.assertEqual(kpi["total_sessions"], 2)
        self.assertEqual(kpi["total_messages"], self.by_id["S1"]["messages"] + 2)
        self.assertEqual(kpi["total_prompts"], len(HISTORY))
        daily = {d["date"]: d for d in self.data["daily_messages"]}
        self.assertEqual(daily["2026-06-11"]["messages"], 2)
        self.assertEqual(daily["2026-06-11"]["sessions"], 1)
        self.assertIn("work/repo", [p["name"] for p in self.data["projects"]])

    def test_without_history_nothing_is_added(self):
        data = _build([])
        self.assertEqual([s["session_id"] for s in data["sessions"]], ["S1"])
        self.assertEqual(data["kpi"]["total_prompts"], 0)


class HistoryMessagesTest(unittest.TestCase):
    def test_messages_are_chronological_user_prompts(self):
        msgs = history_messages(group_history_by_session(HISTORY)["GONE"])
        self.assertEqual([m["content"] for m in msgs], ["first prompt", "second prompt"])
        self.assertTrue(all(m["role"] == "user" for m in msgs))
        self.assertEqual(msgs[0]["timestamp"], "2026-06-11T09:00:00+00:00")

    def test_entries_without_session_id_are_ignored(self):
        self.assertNotIn("", group_history_by_session(HISTORY))


if __name__ == "__main__":
    unittest.main()
