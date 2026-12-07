#!/usr/bin/env python3
"""Run the full corridor story on Stellar testnet and write ``docs/receipts.json``.

    PYTHONPATH=src python3 scripts/demo.py

Prints a narration-ready log, exercises every primitive once (quote, path
payment, escrow claim, escrow refund), and emits the JSON the demo site renders.
"""

from __future__ import annotations

import json
import sys
import time
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from corridorkit.config import TESTNET  # noqa: E402
from corridorkit.harness import Corridor  # noqa: E402
from corridorkit.receipts import ReceiptStore  # noqa: E402

STATE = ROOT / ".corridorkit" / "state.json"
RECEIPTS = ROOT / ".corridorkit" / "receipts.jsonl"
DOCS = ROOT / "docs"


def banner(text: str) -> None:
    print(f"\n▌ {text}")


def main() -> int:
    DOCS.mkdir(exist_ok=True)
    store = ReceiptStore(RECEIPTS)

    banner("bootstrap — four accounts, an issued tBRL, a maker quote priced by Reflector")
    corridor = Corridor.bootstrap(
        network=TESTNET,
        code="tBRL",
        peg="BRL",
        spread_bps=150,
        liquidity="250000",
        state_path=STATE,
        receipts_path=RECEIPTS,
        force=True,  # the demo owns its state file and replaces it on every run
    )

    banner("quote — what the recipient gets, and what the corridor costs")
    quote = corridor.quote("50")
    print(json.dumps(quote.to_dict(), indent=2))

    banner("send — path payment strict send, 50 XLM → tBRL")
    payment = corridor.send("50", memo="payroll-042", dest_min=quote.dest_min)
    print(f"tx {payment['tx_hash']}")
    print(f"recipient now holds {payment['recipient_balance']} {corridor.asset}")

    banner("escrow — pay now, recipient claims immediately")
    instant = corridor.escrow("100", deadline_seconds=1800, memo="invoice-778")
    print(f"balance {instant.balance_id}")
    claim = corridor.claim(instant.balance_id)
    print(f"claim tx {claim['tx_hash']}")

    banner("escrow — refund window: nobody claims, the sender takes it back")
    refundable = corridor.escrow("60", deadline_seconds=60, memo="invoice-779")
    print(f"balance {refundable.balance_id} (refund opens in 60s)")
    wait_s = max(0, (refundable.refund_at or 0) + 12 - int(time.time()))
    print(f"waiting {wait_s}s for the refund predicate to open…")
    time.sleep(wait_s)
    refund = corridor.reclaim(refundable.balance_id)
    print(f"refund tx {refund['tx_hash']}")

    banner("doctor — score the corridor")
    scores = corridor.doctor()
    for check in scores["checks"]:
        print(f"  [{'ok' if check['ok'] else 'FAIL'}] {check['name']:<26} {check['detail']}")
    print(f"  result: {'healthy' if scores['ok'] else 'needs attention'}")

    receipts = store.all()
    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "network": corridor.network.name,
        "corridor": f"XLM → {corridor.asset}",
        "asset": corridor.asset.to_dict(),
        "accounts": {
            role: {"public_key": account["public_key"]}
            for role, account in corridor.state.accounts.items()
        },
        "market": corridor.state.market,
        "quote": quote.to_dict(),
        "payment": payment,
        "escrows": [instant.to_dict(), refundable.to_dict()],
        "doctor": scores,
        "receipts": receipts,
        "explorer": corridor.network.explorer,
    }
    (DOCS / "receipts.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    banner(f"wrote {DOCS / 'receipts.json'} — {len(receipts)} on-chain receipts")
    summary = {
        "corridor": payload["corridor"],
        "cost_bps": quote.cost_bps,
        "send": str(quote.send_amount),
        "received": str(quote.dest_amount),
        "txs": len({item["tx_hash"] for item in receipts}),
    }
    (DOCS / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
