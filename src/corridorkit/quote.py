"""Pricing a corridor: what the recipient gets, and what the corridor costs.

A raw path-payment quote says "50 XLM buys 33.2 tBRL". That is not a number a
remittance builder can judge. CorridorKit converts both ends into the feed's
base (USD) with Reflector, so the quote also says "this costs 154 bps against
the mid-market rate" — the number an anchor's FX margin, the DEX spread and the
network fee all end up in.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from stellar_sdk import Server

from .assets import CorridorAsset, to_amount
from .config import Network
from .errors import OracleError, QuoteError
from .market import PathQuote, best_path

STROOPS_PER_XLM = Decimal(10_000_000)


@dataclass(frozen=True)
class Quote:
    """A strict-send quote with its USD basis and all-in corridor cost."""

    source: CorridorAsset
    destination: CorridorAsset
    send_amount: Decimal
    dest_amount: Decimal
    rate: Decimal
    path: list[CorridorAsset]
    mid_rate: Decimal | None = None
    cost_bps: int | None = None
    send_usd: Decimal | None = None
    dest_usd: Decimal | None = None
    network_fee_xlm: Decimal | None = None
    oracle: dict | None = None
    note: str | None = None

    @property
    def dest_min(self) -> Decimal:
        """Destination minimum for the payment: 0.5% slippage protection."""
        return (self.dest_amount * Decimal("0.995")).quantize(Decimal("0.0000001"))

    def to_dict(self) -> dict:
        return {
            "source": str(self.source),
            "destination": str(self.destination),
            "send_amount": str(self.send_amount),
            "dest_amount": str(self.dest_amount),
            "dest_min": str(self.dest_min),
            "rate": str(self.rate),
            "mid_rate": None if self.mid_rate is None else str(self.mid_rate),
            "cost_bps": self.cost_bps,
            "send_usd": None if self.send_usd is None else str(self.send_usd),
            "dest_usd": None if self.dest_usd is None else str(self.dest_usd),
            "network_fee_xlm": (
                None if self.network_fee_xlm is None else str(self.network_fee_xlm)
            ),
            "path": [str(asset) for asset in self.path],
            "oracle": self.oracle or {},
            "note": self.note,
        }


def network_fee(network: Network, operations: int = 1) -> Decimal:
    """The network's current base fee for a typical transaction."""
    try:
        server = Server(network.horizon_url)
        stats = server.fee_stats().call()
        stroops = Decimal(stats["last_ledger_base_fee"]) * operations
    except Exception:  # noqa: BLE001 - a missing stat must not break a quote
        stroops = Decimal(100) * operations
    return stroops / STROOPS_PER_XLM


def corridor_cost_bps(
    send_amount: str | Decimal,
    dest_amount: str | Decimal,
    mid_rate: Decimal,
    fee_xlm: str | Decimal | None = None,
) -> int:
    """All-in corridor cost in bps against the mid rate, network fee included.

    ``mid_rate`` is destination units per source unit (tBRL per XLM), the same
    orientation as a path quote's rate. The fair send for ``dest_amount`` is
    ``dest_amount / mid_rate``; anything the sender pays above that — the maker
    margin, the DEX price and the network fee — is the corridor's cost. 150 bps
    is 1.5% worse than mid.
    """
    if mid_rate <= 0:
        raise QuoteError("cannot price a corridor whose mid value is zero")
    fair_send = Decimal(str(dest_amount)) / mid_rate
    paid = Decimal(str(send_amount)) + Decimal(str(fee_xlm or 0))
    return int(((paid / fair_send) - 1) * Decimal(10_000))


def quote_corridor(
    network: Network,
    source: CorridorAsset,
    send_amount: str | Decimal,
    destination: CorridorAsset,
    *,
    oracle=None,
    max_age_s: int = 900,
) -> Quote:
    """Quote ``send_amount`` of ``source`` into ``destination`` on the DEX."""
    amount = to_amount(send_amount)
    path_quote: PathQuote | None = best_path(network, source, amount, destination)
    if path_quote is None:
        raise QuoteError(
            f"no path from {source} to {destination}: the corridor has no market "
            "(seed one with `corridorkit bootstrap` or the maker's offers)",
            source=str(source),
            destination=str(destination),
        )

    quote = Quote(
        source=source,
        destination=destination,
        send_amount=amount,
        dest_amount=path_quote.destination_amount,
        rate=path_quote.rate,
        path=path_quote.path,
        network_fee_xlm=network_fee(network),
    )
    if oracle is None:
        return quote

    try:
        source_price = oracle.price(source.symbol, feed=source.feed, max_age_s=max_age_s)
        dest_price = oracle.price(destination.symbol, feed=destination.feed, max_age_s=max_age_s)
    except OracleError as exc:
        return _replace_note(quote, f"no USD basis: {exc.message}")

    if source_price.value <= 0 or dest_price.value <= 0:
        return _replace_note(
            quote,
            f"no USD basis: oracle returned a non-positive price "
            f"({source.symbol} {source_price.value}, {destination.symbol} {dest_price.value})",
        )

    mid_rate = source_price.value / dest_price.value
    send_usd = amount * source_price.value
    dest_usd = path_quote.destination_amount * dest_price.value
    # cost_bps: how much worse the sender's all-in cost is than the mid rate,
    # including the network fee (0.00001 XLM on a 50 XLM quote is 0.002 bps).
    cost_bps = corridor_cost_bps(
        amount, path_quote.destination_amount, mid_rate, fee_xlm=quote.network_fee_xlm
    )
    return Quote(
        **{
            **quote.__dict__,
            "mid_rate": mid_rate,
            "cost_bps": cost_bps,
            "send_usd": send_usd.quantize(Decimal("0.000001")),
            "dest_usd": dest_usd.quantize(Decimal("0.000001")),
            "oracle": {
                source.symbol: source_price.to_dict(),
                destination.symbol: dest_price.to_dict(),
            },
        }
    )


def _replace_note(quote: Quote, note: str) -> Quote:
    return Quote(**{**quote.__dict__, "note": note})
