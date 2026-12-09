"""Offline tests for the Gaian payout rail: signing, the flow, and the Stellar leg.

Nothing here touches the network. The signature tests recompute the HMAC by hand
from the recipe in Gaian's docs, so the client is checked against the spec rather
than against itself, and the flow tests drive a scripted transport with the
response shapes the sandbox documents.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from stellar_sdk import Account, Asset, Keypair, TransactionBuilder
from stellar_sdk.operation import PathPaymentStrictSend

from corridorkit import gaian
from corridorkit.cli import build_parser
from corridorkit.config import TESTNET
from corridorkit.errors import (
    CorridorKitError,
    GaianAuthError,
    GaianConflictError,
    GaianError,
    GaianKycError,
    GaianNotConfigured,
    GaianNotFoundError,
    GaianRateLimited,
)
from corridorkit.gaian import (
    STELLAR_CHAIN_ID,
    VIETQR_VN_SAMPLE,
    GaianClient,
    GaianOrder,
    GaianQuote,
    canonical_body,
    doctor,
    encode_query,
    sign_order_transaction,
    sign_request,
)

FIXED_TS = 1796803508
FIAT = "VND"


class ScriptedTransport:
    """Answers calls in order and records exactly what was signed and sent."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def send(self, method, url, headers, body):
        self.calls.append({"method": method, "url": url, "headers": headers, "body": body})
        status, payload = self.responses.pop(0)
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        return status, raw


def envelope(payload: dict) -> dict:
    return {"success": True, "requestId": "req_test", "data": payload}


def make_client(responses) -> GaianClient:
    return GaianClient(
        api_key="gaian_pub_test",
        secret="gaian_secret_test",
        transport=ScriptedTransport(responses),
        clock=lambda: FIXED_TS,
    )


def quote_payload(seconds_left: int = 120) -> dict:
    expires = datetime.now(UTC) + timedelta(seconds=seconds_left)
    return envelope(
        {
            "quoteId": "qt_9c1f4a7b2e6d",
            "fiatAmount": 250000,
            "fiatCurrency": FIAT,
            "settlementAmount": "10.250000",
            "settlementCurrency": "USDC",
            "chainId": STELLAR_CHAIN_ID,
            "exchangeRate": "24390.24",
            "protocolFeeUsd": "0.10",
            "minimumFeeUsd": "0.50",
            "expiresAt": expires.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "qrInfo": {
                "isValid": True,
                "country": "VN",
                "qrProvider": "VIETQR",
                "bankBin": "970407",
                "accountNumber": "1234567890",
                "beneficiaryName": "NGUYEN VAN A",
                "currency": FIAT,
            },
        }
    )


class TestSigning:
    def test_signature_recomputed_by_hand(self):
        """The docs' recipe, computed independently: key+method+path+query+body+ts."""
        body = canonical_body({"qrString": "abc", "amount": 250000, "chainId": 148})
        timestamp, signature = sign_request(
            "gaian_pub_x", "s3cret", "POST", "/api/v2/quote", "", body, timestamp=FIXED_TS
        )
        message = "gaian_pub_x" + "POST" + "/api/v2/quote" + "" + body + str(FIXED_TS)
        expected = base64.urlsafe_b64encode(
            hmac.new(b"s3cret", message.encode(), hashlib.sha256).digest()
        ).decode()
        assert timestamp == str(FIXED_TS)
        assert signature == expected
        # The gateway rejects a signature without the padding.
        assert signature.endswith("=")

    def test_signature_is_base64url_not_base64(self):
        body = ""
        _ts, signature = sign_request("k", "s", "GET", "/api/v2/exchange-rate", "country=VN", body)
        assert "+" not in signature and "/" not in signature
        assert len(signature) == 44

    def test_signature_covers_method_case_and_query(self):
        a = sign_request("k", "s", "get", "/api/v2/exchange-rate")[1]
        b = sign_request("k", "s", "GET", "/api/v2/exchange-rate")[1]
        c = sign_request("k", "s", "GET", "/api/v2/exchange-rate", "country=VN")[1]
        assert a == b  # the method is normalized to upper case
        assert b != c  # the query string is part of the message

    def test_timestamp_defaults_to_now(self):
        timestamp, _signature = sign_request("k", "s", "GET", "/api/v2/users/x")
        assert timestamp.isdigit() and abs(int(timestamp) - int(datetime.now().timestamp())) < 5


