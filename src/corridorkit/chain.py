"""Thin, well-behaved wrappers around the operations CorridorKit submits.

Every write goes through :func:`submit`, which returns a transaction hash and
turns Horizon's ``result_codes`` into a readable error instead of a raw HTTP
body, so a failed corridor step tells you what the network refused.
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from stellar_sdk import (
    Asset,
    Keypair,
    MuxedAccount,
    Server,
    TransactionBuilder,
)
from stellar_sdk.exceptions import BadRequestError
from stellar_sdk.exceptions import ConnectionError as HorizonConnectionError
from stellar_sdk.operation import Operation

from .config import Network
from .errors import NetworkError

BASE_FEE = 300_000  # stroops; generous so a busy testnet never fails on fee
TIMEOUT_S = 60


@dataclass(frozen=True)
class Submitted:
    hash: str
    ledger: int | None
    source: str

    def to_dict(self) -> dict:
        return {"hash": self.hash, "ledger": self.ledger, "source": self.source}


def horizon(network: Network) -> Server:
    return Server(horizon_url=network.horizon_url)


def submit(
    network: Network,
    signer: Keypair,
    operations: Sequence[Operation] | Iterable[Operation],
    *,
    memo: str | None = None,
    timeout: int = TIMEOUT_S,
) -> Submitted:
    """Sign and submit one transaction, retrying once on a transient failure."""
    server = horizon(network)
    ops = list(operations)
    if not ops:
        raise NetworkError("a transaction needs at least one operation")
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            account = server.load_account(signer.public_key)
            builder = TransactionBuilder(
                source_account=account,
                base_fee=BASE_FEE,
                network_passphrase=network.passphrase,
            )
            for op in ops:
                builder.append_operation(op)
            if memo:
                builder.add_text_memo(memo)
            builder.set_timeout(timeout)
            transaction = builder.build()
            transaction.sign(signer)
            response = server.submit_transaction(transaction)
            return Submitted(
                hash=response["hash"],
                ledger=response.get("ledger"),
                source=signer.public_key,
            )
        except BadRequestError as exc:
            raise NetworkError(_describe_bad_request(exc), stage="submit") from exc
        except (HorizonConnectionError, OSError) as exc:  # transient
            last_error = exc
            if attempt == 0:
                time.sleep(2)
                continue
    raise NetworkError(f"Horizon unreachable: {last_error}", stage="submit")


def _describe_bad_request(exc: BadRequestError) -> str:
    """Pull the useful part out of Horizon's problem detail."""
    payload = getattr(exc, "body", None) or {}
    extras = payload.get("extras") if isinstance(payload, dict) else None
    codes = (extras or {}).get("result_codes", {})
    if codes:
        ops = codes.get("operations") or []
        return "transaction rejected: " + ", ".join(
            [codes.get("transaction", "tx_failed"), *[str(code) for code in ops]]
        )
    detail = payload.get("detail") if isinstance(payload, dict) else None
    return detail or f"transaction rejected ({exc})"


def account_exists(network: Network, public_key: str) -> bool:
    server = horizon(network)
    try:
        server.accounts().account_id(public_key).call()
        return True
    except Exception:  # noqa: BLE001 - a 404 is the expected "no account" answer
        return False


def balances(network: Network, public_key: str) -> dict[str, str]:
    """Balances keyed by ``XLM`` or ``CODE:ISSUER``."""
    server = horizon(network)
    account = server.accounts().account_id(public_key).call()
    result: dict[str, str] = {}
    for balance in account["balances"]:
        if balance["asset_type"] == "native":
            result["XLM"] = balance["balance"]
        else:
            result[f"{balance['asset_code']}:{balance['asset_issuer']}"] = balance["balance"]
    return result


def balance_of(network: Network, public_key: str, asset: Asset) -> str:
    key = "XLM" if asset.is_native() else f"{asset.code}:{asset.issuer}"
    return balances(network, public_key).get(key, "0")


def has_trustline(network: Network, public_key: str, asset: Asset) -> bool:
    if asset.is_native():
        return True
    return balance_of(network, public_key, asset) != "0" or _trustline_listed(
        network, public_key, asset
    )


def _trustline_listed(network: Network, public_key: str, asset: Asset) -> bool:
    server = horizon(network)
    account = server.accounts().account_id(public_key).call()
    for balance in account["balances"]:
        if (
            balance.get("asset_code") == asset.code
            and balance.get("asset_issuer") == asset.issuer
        ):
            return True
    return False


def is_muxed(value: MuxedAccount | str) -> bool:
    return isinstance(value, MuxedAccount)
