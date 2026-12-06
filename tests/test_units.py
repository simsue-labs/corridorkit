"""Offline tests: nothing here touches the network.

The oracle fixture is a real ``Option<PriceData>`` returned by Reflector on
testnet, so decoding is tested against the wire format, not a mock of it.
"""

from __future__ import annotations

import json
from decimal import Decimal

import pytest
from stellar_sdk import ClaimPredicate, scval, xdr

from corridorkit.assets import AmountError, CorridorAsset, to_amount
from corridorkit.chain import _describe_bad_request
from corridorkit.cli import build_parser
from corridorkit.errors import EscrowError, MarketError
from corridorkit.escrow import build_predicates
from corridorkit.harness import CorridorState
from corridorkit.market import maker_price
from corridorkit.oracle import parse_price_data
from corridorkit.quote import Quote
from corridorkit.receipts import Receipt, ReceiptStore

# Reflector testnet CEX feed, lastprice(Asset::Other("XLM")) — captured live.
ORACLE_XDR = (
    "AAAAEQAAAAEAAAACAAAADwAAAAVwcmljZQAAAAAAAAoAAAAAAAAAAAAACtIaHFpNAAAADwAAAAl0aW1lc3Rh"
    "bXAAAAAAAAAFAAAAAGsVWfg="
)


class TestAssets:
    def test_parse_native(self):
        asset = CorridorAsset.parse("XLM")
        assert asset.is_native
        assert asset.symbol == "XLM"
        assert asset.feed == "cex"
        assert str(asset) == "XLM"

    def test_parse_issued_with_peg(self):
        issuer = "G" + "A" * 55
        asset = CorridorAsset.parse(f"tBRL:{issuer}", peg="BRL")
        assert asset.code == "tBRL"
        assert asset.issuer == issuer
        assert asset.symbol == "BRL"
        assert not asset.is_native

    def test_parse_without_issuer_is_rejected(self):
        with pytest.raises(Exception, match="is not an asset"):
            CorridorAsset.parse("tBRL")

    def test_round_trip_dict(self):
        issuer = "G" + "B" * 55
        asset = CorridorAsset(code="tTRY", issuer=issuer, peg="TRY")
        assert CorridorAsset.from_dict(json.loads(json.dumps(asset.to_dict()))) == asset


class TestAmounts:
    @pytest.mark.parametrize("value", ["0", "-1", "0.00000001", "abc", "1.000000001"])
    def test_invalid_amounts(self, value):
        with pytest.raises(AmountError):
            to_amount(value)

    def test_seven_decimals_is_allowed(self):
        assert to_amount("1.1234567") == Decimal("1.1234567")


class TestPricing:
    def test_maker_price_moves_against_the_taker(self):
        # 1 tBRL = $0.17534, 1 XLM = $0.11897 → mid ≈ 1.4736 XLM per tBRL;
        # a 150 bps corridor costs the taker 1.5% more.
        price = maker_price(Decimal("0.17534"), Decimal("0.11897"), spread_bps=150)
        assert price == pytest.approx(Decimal("1.4736") * Decimal("1.015"), rel=Decimal("0.001"))

    def test_zero_basis_is_rejected(self):
        with pytest.raises(MarketError):
            maker_price(Decimal("0"), Decimal("1"))

    def test_quote_dest_min_is_half_a_percent_under(self):
        quote = Quote(
            source=CorridorAsset.parse("XLM"),
            destination=CorridorAsset(code="tBRL", issuer="G" + "C" * 55),
            send_amount=Decimal("50"),
            dest_amount=Decimal("33.2"),
            rate=Decimal("0.664"),
            path=[],
        )
        assert quote.dest_min == Decimal("33.0340000")


