# CorridorKit

**Build, price and settle a Stellar remittance corridor in one command.**

CorridorKit is a Python toolkit and CLI for builders who want to test a cross-border
payment corridor on Stellar without first rebuilding the same plumbing every time:
four funded accounts, an issued local-currency token, trustlines, a DEX market with a
maker quote, path payments that actually route, and time-bound escrow the recipient or
the sender can settle. Every corridor step is priced against the
[Reflector](https://reflector.network) SEP-40 oracle, so a quote reports what a
remittance builder actually has to defend: **the cost of the corridor in basis points
against the mid-market rate.**

```
corridorkit bootstrap --peg BRL      # a live XLM → tBRL corridor on testnet
corridorkit quote 50                 # 50 XLM → 33.3493717 tBRL, 150 bps vs mid
corridorkit send 50 --memo salary    # a real path payment, receipted
corridorkit escrow create 100 --deadline 600
corridorkit doctor                   # score the corridor
```

Live demo, receipts and video: **https://simsue-labs.github.io/corridorkit/**

---

## Why this exists

Anyone building remittances on Stellar starts with the same week of setup: fund accounts,
issue the destination token, open trustlines on both sides, find a maker so
`strict_send_paths` returns something, and then guess whether the rate they got is good.
CorridorKit compresses that week into a bootstrap that takes about twenty seconds, and
turns "is this corridor any good?" into numbers:

| Question a builder asks | What CorridorKit answers |
| --- | --- |
| Does the corridor route at all? | `quote` runs Horizon path finding; no market is an explicit `quote_error`, not a zero |
| What does it cost? | all-in cost in bps against the Reflector mid, both ends converted to USD |
| Is the price fresh? | every oracle reading carries its timestamp and age; stale feeds raise `stale_price` |
| Can the recipient be paid safely? | claimable balances with ledger-enforced claim / refund predicates |
| Can I prove any of it? | one JSONL receipt per action: tx hash, ledger, explorer link, amounts |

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
3. **Send** executes `path_payment_strict_send` with the quoted destination minimum, so
   a market that moved fails the payment instead of quietly paying less.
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

Two ecosystem tools are used together (Reflector + claimable-balance escrow), which is
the combination this hackathon's Open / Builder Tools track rewards.

## CLI

| Command | What it does |
| --- | --- |
| `bootstrap --peg BRL [--code tBRL] [--spread-bps 150]` | build and save a corridor |
| `quote AMOUNT` | quote `AMOUNT` XLM into the corridor token, with cost bps |
| `send AMOUNT [--memo M]` | execute the quoted path payment |
| `escrow create AMOUNT [--deadline S] [--release-in S]` | lock tokens with time predicates |
| `escrow claim ID` / `escrow reclaim ID` | recipient claims / sender refunds |
| `escrow list` | claimable balances for the recipient |
| `doctor` | scorecard for the corridor |
| `receipts` | the receipt log |

Add `--json` to any command for machine-readable output; errors are
`{"error": "<code>", "message": "…"}` with codes such as `stale_price`, `quote_error`,
`escrow_error`.

## Tests

```bash
PYTHONPATH=src python3 -m pytest -q                    # 26 offline tests, no network
CORRIDORKIT_TESTNET=1 PYTHONPATH=src python3 -m pytest -q tests/test_testnet_integration.py
```

The offline suite covers amount precision, asset parsing, maker pricing, claim
predicates, Horizon error mapping, receipt storage, state permissions and — against a
real captured wire payload — Reflector's `Option<PriceData>` decoding. The integration
suite runs the full corridor on testnet: routes, prices within tolerance, moves value,
claims, proves the refund window is closed before its deadline, and asserts `doctor` is
healthy.

## Notes and limits

* The state file (`.corridorkit/state.json`) contains **testnet secret keys**; it is
  written with mode `0600` and git-ignored. Never reuse these keys on mainnet.
* The testnet FX feed quotes EUR, GBP, CHF, CAD, MXN, ARS, BRL, THB and XAU; TRY and KRW
  are not published on testnet. `--peg` accepts any symbol the configured feed quotes,
  and a missing feed is reported (`no USD basis`) instead of guessed.
* CorridorKit does not custody funds. Escrow is a claimable balance, not a contract, so
  there is no code to audit between the two parties — the ledger enforces the timing.
* Mainnet endpoints and Reflector feeds are configured in `corridorkit/config.py`; the
  tool defaults to testnet on purpose.

## License

MIT © 2026 Simsue Labs
