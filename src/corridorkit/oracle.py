"""Reflector SEP-40 oracle access from Python, without a contract SDK.

CorridorKit reads the Reflector price feeds the same way a Soroban contract
would: it builds ``lastprice(Asset::Other("BRL"))`` as a host function call and
asks Soroban RPC to *simulate* it. Simulations are free, need no signature and
change no ledger state, so a quote costs nothing and cannot move funds.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from decimal import Decimal

from stellar_sdk import Keypair, Server, SorobanServer, TransactionBuilder, scval, xdr

from .config import Network
from .errors import OracleError, StalePriceError

DEFAULT_MAX_AGE_S = 900  # feeds publish every 5 minutes; two missed pulses is a warning


@dataclass(frozen=True)
class Price:
    """One oracle reading: the value of 1 unit of ``symbol`` in the feed's base."""

    symbol: str
    value: Decimal
    timestamp: int
    decimals: int
    feed: str
    base: str = "USD"

    def age_seconds(self, now: int | None = None) -> int:
        return max(0, (now if now is not None else int(time.time())) - self.timestamp)

    def is_stale(self, max_age_s: int = DEFAULT_MAX_AGE_S, now: int | None = None) -> bool:
        return self.age_seconds(now) > max_age_s

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "value": str(self.value),
            "timestamp": self.timestamp,
            "age_seconds": self.age_seconds(),
            "decimals": self.decimals,
            "feed": self.feed,
            "base": self.base,
        }


def parse_price_data(native: dict | None, *, decimals: int, symbol: str, feed: str) -> Price | None:
    """Turn a decoded ``Option<PriceData>`` into a :class:`Price`.

    ``None`` means the feed does not quote this symbol — an honest answer that a
    corridor must handle rather than a zero price.
    """
    if native is None:
        return None
    try:
        raw = int(native["price"])
        timestamp = int(native["timestamp"])
    except (KeyError, TypeError, ValueError) as exc:
        raise OracleError(f"unexpected price payload for {symbol}: {native!r}") from exc
    return Price(
        symbol=symbol,
        value=Decimal(raw) / (Decimal(10) ** decimals),
        timestamp=timestamp,
        decimals=decimals,
        feed=feed,
    )


class ReflectorOracle:
    """Read-only client for one network's Reflector feeds."""

    def __init__(
        self,
        network: Network,
        source_public_key: str,
        *,
        cache_seconds: int = 30,
    ) -> None:
        self.network = network
        self.source_public_key = source_public_key
        self.cache_seconds = cache_seconds
        self._soroban = SorobanServer(network.rpc_url)
        self._horizon = Server(network.horizon_url)
        self._decimals: dict[str, int] = {}
        self._cache: dict[tuple[str, str], tuple[float, Price | None]] = {}
        self._account = None

    # -- public API -----------------------------------------------------

    def price(
        self,
        symbol: str,
        *,
        feed: str = "fx",
        max_age_s: int = DEFAULT_MAX_AGE_S,
        required: bool = True,
    ) -> Price | None:
        """Latest price for ``symbol`` on ``feed``.

        Raises :class:`StalePriceError` when the reading is older than
        ``max_age_s`` and :class:`OracleError` when the feed does not quote the
        symbol (unless ``required`` is false).
        """
        quote = self._cached(symbol, feed)
        if quote is None:
            if required:
                raise OracleError(
                    f"Reflector feed {feed!r} does not quote {symbol!r}",
                    symbol=symbol,
                    feed=feed,
                )
            return None
        if quote.is_stale(max_age_s):
            if required:
                raise StalePriceError(
                    f"{symbol} price from feed {feed!r} is {quote.age_seconds()}s old "
                    f"(limit {max_age_s}s)",
                    symbol=symbol,
                    age_seconds=quote.age_seconds(),
                )
        return quote

    def decimals(self, feed: str = "fx") -> int:
        if feed not in self._decimals:
            value = self._simulate(feed, "decimals", [])
            if not isinstance(value, int):
                raise OracleError(f"could not read decimals for feed {feed!r}: {value!r}")
            self._decimals[feed] = value
        return self._decimals[feed]

    def assets(self, feed: str = "fx") -> list[str]:
        """Symbols the feed quotes, as read from the contract."""
        value = self._simulate(feed, "assets", [])
        symbols: list[str] = []
        for item in value or []:
            if isinstance(item, list) and len(item) == 2 and item[0] == "Other":
                symbols.append(str(item[1]))
        return sorted(symbols)

    def is_available(self) -> tuple[bool, str]:
        """Cheap health probe used by ``corridorkit doctor``."""
        try:
            self.decimals("cex")
            return True, "reachable"
        except Exception as exc:  # noqa: BLE001 - health probes report, not raise
            return False, f"{type(exc).__name__}: {exc}"

    # -- internals ------------------------------------------------------

    def _cached(self, symbol: str, feed: str) -> Price | None:
        key = (feed, symbol.upper())
        now = time.monotonic()
        hit = self._cache.get(key)
        if hit and now - hit[0] < self.cache_seconds:
            return hit[1]
        decimals = self.decimals(feed)
        native = self._simulate(
            feed,
            "lastprice",
            [scval.to_vec([scval.to_symbol("Other"), scval.to_symbol(symbol.upper())])],
        )
        price = parse_price_data(native, decimals=decimals, symbol=symbol.upper(), feed=feed)
        self._cache[key] = (now, price)
        return price

    def _source(self):
        if self._account is None:
            try:
                self._account = self._horizon.load_account(self.source_public_key)
            except Exception as exc:  # noqa: BLE001 - a merged account must read as an oracle error
                raise OracleError(
                    f"cannot load the source account {self.source_public_key[:6]}… to simulate "
                    f"the oracle call: {exc}",
                    stage="source_account",
                ) from exc
        return self._account

    def _simulate(self, feed: str, function: str, parameters: list):
        contract = self.network.feeds.get(feed)
        if contract is None:
            raise OracleError(f"no oracle feed named {feed!r} on {self.network.name}")
        transaction = (
            TransactionBuilder(
                source_account=self._source(),
                base_fee=100,
                network_passphrase=self.network.passphrase,
            )
            .append_invoke_contract_function_op(
                contract_id=contract.contract_id,
                function_name=function,
                parameters=parameters,
            )
            .set_timeout(30)
            .build()
        )
        try:
            response = self._soroban.simulate_transaction(transaction)
        except Exception as exc:  # noqa: BLE001 - RPC failures become oracle errors
            raise OracleError(f"Soroban RPC call failed: {exc}", stage="simulate") from exc
        error = getattr(response, "error", None)
        if error:
            raise OracleError(f"oracle simulation failed: {error}", stage="simulate")
        if not response.results:
            return None
        scval_result = xdr.SCVal.from_xdr(response.results[0].xdr)
        return scval.to_native(scval_result)


def oracle_for(network: Network, keypair_or_public: Keypair | str) -> ReflectorOracle:
    public_key = (
        keypair_or_public.public_key
        if isinstance(keypair_or_public, Keypair)
        else str(keypair_or_public)
    )
    return ReflectorOracle(network, public_key)


__all__ = ["DEFAULT_MAX_AGE_S", "Price", "ReflectorOracle", "oracle_for", "parse_price_data"]
