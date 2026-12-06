"""Receipts: the evidence a corridor actually ran.

Every state-changing step CorridorKit takes is appended as one JSON line:
what it did, the transaction hash, the ledger it landed in, and the numbers
that came back. A receipt file is what you hand a judge, a partner or an
auditor when the question is "did this really happen on chain?".
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from pathlib import Path

from .config import Network

DEFAULT_PATH = ".corridorkit/receipts.jsonl"


_JSON_SAFE = (str, int, float, bool, type(None))


@dataclass
class Receipt:
    kind: str
    tx_hash: str
    network: str
    at: str
    ledger: int | None = None
    summary: str = ""
    detail: dict = field(default_factory=dict)
    explorer: str | None = None

    @classmethod
    def of(cls, network: Network, kind: str, tx_hash: str, **kwargs) -> Receipt:
        ledger = kwargs.pop("ledger", None)
        summary = kwargs.pop("summary", "")
        detail = kwargs.pop("detail", {})
        return cls(
            kind=kind,
            tx_hash=tx_hash,
            network=network.name,
            at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            ledger=ledger,
            summary=summary,
            detail=_jsonable(detail),
            explorer=network.tx_url(tx_hash),
        )

    def to_dict(self) -> dict:
        return asdict(self)


def _jsonable(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, _JSON_SAFE):
        return value
    return str(value)


class ReceiptStore:
    """Append-only JSONL store; one corridor run writes one file."""

    def __init__(self, path: str | os.PathLike = DEFAULT_PATH) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def add(self, receipt: Receipt) -> Receipt:
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(_jsonable(receipt.to_dict()), ensure_ascii=False) + "\n")
        return receipt

    def all(self) -> list[dict]:
        if not self.path.exists():
            return []
        with self.path.open("r", encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def by_kind(self, kind: str) -> list[dict]:
        return [item for item in self.all() if item["kind"] == kind]

    def summary(self) -> dict:
        receipts = self.all()
        kinds: dict[str, int] = {}
        for item in receipts:
            kinds[item["kind"]] = kinds.get(item["kind"], 0) + 1
        return {"path": str(self.path), "total": len(receipts), "kinds": kinds}
