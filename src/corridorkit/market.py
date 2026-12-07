"""Seeding and reading a corridor's DEX market.

A corridor is only as real as its liquidity: without a maker quoting the local
token against XLM, ``strict_send_paths`` finds nothing and a path payment has
nowhere to route. This module issues the corridor token, publishes a maker
price derived from the oracle mid (minus a configurable corridor spread), and
reads back the best path Horizon can find.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from stellar_sdk import Keypair, Server
from stellar_sdk.exceptions import BadResponseError, NotFoundError
from stellar_sdk.exceptions import ConnectionError as HorizonConnectionError
from stellar_sdk.operation import CreatePassiveSellOffer, ManageSellOffer, Payment

from .assets import CorridorAsset
from .chain import Submitted, submit
from .config import Network
from .errors import MarketError, NetworkError
from .oracle import Price


@dataclass(frozen=True)
class PathQuote:
    """One path Horizon returned for a strict-send payment."""

    source_amount: Decimal
    destination_amount: Decimal
    path: list[CorridorAsset]

    @property
    def rate(self) -> Decimal:
        return self.destination_amount / self.source_amount

    def to_dict(self) -> dict:
        return {
            "source_amount": str(self.source_amount),
            "destination_amount": str(self.destination_amount),
            "rate": str(self.rate),
            "path": [str(asset) for asset in self.path],
        }


def maker_price(selling_value: Decimal, buying_value: Decimal, *, spread_bps: int = 0) -> Decimal:
    """Price of ``selling`` in units of ``buying``, moved against the taker.

    ``spread_bps`` is how much worse the recipient's rate is than the mid rate:
    150 bps means the corridor costs 1.5%, the way an anchor's FX margin does.
    """
    if selling_value <= 0 or buying_value <= 0:
        raise MarketError("oracle values must be positive to price a market")
    mid = selling_value / buying_value  # units of buying per unit of selling
    # A costlier corridor means the taker hands over more ``buying`` per unit of
    # ``selling``, so the maker quotes the mid *plus* the margin.
    return mid * (Decimal(1) + Decimal(spread_bps) / Decimal(10_000))


def issue(
    network: Network,
    issuer: Keypair,
    asset: CorridorAsset,
    payments: dict[str, str],
) -> list[Submitted]:
    """Issue the corridor token from its issuer to funded accounts."""
    return [
        submit(network, issuer, [Payment(destination, asset.to_sdk(), amount)])
        for destination, amount in payments.items()
    ]


class MarketMaker:
    """One account that holds the corridor token and quotes it against XLM."""

    def __init__(self, network: Network, keypair: Keypair) -> None:
        self.network = network
        self.keypair = keypair

    def trust(self, asset: CorridorAsset) -> str | None:
        from .accounts import ensure_trustline

        return ensure_trustline(self.network, self.keypair, asset.to_sdk())

    def place_offer(
        self,
        selling: CorridorAsset,
        buying: CorridorAsset,
        amount: str | Decimal,
        price: Decimal,
    ) -> Submitted:
        if price <= 0:
            raise MarketError("offer price must be positive")
        return submit(
            self.network,
            self.keypair,
            [ManageSellOffer(selling.to_sdk(), buying.to_sdk(), str(amount), price)],
        )

    def place_passive_offer(
        self,
        selling: CorridorAsset,
        buying: CorridorAsset,
        amount: str | Decimal,
        price: Decimal,
    ) -> Submitted:
        return submit(
            self.network,
            self.keypair,
            [CreatePassiveSellOffer(selling.to_sdk(), buying.to_sdk(), str(amount), price)],
        )


def price_from_oracle(
    oracle,
    selling: CorridorAsset,
    buying: CorridorAsset,
    *,
    spread_bps: int = 0,
    max_age_s: int = 900,
) -> tuple[Decimal, Price, Price]:
    """Maker price for ``selling`` in ``buying``, taken from Reflector."""
    selling_price = oracle.price(selling.symbol, feed=selling.feed, max_age_s=max_age_s)
    buying_price = oracle.price(buying.symbol, feed=buying.feed, max_age_s=max_age_s)
    return maker_price(selling_price.value, buying_price.value, spread_bps=spread_bps), selling_price, buying_price


def best_path(
    network: Network,
    source: CorridorAsset,
    source_amount: str | Decimal,
    destination: CorridorAsset,
) -> PathQuote | None:
    """Best documented path for a strict-send payment; ``None`` if no market."""
    server = Server(network.horizon_url)
    try:
        records = (
            server.strict_send_paths(
                source.to_sdk(), str(source_amount), [destination.to_sdk()]
            )
            .call()["_embedded"]["records"]
        )
    except (HorizonConnectionError, OSError, BadResponseError, NotFoundError) as exc:
        raise NetworkError(f"Horizon path finding failed for {source} → {destination}: {exc}") from exc
    if not records:
        return None
    record = records[0]
    path = [
        CorridorAsset(code=item["asset_code"], issuer=item["asset_issuer"])
        for item in record["path"]
    ]
    return PathQuote(
        source_amount=Decimal(record["source_amount"]),
        destination_amount=Decimal(record["destination_amount"]),
        path=path,
    )


def best_receive_path(
    network: Network,
    source: CorridorAsset,
    destination: CorridorAsset,
    destination_amount: str | Decimal,
) -> PathQuote | None:
    """Best path that delivers an exact ``destination_amount``."""
    server = Server(network.horizon_url)
    try:
        records = (
            server.strict_receive_paths(
                [source.to_sdk()], destination.to_sdk(), str(destination_amount)
            )
            .call()["_embedded"]["records"]
        )
    except (HorizonConnectionError, OSError, BadResponseError, NotFoundError) as exc:
        raise NetworkError(f"Horizon path finding failed for {source} → {destination}: {exc}") from exc
    if not records:
        return None
    record = records[0]
    path = [
        CorridorAsset(code=item["asset_code"], issuer=item["asset_issuer"])
        for item in record["path"]
    ]
    return PathQuote(
        source_amount=Decimal(record["source_amount"]),
        destination_amount=Decimal(record["destination_amount"]),
        path=path,
    )


def open_offers(
    network: Network,
    selling: CorridorAsset,
    buying: CorridorAsset,
) -> list[dict]:
    """Sell offers currently resting in the corridor's book."""
    server = Server(network.horizon_url)
    try:
        return (
            server.offers()
            .for_selling(selling.to_sdk())
            .for_buying(buying.to_sdk())
            .call()["_embedded"]["records"]
        )
    except (HorizonConnectionError, OSError, BadResponseError, NotFoundError) as exc:
        raise NetworkError(f"Cannot read the offer book: {exc}") from exc