class TestEscrowPredicates:
    def test_default_is_unconditional_with_no_refund(self):
        recipient, sender = build_predicates(release_at=None, refund_at=None)
        assert recipient.__dict__ == ClaimPredicate.predicate_unconditional().__dict__
        assert sender is None

    def test_release_and_refund_both_set(self):
        recipient, sender = build_predicates(release_at=1_800_000_000, refund_at=1_800_003_600)
        # both are NOT(before absolute time), pointing at their own timestamps
        assert recipient.not_predicate.abs_before == 1_800_000_000
        assert sender.not_predicate.abs_before == 1_800_003_600

    def test_refund_before_release_is_rejected(self):
        with pytest.raises(EscrowError, match="refund_at must come after release_at"):
            build_predicates(release_at=1_800_003_600, refund_at=1_800_000_000)

    def test_negative_timestamp_is_rejected(self):
        with pytest.raises(EscrowError):
            build_predicates(release_at=-5, refund_at=None)


class TestOracleDecoding:
    def test_decodes_a_real_reflector_answer(self):
        native = scval.to_native(xdr.SCVal.from_xdr(ORACLE_XDR))
        price = parse_price_data(native, decimals=14, symbol="XLM", feed="cex")
        assert price is not None
        assert price.value == Decimal("0.11897497475661")
        assert price.timestamp == 1_796_561_400
        assert price.feed == "cex"

    def test_missing_symbol_decodes_to_none(self):
        assert parse_price_data(None, decimals=14, symbol="KRW", feed="fx") is None

    def test_garbage_payload_raises(self):
        with pytest.raises(Exception, match="unexpected price payload"):
            parse_price_data({"price": "nope"}, decimals=14, symbol="X", feed="fx")


class TestReceipts:
    def test_round_trip(self, tmp_path):
        store = ReceiptStore(tmp_path / "receipts.jsonl")
        store.add(Receipt(kind="path_payment", tx_hash="deadbeef", network="testnet", at="2026-12-06T00:00:00Z"))
        store.add(Receipt(kind="path_payment", tx_hash="cafebabe", network="testnet", at="2026-12-06T00:01:00Z"))
        assert store.summary() == {"path": str(store.path), "total": 2, "kinds": {"path_payment": 2}}
        assert store.by_kind("path_payment")[1]["tx_hash"] == "cafebabe"

    def test_decimals_become_strings(self, tmp_path):
        store = ReceiptStore(tmp_path / "r.jsonl")
        store.add(
            Receipt(
                kind="quote",
                tx_hash="00",
                network="testnet",
                at="now",
                detail={"amount": Decimal("1.5")},
            )
        )
        assert json.loads((tmp_path / "r.jsonl").read_text())["detail"]["amount"] == "1.5"


class TestState:
    def test_save_and_load_round_trip(self, tmp_path):
        state = CorridorState(
            network="testnet",
            asset={"code": "tBRL", "issuer": "G" + "D" * 55, "peg": "BRL", "feed": "fx"},
            accounts={"sender": {"public_key": "G1", "secret": "S1"}},
            receipts_path="receipts.jsonl",
        )
        path = state.save(tmp_path / "state.json")
        assert oct(path.stat().st_mode)[-3:] == "600"
        assert CorridorState.load(path) == state


class TestCliParsing:
    def test_defaults(self):
        args = build_parser().parse_args(["quote", "50"])
        assert args.command == "quote"
        assert args.amount == "50"
        assert args.state.endswith("state.json")

    @pytest.mark.parametrize(
        "argv",
        [["--json", "quote", "50"], ["quote", "50", "--json"], ["quote", "--json", "50"]],
    )
    def test_json_flag_is_accepted_before_and_after_the_command(self, argv):
        assert build_parser().parse_args(argv).json is True

    def test_state_flag_after_the_command(self):
        args = build_parser().parse_args(["quote", "50", "--state", "/tmp/x.json"])
        assert args.state == "/tmp/x.json"

    def test_escrow_subcommand(self):
        args = build_parser().parse_args(["escrow", "create", "100", "--deadline", "60"])
        assert args.escrow_command == "create"
        assert args.deadline == 60


class TestHorizonErrors:
    def test_result_codes_are_surfaced(self):
        exc = type("BadRequest", (Exception,), {})()
        exc.body = {"extras": {"result_codes": {"transaction": "tx_failed", "operations": ["op_no_trust"]}}}
        assert _describe_bad_request(exc) == "transaction rejected: tx_failed, op_no_trust"
