"""Unit tests for ddr-arbiter."""

from __future__ import annotations

import unittest
from pathlib import Path

from ddr_arbiter.cli import main
from ddr_arbiter.sim import simulate

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


class TestDdrArbiter(unittest.TestCase):
    def test_wrr_and_rr_policies(self) -> None:
        wrr = simulate(EXAMPLES / "pynq_z2_hp_contention.json", policy="wrr", cycles=10000)
        rr = simulate(EXAMPLES / "pynq_z2_hp_contention.json", policy="rr", cycles=10000)
        self.assertGreater(wrr["metrics"]["total_achieved_gbps"], 0.0)
        self.assertEqual(len(wrr["metrics"]["masters"]), 3)
        self.assertGreater(rr["metrics"]["bus_util_pct"], 0.0)
        self.assertEqual(main(["sim", str(EXAMPLES / "pynq_z2_hp_contention.json"), "--policy", "wrr"]), 0)


if __name__ == "__main__":
    unittest.main()
