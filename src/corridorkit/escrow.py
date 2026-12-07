"""Time-bound escrow with claimable balances.

Stellar's claimable balances make the missing half of a remittance product:
the recipient can be paid *now* but the sender keeps a reversal window, and a
payout can be scheduled for a future date without anyone holding the funds in
custody. CorridorKit builds both patterns from the same primitive:

* ``release_at`` — the recipient can claim only after this time (a payday).
* ``refund_at``  — the sender can reclaim after this time if nobody claimed.

The predicates are plain ledger time, enforced by stellar-core, not by us.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from decimal import Decimal

from stellar_sdk import Claimant, ClaimPredicate, Keypair, Server
from stellar_sdk.operation import ClaimClaimableBalance, CreateClaimableBalance

from .assets import CorridorAsset, to_amount
from .chain import Submitted, submit
from .config import Network
from .errors import EscrowError
from .receipts import Receipt, ReceiptStore


@dataclass(frozen=True)
class Escrow:
    balance_id: str
    asset: str
    amount: Decimal
    claimant: str
    refund_to: str
    release_at: int | None
    refund_at: int | None
    tx_hash: str

    def to_dict(self) -> dict:
        return {
            "balance_id": self.balance_id,
            "asset": self.asset,
            "amount": str(self.amount),
            "claimant": self.claimant,
            "refund_to": self.refund_to,
            "release_at": self.release_at,
            "refund_at": self.refund_at,
            "tx_hash": self.tx_hash,
        }


def build_predicates(
    *,
    release_at: int | None,
    refund_at: int | None,
) -> tuple[ClaimPredicate, ClaimPredicate | None]:
    """Claim predicates for the recipient and the sender.

    * recipient: unconditional, or "not before ``release_at``" for a scheduled payout
    * sender:    "not before ``refund_at``", or None when the sender cannot refund
    """
    if release_at is not None and release_at <= 0:
        raise EscrowError("release_at must be a unix timestamp in the future")
    if refund_at is not None and refund_at <= 0:
        raise EscrowError("refund_at must be a unix timestamp in the future")
    if release_at is not None and refund_at is not None and refund_at <= release_at:
        raise EscrowError(
            "refund_at must come after release_at, otherwise the sender can "
            "reclaim before the recipient may claim"
        )
    recipient = (
        ClaimPredicate.predicate_unconditional()
        if release_at is None
        else ClaimPredicate.predicate_not(
            ClaimPredicate.predicate_before_absolute_time(int(release_at))
        )
    )
    sender = (
        None
        if refund_at is None
        else ClaimPredicate.predicate_not(
            ClaimPredicate.predicate_before_absolute_time(int(refund_at))
        )
    )
    return recipient, sender


def _claimants(recipient: str, refund_to: str, recipient_pred, sender_pred) -> list[Claimant]:
    claimants = [Claimant(recipient, recipient_pred)]
    if sender_pred is not None:
        claimants.append(Claimant(refund_to, sender_pred))
    return claimants


def create_escrow(
    network: Network,
    source: Keypair,
    asset: CorridorAsset,
    amount: str | Decimal,
    recipient: str,
    *,
    release_at: int | None = None,
    refund_at: int | None = None,
    memo: str | None = None,
    store: ReceiptStore | None = None,
) -> Escrow:
    """Lock ``amount`` of ``asset`` for ``recipient`` with time predicates."""
    amount_dec = to_amount(amount)
    if recipient == source.public_key:
        raise EscrowError("a claimable balance cannot name its creator as the claimant")
    recipient_pred, sender_pred = build_predicates(release_at=release_at, refund_at=refund_at)
    claimants = _claimants(recipient, source.public_key, recipient_pred, sender_pred)
    submitted: Submitted = submit(
        network,
        source,
        [CreateClaimableBalance(asset.to_sdk(), str(amount_dec), claimants)],
        memo=memo,
    )
    balance_id = find_created_balance(
        network,
        claimant=recipient,
        asset=asset,
        amount=amount_dec,
        ledger=submitted.ledger,
        tx_hash=submitted.hash,
    )
    escrow = Escrow(
        balance_id=balance_id,
        asset=str(asset),
        amount=amount_dec,
        claimant=recipient,
        refund_to=source.public_key,
        release_at=release_at,
        refund_at=refund_at,
        tx_hash=submitted.hash,
    )
    if store is not None:
        store.add(
            Receipt.of(
                network,
                "escrow_create",
                submitted.hash,
                ledger=submitted.ledger,
                summary=f"locked {amount_dec} {asset} for {recipient[:8]}…",
                detail=escrow.to_dict(),
            )
        )
    return escrow


def find_created_balance(
    network: Network,
    *,
    claimant: str,
    asset: CorridorAsset,
    amount: Decimal,
    ledger: int | None = None,
    tx_hash: str | None = None,
) -> str:
    """Identify the claimable balance the transaction just created.

    The transaction's own effects name the balance (``claimable_balance_created``),
    which is exact. Only when Horizon has not indexed them yet does this fall back
    to matching claimant, asset, amount and ledger — and it fails loudly rather
    than guessing when two identical balances exist.
    """
    if tx_hash is not None:
        created = _balance_from_effects(network, tx_hash)
        if created is not None:
            return created
    records = list_claimable(network, claimant)
    candidates = [
        record
        for record in records
        if record["asset"] == str(asset) and Decimal(record["amount"]) == amount
    ]
    if not candidates:
        raise EscrowError(
            "the escrow transaction landed but no matching claimable balance is visible "
            "for the recipient; it may need another ledger",
            claimant=claimant,
            asset=str(asset),
        )
    if ledger is not None:
        same_ledger = [r for r in candidates if r.get("last_modified_ledger") == ledger]
        if len(same_ledger) == 1:
            return same_ledger[0]["id"]
        if len(same_ledger) > 1:
            raise EscrowError(
                "two identical claimable balances were created in the same ledger; "
                "refusing to guess which one this transaction made",
                ledger=ledger,
            )
        raise EscrowError(
            "the transaction's claimable balance is not visible yet; retry `escrow list` "
            "rather than creating another escrow",
            ledger=ledger,
        )
    if len(candidates) > 1:
        raise EscrowError(
            "more than one matching claimable balance exists and none is tied to this "
            "transaction; refusing to guess"
        )
    return candidates[0]["id"]


def _balance_from_effects(network: Network, tx_hash: str) -> str | None:
    """Read the balance id a transaction created from its Horizon effects."""
    try:
        effects = (
            Server(network.horizon_url)
            .effects()
            .for_transaction(tx_hash)
            .limit(50)
            .call()["_embedded"]["records"]
        )
    except Exception:  # noqa: BLE001 - effects are an optimisation, not the only route
        return None
    for effect in effects:
        if effect.get("type") == "claimable_balance_created" and effect.get("balance_id"):
            return str(effect["balance_id"])
    return None


def claim_escrow(
    network: Network,
    claimant: Keypair,
    balance_id: str,
    *,
    store: ReceiptStore | None = None,
) -> Submitted:
    submitted = submit(network, claimant, [ClaimClaimableBalance(balance_id)])
    if store is not None:
        store.add(
            Receipt.of(
                network,
                "escrow_claim",
                submitted.hash,
                ledger=submitted.ledger,
                summary=f"claimed {balance_id[:12]}…",
                detail={"balance_id": balance_id, "claimant": claimant.public_key},
            )
        )
    return submitted


def reclaim_escrow(
    network: Network,
    sender: Keypair,
    balance_id: str,
    *,
    store: ReceiptStore | None = None,
) -> Submitted:
    """Sender takes the funds back after ``refund_at`` (fails before it, by design)."""
    submitted = submit(network, sender, [ClaimClaimableBalance(balance_id)])
    if store is not None:
        store.add(
            Receipt.of(
                network,
                "escrow_reclaim",
                submitted.hash,
                ledger=submitted.ledger,
                summary=f"reclaimed {balance_id[:12]}…",
                detail={"balance_id": balance_id, "sender": sender.public_key},
            )
        )
    return submitted


def list_claimable(network: Network, claimant: str) -> list[dict]:
    """Claimable balances a key can claim right now, newest first."""
    server = Server(network.horizon_url)
    records = server.claimable_balances().for_claimant(claimant).limit(50).call()
    result = []
    for record in records["_embedded"]["records"]:
        result.append(
            {
                "id": record["id"],
                "amount": record["amount"],
                "asset": _asset_label(record["asset"]),
                "sponsor": record.get("sponsor"),
                "last_modified_ledger": record.get("last_modified_ledger"),
                "claimants": [
                    {
                        "destination": claimant_entry["destination"],
                        "predicate": claimant_entry["predicate"].get("__type__")
                        or claimant_entry["predicate"].get(
                            "abs_before"
                        ),
                    }
                    for claimant_entry in record["claimants"]
                ],
            }
        )
    return sorted(result, key=lambda item: item.get("last_modified_ledger") or 0, reverse=True)


def _asset_label(raw: str) -> str:
    """Horizon writes ``native`` or ``CODE:ISSUER`` for claimable balances."""
    if raw == "native":
        return "XLM"
    parts = raw.split(":")
    return f"{parts[0]}:{parts[1]}" if len(parts) >= 2 else raw


def seconds_from_now(seconds: int) -> int:
    return int(time.time()) + int(seconds)
