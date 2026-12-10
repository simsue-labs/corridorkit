# Build Your Bridge — submission pack (INC-023)

> **Admin / checklist sections below (Status, Eligibility, Judge checklist) are for our own
> tracking. The text under "Submission copy" is what goes into the form / Stellar Passport
> project description; the admin details are not part of it.**

Program: **Build Your Bridge: Hackathon** — Stellar Chile · Stellar Türkiye · Rise In
Prize pool: **$1,500 USDC** (Build Your Bridge $1,100 + Fystack & Gaian $400)
Registration **Nov 30 – Dec 7, 2026** · Build **12-08 ~ 12-20** · Judging 12-21 ~ 12-29 · Winners **12-30**
(전체 제출 마감: 2026-12-20, KST로는 12-21 11:59)

## Status

| Step | Owner | State |
| --- | --- | --- |
| Rise In registration (simsue1234@gmail.com) | done | ✅ "Application submitted successfully!" |
| Stellar Passport account (passkey) | user's phone | ✅ created 12-07 19:03 KST |
| GitHub `simsue-labs` connected on Passport | user's phone | ✅ 12-07 19:03 KST |
| Join the hackathon on Passport (+50 points) | user's phone | ✅ 12-07 19:03 KST |
| Project built, tested, pushed, deployed, filmed | CorridorKit | ✅ `simsue-labs/corridorkit` |
| Pitch deck (11 slides, judge-facing) | CorridorKit | ✅ `docs/pitch-deck.pdf` (12-09) |
| Link the repo on Passport / submit | user's phone (passkey session) | ✅ submitted 12-08 22:51 KST (Simsue · Build your Bridge) |
| Gaian payout rail (`gaian.py`, CLI, selftest) | CorridorKit | ✅ built + 43 offline tests (12-09) |
| Fystack & Gaian track entry | CorridorKit | ⏳ copy ready below; submit when the phone session is open |
| Gaian API key | CorridorKit | ✅ partner key `corridorkit-cli` created 12-10 20:04 KST in `client-admin.gaian.network`; key/secret live in the operator's vault, never in the repo |
| Gaian **live** rate check | CorridorKit | ✅ 12-10 20:05 KST — `GET /api/v2/exchange-rate` returned rates for VN/PH/BR/ID/TH (`docs/gaian-live.md`) |

## Eligibility — done

The written rule is that every team member needs a Stellar Passport builder profile with
GitHub connected, and the repo must be public and linked on Passport, or the team is
disqualified automatically. As of **12-07 19:03 KST** the account (passkey), the GitHub
connection and the hackathon join are complete, and the repo is public.

The only remaining phone action is the submission itself, from the same phone session
(passkey), when submissions open (12-08 22:00 KST; the window runs to 12-20, 11:59 KST on
12-21):

- repo `https://github.com/simsue-labs/corridorkit` (public)
- live demo `https://simsue-labs.github.io/corridorkit/`
- video `https://simsue-labs.github.io/corridorkit/demo.mp4` (103 s)

## Why this is an Open / Builder Tools entry

The track is for "SDKs, dev tools, infra or anything that makes building on Stellar easier
for the next wave of builders". CorridorKit is that tool; the remittance corridor is its
reference implementation.

- a **Python library and CLI** (`pip install -e .` → `corridorkit`), with a typed surface
  (`Corridor`, `Quote`, `Escrow`, `Receipt`, `ReflectorOracle`), `--json` output and error
  codes (`quote_error`, `stale_price`, `network_error`) a script can branch on;
- every component works alone — the oracle reader and the bps maths are usable without
  bootstrapping a corridor (two examples in the README);
- it combines two Stellar primitives in one tested flow: the **Reflector SEP-40 oracle**
  (an ecosystem project) for the reference price and **native claimable balances** for
  ledger-enforced settlement, on top of the classic DEX and path payments;