class TestCanonicalBody:
    def test_keys_sorted_at_every_level_and_compact(self):
        # Nested objects are sorted too: a Go gateway decodes into maps and
        # re-serializes them with sorted keys, so this cannot disagree with it.
        assert canonical_body({"b": 1, "a": 2, "c": {"z": 1, "y": 2}}) == '{"a":2,"b":1,"c":{"y":2,"z":1}}'

    def test_empty_body_is_empty_string(self):
        assert canonical_body(None) == ""
        assert canonical_body({}) == ""

    def test_non_ascii_is_not_escaped(self):
        assert canonical_body({"purpose": "chuyển tiền"}) == '{"purpose":"chuyển tiền"}'

    def test_query_keys_sorted_and_none_dropped(self):
        assert encode_query({"settlementCurrency": None, "country": "VN"}) == "country=VN"
        assert encode_query(None) == ""


class TestClientRequests:
    def test_headers_and_body_match_what_was_signed(self):
        transport = ScriptedTransport([(200, envelope({"rates": []}))])
        client = GaianClient(
            api_key="gaian_pub_test", secret="s", transport=transport, clock=lambda: FIXED_TS
        )
        client.exchange_rates(country="VN")
        call = transport.calls[0]
        body = canonical_body(None)
        expected = sign_request("gaian_pub_test", "s", "GET", "/api/v2/exchange-rate", "country=VN", body, FIXED_TS)[1]
        assert call["method"] == "GET"
        assert call["url"] == "https://sandbox.gaian.network/api/v2/exchange-rate?country=VN"
        assert call["headers"]["X-Gaian-Key"] == "gaian_pub_test"
        assert call["headers"]["X-Gaian-Timestamp"] == str(FIXED_TS)
        assert call["headers"]["X-Gaian-Signature"] == expected
        assert len(call["headers"]["X-Request-ID"]) == 36
        assert call["body"] == ""

    def test_post_signs_the_canonical_body_it_sends(self):
        transport = ScriptedTransport([(200, envelope({"isValid": True}))])
        client = GaianClient(api_key="k", secret="s", transport=transport, clock=lambda: FIXED_TS)
        client.parse_qr(VIETQR_VN_SAMPLE)
        call = transport.calls[0]
        assert call["body"] == canonical_body({"qrString": VIETQR_VN_SAMPLE})
        expected = sign_request("k", "s", "POST", "/api/v2/parseQr", "", call["body"], FIXED_TS)[1]
        assert call["headers"]["X-Gaian-Signature"] == expected

    def test_production_base_url(self):
        client = GaianClient(api_key="k", secret="s", environment="production", transport=ScriptedTransport([]))
        assert client.base_url == "https://api.gaian.network"

    def test_env_configuration(self):
        client = GaianClient.from_env(
            {"GAIAN_API_KEY": "k", "GAIAN_API_SECRET": "s", "GAIAN_ENVIRONMENT": "production"}
        )
        assert client.configured and client.base_url == "https://api.gaian.network"
        assert not GaianClient.from_env({}).configured

    def test_unconfigured_client_refuses_before_any_request(self):
        transport = ScriptedTransport([])
        client = GaianClient(transport=transport)
        with pytest.raises(GaianNotConfigured) as excinfo:
            client.exchange_rates()
        assert excinfo.value.code == "gaian_not_configured"
        assert transport.calls == []


class TestErrorMapping:
    @pytest.mark.parametrize(
        ("status", "payload", "error"),
        [
            (401, {"message": "Signature verification failed"}, GaianAuthError),
            (403, {"error": {"code": "USER_NOT_ELIGIBLE", "message": "user not eligible"}}, GaianKycError),
            (409, {"error": {"code": "CONFLICT", "message": "Quote has expired"}}, GaianConflictError),
            (404, {"error": {"code": "ORDER_NOT_FOUND", "message": "order not found"}}, GaianNotFoundError),
            (429, {"message": "slow down"}, GaianRateLimited),
        ],
    )
    def test_http_status_maps_to_a_typed_error(self, status, payload, error):
        client = make_client([(status, payload)])
        with pytest.raises(error) as excinfo:
            client.exchange_rates()
        assert isinstance(excinfo.value, CorridorKitError)
        assert excinfo.value.context["status"] == status

    def test_a_200_can_still_carry_a_failure(self):
        client = make_client([(200, {"success": False, "error": {"code": "CONFLICT", "message": "gone"}})])
        with pytest.raises(GaianConflictError):
            client.order_status("ord_x")

    def test_kyc_gate_says_whose_decision_it_is(self):
        client = make_client([(403, {"error": {"code": "USER_NOT_ELIGIBLE", "message": "KYC required"}})])
        with pytest.raises(GaianKycError) as excinfo:
            client.create_quote(qr_string=VIETQR_VN_SAMPLE, amount=250000, user_id="usr_1")
        assert "KYC is the account holder's decision" in excinfo.value.message
        assert excinfo.value.code == "gaian_kyc_required"

    def test_non_json_body_becomes_a_gaian_error(self):
        client = make_client([(502, b"<html>bad gateway</html>")])
        with pytest.raises(GaianError) as excinfo:
            client.exchange_rates()
        assert "502" in excinfo.value.message


