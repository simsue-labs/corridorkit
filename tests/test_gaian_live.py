"""Live checks against the Gaian sandbox — opt in with CORRIDORKIT_GAIAN=1.

These need a key pair from ``client-admin.gaian.network``::

    export GAIAN_API_KEY=gaian_pub_…
    export GAIAN_API_SECRET=…
    CORRIDORKIT_GAIAN=1 PYTHONPATH=src python3 -m pytest -q tests/test_gaian_live.py

Nothing here creates an order or moves money. Quote and order are behind Gaian's
KYC gate, and KYC is the account holder's decision: the suite proves the parts
that need no identity — the signature is accepted, the published VietQR sample
decodes — and leaves the gate to whoever owns the identity.
"""

from __future__ import annotations

import os

import pytest

from corridorkit.errors import GaianError
from corridorkit.gaian import VIETQR_VN_SAMPLE, GaianClient

LIVE = os.environ.get("CORRIDORKIT_GAIAN") == "1"

pytestmark = [
    pytest.mark.gaian,
    pytest.mark.skipif(not LIVE, reason="set CORRIDORKIT_GAIAN=1 (and the key) to run live Gaian checks"),
]


@pytest.fixture(scope="module")
def client() -> GaianClient:
    gaian = GaianClient.from_env()
    if not gaian.configured:
        pytest.skip("GAIAN_API_KEY / GAIAN_API_SECRET are not set")
    return gaian


def test_oracle_feeds_are_listed(client: GaianClient):
    rates = client.exchange_rates()
    assert rates, "the sandbox quotes no corridor at all"
    vn = next((rate for rate in rates if rate.get("country") == "VN"), None)
    assert vn is not None, "the sandbox does not quote Vietnam, which the sample QR needs"
    assert float(vn["exchangeRate"]) > 0
    assert vn["settlementCurrency"] == "USDC"


def test_the_published_vietqr_sample_decodes(client: GaianClient):
    info = client.parse_qr(VIETQR_VN_SAMPLE)
    assert info["country"] == "VN"
    assert info["qrProvider"] == "VIETQR"
    assert info["bankBin"] == "970407"
    assert info["accountNumber"]
    assert info["isValid"] is True


def test_credentials_can_be_created_and_the_market_gate_is_visible(client: GaianClient):
    user = client.create_user()
    user_id = user["userId"]
    assert user_id
    markets = client.market_access(user_id)
    assert "VN" in markets
    assert markets["VN"]["status"] in {"APPROVED", "PENDING", "NOT_STARTED", "REJECTED"}


def test_an_unverified_user_is_refused_a_quote_not_served_one(client: GaianClient):
    """The KYC gate is the boundary this kit documents instead of crossing."""
    user = client.create_user()
    with pytest.raises(GaianError) as excinfo:
        client.create_quote(qr_string=VIETQR_VN_SAMPLE, amount=250000, user_id=user["userId"])
    assert excinfo.value.code in {"gaian_kyc_required", "gaian_conflict", "gaian_error"}
