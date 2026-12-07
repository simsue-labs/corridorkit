"""Integration test: the whole corridor, for real, on Stellar testnet.

Skipped by default because it funds accounts and submits transactions.
Run it with::

    CORRIDORKIT_TESTNET=1 PYTHONPATH=src pytest -q tests/test_testnet_integration.py
"""

from __future__ import annotations

import os
import time
from decimal import Decimal

import pytest

from corridorkit.config import TESTNET
from corridorkit.errors import NetworkError
from corridorkit.harness import Corridor

pytestmark = pytest.mark.skipif(
    os.environ.get("CORRIDORKIT_TESTNET") != "1",
    reason="set CORRIDORKIT_TESTNET=1 to run against Stellar testnet",
)


@pytest.fixture(scope="module")
def corridor(tmp_path_factory):
    directory = tmp_path_factory.mktemp("corridor")
    return Corridor.bootstrap(
        network=TESTNET,
        code="tBRL",
        peg="BRL",
        spread_bps=150,
        liquidity="20000",
        state_path=directory / "state.json",
        receipts_path=directory / "receipts.jsonl",
        quiet=True,
    )


def test_corridor_routes_and_prices(corridor):
    quote = corridor.quote("25")
    assert quote.dest_amount > 0
    assert quote.cost_bps is not None
    assert 0 < quote.cost_bps < 400, f"corridor cost {quote.cost_bps} bps is not plausible"
    assert quote.mid_rate is not None


def test_path_payment_moves_value(corridor):
    before = Decimal(corridor.balance("recipient", corridor.asset))
    result = corridor.send("10", memo="ck-it-1")
    after = Decimal(corridor.balance("recipient", corridor.asset))
    assert result["tx_hash"]
    assert after > before


def test_escrow_claim_and_refund(corridor):
    claimed = corridor.escrow("5", deadline_seconds=3600)
    corridor.claim(claimed.balance_id)
    assert Decimal(corridor.balance("recipient", corridor.asset)) >= Decimal("5")

    # A 60 s window leaves room for the transaction round trips before the
    # "still closed" attempt; the wait then runs to the window's own deadline.
    refundable = corridor.escrow("3", deadline_seconds=60)
    with pytest.raises(NetworkError):
        corridor.reclaim(refundable.balance_id)  # the refund window is still closed
    remaining = (refundable.refund_at or 0) - corridor.ledger_time()
    time.sleep(max(0, remaining) + 5)
    corridor.reclaim(refundable.balance_id)


def test_doctor_reports_healthy(corridor):
    report = corridor.doctor()
    failing = [check for check in report["checks"] if not check["ok"]]
    assert report["ok"], f"failing checks: {failing}"
