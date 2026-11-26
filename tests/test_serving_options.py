"""Check the cluster launcher's serving/preparation flag plumbing without GPUs or SSH."""

import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "flare_cluster.sh"
STATE_DIR = tempfile.mkdtemp(prefix="flare-launcher-test-")
BASE = [
    "bash", str(SCRIPT), "pilcothink/flare_spark:pre-0.2", "192.0.2.1",
    "--workers", "worker", "--model", "test-model", "--state-dir", STATE_DIR,
    "--dry-run",
]


def run(flags):
    result = subprocess.run(BASE + flags, capture_output=True, text=True, check=True)
    return [shlex.split(line) for line in result.stdout.splitlines() if line.startswith("  ")]

def expect_unknown(flag):
    result = subprocess.run(BASE + [flag, "example"], capture_output=True, text=True)
    if result.returncode == 0 or f"Unknown option: {flag}" not in result.stderr:
        raise AssertionError(f"{flag} must be rejected as unknown: {result.stderr}")


class ServingOptionsTests(unittest.TestCase):
    def test_opt_in_flags_go_only_to_both_serving_ranks(self):
        options = {
            "--scheduler-policy": "throughput",
            "--scheduler-terminal-value": "0.5",
            "--kv-cache-limit": "context",
            "--embedding-table-storage": "ram",
            "--embedding-table-cache-size": "1G",
        }
        for opts in ({}, options):
            with self.subTest(opts=opts):
                flags = [part for pair in opts.items() for part in pair]
                commands = run(flags)
                self.assertEqual(len(commands), 4)
                for cmd in commands:
                    is_serving = "/usr/local/bin/flare" in cmd
                    for flag in options:
                        if is_serving and flag in opts:
                            self.assertEqual(cmd[cmd.index(flag) + 1], options[flag])
                        else:
                            self.assertNotIn(flag, cmd)

    def test_unqualified_topology_and_cache_flags_are_not_advertised(self):
        for flag in ("--roce-chain", "--roce-ring", "--prefix-cache-memory",
                     "--prefix-cache-disk", "--prefix-cache-pool"):
            with self.subTest(flag=flag):
                expect_unknown(flag)


class DualCx7Tests(unittest.TestCase):
    def nccl_keys(self, commands):
        keys = set()
        for cmd in commands:
            for i, part in enumerate(cmd):
                if part == "-e" and i + 1 < len(cmd) and cmd[i + 1].startswith("NCCL_"):
                    keys.add(cmd[i + 1].split("=", 1)[0])
        return keys

    def test_defaults_do_not_inject_nccl_or_override_serving(self):
        commands = run([])
        self.assertEqual(len(commands), 4)
        self.assertEqual(self.nccl_keys(commands), set())
        exports = [cmd for cmd in commands if "/opt/venv/bin/ignition" in cmd]
        serves = [cmd for cmd in commands if "/usr/local/bin/flare" in cmd]
        for cmd in exports + serves:
            self.assertNotIn("--max-concurrency", cmd)
            self.assertNotIn("--mtp-draft-tokens", cmd)
            self.assertNotIn("--no-mtp-adaptive-verification", cmd)

    def test_dual_cx7_profile_injects_nccl_into_every_phase(self):
        commands = run(["--dual-cx7-nccl"])
        self.assertEqual(len(commands), 4)
        keys = self.nccl_keys(commands)
        expected = {"NCCL_IB_HCA", "NCCL_IB_MERGE_NICS", "NCCL_NET_GDR_LEVEL",
                    "NCCL_IB_QPS_PER_CONNECTION", "NCCL_IB_SPLIT_DATA_ON_QPS",
                    "NCCL_IB_GID_INDEX", "NCCL_SOCKET_IFNAME"}
        self.assertTrue(expected.issubset(keys), keys)
        for cmd in commands:
            self.assertTrue(any(cmd[i] == "-e" and cmd[i + 1].startswith("NCCL_IB_HCA=")
                                for i in range(len(cmd) - 1)), cmd)

    def test_forwarded_pairs_stay_identical_in_prep_and_serve(self):
        commands = run(["--max-concurrency", "12", "--mtp-draft-tokens", "5"])
        # The export rank is the only ignition container that receives preparation
        # arguments; ignition join replicates the rendezvous settings instead.
        exports = [cmd for cmd in commands if "/opt/venv/bin/ignition" in cmd and "export" in cmd]
        serves = [cmd for cmd in commands if "/usr/local/bin/flare" in cmd]
        self.assertTrue(exports and serves)
        for cmd in exports + serves:
            self.assertEqual(cmd[cmd.index("--max-concurrency") + 1], "12")
            self.assertEqual(cmd[cmd.index("--mtp-draft-tokens") + 1], "5")
        joins = [cmd for cmd in commands if "join" in cmd]
        for cmd in joins:
            self.assertNotIn("--max-concurrency", cmd)

    def test_alpha_is_serving_only(self):
        commands = run(["--mtp-adaptive-verification-alpha", "0.7"])
        exports = [cmd for cmd in commands if "/opt/venv/bin/ignition" in cmd]
        serves = [cmd for cmd in commands if "/usr/local/bin/flare" in cmd]
        for cmd in exports:
            self.assertNotIn("--mtp-adaptive-verification-alpha", cmd)
        for cmd in serves:
            self.assertEqual(cmd[cmd.index("--mtp-adaptive-verification-alpha") + 1], "0.7")


if __name__ == "__main__":
    unittest.main()
