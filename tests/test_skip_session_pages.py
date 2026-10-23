import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import extract_stats as es  # noqa: E402
from tests.fixture_utils import patched_cache  # noqa: E402


def _row(sid, project_dir):
    return {"session_id": sid, "project_dir": project_dir,
            "project": project_dir, "cost": 1.0}


class SkipSessionPagesTest(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cs-skippages-"))
        self._cache = patched_cache()
        self._cache.__enter__()
        self.addCleanup(self._cache.__exit__, None, None, None)
        for name, value in (
            ("OUTPUT_DIR", self.tmp / "public"),
            ("SKIP_SESSION_PAGES_FOR", ["mem-observer"]),
            ("extract_session_messages",
             lambda sid, project_dir: [{"role": "user", "content": "hi",
                                        "timestamp": "2026-01-01T00:00:00Z"}]),
            ("build_session_flow", lambda messages: {}),
            ("_page_render_key", lambda sess_data, project_dir: None),
        ):
            self.addCleanup(setattr, es, name, getattr(es, name))
            setattr(es, name, value)
        es.OUTPUT_DIR.mkdir(parents=True)

    def test_matching_project_gets_no_page_and_no_chat_link(self):
        rows = [_row("KEEP", "-Users-me-Projects-app"),
                _row("SKIP", "-Users-me-claude-mem-observer-sessions")]
        es.generate_session_pages({}, rows)
        pages = {p.stem for p in (es.OUTPUT_DIR / "sessions").glob("*.html")}
        self.assertEqual(pages, {"KEEP"})
        self.assertTrue(rows[0]["has_chat"])
        self.assertFalse(rows[1]["has_chat"])

    def test_empty_list_skips_nothing(self):
        es.SKIP_SESSION_PAGES_FOR = []
        rows = [_row("A", "-Users-me-claude-mem-observer-sessions")]
        es.generate_session_pages({}, rows)
        self.assertTrue((es.OUTPUT_DIR / "sessions" / "A.html").exists())


if __name__ == "__main__":
    unittest.main()
