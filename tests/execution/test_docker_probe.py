"""Host-safe lifecycle tests; only fixed trusted helper commands execute here."""

import copy
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from src.test_anchoring.execution.docker_probe import (
    COMMAND,
    CONFIG,
    IMAGE_ENV,
    MEMORY,
    OUTPUT_LIMIT,
    PROBE_ENV,
    TMPFS,
    Capture,
    capture,
    create_arguments,
    run_probe,
    verify_created,
    verify_probe,
)


def created():
    profile = json.loads((CONFIG / "seccomp.json").read_text())
    return {
        "Image": "sha256:fixture",
        "Name": "/course-t002-fixture",
        "Mounts": [],
        "State": {"Status": "created"},
        "Config": {
            "Env": [f"{k}={v}" for k, v in IMAGE_ENV.items()],
            "User": "65532:65532",
            "Entrypoint": ["/usr/bin/env"],
            "Cmd": COMMAND,
            "WorkingDir": "/tmp",
            "Labels": {"org.gatech.team18.task": "T002", "org.gatech.team18.run": "fixture"},
        },
        "HostConfig": {
            "NanoCpus": 1_000_000_000,
            "Memory": MEMORY,
            "MemorySwap": MEMORY,
            "PidsLimit": 32,
            "ReadonlyRootfs": True,
            "NetworkMode": "none",
            "IpcMode": "none",
            "Privileged": False,
            "CapDrop": ["ALL"],
            "Tmpfs": {"/tmp": TMPFS},
            "LogConfig": {"Type": "none", "Config": {}},
            "RestartPolicy": {"Name": "no"},
            "SecurityOpt": ["no-new-privileges:true", f"seccomp={json.dumps(profile)}"],
            "Ulimits": [{"Name": "nofile", "Hard": 64, "Soft": 64}, {"Name": "core", "Hard": 0, "Soft": 0}],
        },
    }


def verify(item):
    verify_created(
        item,
        image="sha256:fixture",
        name="course-t002-fixture",
        run="fixture",
        profile=json.loads((CONFIG / "seccomp.json").read_text()),
    )


def probe():
    return {
        "kind": "trusted_boundary_probe_v1",
        "python": "3.12.16",
        "uid": 65532,
        "gid": 65532,
        "cap_effective": "0000000000000000",
        "no_new_privileges": "1",
        "seccomp": "2",
        "limits": {
            "memory.max": str(MEMORY),
            "memory.swap.max": "0",
            "pids.max": "32",
            "cpu.max": "100000 100000",
        },
        "tmp_bytes": 16_777_216,
        "fresh_tmp": True,
        "tmp_roundtrip": True,
        "root_write_denied": True,
        "socket_denied": True,
        "active_nonloopback_interfaces": [],
        "ipv4_routes": [],
        "dev_writable": False,
        "environment": PROBE_ENV,
        "host_paths_absent": True,
        "mounts": {
            "/": {"options": "ro,relatime"},
            "/tmp": {"filesystem": "tmpfs", "options": "rw,nosuid,nodev,noexec"},
        },
    }