class TestModels:
    def test_quote_expiry(self):
        quote = GaianQuote.from_dict(
            {"quoteId": "qt_1", "expiresAt": "2026-12-09T08:00:00.000Z", "fiatAmount": 250000, "fiatCurrency": FIAT}
        )
        now = datetime(2026, 12, 9, 7, 59, 0, tzinfo=UTC)
        assert quote.seconds_left(now) == pytest.approx(60)
        assert not quote.expired(now)
        assert quote.expired(datetime(2026, 12, 9, 8, 0, 1, tzinfo=UTC))

    def test_quote_beneficiary_projection(self):
        quote = GaianQuote.from_dict(quote_payload()["data"])
        summary = quote.to_dict()
        assert summary["beneficiary"]["provider"] == "VIETQR"
        assert summary["beneficiary"]["bank_bin"] == "970407"
        assert summary["settlement_amount"] == "10.250000"

    def test_order_terminal_states(self):
        for status in (10, 20, 21, 22):
            assert GaianOrder.from_dict({"orderId": "o", "status": status}).terminal
        for status in (0, 1, 2, 3, 4, 99):
            assert not GaianOrder.from_dict({"orderId": "o", "status": status}).terminal

    def test_status_label_falls_back_to_the_documented_table(self):
        order = GaianOrder.from_dict({"orderId": "o", "status": 3})
        assert order.status_label == "queued"


class TestPayoutFlow:
    def test_quote_order_verify_status_in_one_script(self):
        transport = ScriptedTransport(
            [
                (200, quote_payload()),
                (200, envelope({"orderId": "ord_1", "status": 1, "statusLabel": "awaiting_deposit",
                                "chainId": STELLAR_CHAIN_ID, "depositAddress": "GABC", "memo": "3f9a2c5b7d1e",
                                "encodedTransaction": "AAAA", "expiresAt": "2026-12-09T23:59:59.000Z",
                                "settlementAmount": "10.250000", "settlementCurrency": "USDC"})),
                (200, envelope({"orderId": "ord_1", "status": 1, "statusLabel": "verified"})),
                (200, envelope({"orderId": "ord_1", "status": 4, "statusLabel": "processing"})),
                (200, envelope({"orderId": "ord_1", "status": 10, "statusLabel": "completed"})),
            ]
        )
        client = GaianClient(api_key="k", secret="s", transport=transport, clock=lambda: FIXED_TS)

        quote = client.create_quote(qr_string=VIETQR_VN_SAMPLE, amount=250000, user_id="usr_1", from_address="GPAYER")
        assert quote.quote_id == "qt_9c1f4a7b2e6d"
        assert quote.qr["bankBin"] == "970407"

        order = client.place_order(quote.quote_id, source_asset="XLM")
        assert order.memo == "3f9a2c5b7d1e"
        assert order.source_asset is None  # the fixture did not echo it; the field is optional anyway

        verification = client.verify_order(order.order_id, "abc123")
        assert verification["statusLabel"] == "verified"

        final = client.wait_for_settlement("ord_1", timeout_s=30, interval_s=0, sleep=lambda _s: None)
        assert final.status == 10 and final.terminal

        # The quote request carried exactly the fields the docs require.
        quote_body = json.loads(transport.calls[0]["body"])
        assert quote_body == {
            "amount": 250000.0,
            "chainId": 148,
            "fromAddress": "GPAYER",
            "qrString": VIETQR_VN_SAMPLE,
            "settlementCurrency": "USDC",
            "userId": "usr_1",
        }
        # And the order asked for the XLM path payment.
        assert json.loads(transport.calls[1]["body"]) == {"quoteId": "qt_9c1f4a7b2e6d", "sourceAsset": "XLM"}

    def test_identity_is_exactly_one(self):
        client = GaianClient(api_key="k", secret="s", transport=ScriptedTransport([]))
        with pytest.raises(GaianError):
            client.create_quote(qr_string="x", amount=1, user_id="u", email="e@x.com")
        with pytest.raises(GaianError):
            client.create_quote(qr_string="x", amount=1)

    def test_polling_stops_at_the_deadline(self):
        transport = ScriptedTransport(
            [(200, envelope({"orderId": "ord_1", "status": 4, "statusLabel": "processing"}))] * 4
        )
        client = GaianClient(api_key="k", secret="s", transport=transport, clock=lambda: FIXED_TS)

        class Clock:
            def __init__(self):
                self.seconds = 0.0

            def __call__(self):
                self.seconds += 1.0
                return self.seconds

        order = client.wait_for_settlement(
            "ord_1", timeout_s=3, interval_s=1.0, sleep=lambda _s: None, now=Clock()
        )
        assert order.status == 4 and not order.terminal
        assert len(transport.calls) == 3


