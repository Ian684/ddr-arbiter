"""Discrete-cycle multi-master DDR/HP-port arbitration simulator."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import SCHEMA_VERSION

VALID_POLICIES = ("rr", "priority", "wrr")


@dataclass
class MasterSpec:
    name: str
    burst_bytes: int
    req_period_cycles: int
    priority: int = 1  # higher = more urgent
    weight: int = 1
    latency_budget_cycles: int = 500


def _percentile(sorted_vals: list[int], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    return float(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f))


def simulate(
    spec_path: Path,
    *,
    policy: str | None = None,
    cycles: int = 20000,
) -> dict[str, Any]:
    if not spec_path.exists():
        raise ValueError(f"Spec not found: {spec_path}")
    raw = json.loads(spec_path.read_text(encoding="utf-8"))
    pol = (policy or str(raw.get("policy", "rr"))).lower()
    if pol not in VALID_POLICIES:
        raise ValueError(f"Unknown policy {pol!r}; expected {VALID_POLICIES}")
    ddr_bw_gbps = float(raw.get("ddr_peak_gbps", 3.2))
    fmax_mhz = float(raw.get("fmax_mhz", 100.0))
    bytes_per_cycle = (ddr_bw_gbps * 1e9) / (fmax_mhz * 1e6)
    switch_penalty = int(raw.get("turnaround_cycles", 4))

    masters: list[MasterSpec] = []
    for m in raw.get("masters", []):
        masters.append(
            MasterSpec(
                name=str(m["name"]),
                burst_bytes=max(8, int(m["burst_bytes"])),
                req_period_cycles=max(1, int(m["req_period_cycles"])),
                priority=int(m.get("priority", 1)),
                weight=max(1, int(m.get("weight", 1))),
                latency_budget_cycles=int(m.get("latency_budget_cycles", 500)),
            )
        )
    if not masters:
        raise ValueError("Spec must define at least one master")

    n = len(masters)
    queues: list[list[int]] = [[] for _ in range(n)]  # arrival cycle per queued burst
    waits: list[list[int]] = [[] for _ in range(n)]
    bytes_served = [0] * n
    dropped_or_pending = [0] * n
    wrr_credits = [m.weight for m in masters]
    rr_ptr = 0
    last_master = -1
    busy_until = 0
    busy_cycles = 0

    for cyc in range(cycles):
        for i, m in enumerate(masters):
            if cyc % m.req_period_cycles == 0:
                if len(queues[i]) < 64:
                    queues[i].append(cyc)

        if cyc < busy_until:
            busy_cycles += 1
            continue

        ready = [i for i in range(n) if queues[i]]
        if not ready:
            continue

        if pol == "priority":
            chosen = max(ready, key=lambda i: (masters[i].priority, -queues[i][0]))
        elif pol == "wrr":
            chosen = -1
            for offset in range(n):
                idx = (rr_ptr + offset) % n
                if queues[idx] and wrr_credits[idx] > 0:
                    chosen = idx
                    break
            if chosen == -1:
                wrr_credits = [m.weight for m in masters]
                for offset in range(n):
                    idx = (rr_ptr + offset) % n
                    if queues[idx]:
                        chosen = idx
                        break
            wrr_credits[chosen] -= 1
            if wrr_credits[chosen] <= 0:
                rr_ptr = (chosen + 1) % n
        else:  # rr
            chosen = next(( (rr_ptr + off) % n for off in range(n) if queues[(rr_ptr + off) % n] ), ready[0])
            rr_ptr = (chosen + 1) % n

        arr = queues[chosen].pop(0)
        waits[chosen].append(cyc - arr)
        serv_cycles = max(1, math.ceil(masters[chosen].burst_bytes / bytes_per_cycle))
        if last_master != -1 and last_master != chosen:
            serv_cycles += switch_penalty
        busy_until = cyc + serv_cycles
        busy_cycles += 1
        bytes_served[chosen] += masters[chosen].burst_bytes
        last_master = chosen

    sim_sec = cycles / (fmax_mhz * 1e6)
    findings: list[dict[str, str]] = []
    master_stats: list[dict[str, Any]] = []
    for i, m in enumerate(masters):
        dropped_or_pending[i] = len(queues[i])
        sw = sorted(waits[i])
        ach_gbps = round((bytes_served[i] / 1e9) / sim_sec, 4)
        p50 = round(_percentile(sw, 50), 1)
        p95 = round(_percentile(sw, 95), 1)
        p99 = round(_percentile(sw, 99), 1)
        mx = sw[-1] if sw else 0
        master_stats.append(
            {
                "name": m.name,
                "bursts_served": len(sw),
                "pending_at_end": dropped_or_pending[i],
                "achieved_gbps": ach_gbps,
                "wait_p50": p50,
                "wait_p95": p95,
                "wait_p99": p99,
                "wait_max": mx,
                "budget_cycles": m.latency_budget_cycles,
            }
        )
        if dropped_or_pending[i] >= 16 or (len(sw) == 0):
            findings.append({"severity": "WARNING", "code": "ARB_STARVATION_RISK", "message": f"Master '{m.name}' shows starvation/backlog ({dropped_or_pending[i]} queued, {len(sw)} served).", "location": m.name})
        if p99 > m.latency_budget_cycles:
            findings.append({"severity": "WARNING", "code": "ARB_LATENCY_EXCEEDED", "message": f"Master '{m.name}' p99 wait {p99} cyc > budget {m.latency_budget_cycles} cyc.", "location": m.name})

    total_gbps = round(sum(s["achieved_gbps"] for s in master_stats), 4)
    bus_util = round((busy_cycles / cycles) * 100.0, 2)
    status = "warn" if findings else "pass"
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": "ddr-arbiter",
        "command": "sim",
        "status": status,
        "target": str(raw.get("target", "xc7z020")),
        "inputs": {"spec": spec_path.as_posix(), "policy": pol, "cycles": cycles, "ddr_peak_gbps": ddr_bw_gbps},
        "metrics": {
            "policy": pol,
            "total_achieved_gbps": total_gbps,
            "bus_util_pct": bus_util,
            "masters": master_stats,
        },
        "findings": findings,
        "artifacts": [],
    }
