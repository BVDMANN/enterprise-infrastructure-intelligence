import importlib.util
import json
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("pip-audit-summary.py")
SPEC = importlib.util.spec_from_file_location("pip_audit_summary", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Cannot load audit classifier at {SCRIPT}")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)
classify = MODULE.classify


def report(vulns=None):
    return {
        "dependencies": [
            {"name": "example", "version": "1.0", "vulns": vulns or []}
        ]
    }


class PipAuditSummaryTests(unittest.TestCase):
    def test_clean_report_is_clean(self):
        result = classify(json.dumps(report()), 0)
        self.assertEqual(result["status"], "CLEAN")
        self.assertEqual(result["exit_code"], 0)

    def test_findings_are_report_only(self):
        payload = report([{"id": "PYSEC-2026-1", "fix_versions": ["1.1"]}])
        result = classify(json.dumps(payload), 1)
        self.assertEqual(result["status"], "FINDINGS")
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["findings"][0][2]["id"], "PYSEC-2026-1")

    def test_missing_fix_versions_defaults_to_empty_list(self):
        payload = report([{"id": "PYSEC-2026-1"}])
        result = classify(json.dumps(payload), 1)
        self.assertEqual(result["status"], "FINDINGS")
        self.assertEqual(result["findings"][0][2]["fix_versions"], [])

    def test_null_fix_versions_is_blocking_schema_error(self):
        payload = report([{"id": "PYSEC-2026-1", "fix_versions": None}])
        result = classify(json.dumps(payload), 1)
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["exit_code"], 2)

    def test_mistyped_fix_versions_entry_is_blocking_schema_error(self):
        payload = report([{"id": "PYSEC-2026-1", "fix_versions": ["1.1", 2]}])
        result = classify(json.dumps(payload), 1)
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["exit_code"], 2)

    def test_non_finding_tool_failure_is_blocking_error(self):
        result = classify("{}", 2)
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["exit_code"], 2)

    def test_malformed_json_is_blocking_error(self):
        result = classify('{"dependencies":', 1)
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["exit_code"], 2)

    def test_invalid_schema_is_blocking_error(self):
        result = classify('{"dependencies": null}', 0)
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["exit_code"], 2)

    def test_exit_code_and_report_must_agree(self):
        result = classify(json.dumps(report([{"id": "PYSEC-2026-1"}])), 0)
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["exit_code"], 2)


if __name__ == "__main__":
    unittest.main()