class TestStellarLeg:
    def _gaian_order(self, keypair: Keypair, *, memo="3f9a2c5b7d1e", seconds_left=120, chain_id=148):
        account = Account(keypair.public_key, 100)
        transaction = (
            TransactionBuilder(account, base_fee=100, network_passphrase=TESTNET.passphrase)
            .append_operation(
                PathPaymentStrictSend(
                    destination=Keypair.random().public_key,
                    send_asset=Asset.native(),
                    send_amount="12.3456789",
                    dest_asset=Asset("USDC", Keypair.random().public_key),
                    dest_min="10.250000",
                    path=[],
                )
            )
            .add_text_memo(memo)
            .set_timeout(60)
            .build()
        )
        expires = datetime.now(UTC) + timedelta(seconds=seconds_left)
        return GaianOrder.from_dict(
            {
                "orderId": "ord_1",
                "status": 1,
                "chainId": chain_id,
                "encodedTransaction": transaction.to_xdr(),
                "memo": memo,
                "expiresAt": expires.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "settlementAmount": "10.250000",
                "settlementCurrency": "USDC",
                "sourceAsset": "XLM",
                "sendMax": "12.3456789",
            }
        )

    def test_signs_the_given_envelope_unchanged(self):
        keypair = Keypair.random()
        order = self._gaian_order(keypair)
        signed, tx_hash = sign_order_transaction(TESTNET, keypair, order)
        transaction = getattr(signed, "transaction", signed)
        assert transaction.source.account_id == keypair.public_key
        assert transaction.memo.memo_text.decode() == "3f9a2c5b7d1e"
        assert len(signed.signatures) == 1
        assert tx_hash == signed.hash_hex() != ""
        # Same operations: the envelope Gaian sent was signed, not rebuilt.
        from stellar_sdk import TransactionEnvelope

        original = TransactionEnvelope.from_xdr(order.encoded_transaction, TESTNET.passphrase)
        original_tx = getattr(original, "transaction", original)
        assert original_tx.operations[0].dest_min == transaction.operations[0].dest_min
        assert original.hash_hex() == tx_hash

    def test_the_wrong_payer_is_refused(self):
        order = self._gaian_order(Keypair.random())
        with pytest.raises(GaianError) as excinfo:
            sign_order_transaction(TESTNET, Keypair.random(), order)
        assert "fromAddress" in excinfo.value.message

    def test_a_missing_memo_is_refused(self):
        keypair = Keypair.random()
        order = self._gaian_order(keypair, memo="")
        tampered = GaianOrder.from_dict({**order.raw, "memo": "deadbeef"})
        with pytest.raises(GaianError) as excinfo:
            sign_order_transaction(TESTNET, keypair, tampered)
        assert "memo" in excinfo.value.message

    def test_an_expired_order_is_refused(self):
        keypair = Keypair.random()
        order = self._gaian_order(keypair, seconds_left=-30)
        with pytest.raises(GaianError) as excinfo:
            sign_order_transaction(TESTNET, keypair, order)
        assert "tx_too_late" in excinfo.value.message

    def test_a_non_stellar_order_is_refused(self):
        keypair = Keypair.random()
        order = self._gaian_order(keypair, chain_id=8453)
        with pytest.raises(GaianError) as excinfo:
            sign_order_transaction(TESTNET, keypair, order)
        assert "not Stellar" in excinfo.value.message

    def test_a_different_deposit_address_is_refused(self):
        keypair = Keypair.random()
        order = self._gaian_order(keypair)
        tampered = GaianOrder.from_dict({**order.raw, "depositAddress": Keypair.random().public_key})
        with pytest.raises(GaianError) as excinfo:
            sign_order_transaction(TESTNET, keypair, tampered)
        assert "deposit address" in excinfo.value.message

    def test_a_different_amount_is_refused(self):
        keypair = Keypair.random()
        order = self._gaian_order(keypair)
        tampered = GaianOrder.from_dict({**order.raw, "settlementAmount": "99.000000"})
        with pytest.raises(GaianError) as excinfo:
            sign_order_transaction(TESTNET, keypair, tampered)
        assert "delivers" in excinfo.value.message

    def test_a_different_asset_is_refused(self):
        keypair = Keypair.random()
        order = self._gaian_order(keypair)
        tampered = GaianOrder.from_dict({**order.raw, "settlementCurrency": "EURC"})
        with pytest.raises(GaianError) as excinfo:
            sign_order_transaction(TESTNET, keypair, tampered)
        assert "not EURC" in excinfo.value.message

    def test_an_unexpected_memo_is_refused(self):
        keypair = Keypair.random()
        order = self._gaian_order(keypair)
        # The order claims no memo, but the transaction carries one: a shared
        # deposit address matched by memo would credit the wrong order.
        tampered = GaianOrder.from_dict({**order.raw, "memo": None})
        with pytest.raises(GaianError) as excinfo:
            sign_order_transaction(TESTNET, keypair, tampered)
        assert "memo" in excinfo.value.message

    def test_selftest_runs_the_whole_flow_offline(self):
        report = gaian.selftest(TESTNET)
        names = [step["name"] for step in report["steps"]]
        assert report["ok"], [step for step in report["steps"] if not step["ok"]]
        assert names == ["rates", "parse_qr", "quote", "order", "sign_deposit", "hmac", "verify", "status"]