- the user is the **engineer at an anchor, wallet or aggregator** who needs a reproducible
  environment and an honest cost number before writing product code.

## Submission copy

**Track:** Build your Bridge → Open / Builder Tools

**Project name:** CorridorKit

**One line:** A Python toolkit and CLI that builds, prices and tests a Stellar payment
corridor in one command.

**Short description** (≤300 chars):

> CorridorKit is a Python SDK and CLI for repeatable Stellar payment experiments: it
> provisions accounts and an issued asset, seeds a DEX market priced from the Reflector
> SEP-40 oracle, runs path payments and claimable-balance escrow, and reports the corridor's
> all-in cost in basis points.

**Full description:**

> **Problem.** Building anything on Stellar starts with the same week of plumbing: funded
> accounts, an issued asset, trustlines, a market deep enough for `strict_send_paths` to
> route, a reference price, and then a way to prove that what happened on chain is what you
> meant. Every anchor, wallet and hackathon team rebuilds it, and the "is this rate fair?"
> question usually stays untested.
>
> **What CorridorKit is.** A Python library and CLI for that repeated work. It provisions
> four roles from Friendbot, issues a currency-pegged asset and opens trustlines, seeds a
> maker offer priced at the Reflector mid plus a configurable spread, quotes and executes
> strict path payments, creates claimable balances with time predicates, and writes a
> receipt for every state change. Its reference implementation is a full XLM → tBRL
> remittance corridor, built by `corridorkit bootstrap --peg BRL`.
>
> **The parts a developer reuses.** `bootstrap` (accounts, asset, trustlines, market),
> `quote` (route, destination amount, USD basis of both ends, all-in cost in bps against
> the Reflector mid), `send` (a strict-send path payment whose destination minimum can be
> pinned to the quote, so a book that moved fails the payment instead of paying less),
> `escrow` (claim now, claim only after a payday, or sender reclaim after a refund window),
> `doctor` (eight checks: oracle reachability, routing, pricing tolerance, freshness of
> both feeds, book depth, recipient value, sender reserve), and `receipts` (JSONL hashes,
> ledgers and explorer links). The oracle reader and pricing maths are usable on their own,
> without a corridor.
>
> **Stellar tools used.** Reflector SEP-40 prices read from Python by simulating
> `lastprice(Asset::Other("BRL"))` over Soroban RPC — free, read-only, no signing, no Rust
> toolchain; native claimable balances with absolute-time predicates; the classic DEX,
> path finding and path payments; Friendbot for reproducible testnet accounts.
>
> **Proof from the recorded run** (Stellar testnet, 2026-12-06): 50 XLM → 33.3493717 tBRL at
> 150 bps versus the Reflector mid (XLM $0.118708 on the CEX feed, BRL $0.175345 on the FX
> feed), network fee 0.00001 XLM; maker offer `5ec666ff…58d163`; path payment
> `7897d78f…c4570e`; escrow claim of 100 tBRL `cec24870…48ec35`; escrow refund of 60 tBRL
> after its 60-second window closed `84606904…0a7731`. Twelve receipted transactions in
> `docs/receipts.json`, every hash on the public ledger, plus a 103-second demo video.
>
> **Engineering.** Python 3.11+ and `stellar-sdk` 17, MIT, no Rust. 88 offline tests (amount
> precision, predicates, the all-in bps arithmetic, oracle wire decoding against a captured
> payload, freshness rules, Horizon error mapping, transaction recovery, state guards) and
> a testnet integration suite that proves routing, pricing, value transfer, the early-reclaim
> rejection and the refund after the deadline. CI runs ruff and pytest on Python 3.12.
>
> **Where it stops.** Testnet reference implementation: Friendbot accounts and a synthetic
> issuer, no SEP-24/SEP-31 anchor integration, no KYC, no custody, no production liquidity.
> Escrow is a native claimable balance with time predicates — enforced by the ledger, with
> no contract-level dispute logic; a custom Soroban contract is the next step when a
> condition needs more than time. The reference corridor is XLM → tBRL because the testnet
> FX feed does not publish TRY or KRW; `--peg` accepts any symbol the configured feed
> quotes.
>
> **Why it helps other builders.** A corridor is a product decision about basis points.
> CorridorKit turns that decision into a repeatable, receipted test: anyone can rebuild the
> same environment, quote the same way, and compare numbers before writing product code —
> and the pieces (oracle, pricing, market seeding, escrow, receipts) can be lifted into
> their own project without the rest.

