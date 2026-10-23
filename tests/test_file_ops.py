import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from claudestats_core.sessions import bash_file_ops, summarize_file_ops
from tests.fixture_utils import (assistant_line, patched_sources, user_line,
                                 write_jsonl)


def op(kind, path, ts):
    return {"op": kind, "path": path, "timestamp": ts}


class BashFileOpsTest(unittest.TestCase):
    def test_pagers_are_views(self):
        self.assertEqual(bash_file_ops("cat src/a.py"), [("view", "src/a.py")])
        self.assertEqual(bash_file_ops("head -n 20 README.md"), [("view", "README.md")])
        self.assertEqual(bash_file_ops("tail -f logs/app.log"), [("view", "logs/app.log")])
        self.assertEqual(bash_file_ops("less notes.txt"), [("view", "notes.txt")])

    def test_rm_and_git_rm_are_deletes(self):
        self.assertEqual(bash_file_ops("rm -f build/out.js"), [("delete", "build/out.js")])
        self.assertEqual(bash_file_ops("git rm --cached old.py"), [("delete", "old.py")])

    def test_chained_commands_yield_every_op(self):
        self.assertEqual(bash_file_ops("cat a.txt && rm b.txt | head c.log"),
                         [("delete", "b.txt"), ("view", "a.txt"), ("view", "c.log")])

    def test_non_paths_are_ignored(self):
        self.assertEqual(bash_file_ops("cat $FILE"), [])
        self.assertEqual(bash_file_ops("rm -rf node_modules"), [])
        self.assertEqual(bash_file_ops("ls -la && git status"), [])
        self.assertEqual(bash_file_ops("concat foo.txt"), [])
        self.assertEqual(bash_file_ops(""), [])
        self.assertEqual(bash_file_ops(None), [])

    def test_flags_and_globs_are_not_files(self):
        self.assertEqual(bash_file_ops("docker run --rm -v data:/s:ro img"), [])
        self.assertEqual(bash_file_ops("docker run --rm -e NODE_PATH=/app/x img"), [])
        self.assertEqual(bash_file_ops("rm -f /tmp/run/*.log"), [])
        self.assertEqual(bash_file_ops("npm run --cat x.js"), [])
        self.assertEqual(bash_file_ops("(cat snap.txt)"), [("view", "snap.txt")])


class SummarizeFileOpsTest(unittest.TestCase):
    def test_changes_are_chronological_and_collapse_consecutive_repeats(self):
        ops = [
            op("edit", "/p/b.py", "2026-06-10T10:00:03Z"),
            op("write", "/p/a.py", "2026-06-10T10:00:01Z"),
            op("edit", "/p/b.py", "2026-06-10T10:00:04Z"),
            op("edit", "/p/a.py", "2026-06-10T10:00:05Z"),
            op("edit", "/p/b.py", "2026-06-10T10:00:06Z"),
            op("delete", "/p/a.py", "2026-06-10T10:00:07Z"),
        ]
        result = summarize_file_ops(ops)
        self.assertEqual(result["file_changes"], [
            {"op": "write", "path": "/p/a.py"},
            {"op": "edit", "path": "/p/b.py"},
            {"op": "edit", "path": "/p/a.py"},
            {"op": "edit", "path": "/p/b.py"},
            {"op": "delete", "path": "/p/a.py"},
        ])
        self.assertEqual(result["file_stats"],
                         {"added": 1, "edited": 3, "deleted": 1, "viewed": 0})

    def test_viewed_files_are_unique_in_first_seen_order(self):
        ops = [
            op("view", "b.txt", "2026-06-10T10:00:02Z"),
            op("read", "/p/a.py", "2026-06-10T10:00:01Z"),
            op("read", "/p/a.py", "2026-06-10T10:00:03Z"),
            op("edit", "/p/a.py", "2026-06-10T10:00:04Z"),
        ]
        result = summarize_file_ops(ops)
        self.assertEqual(result["viewed_files"], ["/p/a.py", "b.txt"])
        self.assertEqual(result["file_stats"],
                         {"added": 0, "edited": 1, "deleted": 0, "viewed": 2})

    def test_empty_input(self):
        self.assertEqual(summarize_file_ops(None), {
            "file_changes": [], "viewed_files": [],
            "file_stats": {"added": 0, "edited": 0, "deleted": 0, "viewed": 0},
        })


TOOL_TURN = [
    {"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": "/p/a.py"}},
    {"type": "tool_use", "id": "t2", "name": "Write", "input": {"file_path": "/p/new.py"}},
    {"type": "tool_use", "id": "t3", "name": "Edit", "input": {"file_path": "/p/a.py"}},
    {"type": "tool_use", "id": "t4", "name": "Bash",
     "input": {"command": "cat docs/x.md && rm /p/old.py"}},
]


class FileOpsPipelineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cs-fileops-"))
        self.pd = self.tmp / "projects"
        write_jsonl(self.pd / "proj1" / "S1.jsonl",
                    [user_line(), assistant_line(msg_id="m1", content=TOOL_TURN)])

    def _parse(self, cache_dir):
        with patched_sources(self.pd, cache_dir=cache_dir) as es:
            sessions = es.parse_session_transcripts()
            return sessions, es.build_dashboard_data(sessions, {}, {}, [])

    def test_session_row_carries_counts_only(self):
        _, data = self._parse(self.tmp / "cache")
        row = data["sessions"][0]
        self.assertEqual(row["file_stats"],
                         {"added": 1, "edited": 1, "deleted": 1, "viewed": 2})
        self.assertEqual(row["file_ops_count"], 5)
        self.assertNotIn("file_changes", row)
        self.assertNotIn("viewed_files", row)

    def test_warm_cache_keeps_bash_ops(self):
        cache = self.tmp / "cache"
        cold_sessions, cold = self._parse(cache)
        warm_sessions, warm = self._parse(cache)
        self.assertEqual(warm_sessions["S1"]["file_ops"], cold_sessions["S1"]["file_ops"])
        self.assertEqual(warm["sessions"][0]["file_stats"], cold["sessions"][0]["file_stats"])
        self.assertIn({"op": "delete", "path": "/p/old.py",
                       "timestamp": "2026-06-10T10:00:05Z"},
                      warm_sessions["S1"]["file_ops"])


if __name__ == "__main__":
    unittest.main()
