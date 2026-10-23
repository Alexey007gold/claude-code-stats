import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from extract_stats import _messages_from_lines


def _assistant(mid, blocks):
    return json.dumps({
        "type": "assistant",
        "timestamp": "2026-01-01T10:00:00Z",
        "message": {
            "id": mid,
            "model": "claude-opus-4-8",
            "content": blocks,
            "usage": {"input_tokens": 10, "output_tokens": 5},
        },
    })


def _results(blocks):
    return json.dumps({
        "type": "user",
        "timestamp": "2026-01-01T10:00:05Z",
        "message": {"role": "user", "content": blocks},
    })


LONG_COMMAND = "echo " + "x" * 500


class ToolResultPairingTest(unittest.TestCase):
    def setUp(self):
        lines = [
            _assistant("msg_A", [
                {"type": "tool_use", "id": "t_bash", "name": "Bash",
                 "input": {"command": LONG_COMMAND, "description": "Print"}},
                {"type": "tool_use", "id": "t_edit", "name": "Edit",
                 "input": {"file_path": "/a.py", "old_string": "a", "new_string": "b"}},
                {"type": "tool_use", "id": "t_grep", "name": "Grep",
                 "input": {"pattern": "foo"}},
            ]),
            _results([
                {"type": "tool_result", "tool_use_id": "t_bash", "content": "ok"},
                {"type": "tool_result", "tool_use_id": "t_edit", "is_error": True,
                 "content": "<tool_use_error>String not found</tool_use_error>"},
                {"type": "tool_result", "tool_use_id": "t_grep",
                 "content": [{"type": "text", "text": "line1"},
                             {"type": "image", "source": {}},
                             {"type": "text", "text": "line2"}]},
            ]),
        ]
        messages = _messages_from_lines(lines)
        assistant = next(m for m in messages if m["role"] == "assistant")
        self.tools = {t["name"]: t for t in assistant["tools"]}

    def test_full_input_is_kept(self):
        self.assertEqual(self.tools["Bash"]["input"]["command"], LONG_COMMAND)
        self.assertEqual(self.tools["Bash"]["detail"], LONG_COMMAND)
        self.assertEqual(self.tools["Edit"]["input"]["new_string"], "b")

    def test_success_result_is_paired_by_tool_use_id(self):
        self.assertEqual(self.tools["Bash"]["result"], {"content": "ok", "is_error": False})

    def test_error_result_is_flagged(self):
        result = self.tools["Edit"]["result"]
        self.assertTrue(result["is_error"])
        self.assertIn("String not found", result["content"])

    def test_list_content_joins_text_blocks_only(self):
        self.assertEqual(self.tools["Grep"]["result"]["content"], "line1\nline2")

    def test_unanswered_tool_has_no_result(self):
        messages = _messages_from_lines([
            _assistant("msg_B", [{"type": "tool_use", "id": "t_x", "name": "Read",
                                  "input": {"file_path": "/b"}}]),
        ])
        tool = messages[0]["tools"][0]
        self.assertNotIn("result", tool)
        self.assertEqual(tool["input"], {"file_path": "/b"})


if __name__ == "__main__":
    unittest.main()
