"""Executing a quoted payment.

The quote is never re-derived at send time: the caller passes the destination
minimum the recipient was quoted, so a market that moved between quote and
send fails the payment instead of quietly paying less.
"""

from __future__ import annotations

from decimal import Decimal

from stellar_sdk import Keypair
from stellar_sdk.operation import PathPaymentStrictReceive, PathPaymentStrictSend

from .assets import CorridorAsset, to_amount
from .chain import Submitted, submit
from .config import Network
from .errors import QuoteError
from .receipts import Receipt, ReceiptStore


def send_strict_send(
    network: Network,
    sender: Keypair,
    destination: str,
    source: CorridorAsset,
    send_amount: str | Decimal,
    destination_asset: CorridorAsset,
    dest_min: str | Decimal,
    path: list[CorridorAsset] | None = None,
    *,
    memo: str | None = None,
    store: ReceiptStore | None = None,
) -> Submitted:
    """Send ``send_amount`` of ``source`` and deliver at least ``dest_min``."""
    amount = to_amount(send_amount)
    minimum = to_amount(dest_min)
    submitted = submit(
        network,
        sender,
        [
            PathPaymentStrictSend(
                destination=destination,
                send_asset=source.to_sdk(),
                send_amount=str(amount),
                dest_asset=destination_asset.to_sdk(),
                dest_min=str(minimum),
                path=[asset.to_sdk() for asset in (path or [])],
            )
        ],
        memo=memo,
    )
    if store is not None:
        store.add(
            Receipt.of(
                network,
                "path_payment",
                submitted.hash,
                ledger=submitted.ledger,
                summary=f"sent {amount} {source} → {destination[:8]}… (min {minimum} {destination_asset})",
                detail={
                    "from": sender.public_key,
                    "to": destination,
                    "send_asset": str(source),
                    "send_amount": str(amount),
                    "dest_asset": str(destination_asset),
                    "dest_min": str(minimum),
                    "path": [str(asset) for asset in (path or [])],
                    "memo": memo,
                },
            )
        )
    return submitted


def send_strict_receive(
    network: Network,
    sender: Keypair,
    destination: str,
    source: CorridorAsset,
    send_max: str | Decimal,
    destination_asset: CorridorAsset,
    dest_amount: str | Decimal,
    path: list[CorridorAsset] | None = None,
    *,
    memo: str | None = None,
    store: ReceiptStore | None = None,
) -> Submitted:
    """Deliver an exact ``dest_amount`` while spending at most ``send_max``."""
    maximum = to_amount(send_max)
    amount = to_amount(dest_amount)
    submitted = submit(
        network,
        sender,
        [
            PathPaymentStrictReceive(
                destination=destination,
                send_asset=source.to_sdk(),
                send_max=str(maximum),
                dest_asset=destination_asset.to_sdk(),
                dest_amount=str(amount),
                path=[asset.to_sdk() for asset in (path or [])],
            )
        ],
        memo=memo,
    )
    if store is not None:
        store.add(
            Receipt.of(
                network,
                "path_payment_receive",
                submitted.hash,
                ledger=submitted.ledger,
                summary=f"bought exactly {amount} {destination_asset} with at most {maximum} {source}",
                detail={
                    "from": sender.public_key,
                    "to": destination,
                    "send_max": str(maximum),
                    "dest_amount": str(amount),
                    "memo": memo,
                },
            )
        )
    return submitted


def ensure_positive_dest(dest_min: Decimal) -> None:
    if dest_min <= 0:
        raise QuoteError("dest_min must be positive; a zero minimum pays nothing")
