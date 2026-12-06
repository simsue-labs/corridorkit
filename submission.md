# Build Your Bridge — submission pack (INC-023)

Program: **Build Your Bridge: Hackathon** — Stellar Chile · Stellar Türkiye · Rise In
Prize pool: **$1,500 USDC** (Build your Bridge $1,100 + Fystack & Gaian $400)
Registration closes **2026-12-07** · Submissions **12-08 22:00 → 12-21 11:59 KST** · Results **12-30**

## Status

| Step | Owner | State |
| --- | --- | --- |
| Rise In registration (simsue1234@gmail.com) | done | ✅ "Application submitted successfully!" |
| Project built, tested, pushed, deployed, filmed | CorridorKit | ✅ `simsue-labs/corridorkit` |
| Stellar Passport account (passkey) | **user's phone** | ⬜ needs 1 passkey creation |
| GitHub `simsue-labs` connected on Passport | **user's phone** | ⬜ |
| Join the hackathon on Passport (+50 points) | **user's phone** | ⬜ |
| Link the repo on Passport / submit at 12-08 | **user's phone** (passkey session) | ⬜ after submissions open |

### The three phone steps

1. Open **https://demo.stellarpassport.xyz/auth/signup** on the phone.
   Full name `Simsue Labs`, email `simsue1234@gmail.com` → **Create account with passkey**
   (fingerprint / face unlock) → pick country **South Korea** → Continue.
   *The passkey must be created on a device that has one; the remote browser here has no
   security key, which is why this step is the user's.*
2. On the new Passport profile, connect **GitHub** and authorise the `simsue-labs` account.
3. Open **https://demo.stellarpassport.xyz/hackathons/build-your-bridge-hackathon** → tab
   **Join** → register (+50 Passport points).

When submissions open (12-08 22:00 KST), submit from the same phone session:
repo `https://github.com/simsue-labs/corridorkit`, live demo
`https://simsue-labs.github.io/corridorkit/`, video
`https://simsue-labs.github.io/corridorkit/demo.mp4`.

## Submission copy

**Track:** Build your Bridge → Open / Builder Tools (uses two ecosystem tools: Reflector
SEP-40 oracle + claimable-balance escrow)

**Project name:** CorridorKit

**One line:** Bootstrap, price and settle a Stellar remittance corridor in one command.

**Short description** (≤300 chars):
> CorridorKit is a Python toolkit and CLI that builds a working Stellar testnet remittance
> corridor — funded accounts, issued local token, DEX maker, path payments, time-bound
> escrow — and prices every quote against the Reflector SEP-40 oracle, reporting the
> corridor's all-in cost in basis points.

**Full description:**

> **Problem.** Every team building remittances on Stellar spends its first week on the same
> plumbing: four funded accounts, an issued destination token, trustlines on both sides, a
> maker so `strict_send_paths` returns something, routing path payments, and then a
> guess about whether the rate the recipient got was fair.
>
> **What CorridorKit does.** One command — `corridorkit bootstrap --peg BRL` — stands up a
> complete corridor on testnet in about twenty seconds: issuer, maker, sender and recipient
> funded from Friendbot; a `tBRL` token issued and trusted; a maker offer priced at the
> Reflector mid plus a configurable margin. `quote` returns the destination amount, the USD
> basis of both ends and, crucially, the corridor's cost in basis points against the
> mid-market rate. `send` executes `path_payment_strict_send` with the quoted destination
> minimum, so a moved book fails the payment instead of paying the recipient less. `escrow`
> locks the token in a claimable balance with absolute-time predicates: claim now, claim
> only after payday (`--release-in`), or let the sender reclaim after the refund window.
> `doctor` scores the corridor on eight checks (oracle reachability, routing, pricing
> tolerance, freshness of both feeds, book depth, recipient value, sender reserve).
>
> **Proof from the recorded run** (Stellar testnet, 2026-12-06):
> 50 XLM → 33.3493717 tBRL at 150 bps versus the Reflector mid (XLM $0.118708 on the CEX
> feed, BRL $0.175345 on the FX feed), network fee 0.00001 XLM; maker offer
> `5ec666ff…58d163`; path payment `7897d78f…c4570e`; escrow claim of 100 tBRL
> `cec24870…48ec35`; escrow refund of 60 tBRL after its 60-second window closed
> `84606904…0a7731`. Twelve receipted transactions in `docs/receipts.json`, every hash on
> the public ledger.
>
> **Engineering.** Python 3.12 + `stellar-sdk` 17. The Reflector oracle is read from Python
> by simulating `lastprice(Asset::Other("BRL"))` over Soroban RPC — free, read-only, no
> signing, no Rust toolchain. 30 offline tests (amount precision, predicates, oracle wire
> decoding against a captured payload, Horizon error mapping) plus a testnet integration
> suite that proves routing, pricing, value transfer, the early-reclaim rejection and the
> refund after the deadline; CI runs ruff and pytest.
>
> **Why it helps other builders.** A corridor is a product decision about basis points. The
> toolkit turns that decision into a repeatable, receipted test — the same corridor can be
> rebuilt by anyone, on any of the €/₺/R$ corridors Reflector quotes, and dropped into a
> real anchor integration once the numbers work.

**Links:**
- Repo: https://github.com/simsue-labs/corridorkit
- Live demo: https://simsue-labs.github.io/corridorkit/
- Video (103 s): https://simsue-labs.github.io/corridorkit/demo.mp4
- Contact: simsue1234@gmail.com

**Honest limits to state if asked:** testnet only; the FX testnet feed does not carry TRY or
KRW, so the demo corridor is XLM → tBRL; escrow is a claimable balance, not a Soroban
contract — deliberately, so there is no contract to audit between the two parties.
