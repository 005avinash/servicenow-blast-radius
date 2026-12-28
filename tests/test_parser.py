import os
import sys
import unittest

# Ensure project root is on sys.path so `from src.parser import ServiceNowScriptParser` works
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.parser import ServiceNowScriptParser


class TestServiceNowScriptParser(unittest.TestCase):
    """Unit tests for ServiceNowScriptParser static dependency & inheritance extraction."""

    def setUp(self):
        self.known_includes = [
            "AbstractAjaxProcessor",
            "ESignatureUtils",
            "TaskUtils",
            "ApprovalHelper",
            "CrossScopeLogger",
        ]
        self.parser = ServiceNowScriptParser(
            target_tables=["incident", "change_request", "sys_user"],
            known_script_includes=self.known_includes,
        )

    def _edge_tuples(self, edges):
        """Helper to simplify edge assertions to (source_name, target_name, target_type, relationship)."""
        return {
            (e["source_name"], e["target_name"], e["target_type"], e["relationship"])
            for e in edges
        }

    def test_script_include_inheritance(self):
        artifact = {
            "sys_id": "11111111111111111111111111111111",
            "name": "ESignatureAjax",
            "table": "sys_script_include",
            "app_name": "Global Scope",
            "script": """
                var ESignatureAjax = Class.create();
                ESignatureAjax.prototype = Object.extendsObject(AbstractAjaxProcessor, {
                    validate: function() { return true; },
                    type: 'ESignatureAjax'
                });
            """,
        }
        edges = self._edge_tuples(self.parser.parse_dependencies(artifact))
        self.assertIn(
            ("ESignatureAjax", "AbstractAjaxProcessor", "sys_script_include", "extends_script"),
            edges,
        )

    def test_cross_scope_and_same_scope_script_calls(self):
        artifact = {
            "sys_id": "22222222222222222222222222222222",
            "name": "ChangeApprovalBR",
            "table": "sys_script",
            "app_name": "Change Management",
            "script": """
                (function executeRule(current, previous) {
                    var utils = new esignatureutils(); // case-insensitive resolution
                    utils.verify();
                    ApprovalHelper.syncState(current);
                    x_sec_ops.CrossScopeLogger.audit("approved");
                })(current, previous);
            """,
        }
        edges = self._edge_tuples(self.parser.parse_dependencies(artifact))
        self.assertIn(("ChangeApprovalBR", "Change Management", "sys_store_app", "belongs_to_app"), edges)
        self.assertIn(("ChangeApprovalBR", "ESignatureUtils", "sys_script_include", "invokes_script"), edges)
        self.assertIn(("ChangeApprovalBR", "ApprovalHelper", "sys_script_include", "invokes_script"), edges)
        self.assertIn(("ChangeApprovalBR", "CrossScopeLogger", "sys_script_include", "invokes_script"), edges)

    def test_client_side_glideajax_invocation(self):
        artifact = {
            "sys_id": "33333333333333333333333333333333",
            "name": "Verify Signature [33333333]",
            "raw_name": "Verify Signature",
            "table": "sys_ui_action",
            "app_name": "Global Scope",
            "script": """
                function onClientClick() {
                    var ga = new GlideAjax('ESignatureUtils');
                    ga.addParam('sysparm_name', 'checkStatus');
                    ga.getXMLAnswer(function(answer) {});
                }
            """,
        }
        edges = self._edge_tuples(self.parser.parse_dependencies(artifact))
        self.assertIn(
            ("Verify Signature [33333333]", "ESignatureUtils", "sys_script_include", "invokes_script"),
            edges,
        )

    def test_gliderecord_and_table_filtering(self):
        artifact = {
            "sys_id": "44444444444444444444444444444444",
            "name": "IncidentCleanupJob",
            "table": "sysauto",
            "app_name": "Global Scope",
            "script": """
                var inc = new GlideRecord('incident');
                var usr = new GlideRecordSecure("sys_user");
                var ignored = new GlideRecord('syslog'); // Not in target_tables
            """,
        }
        edges = self._edge_tuples(self.parser.parse_dependencies(artifact))
        self.assertIn(("IncidentCleanupJob", "incident", "sys_db_object", "queries_table"), edges)
        self.assertIn(("IncidentCleanupJob", "sys_user", "sys_db_object", "queries_table"), edges)
        self.assertNotIn(("IncidentCleanupJob", "syslog", "sys_db_object", "queries_table"), edges)

    def test_properties_and_events(self):
        artifact = {
            "sys_id": "55555555555555555555555555555555",
            "name": "EventDispatcherScript",
            "table": "sysevent_script_action",
            "app_name": "Global Scope",
            "event_name": "incident.escalated",
            "script": """
                var enabled = gs.getProperty('com.snc.incident.escalation.enabled');
                if (enabled === 'true') {
                    gs.eventQueue("notification.send.urgent", current, gs.getUserID());
                }
            """,
        }
        edges = self._edge_tuples(self.parser.parse_dependencies(artifact))
        self.assertIn(
            ("EventDispatcherScript", "incident.escalated", "sysevent_register", "triggered_by_event"),
            edges,
        )
        self.assertIn(
            ("EventDispatcherScript", "com.snc.incident.escalation.enabled", "sys_properties", "reads_property"),
            edges,
        )
        self.assertIn(
            ("EventDispatcherScript", "notification.send.urgent", "sysevent_register", "queues_event"),
            edges,
        )

    def test_prevents_self_reference_loops_and_duplicates(self):
        artifact = {
            "sys_id": "66666666666666666666666666666666",
            "name": "TaskUtils",
            "raw_name": "TaskUtils",
            "table": "sys_script_include",
            "app_name": "Global Scope",
            "script": """
                var selfRef1 = new TaskUtils();
                var selfRef2 = new TaskUtils();
                TaskUtils.helperMethod();
                var prop1 = gs.getProperty('glide.ui.strict_customer');
                var prop2 = gs.getProperty('glide.ui.strict_customer');
            """,
        }
        edges = self.parser.parse_dependencies(artifact)
        # Should not create self-loop edges to TaskUtils, and duplicate property reads should deduplicate to 1
        self.assertEqual(len(edges), 1)
        self.assertEqual(edges[0]["target_name"], "glide.ui.strict_customer")


if __name__ == "__main__":
    unittest.main()
