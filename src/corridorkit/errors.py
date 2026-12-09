"""Errors raised by CorridorKit.

Each error carries the machine-readable ``code`` that the CLI prints, so a
script can branch on the failure without parsing prose.
"""

from __future__ import annotations


class CorridorKitError(Exception):
    """Base class for every CorridorKit failure."""

    code = "corridorkit_error"

    def __init__(self, message: str, **context) -> None:
        super().__init__(message)
        self.message = message
        self.context = context

    def to_dict(self) -> dict:
        return {"error": self.code, "message": self.message, **self.context}


class NetworkError(CorridorKitError):
    code = "network_error"


class AccountError(CorridorKitError):
    code = "account_error"


class MarketError(CorridorKitError):
    code = "market_error"


class QuoteError(CorridorKitError):
    code = "quote_error"


class OracleError(CorridorKitError):
    code = "oracle_error"


class StalePriceError(OracleError):
    code = "stale_price"


class EscrowError(CorridorKitError):
    code = "escrow_error"


class GaianError(CorridorKitError):
    """A Gaian API call that did not do what was asked."""

    code = "gaian_error"


class GaianNotConfigured(GaianError):
    code = "gaian_not_configured"


class GaianAuthError(GaianError):
    """401: the key, the signature or the timestamp was refused."""

    code = "gaian_auth"


class GaianKycError(GaianError):
    """403 USER_NOT_ELIGIBLE: the identity behind this user has not passed KYC."""

    code = "gaian_kyc_required"


class GaianConflictError(GaianError):
    """409: the quote expired or was already consumed, or the order cannot move."""

    code = "gaian_conflict"


class GaianNotFoundError(GaianError):
    code = "gaian_not_found"


class GaianRateLimited(GaianError):
    code = "gaian_rate_limited"
