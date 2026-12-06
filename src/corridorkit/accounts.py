"""Account lifecycle on a corridor: fund, trust, check.

Testnet accounts come from Friendbot for free; that is what makes a corridor
reproducible — anyone can rebuild the same four roles in about ten seconds.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from stellar_sdk import Asset, Keypair
from stellar_sdk.operation import ChangeTrust

from .chain import balance_of, balances, has_trustline, submit
from .config import Network
from .errors import AccountError, NetworkError

USER_AGENT = "corridorkit/0.1 (+https://github.com/simsue-labs/corridorkit)"


def fund_from_friendbot(network: Network, public_key: str, *, retries: int = 3) -> dict:
    """Ask Friendbot for a funded testnet account and wait until Horizon sees it."""
    if not network.friendbot_url:
        raise AccountError(
            f"{network.name} has no Friendbot; pre-fund the account another way",
            public_key=public_key,
        )
    request = urllib.request.Request(
        f"{network.friendbot_url}/?addr={public_key}",
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                payload = json.load(response)
            _wait_for_account(network, public_key)
            return payload
        except (urllib.error.HTTPError, urllib.error.URLError, OSError) as exc:
            last_error = exc
            time.sleep(2 * (attempt + 1))
    raise NetworkError(f"Friendbot refused {public_key}: {last_error}", stage="friendbot")


def _wait_for_account(network: Network, public_key: str, *, seconds: float = 20) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if balances(network, public_key):
            return
        time.sleep(1)
    raise AccountError(
        "Friendbot funded the account but Horizon does not show it yet",
        public_key=public_key,
    )


def create_role(network: Network, name: str) -> dict:
    """Create and fund a fresh account for one corridor role."""
    keypair = Keypair.random()
    fund_from_friendbot(network, keypair.public_key)
    return {
        "role": name,
        "public_key": keypair.public_key,
        "secret": keypair.secret,
        "funded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def keypair_of(account: dict) -> Keypair:
    try:
        return Keypair.from_secret(account["secret"])
    except (KeyError, ValueError) as exc:
        raise AccountError("corridor state is missing a usable secret key") from exc


def ensure_trustline(
    network: Network,
    keypair: Keypair,
    asset: Asset,
    *,
    limit: str = "1000000000",
) -> str | None:
    """Add a trustline if the account does not have one yet; returns the tx hash."""
    if asset.is_native() or has_trustline(network, keypair.public_key, asset):
        return None
    return submit(network, keypair, [ChangeTrust(asset, limit)]).hash


def xlm_balance(network: Network, public_key: str) -> float:
    return float(balance_of(network, public_key, Asset.native()))
