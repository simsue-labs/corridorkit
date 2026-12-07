"""The corridor itself: bootstrap it, drive it, score it.

``Corridor.bootstrap()`` performs the whole setup a remittance builder would
otherwise do by hand — four accounts, an issued local token, trustlines, a
maker quote derived from the oracle, and a path that actually routes — and
stores the result in a state file so every later command (quote, send, escrow,
doctor) runs against the same corridor instead of rebuilding it.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from stellar_sdk import Keypair

from .accounts import create_role, ensure_trustline, keypair_of, xlm_balance
from .assets import CorridorAsset, to_amount
from .chain import balances, latest_ledger_time
from .config import Network, get_network
from .errors import CorridorKitError, MarketError
from .escrow import Escrow, claim_escrow, create_escrow, list_claimable, reclaim_escrow
from .market import MarketMaker, best_path, best_receive_path, issue, open_offers, price_from_oracle
from .oracle import ReflectorOracle
from .payments import send_strict_receive, send_strict_send
from .quote import Quote, quote_corridor
from .receipts import DEFAULT_PATH, Receipt, ReceiptStore

STATE_VERSION = 3
DEFAULT_STATE_PATH = ".corridorkit/state.json"


@dataclass
class CorridorState:
    network: str
    asset: dict
    accounts: dict[str, dict]
    market: dict = field(default_factory=dict)
    receipts_path: str = DEFAULT_PATH
    created_at: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    version: int = STATE_VERSION
    #: ``accounts`` while a bootstrap is mid-flight, ``ready`` once it routed.
    stage: str = "ready"

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "stage": self.stage,
            "network": self.network,
            "created_at": self.created_at,
            "asset": self.asset,
            "accounts": self.accounts,
            "market": self.market,
            "receipts_path": self.receipts_path,
        }

    @classmethod
    def from_dict(cls, data: dict) -> CorridorState:
        return cls(
            network=data["network"],
            asset=data["asset"],
            accounts=data["accounts"],
            market=data.get("market", {}),
            receipts_path=data.get("receipts_path", DEFAULT_PATH),
            created_at=data.get("created_at", ""),
            version=data.get("version", STATE_VERSION),
            stage=data.get("stage", "ready"),
        )

    def save(self, path: str | os.PathLike = DEFAULT_STATE_PATH) -> Path:
        """Write the state atomically, secret-key permissions from the first byte."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".tmp")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(self.to_dict(), indent=2))
        temporary.replace(target)
        target.chmod(0o600)  # the file holds testnet secret keys
        return target

    @classmethod
    def load(cls, path: str | os.PathLike = DEFAULT_STATE_PATH) -> CorridorState:
        try:
            return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
        except FileNotFoundError as exc:
            raise CorridorKitError(f"no corridor state at {path}; run `corridorkit bootstrap` first") from exc
        except json.JSONDecodeError as exc:
            raise CorridorKitError(
                f"corridor state at {path} is not valid JSON; re-run `corridorkit bootstrap --force`"
            ) from exc