**Links:**
- Repo: https://github.com/simsue-labs/corridorkit
- Live demo: https://simsue-labs.github.io/corridorkit/
- Pitch deck (11 slides, PDF): https://simsue-labs.github.io/corridorkit/pitch-deck.pdf
- Video (103 s): https://simsue-labs.github.io/corridorkit/demo.mp4
- Contact: simsue1234@gmail.com

## Judge verification checklist (2 minutes)

1. README first screen: three-command quickstart, the Stellar-tools table, the receipt
   hashes, and a Python-API example.
2. `docs/receipts.json` → 12 receipts with `tx_hash` and explorer links.
3. Follow one hash (`7897d78f…c4570e`) → a real `path_payment_strict_send` on testnet.
4. `PYTHONPATH=src python3 -m pytest -q` → 88 passed, 8 skipped (network tests are opt-in).
5. `PYTHONPATH=src python3 -m corridorkit.cli gaian selftest` → the Gaian payout flow
   (quote → order → deposit check → sign → verify → status) runs offline in one command.
   With a partner key: `GAIAN_ENVIRONMENT=production corridorkit gaian rates --country VN --json`
   → a live Gaian rate (VND/USDC, `routeId` 4). Recorded run: `docs/gaian-live.md`.
6. Watch the 103 s video → bootstrap, quote, pay, claim, refund, doctor, all real.

## Honest limits to state if asked

- testnet only; the testnet FX feed does not carry TRY or KRW, so the demo corridor is
  XLM → tBRL (more symbols are quoted on mainnet);
- escrow is a claimable balance, not a Soroban contract — deliberately, so the timing is
  ledger-enforced with no contract to deploy; contract-level conditions are out of scope;
- the corridor's liquidity is one maker offer seeded from the issuer: enough to measure
  cost, not a market;
- `cost_bps` is measured against the Reflector mid and includes the network fee; the fee is
  0.00001 XLM at the base fee, so on very small quotes it is a visible share of cost, which
  is exactly why it is in the number.
- Gaian: `quote`/`order` need a KYC-verified user and this kit never submits KYC, so the
  live payout leg has not been broadcast. The client, the signing, the deposit checks and
  the state machine are covered offline and by `gaian selftest`; `parseQr` and
  `exchange-rate` are the calls that run live. Say that plainly rather than implying a
  live order.

---

# Stellar Payments with Fystack & Gaian — entry copy

Same project, second track. CorridorKit's other half: the beneficiary gets paid in local
currency, through Gaian, on the same Stellar rail the corridor prices.

**Track:** Stellar Payments with Fystack & Gaian

**Project name:** CorridorKit

**One line:** A Stellar corridor toolkit that also drives Gaian's stablecoin → local-currency
payout — quote, order, sign, verify, status — and checks the deposit before it signs it.

**Short description** (≤300 chars):

> CorridorKit prices a Stellar payment corridor in basis points and drives Gaian's
> crypto → local-currency payout on the same rail: quote → order → sign → verify → status,
> where the returned Stellar transaction is checked field by field (payer, deposit address,
> amount, asset, memo, expiry) before the key is used.

**Full description:**

