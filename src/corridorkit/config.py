"""Network configuration.

Every CorridorKit command works against a :class:`Network`, which bundles the
Horizon endpoint, the Friendbot faucet, the Soroban RPC endpoint and the
Reflector SEP-40 oracle feeds that belong to one Stellar network.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from stellar_sdk import Network as SdkNetwork

TESTNET_HORIZON = "https://horizon-testnet.stellar.org"
TESTNET_FRIENDBOT = "https://friendbot.stellar.org"
TESTNET_RPC = "https://soroban-testnet.stellar.org"
MAINNET_HORIZON = "https://horizon.stellar.org"
MAINNET_RPC = "https://mainnet.sorobanrpc.com"


@dataclass(frozen=True)
class OracleFeed:
    """A Reflector SEP-40 price feed and the base asset its prices are quoted in."""

    name: str
    contract_id: str
    base: str = "USD"


#: Reflector public oracles, verified on chain (see README "Which Stellar tools").
TESTNET_FEEDS: dict[str, OracleFeed] = {
    "fx": OracleFeed(
        name="fx",
        contract_id="CCSSOHTBL3LEWUCBBEB5NJFC2OKFRC74OWEIJIZLRJBGAAU4VMU5NV4W",
    ),
    "cex": OracleFeed(
        name="cex",
        contract_id="CCYOZJCOPG34LLQQ7N24YXBM7LL62R7ONMZ3G6WZAAYPB5OYKOMJRN63",
    ),
    "dex": OracleFeed(
        name="dex",
        contract_id="CAVLP5DH2GJPZMVO7IJY4CVOD5MWEFTJFVPD2YY2FQXOQHRGHK4D6HLP",
    ),
}

MAINNET_FEEDS: dict[str, OracleFeed] = {
    "fx": OracleFeed(
        name="fx",
        contract_id="CBKGPWGKSKZF52CFHMTRR23TBWTPMRDIYZ4O2P5VS65BMHYH4DXMCJZC",
    ),
    "cex": OracleFeed(
        name="cex",
        contract_id="CAFJZQWSED6YAWZU3GWRTOCNPPCGBN32L7QV43XX5LZLFTK6JLN34DLN",
    ),
    "dex": OracleFeed(
        name="dex",
        contract_id="CALI2BYU2JE6WVRUFYTS6MSBNEHGJ35P4AVCZYF3B6QOE3QKOB2PLE6M",
    ),
}


@dataclass(frozen=True)
class Network:
    """One Stellar network plus everything CorridorKit needs to talk to it."""

    name: str
    passphrase: str
    horizon_url: str
    rpc_url: str
    friendbot_url: str | None = None
    feeds: dict[str, OracleFeed] = field(default_factory=dict)
    explorer: str = "https://stellar.expert/explorer/testnet"

    def tx_url(self, tx_hash: str) -> str:
        return f"{self.explorer}/tx/{tx_hash}"

    def account_url(self, public_key: str) -> str:
        return f"{self.explorer}/account/{public_key}"


TESTNET = Network(
    name="testnet",
    passphrase=SdkNetwork.TESTNET_NETWORK_PASSPHRASE,
    horizon_url=TESTNET_HORIZON,
    rpc_url=TESTNET_RPC,
    friendbot_url=TESTNET_FRIENDBOT,
    feeds=TESTNET_FEEDS,
    explorer="https://stellar.expert/explorer/testnet",
)

MAINNET = Network(
    name="public",
    passphrase=SdkNetwork.PUBLIC_NETWORK_PASSPHRASE,
    horizon_url=MAINNET_HORIZON,
    rpc_url=MAINNET_RPC,
    friendbot_url=None,
    feeds=MAINNET_FEEDS,
    explorer="https://stellar.expert/explorer/public",
)

NETWORKS: dict[str, Network] = {"testnet": TESTNET, "public": MAINNET, "mainnet": MAINNET}


def get_network(name: str) -> Network:
    try:
        return NETWORKS[name]
    except KeyError as exc:  # pragma: no cover - argparse restricts the choices
        raise ValueError(f"unknown network {name!r}; choose from {sorted(NETWORKS)}") from exc
