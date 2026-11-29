"""Static contract tests for the Linux agent systemd unit."""

from __future__ import annotations

import unittest
from pathlib import Path


def service_directives() -> dict[str, str]:
    unit = Path(__file__).with_name("eii-agent.service").read_text(
        encoding="utf-8"
    )
    in_service = False
    directives: dict[str, str] = {}
    for raw_line in unit.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            in_service = line == "[Service]"
            continue
        if in_service and "=" in line:
            key, value = line.split("=", 1)
            directives[key] = value
    return directives


class ServiceUnitTests(unittest.TestCase):
    def test_runs_as_dedicated_unprivileged_account(self) -> None:
        directives = service_directives()
        self.assertEqual(directives.get("User"), "eii-agent")
        self.assertEqual(directives.get("Group"), "eii-agent")
        self.assertEqual(directives.get("NoNewPrivileges"), "true")
        self.assertEqual(directives.get("CapabilityBoundingSet"), "")
        self.assertEqual(directives.get("AmbientCapabilities"), "")

    def test_filesystem_and_device_sandbox_is_enabled(self) -> None:
        directives = service_directives()
        self.assertEqual(directives.get("PrivateDevices"), "true")
        self.assertEqual(directives.get("PrivateTmp"), "true")
        self.assertEqual(directives.get("ProtectSystem"), "strict")
        self.assertEqual(directives.get("ProtectHome"), "true")
        self.assertEqual(directives.get("UMask"), "0077")

    def test_kernel_and_scheduling_restrictions_are_enabled(self) -> None:
        directives = service_directives()
        self.assertEqual(directives.get("ProtectKernelTunables"), "true")
        self.assertEqual(directives.get("ProtectKernelModules"), "true")
        self.assertEqual(directives.get("ProtectControlGroups"), "true")
        self.assertEqual(directives.get("RestrictNamespaces"), "true")
        self.assertEqual(directives.get("RestrictRealtime"), "true")
        self.assertEqual(directives.get("RestrictSUIDSGID"), "true")
        self.assertEqual(directives.get("LockPersonality"), "true")

    def test_invalid_configuration_does_not_restart_forever(self) -> None:
        directives = service_directives()
        self.assertEqual(directives.get("Restart"), "on-failure")
        self.assertEqual(directives.get("RestartPreventExitStatus"), "2")


if __name__ == "__main__":
    unittest.main()