> **The gap.** A remittance is two legs, and most tooling only measures one. A corridor can
> be priced to the basis point and still end where the money has to be picked up. Gaian's
> v2 API closes that leg — a VietQR/PIX beneficiary is paid local currency from a
> stablecoin deposit — and on Stellar it settles in USDC with `chainId` 148. With
> `sourceAsset: XLM` the deposit becomes a path payment: the payer spends XLM, the exact
> USDC arrives, no USDC balance required.
>
> **What was built.** `corridorkit/gaian.py` and `corridorkit gaian …`:
>
> - the signed-request recipe the gateway verifies (`apiKey + METHOD + path + query +
>   canonicalBody + timestamp`, HMAC-SHA256, base64url with padding, no HTTP dependency
>   beyond the standard library);
> - `quote → order → verify → status` as typed calls, with quote expiry read from
>   `expiresAt` and the terminal states (`completed`, `failed`, `cancelled`, `expired`)
>   polled rather than assumed;
> - **a deposit checked before signing.** Gaian returns the Stellar transaction; a client
>   that signs whatever a server sends is a blind signer. `gaian pay` parses the XDR and
>   refuses it unless the payer, the deposit address, the delivered amount, the asset, the
>   `MEMO_TEXT` and the order's expiry all match the order. The memo matters most: every
>   Stellar order pays into one shared address and only the memo says whose money it is.
> - errors a script can branch on (`gaian_auth`, `gaian_kyc_required`, `gaian_conflict`,
>   `gaian_not_found`, `gaian_rate_limited`) and a receipt for the settlement itself.
>
> **What a judge can run right now.** `corridorkit gaian selftest` runs the whole flow
> offline — quote, order, deposit check, signing, verification, status — against replayed
> payloads, in one command, with no key and no money. 43 offline tests cover the signature
> vector (recomputed by hand from the published recipe), canonical bodies, every documented
> error including a `200` carrying `success: false`, quote expiry, the polling deadline, and
> the Stellar leg's refusals (wrong payer, destination, amount, asset, memo, expired order).
>
> **Where it stops, on purpose.** `quote` and `order` need a KYC-verified user; this kit
> does not submit KYC, because the documents and the identity are the account holder's
> decision, not a tool's. An unverified user gets `403 USER_NOT_ELIGIBLE`, surfaced as
> `gaian_kyc_required`. The endpoints that need no identity — `parseQr` (the VietQR sample
> Gaian publishes) and `exchange-rate` — are what `corridorkit gaian doctor` calls live.
>
> **Why it belongs to this track.** It is the payout leg of a Stellar payment flow, wired to
> an existing, receipted corridor: the same account that prices 150 bps on the XLM → tBRL
> corridor signs Gaian's USDC deposit. Fystack's MPC wallet is the natural signer for the
> production version, where the key should not live in an environment variable; that is the
> next step, not a claim.

**Links:** repo, live demo and deck as above · `src/corridorkit/gaian.py` ·
`corridorkit gaian selftest`

## Passport description addendum (phone passkey, ~1 minute)

The project page is already submitted to "Build your Bridge". If the Gaian track needs the
same project, add this paragraph to the description — it only claims what is in the repo:

> CorridorKit also drives the payout leg. `corridorkit gaian` implements Gaian's v2 flow —
> quote → order → verify → status — over Stellar USDC (`chainId 148`); with `sourceAsset:
> XLM` the deposit is a path payment, so XLM leaves the payer and the exact USDC arrives.
> The transaction Gaian returns is parsed and refused unless the payer, deposit address,
> amount, asset, `MEMO_TEXT` and expiry match the order — a client that signs whatever a
> server sends is a blind signer, and every Stellar order pays into one shared deposit
> address where only the memo says whose money it is. `corridorkit gaian selftest` runs the
> whole flow offline against replayed payloads (no key, no money), and 43 offline tests
> cover the HMAC recipe, the error map and the Stellar leg. `quote`/`order` need a
> KYC-verified user, so the kit reports that gate (`gaian_kyc_required`) instead of
> submitting anyone's KYC; `parseQr` and `exchange-rate` are the live calls.
