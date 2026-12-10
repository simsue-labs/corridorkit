# Gaian live check — 2026-12-10

The kit ships an offline `gaian selftest`; this note records a **live** call against Gaian's
own API from the same client, so the integration is verifiable rather than only described.

## What was called

- Client: `corridorkit.gaian.GaianClient` (`src/corridorkit/gaian.py`), signing scheme
  `X-Gaian-Key` / `X-Gaian-Timestamp` / `X-Gaian-Signature`, `X-Request-ID` per call,
  `User-Agent: corridorkit/0.1 (+https://github.com/simsue-labs/corridorkit)`.
- Endpoint: `GET /api/v2/exchange-rate?country=<ISO-3166-1 alpha-2>&settlementCurrency=USDC`
  — the read-only indicative rate, no identity needed.
- Environment: `GAIAN_ENVIRONMENT=production` → `https://api.gaian.network`.
  Credentials: a partner workspace key created in `client-admin.gaian.network → API Keys`
  (label `corridorkit-cli`). The key and secret stay in the operator's vault; nothing is
  committed here.
- CLI: `GAIAN_ENVIRONMENT=production corridorkit gaian rates --country VN --json`

## Result (2026-12-10 20:05–20:06 KST, i.e. 11:05–11:06 UTC)

| country | fiat | settlement | routeId | exchangeRate | capturedAt (UTC) |
|---|---|---|---|---|---|
| VN | VND | USDC | 4 | 25625.0000 | 2026-12-10T11:05:00.493Z |
| PH | PHP | USDC | 7 | 63.6436 | 2026-12-10T11:05:00.569Z |
| BR | BRL | USDC | 5 | 5.6494 | 2026-12-10T11:03:00.611Z |
| ID | IDR | USDC | 5 | 18285.0790 | 2026-12-10T11:03:00.611Z |
| TH | THB | USDC | 5 | 32.5627 | 2026-12-10T11:06:00.642Z |

Raw responses: [`gaian-live-rates.json`](gaian-live-rates.json).

## One thing the live check found

`sandbox.gaian.network` (the client's default `GAIAN_ENVIRONMENT`) answers the same endpoint
with `500 Internal server error` for every country, while `api.gaian.network` returns the
rates above with the same key. So for read-only rate checks the environment must be set to
`production`; the sandbox host is for order creation, which needs a KYC-verified user.
The client keeps `sandbox` as the default on purpose — a production default would be the
wrong way round for a payout kit.

## What this does not show

- No order was created and no funds moved: `quote`/`order` require a KYC-verified Gaian user
  (`userId` with market access), which this workspace does not have.
- The rate is indicative and refreshed roughly every two minutes by Gaian, not a binding quote.
