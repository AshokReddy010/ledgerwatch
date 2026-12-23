"""Load test for the console API: latency percentiles and throughput under concurrent analysts.

    python scripts/load_test.py --base http://127.0.0.1:8000 --requests 2000 --concurrency 20

Signs in as the analyst persona, then sends a weighted mix of the read endpoints an analyst uses (overview, alert
queue, an account and its ledger, the loan book and one loan) from N concurrent clients, picking real account and
loan ids from the API itself. Reports p50, p95 and p99 latency per endpoint and overall, throughput, and any
non-200 responses. Exits non-zero if any request failed or the overall p95 is above --max-p95-ms, so it can gate CI.
"""

from __future__ import annotations

import argparse
import asyncio
import random
import statistics
import sys
import time
from collections import defaultdict

import httpx

HEADERS = {"X-LedgerWatch-Client": "console"}


def pct(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    k = max(0, min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1))))
    return ordered[k]


async def sign_in(client: httpx.AsyncClient, persona: str) -> None:
    r = await client.post("/api/session", json={"persona_id": persona}, headers=HEADERS)
    r.raise_for_status()


async def discover(client: httpx.AsyncClient) -> tuple[list[int], list[int]]:
    alerts = (await client.get("/api/alerts", params={"page_size": 100})).json()
    loans = (await client.get("/api/credit/loans", params={"page_size": 100})).json()
    accounts = sorted({a["account_id"] for a in alerts["items"]})
    loan_ids = sorted({x["loan_id"] for x in loans["items"]})
    if not accounts or not loan_ids:
        raise SystemExit("no accounts or loans visible to this persona")
    return accounts, loan_ids


def plan(accounts: list[int], loans: list[int], n: int, seed: int) -> list[tuple[str, str]]:
    """(label, path) pairs: a fixed, seeded mix so runs are comparable."""
    rng = random.Random(seed)
    mix = [
        ("overview", lambda: "/api/overview", 1),
        ("alert queue", lambda: "/api/alerts?page_size=50", 3),
        ("account", lambda: f"/api/accounts/{rng.choice(accounts)}", 2),
        ("account ledger", lambda: f"/api/accounts/{rng.choice(accounts)}/ledger", 2),
        ("loan book", lambda: "/api/credit/loans?page_size=50", 1),
        ("one loan", lambda: f"/api/credit/loans/{rng.choice(loans)}", 1),
    ]
    weights = [w for _, _, w in mix]
    out = []
    for _ in range(n):
        label, path, _ = rng.choices(mix, weights=weights)[0]
        out.append((label, path()))
    return out


async def run(base: str, persona: str, n: int, concurrency: int, seed: int) -> dict:
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)
    async with httpx.AsyncClient(base_url=base, timeout=30, limits=limits) as client:
        await sign_in(client, persona)
        accounts, loans = await discover(client)
        work = plan(accounts, loans, n, seed)
        for _ in range(min(20, n)):  # warm the caches and connections; not measured
            await client.get("/api/overview")

        queue: asyncio.Queue[tuple[str, str]] = asyncio.Queue()
        for item in work:
            queue.put_nowait(item)
        latencies: dict[str, list[float]] = defaultdict(list)
        failures: dict[str, int] = defaultdict(int)

        async def worker() -> None:
            while True:
                try:
                    label, path = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                t0 = time.perf_counter()
                try:
                    r = await client.get(path)
                    ok = r.status_code == 200
                except httpx.HTTPError:
                    ok = False
                ms = (time.perf_counter() - t0) * 1000
                latencies[label].append(ms)
                if not ok:
                    failures[label] += 1

        start = time.perf_counter()
        await asyncio.gather(*(worker() for _ in range(concurrency)))
        elapsed = time.perf_counter() - start
    return {"latencies": latencies, "failures": failures, "elapsed": elapsed, "n": n}


def report(result: dict, concurrency: int) -> tuple[float, int]:
    lat, fail = result["latencies"], result["failures"]
    every = [v for vs in lat.values() for v in vs]
    print(
        f"{result['n']} requests, {concurrency} concurrent clients, {result['elapsed']:.1f} s, "
        f"{result['n'] / result['elapsed']:.0f} requests/s"
    )
    print(f"{'endpoint':<16}{'count':>7}{'p50 ms':>9}{'p95 ms':>9}{'p99 ms':>9}{'errors':>8}")
    for label in sorted(lat):
        vs = lat[label]
        print(
            f"{label:<16}{len(vs):>7}{statistics.median(vs):>9.1f}{pct(vs, 95):>9.1f}{pct(vs, 99):>9.1f}"
            f"{fail.get(label, 0):>8}"
        )
    p95 = pct(every, 95)
    errors = sum(fail.values())
    print(f"{'all':<16}{len(every):>7}{statistics.median(every):>9.1f}{p95:>9.1f}{pct(every, 99):>9.1f}{errors:>8}")
    return p95, errors


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--persona", default="jnovak", help="the analyst persona (sees every region, masked)")
    ap.add_argument("--requests", type=int, default=2000)
    ap.add_argument("--concurrency", type=int, default=20)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--max-p95-ms", type=float, default=None, help="fail if the overall p95 is above this")
    args = ap.parse_args()
    result = asyncio.run(run(args.base, args.persona, args.requests, args.concurrency, args.seed))
    p95, errors = report(result, args.concurrency)
    if errors:
        sys.exit(f"{errors} request(s) failed")
    if args.max_p95_ms is not None and p95 > args.max_p95_ms:
        sys.exit(f"p95 {p95:.1f} ms is above the {args.max_p95_ms:.0f} ms budget")


if __name__ == "__main__":
    main()