class DockerProbeTests(unittest.TestCase):
    def test_ambiguous_create_cannot_claim_cleanup_from_empty_listing(self):
        image = json.loads((CONFIG / "image.json").read_text())["image_id"]
        server = {
            "Version": "29.9.2",
            "Platform": {"Name": "Docker Desktop 4.98.0"},
            "Components": [{"Name": "runc", "Version": "1.5.2"}],
        }
        replies = [
            Capture(json.dumps(server).encode(), 0, False, False),
            Capture(b'["name=seccomp,profile=builtin"]', 0, False, False),
            Capture(b"", 0, False, False),
            Capture(json.dumps([{"Id": image, "Architecture": "arm64"}]).encode(), 0, False, False),
            Capture(b"", -9, True, False),
            Capture(b"", 0, False, False),
            Capture(b"", 0, False, False),
        ]
        with (
            patch("src.test_anchoring.execution.docker_probe.capture", side_effect=replies),
            patch("src.test_anchoring.execution.docker_probe.shutil.which", return_value="/docker"),
            patch(
                "src.test_anchoring.execution.docker_probe._read_json",
                return_value=[{"Endpoints": {"docker": {"Host": "unix:///fixture.sock"}}}],
            ),
        ):
            result = run_probe()
        self.assertFalse(result["boundary_verified"])
        self.assertFalse(result["cleanup_confirmed"])
        self.assertEqual(result["reason"], "cleanup_unconfirmed")

    def test_timeout_removes_exact_id_before_inspection_and_requires_absence(self):
        image = json.loads((CONFIG / "image.json").read_text())["image_id"]
        identity = "f" * 64
        for still_present in (False, True):
            commands: list[list[str]] = []

            def fake_capture(arguments, commands=commands, still_present=still_present, **kwargs):
                argv = arguments[5:]
                commands.append(argv)
                value: Any = None
                output = b""
                if argv[0] == "version":
                    value = {
                        "Version": "29.9.2",
                        "Platform": {"Name": "Docker Desktop 4.98.0"},
                        "Components": [{"Name": "runc", "Version": "1.5.2"}],
                    }
                elif argv[0] == "info":
                    value = ["name=seccomp,profile=builtin"]
                elif argv[:2] == ["image", "inspect"]:
                    value = [{"Id": image, "Architecture": "arm64"}]
                elif argv[0] == "create":
                    output = identity.encode()
                elif argv[0] == "inspect":
                    item = created()
                    item.update({"Id": identity, "Image": image})
                    value = [item]
                elif argv[0] == "start":
                    return Capture(b"", -9, True, False)
                elif argv[0] == "ps" and f"id={identity}" in argv and still_present:
                    output = identity.encode()
                return Capture(json.dumps(value).encode() if value is not None else output, 0, False, False)

            with (
                patch("src.test_anchoring.execution.docker_probe.capture", side_effect=fake_capture),
                patch("src.test_anchoring.execution.docker_probe.shutil.which", return_value="/docker"),
                patch(
                    "src.test_anchoring.execution.docker_probe.uuid.uuid4",
                    return_value=SimpleNamespace(hex="fixture"),
                ),
                patch(
                    "src.test_anchoring.execution.docker_probe._read_json",
                    return_value=[{"Endpoints": {"docker": {"Host": "unix:///fixture.sock"}}}],
                ),
            ):
                result = run_probe()
            start_index = next(i for i, argv in enumerate(commands) if argv[0] == "start")
            self.assertEqual(commands[start_index + 1], ["rm", "--force", identity])
            self.assertFalse(result["boundary_verified"])
            self.assertEqual(result["cleanup_confirmed"], not still_present)
            if still_present:
                self.assertEqual(result["reason"], "cleanup_unconfirmed")

    def test_trusted_capture_caps_combined_output_and_reaps_on_deadline(self):
        # Fixed, reviewed test commands. These never contain suite or implementation bytes.
        result = capture(
            [sys.executable, "-I", "-c", "import os; os.write(1, b'x' * 100000)"], env={"PATH": os.defpath}
        )
        self.assertTrue(result.overflow)
        self.assertEqual(len(result.output), OUTPUT_LIMIT)
        result = capture(
            [sys.executable, "-I", "-c", "import time; time.sleep(2)"], env={"PATH": os.defpath}, seconds=0.05
        )
        self.assertTrue(result.timed_out)
        self.assertNotEqual(result.returncode, 0)

    def test_created_config_rejects_injected_mounts_credentials_and_weaker_limits(self):
        verify(created())
        for area, key, value in (
            ("HostConfig", "Memory", 0),
            ("HostConfig", "MemorySwap", -1),
            ("HostConfig", "PidsLimit", 0),
            ("HostConfig", "NanoCpus", 0),
            ("HostConfig", "Binds", ["/Users:/host"]),
            ("HostConfig", "NetworkMode", "bridge"),
            ("HostConfig", "IpcMode", "host"),
            ("HostConfig", "Privileged", True),
            ("HostConfig", "ReadonlyRootfs", False),
            ("HostConfig", "SecurityOpt", ["seccomp=unconfined"]),
            ("HostConfig", "Ulimits", []),
            ("HostConfig", "LogConfig", {"Type": "json-file"}),
            ("Config", "Env", ["AWS_SECRET_ACCESS_KEY=not-a-real-credential"]),
            ("Config", "User", "0:0"),
            ("Config", "Cmd", ["arbitrary.py"]),
        ):
            item = created()
            item[area][key] = value
            with self.subTest(area=area, key=key), self.assertRaises(ValueError):
                verify(item)

    def test_live_observations_cannot_hide_effective_limit_or_environment_drift(self):
        verify_probe(probe())
        for key, value in (
            ("no_new_privileges", "0"),
            ("uid", 0),
            ("seccomp", "0"),
            ("fresh_tmp", False),
            ("tmp_bytes", 32_000_000),
            ("socket_denied", False),
            ("limits", {}),
            ("active_nonloopback_interfaces", ["eth0"]),
            ("ipv4_routes", ["default route"]),
            ("dev_writable", True),
        ):
            item = copy.deepcopy(probe())
            item[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify_probe(item)

    def test_profile_is_default_deny_with_no_network_or_process_creation(self):
        profile = json.loads((CONFIG / "seccomp.json").read_text())
        self.assertEqual(profile["defaultAction"], "SCMP_ACT_ERRNO")
        allowed = {name for rule in profile["syscalls"] for name in rule["names"]}
        self.assertFalse(
            allowed
            & {
                "socket",
                "connect",
                "clone",
                "clone3",
                "fork",
                "vfork",
                "unshare",
                "setns",
                "ptrace",
                "mount",
                "bpf",
            }
        )
        argv = create_arguments("sha256:fixture", "course-t002-fixture", "fixture", Path("profile.json"))
        self.assertIn("--pull=never", argv)
        self.assertFalse(any(arg.startswith(("--volume", "--mount")) for arg in argv))
        self.assertEqual(argv[-len(COMMAND) :], COMMAND)
