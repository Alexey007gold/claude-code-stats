import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import extract_stats


class ScriptJsonTest(unittest.TestCase):

    def test_embedded_text_cannot_change_how_the_script_tag_is_parsed(self):
        data = {"prompt": "<!-- note\n<script src=x> </script> -->"}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "index.html"
            with mock.patch.object(extract_stats, "DASHBOARD_HTML", out):
                extract_stats.generate_dashboard(data)
            html = out.read_text(encoding="utf-8")
        payload = html.split("\nconst D = ", 1)[1].split(";\n", 1)[0]
        self.assertNotIn("<", payload)
        self.assertEqual(json.loads(payload), data)


if __name__ == "__main__":
    unittest.main()
