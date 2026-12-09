"""CorridorKit — a test harness and CLI for Stellar remittance corridors.

Build a working cross-border corridor on Stellar testnet in one command:
fund accounts with Friendbot, issue a local fiat-pegged asset, seed a DEX
market, quote and execute path payments, and settle with time-bound escrows —
with every step priced against the Reflector SEP-40 oracle and recorded as a
receipt you can show a judge, a partner, or an auditor.
"""

from .assets import CorridorAsset
from .config import MAINNET, TESTNET, Network
from .escrow import Escrow, build_predicates, claim_escrow, create_escrow, reclaim_escrow
from .gaian import GaianClient, GaianOrder, GaianQuote, settle_order
from .harness import Corridor, CorridorState
from .oracle import Price, ReflectorOracle
from .quote import Quote, quote_corridor
from .receipts import Receipt, ReceiptStore

__version__ = "0.1.0"

__all__ = [
    "Corridor",
    "CorridorAsset",
    "CorridorState",
    "Escrow",
    "GaianClient",
    "GaianOrder",
    "GaianQuote",
    "MAINNET",
    "Network",
    "Price",
    "Quote",
    "Receipt",
    "ReceiptStore",
    "ReflectorOracle",
    "TESTNET",
    "build_predicates",
    "claim_escrow",
    "create_escrow",
    "quote_corridor",
    "reclaim_escrow",
    "settle_order",
]
