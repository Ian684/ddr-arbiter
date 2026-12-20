"""CLI for ddr-arbiter."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from .sim import VALID_POLICIES, simulate

VALID_FORMATS = ("text", "json", "md")


def _render(payload: dict[str, Any], fmt: str) -> str:
    if fmt == "json":
        return json.dumps(payload, indent=2)
    m = payload["metrics"]
    if fmt == "md":
        lines = [
            f"# ddr-arbiter ({payload['target']} | `{m['policy']}`) — `{payload['status'].upper()}`",
            "",
            f"- Total achieved: **{m['total_achieved_gbps']} GB/s** · Bus utilization: **{m['bus_util_pct']}%**",
            "",
            "| Master | Served | Pending | GB/s | p50 (cyc) | p95 | p99 | Max |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for s in m["masters"]:
            lines.append(f"| `{s['name']}` | {s['bursts_served']} | {s['pending_at_end']} | {s['achieved_gbps']} | {s['wait_p50']} | {s['wait_p95']} | {s['wait_p99']} | {s['wait_max']} |")
        return "\n".join(lines)
    lines = [
        f"ddr-arbiter [{payload['target']} | policy={m['policy']}] - Status: {payload['status'].upper()} | BW={m['total_achieved_gbps']} GB/s | Util={m['bus_util_pct']}%",
        f"  {'MASTER':<18} {'SERVED':>7} {'PEND':>5} {'GB/S':>7} {'P50':>7} {'P95':>7} {'P99':>7} {'MAX':>7}",
    ]
    for s in m["masters"]:
        lines.append(f"  {s['name']:<18} {s['bursts_served']:>7} {s['pending_at_end']:>5} {s['achieved_gbps']:>7.3f} {s['wait_p50']:>7.1f} {s['wait_p95']:>7.1f} {s['wait_p99']:>7.1f} {s['wait_max']:>7}")
    for f in payload.get("findings", []):
        lines.append(f"  [{f['severity']}] {f['code']}: {f['message']}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ddr-arbiter", description="Multi-master FPGA DDR3/HP-port arbitration & QoS simulator.")
    sub = p.add_subparsers(dest="command", required=True)
    ps = sub.add_parser("sim", help="Simulate contention under rr, priority, or wrr policy")
    ps.add_argument("spec", type=Path)
    ps.add_argument("--policy", choices=VALID_POLICIES, default=None)
    ps.add_argument("--cycles", type=int, default=20000)
    ps.add_argument("--format", dest="fmt", choices=VALID_FORMATS, default="text")
    ps.add_argument("--strict", action="store_true")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        res = simulate(args.spec, policy=args.policy, cycles=args.cycles)
        print(_render(res, args.fmt))
        return 1 if (args.strict and res["status"] != "pass") else 0
    except (ValueError, KeyError, json.JSONDecodeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