class TestDoctor:
    def test_reports_missing_credentials_without_calling_out(self):
        report = doctor(GaianClient(transport=ScriptedTransport([])))
        assert report["ok"] is False
        assert report["checks"][0]["name"] == "credentials"

    def test_live_checks_pass_against_documented_shapes(self):
        transport = ScriptedTransport(
            [
                (200, envelope({"indicativeOnly": True, "rates": [
                    {"country": "VN", "fiatCurrency": FIAT, "settlementCurrency": "USDC", "exchangeRate": "24390.24"}
                ]})),
                (200, envelope({"isValid": True, "country": "VN", "qrProvider": "VIETQR",
                                "bankBin": "970407", "accountNumber": "1234567890", "currency": FIAT})),
                (200, envelope({"userId": "usr_new"})),
                (200, envelope({"markets": {"VN": {"status": "NOT_STARTED"}}})),
            ]
        )
        client = GaianClient(api_key="k", secret="s", transport=transport, clock=lambda: FIXED_TS)
        report = doctor(client)
        names = {check["name"]: check for check in report["checks"]}
        assert names["signed_request"]["ok"]
        assert names["parse_qr_vietqr"]["ok"]
        assert names["user_and_market"]["ok"]
        assert names["kyc_gate"]["ok"]

    def test_a_rejected_signature_is_a_failed_check_not_a_crash(self):
        client = make_client([(401, {"message": "Signature verification failed"})])
        report = doctor(client)
        check = next(c for c in report["checks"] if c["name"] == "signed_request")
        assert check["ok"] is False and "401" in check["detail"]
        assert report["ok"] is False


class TestCli:
    def test_parser_accepts_the_payout_flow(self):
        parser = build_parser()
        args = parser.parse_args(
            ["gaian", "quote", "--qr", VIETQR_VN_SAMPLE, "--amount", "250000", "--user", "usr_1",
             "--from", "GPAYER", "--json"]
        )
        assert args.command == "gaian" and args.gaian_command == "quote"
        assert args.amount == "250000" and args.chain == STELLAR_CHAIN_ID and args.json

        args = parser.parse_args(["gaian", "order", "--quote", "qt_1", "--xlm"])
        assert args.gaian_command == "order" and args.xlm

        args = parser.parse_args(["gaian", "pay", "--order", "ord_1", "--wait", "30"])
        assert args.gaian_command == "pay" and args.wait == 30

        args = parser.parse_args(["gaian", "doctor"])
        assert args.gaian_command == "doctor"

        args = parser.parse_args(["gaian", "selftest", "--json"])
        assert args.gaian_command == "selftest" and args.json

    def test_currency_math_is_decimal_not_float(self):
        order = GaianOrder.from_dict({"orderId": "o", "settlementAmount": "10.250000"})
        assert gaian.order_amount(order) == Decimal("10.250000")
        assert gaian.order_amount(GaianOrder.from_dict({"orderId": "o"})) == Decimal(0)
