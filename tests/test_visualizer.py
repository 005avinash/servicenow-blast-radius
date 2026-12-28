import base64
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

# Ensure project root is on sys.path so `from src.visualizer import ServiceNowGraphVisualizer` works
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.visualizer import ServiceNowGraphVisualizer


class TestServiceNowGraphVisualizer(unittest.TestCase):
    """Unit tests for ServiceNowGraphVisualizer zero-CDN HTML & Base64 payload generation."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.output_html = Path(self.temp_dir.name) / "test_blast_radius.html"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_generates_self_contained_html_with_valid_base64_payload(self):
        edges = [
            {
                "source_name": "Verify Signature [1111]",
                "source_type": "sys_ui_action",
                "target_name": "ESignatureUtils",
                "target_type": "sys_script_include",
                "relationship": "invokes_script",
            },
            {
                "source_name": "ESignatureUtils",
                "source_type": "sys_script_include",
                "target_name": "incident",
                "target_type": "sys_db_object",
                "relationship": "queries_table",
            },
        ]
        delta_nodes = ["ESignatureUtils"]

        viz = ServiceNowGraphVisualizer(output_filename=str(self.output_html))
        viz.generate_html(edges, delta_node_names=delta_nodes)

        self.assertTrue(self.output_html.exists())
        html_text = self.output_html.read_text(encoding="utf-8")

        # Verify zero external CDN dependencies
        self.assertNotIn("http://", html_text)
        self.assertNotIn("https://", html_text)

        # Verify header metrics and delta count substitution
        self.assertIn("Indexed: 3 artifacts | 2 dependencies", html_text)
        self.assertIn("Show Delta Artifacts Only (1)", html_text)

        # Extract and decode Base64 JSON payload embedded in JS
        match = re.search(r'atob\("([A-Za-z0-9+/=]+)"\)', html_text)
        self.assertIsNotNone(match, "Base64 payload was not found in generated HTML.")
        decoded_json = json.loads(base64.b64decode(match.group(1)).decode("utf-8"))

        self.assertEqual(len(decoded_json["nodes"]), 3)
        self.assertEqual(len(decoded_json["edges"]), 2)
        self.assertTrue(decoded_json["nodes"]["ESignatureUtils"]["is_delta"])
        self.assertFalse(decoded_json["nodes"]["incident"]["is_delta"])
        self.assertEqual(decoded_json["nodes"]["ESignatureUtils"]["color"], "#4A90E2")
        self.assertEqual(decoded_json["nodes"]["incident"]["color"], "#D0021B")

    def test_empty_edges_gracefully_exits_without_crashing(self):
        viz = ServiceNowGraphVisualizer(output_filename=str(self.output_html))
        viz.generate_html([])
        self.assertFalse(self.output_html.exists())


if __name__ == "__main__":
    unittest.main()
