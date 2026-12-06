"""Assets on a corridor.

A corridor has two ends: what the sender spends (usually XLM) and what the
recipient receives (usually a local-currency token issued by an anchor). A
:class:`CorridorAsset` keeps, next to the on-chain asset, the two facts the
pricing layer needs: which real-world currency the token is pegged to, and
which Reflector feed can quote it.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from stellar_sdk import Asset

from .errors import CorridorKitError

#: Stellar stores amounts with 7 decimal places.
STROOP_PRECISION = Decimal("0.0000001")


class AmountError(CorridorKitError):
    code = "amount_error"


def to_amount(value: str | float | Decimal) -> Decimal:
    """Parse a human amount into a Stellar-precise Decimal.

    Rejects zero, negatives and anything finer than one stroop instead of
    silently rounding it, because a rounded amount on a payment is a wrong
    amount.
    """
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise AmountError(f"{value!r} is not a number") from exc
    if amount <= 0:
        raise AmountError(f"amount must be positive, got {value!r}")
    if amount != amount.quantize(STROOP_PRECISION):
        raise AmountError(
            f"amount {value!r} has more than 7 decimal places; "
            "Stellar amounts are stroop-precise"
        )
    return amount


@dataclass(frozen=True)
class CorridorAsset:
    """One end of a corridor: an issued asset, or native XLM."""

    code: str
    issuer: str | None = None
    #: Real-world currency this token tracks, e.g. ``BRL`` for a ``tBRL`` test token.
    peg: str | None = None
    #: Reflector feed that quotes the peg: ``fx`` for fiat, ``cex`` for crypto majors.
    feed: str = "fx"

    def __post_init__(self) -> None:
        if not self.code:
            raise CorridorKitError("asset code cannot be empty")
        if self.issuer is None and self.code.upper() != "XLM":
            raise CorridorKitError(
                f"{self.code!r} needs an issuer; native XLM is the only issuer-less asset"
            )

    @property
    def is_native(self) -> bool:
        return self.issuer is None

    @property
    def symbol(self) -> str:
        """Symbol to ask the oracle about: the peg, or the code itself."""
        return (self.peg or self.code).upper()

    def to_sdk(self) -> Asset:
        return Asset.native() if self.is_native else Asset(self.code, self.issuer)

    def __str__(self) -> str:
        return self.code.upper() if self.is_native else f"{self.code}:{self.issuer}"

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "issuer": self.issuer,
            "peg": self.peg,
            "feed": self.feed,
            "is_native": self.is_native,
        }

    @classmethod
    def parse(
        cls,
        text: str,
        *,
        peg: str | None = None,
        feed: str = "fx",
    ) -> CorridorAsset:
        """Parse ``XLM`` or ``CODE:ISSUER``."""
        text = text.strip()
        if text.upper() == "XLM":
            return cls(code="XLM", issuer=None, peg=peg or "XLM", feed="cex")
        if ":" not in text:
            raise CorridorKitError(
                f"{text!r} is not an asset; use XLM or CODE:ISSUER"
            )
        code, issuer = text.split(":", 1)
        if len(code) > 12:
            raise CorridorKitError(f"asset code {code!r} is longer than 12 characters")
        return cls(code=code, issuer=issuer or None, peg=peg, feed=feed)

    @classmethod
    def from_dict(cls, data: dict) -> CorridorAsset:
        return cls(
            code=data["code"],
            issuer=data.get("issuer"),
            peg=data.get("peg"),
            feed=data.get("feed", "fx"),
        )
