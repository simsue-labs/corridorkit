"""Thin, well-behaved wrappers around the operations CorridorKit submits.

Every write goes through :func:`submit`, which returns a transaction hash and
turns Horizon's ``result_codes`` into a readable error instead of a raw HTTP
body, so a failed corridor step tells you what the network refused.
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from stellar_sdk import (
    Asset,
    Keypair,
    MuxedAccount,
    Server,
    TransactionBuilder,
)
from stellar_sdk.exceptions import BadRequestError, BadResponseError, NotFoundError
from stellar_sdk.exceptions import ConnectionError as HorizonConnectionError
from stellar_sdk.operation import Operation

from .config import Network
from .errors import NetworkError

BASE_FEE = 100  # stroops (0.00001 XLM); only raised when the network says so
MAX_BASE_FEE = 1_000_000  # 0.1 XLM: enough headroom for a fee surge, still bounded
FEE_BUMP_FACTOR = 100
TIMEOUT_S = 60


@dataclass(frozen=True)
class Submitted:
    hash: str
    ledger: int | None
    source: str
    fee_charged: int | None = None

    def to_dict(self) -> dict:
        return {
            "hash": self.hash,
            "ledger": self.ledger,
            "source": self.source,
            "fee_charged": self.fee_charged,
        }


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
    """Sign and submit one transaction, safely under an ambiguous failure.

    The envelope is built and signed once. If the response is lost, the
    transaction is looked up by its hash before anything is resubmitted: a
    payment that already landed is reported as landed, not retried. A fee the
    network considers too low is the one reason to rebuild (and re-sign) at a
    higher base fee.
    """
    server = horizon(network)
    ops = list(operations)
    if not ops:
        raise NetworkError("a transaction needs at least one operation")
    base_fee = BASE_FEE
    transaction = None
    last_error: Exception | None = None
    for attempt in range(4):
        if transaction is None:
            account = server.load_account(signer.public_key)
            builder = TransactionBuilder(
                source_account=account,
                base_fee=base_fee,
                network_passphrase=network.passphrase,
            )
            for op in ops:
                builder.append_operation(op)
            if memo:
                builder.add_text_memo(memo)
            builder.set_timeout(timeout)
            transaction = builder.build()
            transaction.sign(signer)
        tx_hash = transaction.hash_hex()
        try:
            response = server.submit_transaction(transaction)
            return Submitted(
                hash=response["hash"],
                ledger=response.get("ledger"),
                source=signer.public_key,
                fee_charged=int(response.get("fee_charged") or 0) or None,
            )
        except BadRequestError as exc:
            landed = _find_transaction(server, tx_hash, signer.public_key)
            if landed is not None:
                return landed
            message = _describe_bad_request(exc)
            if "tx_insufficient_fee" in message and base_fee < MAX_BASE_FEE:
                base_fee = min(base_fee * FEE_BUMP_FACTOR, MAX_BASE_FEE)
                transaction = None
                continue
            raise NetworkError(message, stage="submit") from exc
        except (HorizonConnectionError, OSError) as exc:  # transient
            last_error = exc
            landed = _find_transaction(server, tx_hash, signer.public_key)
            if landed is not None:
                return landed
            if attempt < 3:
                time.sleep(2)
                continue  # the same signed envelope: one hash, one payment
    raise NetworkError(f"Horizon unreachable: {last_error}", stage="submit")


def submit_signed(
    network: Network,
    envelope,
    *,
    expected_hash: str | None = None,
    source: str | None = None,
    tries: int = 4,
) -> Submitted:
    """Submit an envelope somebody else built and we only signed.

    Gaian hands over the exact deposit transaction (destination, amount and
    ``MEMO_TEXT`` already inside it), so this path never builds or re-signs: it
    sends that envelope, and if the response is lost it looks the transaction up
    by hash before sending it again. One envelope, one hash, one payment.
    """
    server = horizon(network)
    tx_hash = expected_hash or envelope.hash_hex()
    signer = source or _payer_of(envelope)
    last_error: Exception | None = None
    for attempt in range(tries):
        try:
            response = server.submit_transaction(envelope)
            return Submitted(
                hash=response["hash"],
                ledger=response.get("ledger"),
                source=signer,
                fee_charged=int(response.get("fee_charged") or 0) or None,
            )
        except BadRequestError as exc:
            landed = _find_transaction(server, tx_hash, signer)
            if landed is not None:
                return landed
            raise NetworkError(_describe_bad_request(exc), stage="submit") from exc
        except (HorizonConnectionError, OSError) as exc:
            last_error = exc
            landed = _find_transaction(server, tx_hash, signer)
            if landed is not None:
                return landed
            if attempt < tries - 1:
                time.sleep(2)
                continue
    raise NetworkError(f"Horizon unreachable: {last_error}", stage="submit")


def _payer_of(envelope) -> str:
    transaction = getattr(envelope, "transaction", envelope)
    source = getattr(transaction, "source", None)
    return getattr(source, "account_id", None) or str(source or "")


def _find_transaction(server: Server, tx_hash: str, source: str) -> Submitted | None:
    """Did a transaction whose response we never saw actually land?

    Horizon answers ``/transactions/{hash}`` for failed transactions too, so the
    record's ``successful`` flag decides: a failed transaction did not happen,
    and reporting it as a success would hide a rejected payment.
    """
    try:
        record = server.transactions().transaction(tx_hash).call()
    except Exception:  # noqa: BLE001 - not found is the normal "it did not land" answer
        return None
    if record.get("successful") is False:
        return None
    return Submitted(
        hash=record.get("hash", tx_hash),
        ledger=record.get("ledger"),
        source=source,
        fee_charged=int(record.get("fee_charged") or 0) or None,
    )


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


def parse_closed_at(value: str) -> int:
    """Horizon writes ledger close times as ``2026-12-06T22:00:00Z``."""
    return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())


def latest_ledger_time(network: Network) -> int:
    """Close time of the newest ledger, falling back to the local clock.

    Claimable-balance predicates are compared against ledger time, not the
    machine's clock, so deadlines are derived from the ledger whenever Horizon
    can be reached. A second of skew is enough to make a 60-second refund
    window behave differently from what the operator expected.
    """
    try:
        records = horizon(network).ledgers().order(desc=True).limit(1).call()["_embedded"]["records"]
        return parse_closed_at(records[0]["closed_at"])
    except Exception:  # noqa: BLE001 - a missing ledger time must not block an escrow
        return int(time.time())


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
    try:
        account = server.accounts().account_id(public_key).call()
    except (HorizonConnectionError, OSError, BadResponseError, NotFoundError) as exc:
        raise NetworkError(f"cannot read account {public_key[:6]}…: {exc}", stage="read") from exc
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
    """True when the account lists the trustline, even with a zero balance."""
    if asset.is_native():
        return True
    return f"{asset.code}:{asset.issuer}" in balances(network, public_key)


def is_muxed(value: MuxedAccount | str) -> bool:
    return isinstance(value, MuxedAccount)