class Corridor:
    """A live corridor: accounts, token, market, oracle and receipt store."""

    def __init__(self, state: CorridorState, network: Network | None = None) -> None:
        self.state = state
        self.network = network or get_network(state.network)
        self.asset = CorridorAsset.from_dict(state.asset)
        self.store = ReceiptStore(state.receipts_path)

    # -- construction ---------------------------------------------------

    @classmethod
    def bootstrap(
        cls,
        *,
        network: Network,
        code: str = "tBRL",
        peg: str = "BRL",
        spread_bps: int = 150,
        liquidity: str = "300000",
        state_path: str | os.PathLike = DEFAULT_STATE_PATH,
        receipts_path: str | os.PathLike = DEFAULT_PATH,
        quiet: bool = False,
        force: bool = False,
    ) -> Corridor:
        """Build a working corridor end to end and write its state file.

        The state file is written as soon as the accounts exist and rewritten at
        the end, so a failure halfway (an oracle hiccup, a slow ledger) cannot
        strand funded accounts whose secret keys were only in memory. A rerun
        replaces the file only with ``force``; the old testnet accounts stay on
        chain either way.
        """
        if Path(state_path).exists() and not force:
            raise CorridorKitError(
                f"a corridor already exists at {state_path}; pass --force to replace "
                "its state file (the old testnet accounts stay on chain)"
            )
        say = (lambda *_: None) if quiet else print
        store = ReceiptStore(receipts_path)

        say("① funding four accounts from Friendbot…")
        roles = {}
        for role in ("issuer", "maker", "sender", "recipient"):
            roles[role] = create_role(network, role)
            say(f"   {role:<9} {roles[role]['public_key']}")

        asset = CorridorAsset(code=code, issuer=roles["issuer"]["public_key"], peg=peg, feed="fx")
        state = CorridorState(
            network=network.name,
            asset=asset.to_dict(),
            accounts=roles,
            receipts_path=str(receipts_path),
            stage="accounts",
        )
        state.save(state_path)  # the keys are on disk before anything else can fail
        maker_kp = keypair_of(roles["maker"])
        sender_kp = keypair_of(roles["sender"])
        recipient_kp = keypair_of(roles["recipient"])

        say(f"② opening trustlines for {asset}…")
        maker = MarketMaker(network, maker_kp)
        trust_hashes = {
            "maker": maker.trust(asset),
            "sender": ensure_trustline(network, sender_kp, asset.to_sdk()),
            "recipient": ensure_trustline(network, recipient_kp, asset.to_sdk()),
        }

        say(f"③ issuing {liquidity} {asset} to the maker…")
        issued = issue(network, keypair_of(roles["issuer"]), asset, {maker_kp.public_key: liquidity})
        _wait_for_token_balance(network, maker_kp.public_key, asset, Decimal(liquidity))

        say("④ pricing the maker quote from the Reflector oracle…")
        oracle = ReflectorOracle(network, sender_kp.public_key)
        price, fiat_price, xlm_price = price_from_oracle(
            oracle, asset, CorridorAsset(code="XLM", peg="XLM", feed="cex"), spread_bps=spread_bps
        )

        say(f"⑤ placing maker offer: {liquidity} {asset} at {price:.6f} XLM…")
        offer = maker.place_offer(asset, CorridorAsset(code="XLM", peg="XLM", feed="cex"), liquidity, price)

        say("⑥ waiting until the corridor routes…")
        path_quote = _wait_for_path(network, CorridorAsset(code="XLM", peg="XLM", feed="cex"), "10", asset)

        state.market = {
            "liquidity": liquidity,
            "price_xlm_per_asset": str(price),
            "spread_bps": spread_bps,
            "offer_tx": offer.hash,
            "path_rate": str(path_quote.rate) if path_quote else None,
            "oracle": {
                "fixture": fiat_price.to_dict(),
                "xlm": xlm_price.to_dict(),
            },
        }
        state.stage = "ready"
        state.save(state_path)

        for kind, tx_hash in (("bootstrap_trustline", h) for h in trust_hashes.values() if h):
            store.add(Receipt.of(network, kind, tx_hash, summary="trustline opened"))
        for submitted in issued:
            store.add(
                Receipt.of(
                    network,
                    "issue",
                    submitted.hash,
                    ledger=submitted.ledger,
                    summary=f"issued {liquidity} {asset} to the maker",
                    detail={"destination": maker_kp.public_key, "amount": liquidity},
                )
            )
        store.add(
            Receipt.of(
                network,
                "maker_offer",
                offer.hash,
                ledger=offer.ledger,
                summary=f"{liquidity} {asset} quoted at {price:.6f} XLM "
                f"({spread_bps} bps off the oracle mid)",
                detail={
                    "price_xlm_per_asset": str(price),
                    "spread_bps": spread_bps,
                    "oracle_fixture_usd": str(fiat_price.value),
                    "oracle_xlm_usd": str(xlm_price.value),
                },
            )
        )
        say(f"✓ corridor ready — state at {state_path}")
        return cls(state, network)

    @classmethod
    def load(cls, path: str | os.PathLike = DEFAULT_STATE_PATH, network: Network | None = None) -> Corridor:
        return cls(CorridorState.load(path), network)

    # -- roles ----------------------------------------------------------

    def keypair(self, role: str) -> Keypair:
        try:
            return keypair_of(self.state.accounts[role])
        except KeyError as exc:
            raise CorridorKitError(f"corridor has no role {role!r}") from exc

    def public(self, role: str) -> str:
        return self.state.accounts[role]["public_key"]

    @property
    def xlm(self) -> CorridorAsset:
        return CorridorAsset(code="XLM", peg="XLM", feed="cex")

    # -- operations -----------------------------------------------------

    def oracle(self) -> ReflectorOracle:
        return ReflectorOracle(self.network, self.public("sender"))

    def ledger_time(self) -> int:
        """Newest ledger close time, the clock escrow predicates are judged on."""
        return latest_ledger_time(self.network)

    def quote(self, amount: str | Decimal, *, use_oracle: bool = True) -> Quote:
        return quote_corridor(
            self.network,
            self.xlm,
            amount,
            self.asset,
            oracle=self.oracle() if use_oracle else None,
        )

    def send(
        self,
        amount: str | Decimal,
        *,
        memo: str | None = None,
        dest_min: str | Decimal | None = None,
    ) -> dict:
        """Pay ``amount``; with ``dest_min`` the quoted minimum is enforced on chain.

        Passing the ``dest_min`` printed by an earlier ``quote`` is what makes a
        moved book fail the payment instead of quietly paying the recipient less:
        the transaction carries the number the sender saw, not a fresh one.
        """
        quote = self.quote(amount)
        minimum = to_amount(dest_min) if dest_min is not None else quote.dest_min
        submitted = send_strict_send(
            self.network,
            self.keypair("sender"),
            self.public("recipient"),
            self.xlm,
            quote.send_amount,
            self.asset,
            minimum,
            quote.path,
            memo=memo,
            store=self.store,
        )
        return {
            "quote": quote.to_dict(),
            "dest_min": str(minimum),
            "pinned": dest_min is not None,
            "tx_hash": submitted.hash,
            "ledger": submitted.ledger,
            "explorer": self.network.tx_url(submitted.hash),
            "recipient_balance": self.balance("recipient", self.asset),
        }

    def acquire_token(self, amount: str | Decimal, *, attempts: int = 3) -> list[dict]:
        """Buy the corridor token with XLM through the corridor, to self.

        A claimable balance can only lock an asset its creator already holds, so
        an escrow in tBRL starts with a swap: the same path payment a remitter
        makes, sent to the sender's own account. Every swap is receipted.
        """
        target = to_amount(amount)
        swaps: list[dict] = []
        for _ in range(attempts):
            held = Decimal(self.balance("sender", self.asset))
            if held >= target:
                return swaps
            deficit = (target - held).quantize(Decimal("0.0000001"))
            route = best_receive_path(self.network, self.xlm, self.asset, deficit)
            if route is None:
                raise CorridorKitError(
                    f"no path can deliver {deficit} {self.asset}; the book may be empty"
                )
            # a little headroom so the next ledger's price cannot fail the swap
            send_max = (route.source_amount * Decimal("1.02")).quantize(Decimal("0.0000001"))
            submitted = send_strict_receive(
                self.network,
                self.keypair("sender"),
                self.public("sender"),
                self.xlm,
                send_max,
                self.asset,
                deficit,
                route.path,
                memo="acquire",
                store=self.store,
            )
            swaps.append(
                {
                    "tx_hash": submitted.hash,
                    "dest_amount": str(deficit),
                    "send_max": str(send_max),
                    "explorer": self.network.tx_url(submitted.hash),
                }
            )
        held = Decimal(self.balance("sender", self.asset))
        if held < target:
            raise CorridorKitError(
                f"sender still holds {held} {self.asset} after {attempts} swaps, "
                f"needed {target}"
            )
        return swaps

    def escrow(
        self,
        amount: str | Decimal,
        *,
        deadline_seconds: int | None = 3600,
        release_at: int | None = None,
        memo: str | None = None,
        fund: bool = True,
    ) -> Escrow:
        if deadline_seconds is not None and deadline_seconds < 0:
            raise CorridorKitError("deadline_seconds cannot be negative; use 0 for no refund window")
        if release_at is not None and release_at <= int(time.time()) - 60:
            raise CorridorKitError("release_at must be in the future")
        if fund:
            self.acquire_token(amount)
        # Predicates are ledger time, so the deadline is anchored to the newest
        # ledger's close time rather than this machine's clock.
        refund_at = latest_ledger_time(self.network) + deadline_seconds if deadline_seconds else None
        return create_escrow(
            self.network,
            self.keypair("sender"),
            self.asset,
            amount,
            self.public("recipient"),
            release_at=release_at,
            refund_at=refund_at,
            memo=memo,
            store=self.store,
        )

    def claim(self, balance_id: str) -> dict:
        submitted = claim_escrow(self.network, self.keypair("recipient"), balance_id, store=self.store)
        return {"tx_hash": submitted.hash, "explorer": self.network.tx_url(submitted.hash)}

    def reclaim(self, balance_id: str) -> dict:
        submitted = reclaim_escrow(self.network, self.keypair("sender"), balance_id, store=self.store)
        return {"tx_hash": submitted.hash, "explorer": self.network.tx_url(submitted.hash)}

    def claimable(self) -> list[dict]:
        return list_claimable(self.network, self.public("recipient"))

    def balance(self, role: str, asset: CorridorAsset | None = None) -> str:
        key = str(asset or self.asset)
        return balances(self.network, self.public(role)).get(key, "0")

    # -- assessment -----------------------------------------------------

    def doctor(self, *, max_spread_bps: int = 400, max_oracle_age_s: int = 900) -> dict:
        """Score the corridor: does it route, price honestly, and settle?"""
        checks: list[dict] = []
        oracle = self.oracle()

        available, detail = oracle.is_available()
        checks.append({"name": "oracle_rpc", "ok": available, "detail": detail})

        quote = None
        try:
            quote = self.quote("50")
            checks.append(
                {
                    "name": "path_routes",
                    "ok": True,
                    "detail": f"50 XLM → {quote.dest_amount} {self.asset} at {quote.rate:.6f}",
                }
            )
        except CorridorKitError as exc:
            checks.append({"name": "path_routes", "ok": False, "detail": exc.message})

        if quote and quote.cost_bps is not None:
            ok = abs(quote.cost_bps) <= max_spread_bps
            checks.append(
                {
                    "name": "pricing_within_tolerance",
                    "ok": ok,
                    "detail": f"{quote.cost_bps} bps vs oracle mid (limit {max_spread_bps})",
                }
            )
            if quote.oracle:
                for symbol, price in quote.oracle.items():
                    age = price.get("age_seconds", 0)
                    checks.append(
                        {
                            "name": f"oracle_fresh_{symbol}",
                            "ok": age <= max_oracle_age_s,
                            "detail": f"{age}s old ({price.get('feed')} feed)",
                        }
                    )

        offers = open_offers(self.network, self.asset, self.xlm)
        depth = sum(Decimal(offer["amount"]) for offer in offers)
        checks.append(
            {
                "name": "market_depth",
                "ok": bool(offers),
                "detail": f"{len(offers)} offer(s), {depth} {self.asset} resting",
            }
        )

        try:
            balance = Decimal(self.balance("recipient", self.asset))
            checks.append(
                {
                    "name": "recipient_holds_token",
                    "ok": balance > 0,
                    "detail": (
                        f"{balance} {self.asset} (a received value, not a seeded one)"
                        if balance > 0
                        else f"0 {self.asset}: nothing has reached the recipient yet "
                        "— run `send` or claim a balance"
                    ),
                }
            )
        except Exception as exc:  # noqa: BLE001
            checks.append({"name": "recipient_holds_token", "ok": False, "detail": str(exc)})

        xlm_left = xlm_balance(self.network, self.public("sender"))
        checks.append(
            {
                "name": "sender_funded",
                "ok": xlm_left > 2,
                "detail": f"{xlm_left:.2f} XLM left",
            }
        )

        return {
            "corridor": f"XLM → {self.asset}",
            "network": self.network.name,
            "ok": all(check["ok"] for check in checks),
            "checks": checks,
            "quote": quote.to_dict() if quote else None,
        }


def _wait_for_token_balance(network: Network, public_key: str, asset: CorridorAsset, amount: Decimal, *, tries: int = 10) -> None:
    """Horizon can trail the ledger by a moment; do not offer what we cannot see yet."""
    for _ in range(tries):
        current = balances(network, public_key).get(str(asset), "0")
        if Decimal(current) >= amount:
            return
        time.sleep(1)
    raise MarketError(f"{public_key} does not show {amount} {asset} after issuing")


def _wait_for_path(network: Network, source: CorridorAsset, amount: str, destination: CorridorAsset, *, tries: int = 8):
    last = None
    for _ in range(tries):
        last = best_path(network, source, amount, destination)
        if last is not None:
            return last
        time.sleep(2)
    raise MarketError(
        "the maker offer landed but Horizon still reports no path; "
        "the book may need another ledger to settle"
    )


def short(public_key: str) -> str:
    return f"{public_key[:4]}…{public_key[-4:]}"


__all__ = ["Corridor", "CorridorState", "DEFAULT_STATE_PATH", "short"]
