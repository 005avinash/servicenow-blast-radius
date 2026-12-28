import os
import sys
import tempfile
import unittest
from pathlib import Path

# Ensure project root is on sys.path so `from src.extractor import ServiceNowExtractor` works
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.extractor import ServiceNowExtractor


class TestServiceNowExtractor(unittest.TestCase):
    """Unit tests for ServiceNowExtractor two-pass scope resolution & Delta payload unwrapping."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_dir = Path(self.temp_dir.name) / "data"
        self.delta_dir = Path(self.temp_dir.name) / "delta"
        self.base_dir.mkdir()
        self.delta_dir.mkdir()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_two_pass_scoped_app_resolution_and_active_filtering(self):
        # File 1: Scoped app definition
        apps_xml = """<?xml version="1.0" encoding="UTF-8"?>
        <unload>
            <sys_store_app>
                <sys_id>aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa</sys_id>
                <name>Enterprise Security Ops</name>
                <scope>x_sec_ops</scope>
            </sys_store_app>
        </unload>
        """
        # File 2: Script Includes (one active in custom scope, one inactive that must be skipped)
        scripts_xml = """<?xml version="1.0" encoding="UTF-8"?>
        <unload>
            <sys_script_include>
                <sys_id>11111111111111111111111111111111</sys_id>
                <name>SecurityAuditHelper</name>
                <sys_scope>aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa</sys_scope>
                <active>true</active>
                <script><![CDATA[var SecurityAuditHelper = Class.create();]]></script>
            </sys_script_include>
            <sys_script_include>
                <sys_id>22222222222222222222222222222222</sys_id>
                <name>DeprecatedHelper</name>
                <sys_scope>aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa</sys_scope>
                <active>false</active>
                <script><![CDATA[var DeprecatedHelper = Class.create();]]></script>
            </sys_script_include>
        </unload>
        """
        # Put scripts in a.xml and apps in z.xml to verify two-pass order independence
        (self.base_dir / "a_scripts.xml").write_text(scripts_xml, encoding="utf-8")
        (self.base_dir / "z_apps.xml").write_text(apps_xml, encoding="utf-8")

        extractor = ServiceNowExtractor(self.base_dir)
        artifacts = extractor.extract_script_artifacts()

        self.assertEqual(len(artifacts), 1)
        self.assertEqual(artifacts[0]["name"], "SecurityAuditHelper")
        self.assertEqual(artifacts[0]["app_name"], "Enterprise Security Ops")
        self.assertFalse(artifacts[0]["is_delta"])

    def test_ui_action_disambiguation_and_ui_page_script_combining(self):
        ui_xml = """<?xml version="1.0" encoding="UTF-8"?>
        <unload>
            <sys_ui_action>
                <sys_id>33333333333333333333333333333333</sys_id>
                <name>Approve Change</name>
                <active>true</active>
                <script><![CDATA[current.state = 'approved';]]></script>
            </sys_ui_action>
            <sys_ui_page>
                <sys_id>44444444444444444444444444444444</sys_id>
                <name>esignature_modal</name>
                <active>true</active>
                <client_script><![CDATA[function submitModal() {}]]></client_script>
                <processing_script><![CDATA[var utils = new ESignatureUtils();]]></processing_script>
            </sys_ui_page>
            <sys_script_client>
                <sys_id>55555555555555555555555555555555</sys_id>
                <name>OnLoadCheck</name>
                <active>true</active>
                <script><![CDATA[function onLoad() {}]]></script>
            </sys_script_client>
        </unload>
        """
        (self.base_dir / "ui_artifacts.xml").write_text(ui_xml, encoding="utf-8")

        extractor = ServiceNowExtractor(self.base_dir)
        artifacts = extractor.extract_script_artifacts()
        by_id = {a["sys_id"]: a for a in artifacts}

        # UI Action name should include [sys_id]
        self.assertEqual(
            by_id["33333333333333333333333333333333"]["name"],
            "Approve Change [33333333333333333333333333333333]",
        )
        # UI Page should combine client_script and processing_script
        self.assertIn("submitModal", by_id["44444444444444444444444444444444"]["script"])
        self.assertIn("ESignatureUtils", by_id["44444444444444444444444444444444"]["script"])
        # sys_script_client should normalize to sys_client_script
        self.assertEqual(by_id["55555555555555555555555555555555"]["table"], "sys_client_script")

    def test_delta_update_set_payload_unwrapping_and_delete_skip(self):
        # First map a scope in baseline
        apps_xml = """<?xml version="1.0" encoding="UTF-8"?>
        <unload>
            <sys_store_app>
                <sys_id>bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb</sys_id>
                <name>Change Management Core</name>
            </sys_store_app>
        </unload>
        """
        (self.base_dir / "apps.xml").write_text(apps_xml, encoding="utf-8")

        # Exported Update Set with HTML-escaped XML inside <payload>, plus a DELETE record to ignore
        delta_xml = """<?xml version="1.0" encoding="UTF-8"?>
        <unload>
            <sys_update_xml>
                <action>INSERT_OR_UPDATE</action>
                <payload>&lt;?xml version="1.0" encoding="UTF-8"?&gt;&lt;record_update&gt;&lt;sys_script&gt;&lt;sys_id&gt;77777777777777777777777777777777&lt;/sys_id&gt;&lt;name&gt;Validate Emergency Change&lt;/name&gt;&lt;sys_scope&gt;bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb&lt;/sys_scope&gt;&lt;active&gt;true&lt;/active&gt;&lt;script&gt;var gr = new GlideRecord('change_request');&lt;/script&gt;&lt;/sys_script&gt;&lt;/record_update&gt;</payload>
            </sys_update_xml>
            <sys_update_xml>
                <action>DELETE</action>
                <payload>&lt;?xml version="1.0" encoding="UTF-8"?&gt;&lt;record_update&gt;&lt;sys_script&gt;&lt;sys_id&gt;88888888888888888888888888888888&lt;/sys_id&gt;&lt;name&gt;DeletedRule&lt;/name&gt;&lt;active&gt;true&lt;/active&gt;&lt;script&gt;// deleted&lt;/script&gt;&lt;/sys_script&gt;&lt;/record_update&gt;</payload>
            </sys_update_xml>
        </unload>
        """
        (self.delta_dir / "update_set_v1.xml").write_text(delta_xml, encoding="utf-8")

        extractor = ServiceNowExtractor(self.base_dir)
        extractor.extract_script_artifacts()
        deltas = extractor.extract_delta_update_set(self.delta_dir)

        self.assertEqual(len(deltas), 1)
        self.assertEqual(deltas[0]["name"], "Validate Emergency Change")
        self.assertEqual(deltas[0]["app_name"], "Change Management Core")
        self.assertTrue(deltas[0]["is_delta"])
        self.assertIn("GlideRecord('change_request')", deltas[0]["script"])

    def test_missing_input_directory_raises_file_not_found(self):
        missing_path = Path(self.temp_dir.name) / "does_not_exist"
        extractor = ServiceNowExtractor(missing_path)
        with self.assertRaises(FileNotFoundError):
            extractor.extract_script_artifacts()


if __name__ == "__main__":
    unittest.main()
