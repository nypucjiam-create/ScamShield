"""Monte Carlo schedule estimate from three-point (PERT) estimates.

Usage: python scripts/monte_carlo.py [--runs 10000] [--seed 42]

The estimates below are PLANNING ASSUMPTIONS in person-days, not recorded effort.
Replace them with the team's own estimates.
"""

from __future__ import annotations

import argparse
import random
import statistics

# work package: (optimistic, most likely, pessimistic) person-days
ESTIMATES: dict[str, tuple[float, float, float]] = {
    "M1 Foundation": (8, 12, 20),
    "M2 Core security": (12, 18, 30),
    "M3 Extended functionality": (8, 12, 20),
    "M4 Commercial SaaS": (10, 14, 24),
    "M5 Quality and deployment": (6, 9, 15),
    "Project management and docs": (5, 8, 12),
}


def pert_sample(rng: random.Random, a: float, m: float, b: float, lam: float = 4.0) -> float:
    """Sample a Beta-PERT distribution."""
    if b == a:
        return a
    alpha = 1 + lam * (m - a) / (b - a)
    beta = 1 + lam * (b - m) / (b - a)
    return a + rng.betavariate(alpha, beta) * (b - a)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--runs", type=int, default=10000)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    rng = random.Random(args.seed)
    totals = sorted(sum(pert_sample(rng, *e) for e in ESTIMATES.values()) for _ in range(args.runs))

    def pct(q: float) -> float:
        return totals[min(len(totals) - 1, int(q * len(totals)))]

    print(f"Runs: {args.runs} (seed {args.seed}); estimates are planning assumptions")
    print(f"Mean total effort: {statistics.mean(totals):.1f} person-days")
    for q in (0.5, 0.8, 0.95):
        print(f"P{int(q * 100)}: {pct(q):.1f} person-days")


if __name__ == "__main__":
    main()
