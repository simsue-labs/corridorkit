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
from corridorkit.chain import _describe_bad_request, parse_closed_at
from corridorkit.cli import build_parser
from corridorkit.config import TESTNET
from corridorkit.errors import CorridorKitError, EscrowError, MarketError, QuoteError
from corridorkit.escrow import build_predicates
from corridorkit.harness import CorridorState
from corridorkit.market import maker_price
from corridorkit.oracle import Price, parse_price_data
from corridorkit.quote import Quote, corridor_cost_bps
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


class TestCorridorCost:
    """The bps number is the product's whole claim, so it is pinned down here."""

    def test_150_bps_spread_is_150_bps_of_cost(self):
        # The recorded run: 50 XLM bought 33.3493717 tBRL, mid = $0.118708 / $0.175345.
        mid = Decimal("0.118708") / Decimal("0.175345")  # tBRL per XLM
        assert corridor_cost_bps("50", "33.3493717", mid, "0.00001") == 150

    def test_network_fee_is_included_in_the_cost(self):
        mid = Decimal("0.118708") / Decimal("0.175345")
        dest = Decimal("33.3493717")
        without = corridor_cost_bps("50", dest, mid, None)
        with_fee = corridor_cost_bps("50", dest, mid, "0.5")
        assert with_fee > without  # half an XLM of fee is visible in the number

    def test_zero_mid_is_rejected_instead_of_dividing(self):
        with pytest.raises(QuoteError):
            corridor_cost_bps("50", "33", Decimal("0"))

    def test_the_mid_orientation_is_the_quoted_rate_not_its_inverse(self):
        # A corridor that trades 50 XLM for 33.3493717 tBRL has rate 0.666987 tBRL/XLM;
        # treating the mid as XLM per tBRL would report a 12,000 bps corridor.
        assert corridor_cost_bps("50", "33.3493717", Decimal("0.666987")) == 0


class TestOracleFreshness:
    def test_age_and_staleness_follow_the_payload_timestamp(self):
        price = Price(symbol="BRL", value=Decimal("0.1753"), timestamp=1_796_561_400, decimals=14, feed="fx")
        assert price.age_seconds(now=1_796_561_700) == 300
        assert not price.is_stale(max_age_s=900, now=1_796_561_700)
        assert price.is_stale(max_age_s=900, now=1_796_563_000)

    def test_a_future_timestamp_never_reports_negative_age(self):
        price = Price(symbol="BRL", value=Decimal("1"), timestamp=2_000_000_000, decimals=14, feed="fx")
        assert price.age_seconds(now=1_999_999_900) == 0


class TestLedgerTime:
    def test_horizon_closed_at_is_parsed_as_utc(self):
        assert parse_closed_at("2026-12-06T22:00:00Z") == 1_796_594_400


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

    def test_send_accepts_a_pinned_destination_minimum(self):
        args = build_parser().parse_args(["send", "50", "--dest-min", "33.18", "--memo", "salary"])
        assert args.dest_min == "33.18"
        assert args.memo == "salary"
        assert build_parser().parse_args(["send", "50"]).dest_min is None


class TestGuards:
    def test_bootstrap_refuses_to_overwrite_state_without_force(self, tmp_path):
        from corridorkit.harness import Corridor

        state = tmp_path / "state.json"
        state.write_text("{}")
        with pytest.raises(CorridorKitError, match="--force"):
            Corridor.bootstrap(network=TESTNET, state_path=state)

    def test_escrow_refuses_a_negative_deadline(self, tmp_path):
        from corridorkit.harness import Corridor

        corridor = Corridor(
            CorridorState(
                network="testnet",
                asset={"code": "tBRL", "issuer": "G" + "E" * 55, "peg": "BRL", "feed": "fx"},
                accounts={"sender": {"public_key": "G1", "secret": "S1"}},
                receipts_path=str(tmp_path / "r.jsonl"),
            )
        )
        with pytest.raises(CorridorKitError, match="deadline_seconds"):
            corridor.escrow("5", deadline_seconds=-1)

    def test_public_bootstrap_is_refused_before_any_network_call(self, tmp_path, capsys):
        from corridorkit.cli import main

        code = main(["bootstrap", "--network", "public", "--state", str(tmp_path / "s.json")])
        assert code == 2
        assert "Friendbot" in capsys.readouterr().err


class TestStateErrors:
    def test_missing_state_file_points_at_bootstrap(self, tmp_path):
        from corridorkit.harness import CorridorState as State

        with pytest.raises(CorridorKitError, match="bootstrap"):
            State.load(tmp_path / "nope.json")

    def test_corrupt_state_file_is_a_corridor_error_not_a_traceback(self, tmp_path):
        from corridorkit.harness import CorridorState as State

        path = tmp_path / "state.json"
        path.write_text("{not json")
        with pytest.raises(CorridorKitError, match="not valid JSON"):
            State.load(path)


class TestTransactionLookup:
    """A lost response must never turn a rejected payment into a reported success."""

    @staticmethod
    def _server(record):
        class FakeTransaction:
            def call(self):
                return record

        class FakeTransactions:
            def transaction(self, _hash):
                return FakeTransaction()

        class FakeServer:
            def transactions(self):
                return FakeTransactions()

        return FakeServer()

    def test_a_failed_transaction_is_not_landed(self):
        from corridorkit.chain import _find_transaction

        server = self._server({"hash": "aa", "ledger": 5, "successful": False})
        assert _find_transaction(server, "aa", "GSENDER") is None

    def test_a_successful_transaction_is_recovered(self):
        from corridorkit.chain import _find_transaction

        server = self._server(
            {"hash": "bb", "ledger": 6, "successful": True, "fee_charged": "100"}
        )
        found = _find_transaction(server, "bb", "GSENDER")
        assert found is not None
        assert (found.hash, found.ledger, found.fee_charged) == ("bb", 6, 100)


class TestHorizonErrors:
    def test_result_codes_are_surfaced(self):
        exc = type("BadRequest", (Exception,), {})()
        exc.body = {"extras": {"result_codes": {"transaction": "tx_failed", "operations": ["op_no_trust"]}}}
        assert _describe_bad_request(exc) == "transaction rejected: tx_failed, op_no_trust"
