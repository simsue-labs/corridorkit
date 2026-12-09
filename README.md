# CorridorKit

**Build, price and settle a Stellar remittance corridor in one command.**

CorridorKit is a Python toolkit and CLI for builders who want to test a cross-border
payment corridor on Stellar without first rebuilding the same plumbing every time:
four funded accounts, an issued local-currency token, trustlines, a DEX market with a
maker quote, path payments that actually route, and time-bound escrow the recipient or
the sender can settle. Every maker price and every quote is measured against the
[Reflector](https://reflector.network) SEP-40 oracle, so a quote reports what a
remittance builder actually has to defend: **the cost of the corridor in basis points
against the mid-market rate.**

```
corridorkit bootstrap --peg BRL      # a live XLM → tBRL corridor on testnet
corridorkit quote 50                 # 50 XLM → 33.3493717 tBRL, 150 bps vs mid
corridorkit send 50 --dest-min 33.18 # a real path payment, receipted
corridorkit escrow create 100 --deadline 600
corridorkit doctor                   # score the corridor
```

Live demo, receipts and video: **https://simsue-labs.github.io/corridorkit/**
Pitch deck (PDF, 11 slides): **https://simsue-labs.github.io/corridorkit/pitch-deck.pdf**

A corridor ends with someone being paid in their own currency. `corridorkit gaian` drives
that half too — Gaian's `quote → order → verify → status` over Stellar USDC, paid in XLM
with a path payment — and checks the transaction before it signs it. See
[the payout rail](#the-payout-rail-gaian).

---

## Try it in three minutes

1. Open **https://simsue-labs.github.io/corridorkit/** and press **Quote live on testnet** —
   the page asks Horizon for the demo maker's offer and prints the live rate (no install).
2. `docs/receipts.json` → 12 receipts with tx hash, ledger and explorer link. Follow one
   hash (`7897d78f…c4570e`) → a real `path_payment_strict_send` on testnet.
3. `python -m pip install -e . && PYTHONPATH=src python3 -m pytest -q` → 88 passed,
   8 skipped (the network tests are opt-in). The testnet integration suite is
   `CORRIDORKIT_TESTNET=1 PYTHONPATH=src python3 -m pytest -q tests/test_testnet_integration.py`.
4. `PYTHONPATH=src python3 -m corridorkit.cli gaian selftest` → the Gaian payout flow
   (quote → order → deposit check → sign → verify → status) runs in one command, offline.

Common snags: `quote_error` means no path — the testnet maker's offer was taken; run
`corridorkit bootstrap --peg BRL` again. `stale_price` means the Reflector feed you read is
older than 900 s; re-running the command re-reads it. A `state.json` error means the file
belongs to a different corridor: `bootstrap --force` starts a new one.

## Why this exists

Anyone building remittances on Stellar starts with the same week of setup: fund accounts,
issue the destination token, open trustlines on both sides, find a maker so
`strict_send_paths` returns something, and then guess whether the rate they got is good.
CorridorKit compresses that week into one bootstrap — under a minute on a quiet testnet —
and turns "is this corridor any good?" into numbers:

| Question a builder asks | What CorridorKit answers |
| --- | --- |
| Does the corridor route at all? | `quote` runs Horizon path finding; no market is an explicit `quote_error`, not a zero |
| What does it cost? | all-in cost in bps against the Reflector mid — maker margin, DEX price and the network fee — with both ends converted to USD |
| Is the price fresh? | every oracle reading carries its timestamp and age; stale feeds raise `stale_price` |
| Can the recipient be paid safely? | claimable balances with ledger-enforced claim / refund predicates |
| Can I prove any of it? | one JSONL receipt per action: tx hash, ledger, explorer link, amounts |

## Who this is for, and where it stops

This is a **builder tool**, not a remittance app: the engineer at an anchor, wallet or
aggregator who has to answer "what does this corridor cost, and does settlement work?"
before writing production code. It gives them a reproducibility harness, the bps math and
the strict payment bounds, so the first week of plumbing is one command and the next week
is spent on their product.

It deliberately stops at the sandbox edge: testnet accounts and a synthetic
issuer, no anchor SEP-24/SEP-31 integration, no KYC, no custody, no production
liquidity. Escrow is a claimable balance with time predicates — perfect for payday and
refund windows, not for disputes or conditions that need contract logic; that is where a
Soroban contract would come next, and the toolkit is built so its numbers can be carried
into one.

## How it works

```
                ┌──────────── bootstrap (≈20 s) ────────────┐
 Friendbot ──▶ issuer ──issue tBRL──▶ maker ──sell offer──▶ DEX book
                 │                                            │
                 ├── trustline ──▶ sender                      │ path payment
                 └── trustline ──▶ recipient ◀────────────────┘
                                        ▲
 Reflector SEP-40 (Soroban RPC, read-only simulation)
   FX feed  → BRL, MXN, ARS, THB, EUR, GBP …      CEX feed → XLM, BTC, EURC …
                                        │
                              quote: dest amount, USD basis, cost bps
```

1. **Bootstrap** funds four roles from Friendbot, issues the corridor token, opens
   trustlines, asks Reflector for both ends, and publishes a maker offer at the oracle
   mid plus the configured spread (150 bps by default — an anchor's FX margin).
2. **Quote** finds the best path and converts both ends into the feed's base (USD), so
   the corridor reports `cost_bps` — the number that includes the maker margin, the DEX
   price and the network fee.
3. **Send** executes `path_payment_strict_send` with a destination minimum. Pass the
   `dest_min` your quote printed (`send 50 --dest-min 33.18`) and the number the sender
   agreed to is enforced on chain: a book that moved against you fails the payment instead
   of quietly paying the recipient less. Without `--dest-min` the command quotes fresh and
   says so in its output.
4. **Escrow** locks the token in a claimable balance: the recipient can claim now (or
   only after `--release-in`), the sender can reclaim after `--deadline`. The predicates
   are ledger time, enforced by stellar-core.
5. **Doctor** scores the corridor: RPC health, routing, pricing tolerance, oracle
   freshness per symbol, book depth, recipient balance, sender reserve.

## Install

```bash
python -m pip install -e .          # from this repository
# or, for the demo without installing:
PYTHONPATH=src python3 -m corridorkit.cli quote 50
```

Requires Python 3.11+ and [`stellar-sdk`](https://github.com/StellarCN/py-stellar-base) 17.
No Rust, no Soroban CLI, no wallet extension: the oracle is read by simulating a
contract call over Soroban RPC.

## Use it from Python

The CLI is a thin layer over the library, so a corridor can be part of another tool:

```python
from corridorkit import TESTNET, Corridor

corridor = Corridor.bootstrap(network=TESTNET, peg="BRL", spread_bps=150)
quote = corridor.quote("50")
print(quote.dest_amount, quote.cost_bps)      # 33.3493717 150

paid = corridor.send("50", dest_min=quote.dest_min, memo="salary")
escrow = corridor.escrow("100", deadline_seconds=600, release_at=None)
print(paid["tx_hash"], escrow.balance_id)
```

Errors are typed (`StalePriceError`, `QuoteError`, `EscrowError`, `NetworkError`), so the
caller can branch on a reason rather than parse a string.

Every piece works on its own, too — a project that does not need a corridor can use the
oracle and the pricing maths directly:

```python
from corridorkit import TESTNET, ReflectorOracle, CorridorAsset
from corridorkit.market import maker_price

oracle = ReflectorOracle(TESTNET, "G…your funded testnet account…")
brl = oracle.price("BRL", feed="fx")          # raises stale_price if older than 900 s
xlm = oracle.price("XLM", feed="cex")
price = maker_price(brl.value, xlm.value, spread_bps=150)   # XLM per tBRL
print(brl.value, xlm.value, price, brl.age_seconds())
```

## Run the whole story

```bash
PYTHONPATH=src python3 scripts/demo.py
```

It bootstraps a corridor, quotes, pays, runs both escrow outcomes (claim and refund after
the deadline), prints the doctor scorecard and writes `docs/receipts.json` — the file the
demo site renders.

### A real run (Stellar testnet, 2026-12-06)

```
corridor   XLM → tBRL:GB2NIDE5KVIKN53FPDNW225R3XITL6XG2UMYISPN6ZXMODUMMFNSDLCC
maker      1 tBRL = 1.4992786 XLM  (1.4771218 mid + 150 bps)
quote      50 XLM → 33.3493717 tBRL   ($5.935376 → $5.847661)
cost       150 bps vs Reflector mid   (XLM: $0.1187 cex, BRL: $0.17534 fx)
fee        0.00001 XLM
```

| Step | Transaction |
| --- | --- |
| maker offer (250,000 tBRL) | [`5ec666ff…`](https://stellar.expert/explorer/testnet/tx/5ec666ff635411dd704180b17418441ab8ab837a4b15cc110cda3700ae58d163) |
| path payment 50 XLM → tBRL | [`7897d78f…`](https://stellar.expert/explorer/testnet/tx/7897d78ff6190ec0324e25c2b4cb215ad13488509fe55cb4662e156848c4570e) |
| escrow claim (100 tBRL) | [`cec24870…`](https://stellar.expert/explorer/testnet/tx/cec248706e91d43becfeabf8fdd169370efa3f1a925f3b2c5473c7997248ec35) |
| escrow refund after deadline (60 tBRL) | [`84606904…`](https://stellar.expert/explorer/testnet/tx/846069044752afbc74975c6885cfaec5378c6aa3a8afaf44f155336ac60a7731) |

The full hash list, ledger numbers and amounts are in
[`docs/receipts.json`](docs/receipts.json) — 12 receipts from that run.

## Which Stellar tools it uses

* **Stellar testnet + Friendbot** — free accounts, so a corridor is reproducible by anyone.
* **Stellar Classic DEX** — `manage_sell_offer` (maker), `strict_send_paths` /
  `strict_receive_paths` (quoting), `path_payment_strict_send` /
  `path_payment_strict_receive` (settlement).
* **Claimable balances** — time-bound escrow with absolute-time predicates on both
  claimants; the same primitive Trustless Work builds escrow products on.
* **Reflector SEP-40 oracle** — read from Python by simulating
  `lastprice(Asset::Other("BRL"))` on Soroban RPC. Testnet feeds used:
  FX `CCSSOHTB…V4W` and CEX/DEX `CCYOZJCO…N63`; mainnet equivalents are in
  `corridorkit/config.py`.

**One ecosystem project, used where it matters.** Reflector is the ecosystem project this
kit builds on: every maker price and every quote is measured against its SEP-40 mid. The
escrow is a *native* Stellar primitive (claimable balances with time predicates), not one
of the hackathon's listed ecosystem projects, so we make no claim to the bonus for
combining two of them. Bolting on a second project the SDK does not rely on would grow
the demo, not the tool; [Trustless Work as a second escrow backend](docs/pitch-deck.html)
is on the roadmap, where it can be done properly.

## The payout rail: Gaian

A corridor is only half a remittance: someone still has to hand the money to the
beneficiary in their own currency. [`corridorkit/gaian.py`](src/corridorkit/gaian.py)
drives that half through [Gaian's v2 API](https://developer.gaian.network/v2/introduction) —
`quote → order → verify → status` — and joins it to the corridor at the settlement point:

```
corridorkit quote 50                     # what the corridor costs, in bps vs the oracle mid
corridorkit gaian rates --country VN     # what 1 USDC pays out, indicatively
corridorkit gaian qr <vietqr string>     # who the beneficiary is
export GAIAN_API_KEY=… GAIAN_API_SECRET=…
corridorkit gaian quote --qr <string> --amount 250000 --user usr_… --from G…
corridorkit gaian order --quote qt_… --xlm      # Gaian returns the Stellar XDR + memo
corridorkit gaian pay   --order ord_…           # check it, sign it, broadcast, verify, poll
```

On Stellar Gaian settles in USDC (`chainId` 148). With `sourceAsset: "XLM"` the order's
transaction is a **path payment**: the payer spends XLM, the exact USDC arrives, and the
payer needs no USDC balance. That is the same rail `corridorkit send` already prices, so a
quote and a payout can be compared in one place.

What the kit adds to the API's happy path is the part the client is left holding:

* **A signature that can be checked byte for byte.** `apiKey + METHOD + path + query +
  canonicalBody + timestamp`, HMAC-SHA256, base64url **with** the `=` padding the gateway
  requires; the canonical body is sorted and compact, and the body that is signed is the
  body that is sent.
* **A deposit checked before the key is used.** Gaian sends the transaction to sign, and a
  client that signs whatever a server sends is a blind signer. `gaian pay` parses the XDR
  and refuses it unless the payer, the deposit address, the amount, the asset, the memo
  and the order's expiry all match — the memo especially, because every Stellar order pays
  into one shared address and only the memo says whose money it is.
* **Errors you can branch on.** `gaian_auth`, `gaian_kyc_required`, `gaian_conflict`
  (quote expired or consumed), `gaian_not_found`, `gaian_rate_limited`, and a receipt for
  the settlement itself (`gaian_deposit`, with the transaction hash).

**What is exercised, and what is not.** `corridorkit gaian selftest` runs the whole flow
— quote, order, deposit check, signing, verification, status — offline against replayed
payloads, so the machinery can be seen working in one command. `parseQr` and
`exchange-rate` need no identity and are what `corridorkit gaian doctor` calls live:
put the sandbox key in `.env` (`GAIAN_API_KEY`, `GAIAN_API_SECRET`; git-ignored) and run
`scripts/gaian_smoke.sh`.
`quote` and `order` sit behind Gaian's KYC gate, and this kit never submits KYC: an
unverified user gets `403 USER_NOT_ELIGIBLE`, surfaced as `gaian_kyc_required`. That is a
deliberate boundary — the documents and the identity are the account holder's, not a
tool's — and it is why the live payout has not been run end to end here.

## CLI

| Command | What it does |
| --- | --- |
| `bootstrap --peg BRL [--code tBRL] [--spread-bps 150] [--force]` | build and save a corridor |
| `quote AMOUNT` | quote `AMOUNT` XLM into the corridor token, with cost bps |
| `send AMOUNT [--dest-min D] [--memo M]` | execute the path payment; `--dest-min` pins the quote |
| `escrow create AMOUNT [--deadline S] [--release-in S]` | lock tokens with time predicates |
| `escrow claim ID` / `escrow reclaim ID` | recipient claims / sender refunds |
| `escrow list` | claimable balances for the recipient |
| `doctor` | scorecard for the corridor |
| `receipts` | the receipt log |
| `gaian doctor` / `selftest` | live checks for the payout rail / the whole flow replayed offline |
| `gaian rates` / `qr` / `user` | indicative rates, QR decoding, market access |
| `gaian quote` → `order` → `pay` | price a payout, get the Stellar transaction, check + sign + broadcast + verify + poll |

Add `--json` to any command for machine-readable output; errors are
`{"error": "<code>", "message": "…"}` with codes such as `stale_price`, `quote_error`,
`escrow_error`.

## Tests

```bash
PYTHONPATH=src python3 -m pytest -q                    # 88 offline tests, no network
CORRIDORKIT_TESTNET=1 PYTHONPATH=src python3 -m pytest -q tests/test_testnet_integration.py
CORRIDORKIT_GAIAN=1 PYTHONPATH=src python3 -m pytest -q tests/test_gaian_live.py
```

The offline suite covers amount precision, asset parsing, maker pricing, the all-in
`cost_bps` arithmetic (a 150 bps corridor measures 150 bps, network fee included), claim
predicates, Horizon error mapping, transaction recovery (a failed transaction is never
reported as landed), ledger-time parsing, receipt storage, state permissions and guards,
and — against a real captured wire payload — Reflector's `Option<PriceData>` decoding and
freshness rules. The Gaian suite recomputes the HMAC by hand from the published recipe,
checks the canonical body, maps every documented error (including a `200` that carries
`success: false`), drives quote → order → verify → status through a scripted transport,
and proves the Stellar leg refuses a wrong payer, destination, amount, asset, memo or an
expired order. The integration suite runs the full corridor on testnet: routes, prices
within tolerance, moves value, claims, proves the refund window is closed before its
deadline, and asserts `doctor` is healthy.

## Notes and limits

* The state file (`.corridorkit/state.json`) contains **testnet secret keys**; it is
  created with mode `0600` before the first byte is written, replaced atomically, and
  git-ignored. It is written as soon as the four accounts exist (`"stage": "accounts"`)
  and again when the corridor routes (`"stage": "ready"`), so a failure halfway cannot
  strand funded accounts whose keys only lived in memory. Never reuse these keys on
  mainnet.
* Transactions are built and signed once from a 100-stroop base fee (0.00001 XLM). Only a
  `tx_insufficient_fee` answer rebuilds at a higher fee; a lost response is checked by
  transaction hash before anything is resubmitted, so a payment that landed is reported
  as landed rather than sent twice.
* `bootstrap --network public` is rejected: the four roles are funded from Friendbot,
  which is testnet-only. Mainnet endpoints are configured for quoting, not for this
  bootstrap.
* The testnet FX feed quotes EUR, GBP, CHF, CAD, MXN, ARS, BRL, THB and XAU; TRY and KRW
  are not published on testnet. `--peg` accepts any symbol the configured feed quotes,
  and a missing, stale or non-positive feed is reported (`no USD basis`, `stale_price`)
  instead of guessed.
* Every oracle reading carries its timestamp; readings older than 900 s are rejected for
  pricing, so a frozen testnet feed cannot silently become the mid.
* Escrow deadlines are anchored to the newest ledger's close time, not the machine clock,
  because claimable-balance predicates are compared against ledger time.
* `cost_bps` is computed against the oracle mid as `(send + network fee) / (dest × mid) − 1`,
  so it is an all-in number rather than a spread-only one; on a 50 XLM quote the 0.00001 XLM
  fee moves it by 0.002 bps.
* CorridorKit does not custody funds. Escrow is a native claimable balance whose claim and
  refund conditions are enforced by Stellar's ledger predicates, so the two parties need
  no custom Soroban contract between them; that also means there is no contract-level
  dispute logic — just time.
* Mainnet endpoints and Reflector feeds are configured in `corridorkit/config.py`; the
  tool defaults to testnet on purpose.
* The Gaian client keeps its credentials in `GAIAN_API_KEY` / `GAIAN_API_SECRET` (sandbox
  by default, `GAIAN_ENVIRONMENT=production` to switch). No secret is written to the state
  file or a receipt: a receipt carries the order id and the transaction hash, not the key.
* Gaian's sandbox Stellar deposit has not been broadcast from this kit yet, because
  `quote`/`order` need a KYC-verified user and this kit does not submit KYC. `gaian pay`
  is complete and offline-tested; it is the live leg that waits for an account holder's
  own KYC.

## License

MIT © 2026 Simsue Labs
