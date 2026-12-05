#!/usr/bin/env python3
"""Classify pip-audit JSON without hiding tool or parsing failures.

Vulnerability findings are report-only while remediation is pending. A broken
pip-audit invocation or an invalid/inconsistent report remains a blocking error.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def classify(raw_json: str, audit_exit_code: int) -> dict[str, Any]:
    if audit_exit_code not in (0, 1):
        return {
            "status": "ERROR",
            "exit_code": audit_exit_code,
            "message": f"pip-audit tooling failed with exit code {audit_exit_code}",
        }

    try:
        report = json.loads(raw_json)
    except json.JSONDecodeError as error:
        return {
            "status": "ERROR",
            "exit_code": 2,
            "message": f"Could not parse pip-audit JSON: {error}",
        }

    if not isinstance(report, dict) or not isinstance(report.get("dependencies"), list):
        return {
            "status": "ERROR",
            "exit_code": 2,
            "message": "pip-audit JSON must contain a dependencies array",
        }

    findings: list[tuple[str, str, dict[str, Any]]] = []
    for dependency in report["dependencies"]:
        if not isinstance(dependency, dict):
            return {"status": "ERROR", "exit_code": 2, "message": "Invalid dependency entry"}
        name, version, vulns = (
            dependency.get("name"),
            dependency.get("version"),
            dependency.get("vulns"),
        )
        if not isinstance(name, str) or not isinstance(version, str) or not isinstance(vulns, list):
            return {
                "status": "ERROR",
                "exit_code": 2,
                "message": "Each dependency must contain name, version and vulns",
            }
        for vulnerability in vulns:
            if not isinstance(vulnerability, dict) or not isinstance(vulnerability.get("id"), str):
                return {
                    "status": "ERROR",
                    "exit_code": 2,
                    "message": f"Invalid vulnerability entry for {name}=={version}",
                }
            findings.append((name, version, vulnerability))

    if audit_exit_code == 0 and findings:
        return {
            "status": "ERROR",
            "exit_code": 2,
            "message": "pip-audit exited 0 but the JSON report contains vulnerabilities",
        }
    if audit_exit_code == 1 and not findings:
        return {
            "status": "ERROR",
            "exit_code": 2,
            "message": "pip-audit exited 1 but the JSON report contains no vulnerabilities",
        }
    return {
        "status": "FINDINGS" if findings else "CLEAN",
        "exit_code": 0,
        "findings": findings,
    }


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: pip-audit-summary.py REPORT.json AUDIT_EXIT_CODE", file=sys.stderr)
        return 2
    try:
        audit_exit_code = int(sys.argv[2])
        raw_json = Path(sys.argv[1]).read_text(encoding="utf-8")
    except (ValueError, OSError) as error:
        print(f"ERROR: could not read pip-audit result: {error}", file=sys.stderr)
        return 2

    result = classify(raw_json, audit_exit_code)
    status = result["status"]
    if status == "ERROR":
        print(f"Python dependency audit — ERROR: {result['message']}", file=sys.stderr)
        return int(result["exit_code"])

    findings = result.get("findings", [])
    if status == "CLEAN":
        print("Python dependency audit — CLEAN: no known vulnerabilities reported.")
        return 0

    print(f"Python dependency audit — FINDINGS (report-only): {len(findings)} advisory finding(s).")
    for name, version, vulnerability in findings:
        fixes = ", ".join(vulnerability.get("fix_versions", [])) or "no fix version listed"
        print(f"- {name}=={version}: {vulnerability['id']} (fix: {fixes})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
