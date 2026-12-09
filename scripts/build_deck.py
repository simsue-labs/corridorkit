#!/usr/bin/env python3
"""Build docs/pitch-deck.html (11 slides, US Letter landscape, print-ready).

The remote browser prints US Letter landscape (11 x 8.5 in) regardless of CSS
@page size, so each slide is laid out at exactly that size inside a block
container with `break-after: page`, which paginates reliably.
Screenshots of the live site are embedded as JPEG data URIs.
"""
import base64
import io
from pathlib import Path

from PIL import Image

ROOT = Path("/workspace/work/corridorkit")
OUT = ROOT / "docs" / "pitch-deck.html"

SHOTS = {
    "hero": "/workspace/browser/ck-hero-2026-12-09-093625.png",
    "quote": "/workspace/browser/ck-live-quote-2026-12-09-093619.png",
    "receipts": "/workspace/browser/ck-receipts2-2026-12-09-093640.png",
}


def data_uri(path, width=1500, quality=84):
    im = Image.open(path).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


IMG = {k: data_uri(v) for k, v in SHOTS.items()}

CSS = """
@page { size: 11in 8.5in; margin: 0; }
* { box-sizing: border-box; margin: 0; padding: 0; }
:root {
  --ink: #0d1524; --soft: #4b5b73; --line: #d5dde8; --teal: #0d7f74;
  --teal-soft: #e6f4f2; --amber: #a86412;
  --mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
  --sans: "Inter", "Helvetica Neue", -apple-system, "Segoe UI", sans-serif;
}
html, body { background: #e9edf3; font-family: var(--sans); color: var(--ink);
  -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.sheet { position: relative; width: 11in; height: 8.5in; background: #ffffff; overflow: hidden;
         break-after: page; page-break-after: always; }
.sheet:last-child { break-after: auto; page-break-after: auto; }
.content { position: absolute; left: 0.6in; right: 0.6in; top: 0.55in; bottom: 0.62in;
           display: flex; flex-direction: column; justify-content: center; }
.eyebrow { font-family: var(--mono); font-size: 9.4pt; letter-spacing: .15em; text-transform: uppercase; color: var(--teal); }
h1 { font-size: 46pt; line-height: 1; letter-spacing: -0.025em; font-weight: 650; margin: 9pt 0 0; }
h2 { font-size: 25pt; line-height: 1.06; letter-spacing: -0.018em; font-weight: 650; margin: 5pt 0 0; }
h3 { font-size: 11pt; font-weight: 650; margin-bottom: 2.5pt; }
p, li { font-size: 11pt; line-height: 1.4; color: #24303f; }
.lede { font-size: 14pt; line-height: 1.34; color: var(--soft); }
.mono { font-family: var(--mono); }
.small { font-size: 8.9pt; line-height: 1.38; color: var(--soft); }
.foot { position: absolute; left: 0.6in; right: 0.6in; bottom: 0.28in; display: flex; justify-content: space-between;
        font-family: var(--mono); font-size: 8pt; color: #93a1b5; border-top: 1px solid var(--line); padding-top: 4.5pt; }
.body { flex: 0 1 auto; display: flex; gap: 0.34in; min-height: 0; margin-top: 13pt; }
.col { flex: 1; min-width: 0; }
ul { list-style: none; }
ul li { padding-left: 12pt; position: relative; margin-bottom: 6pt; }
ul li:before { content: ""; position: absolute; left: 0; top: 6pt; width: 4.5pt; height: 4.5pt; border-radius: 50%; background: var(--teal); }
ul.dash li:before { width: 7pt; height: 2px; border-radius: 0; top: 7.5pt; background: #a9b8cb; }
.card { border: 1px solid var(--line); border-radius: 7pt; padding: 10pt 12pt; background: #fbfcfe; }
.card + .card { margin-top: 8pt; }
.k { font-family: var(--mono); font-size: 8.4pt; letter-spacing: .1em; text-transform: uppercase; color: var(--teal); }
.kv { display: flex; justify-content: space-between; gap: 10pt; padding: 4pt 0; border-bottom: 1px dashed #e2e8f0; font-size: 10pt; }
.kv:last-child { border-bottom: 0; }
.kv span:first-child { color: var(--soft); }
.kv b { font-family: var(--mono); font-weight: 600; }
.term { background: #0d1524; border-radius: 7pt; padding: 10pt 12pt; font-family: var(--mono); font-size: 8.8pt;
        line-height: 1.5; color: #d9e4f2; white-space: pre; }
.term .c { color: #5eead4; } .term .a { color: #f5b95b; } .term .m { color: #8ea0bb; }
.shot { width: 100%; border: 1px solid #24304a; border-radius: 5pt; display: block; }
.cap { font-family: var(--mono); font-size: 7.8pt; color: #8b9ab0; margin-top: 4pt; }
.flow { display: flex; align-items: stretch; gap: 6pt; }
.step { flex: 1; border: 1px solid var(--line); border-radius: 6pt; padding: 8pt 8pt; background: #fbfcfe; }
.step .n { font-family: var(--mono); font-size: 8pt; color: var(--teal); }
.step h3 { font-size: 9.8pt; margin: 1.5pt 0 2.5pt; }
.step p { font-size: 8.5pt; line-height: 1.3; color: #37455a; }
.big { font-family: var(--mono); font-size: 38pt; font-weight: 600; letter-spacing: -0.02em; color: var(--teal); line-height: 1; }
.note { border-left: 3pt solid #f0c37a; background: #fdf7ec; padding: 6.5pt 9pt; font-size: 9.4pt; line-height: 1.36; color: #5b4415; }
a { color: var(--teal); text-decoration: none; }
.title-rule { width: 1in; height: 3pt; background: var(--teal); margin: 14pt 0; }
.linkrow { font-family: var(--mono); font-size: 9.6pt; color: #24303f; }
.linkrow div { margin-bottom: 3.5pt; }
"""

SLIDES = []


def slide(inner, n):
    SLIDES.append(f"""<section class="sheet">
<div class="content">
{inner}
</div>
<div class="foot"><span>CorridorKit · Simsue Labs</span><span>Build Your Bridge: Hackathon · Open / Builder Tools · {n}/11</span></div>
</section>""")


# 1 — title
slide("""
<div style="flex:1; display:flex; flex-direction:column; justify-content:center;">
  <div class="eyebrow">Build Your Bridge: Hackathon · Stellar Chile · Stellar Türkiye · Rise In</div>
  <h1>CorridorKit</h1>
  <div class="title-rule"></div>
  <div class="lede" style="max-width: 7.2in;">A Python toolkit and CLI that builds, prices and settles a Stellar payment corridor in one command — and reports what the corridor costs in basis points against the Reflector SEP-40 oracle.</div>
  <div style="margin-top:26pt; display:flex; gap:22pt; align-items:flex-end;">
    <div class="card" style="flex:0 0 3.5in;">
      <div class="k">Team</div>
      <p style="margin-top:3pt;"><b>Simsue Labs</b> · Hyeokjun Jung<br><span class="small">github.com/simsue-labs · MIT licence</span></p>
    </div>
    <div class="card" style="flex:1;">
      <div class="k">Live now</div>
      <p class="mono" style="font-size:9.8pt; margin-top:3pt;">simsue-labs.github.io/corridorkit</p>
      <p class="small">testnet demo · 12 on-chain receipts · 103-second video · this deck</p>
    </div>
  </div>
</div>""", 1)

# 2 — problem
slide("""
<div class="eyebrow">The problem</div>
<h2>A week of plumbing before the first payment — and still no honest cost number</h2>
<div class="body">
  <div class="col" style="flex:1.05;">
    <p class="lede">Anyone building remittances on Stellar starts with the same setup: fund accounts, issue the destination token, open trustlines on both sides, find a maker so path payments route at all, and then guess whether the rate they got is good.</p>
    <p style="margin-top:12pt; color:#4b5b73;">Every anchor, wallet and hackathon team rebuilds it. The question “is this rate fair?” usually stays untested until after launch — when it is a support ticket.</p>
  </div>
  <div class="col" style="flex:0 0 4.15in;">
    <div class="card">
      <div class="k">What actually blocks a builder</div>
      <ul style="margin-top:7pt;">
        <li><b>Four funded roles</b> — issuer, maker, sender, recipient — before anything routes.</li>
        <li><b>A market, not a rate</b>: no maker offer, no path; a thin book silently pays less.</li>
        <li><b>One invisible number</b>: FX margin + DEX spread + network fee, all inside “what the recipient got”.</li>
        <li><b>No proof</b>: what happened on chain is not written down, so it cannot be compared.</li>
      </ul>
    </div>
  </div>
</div>""", 2)

# 3 — solution
slide("""
<div class="eyebrow">The tool</div>
<h2>One bootstrap. One quote in bps. One receipt per action.</h2>
<div class="body">
  <div class="col" style="flex:1.2;">
    <div class="term"><span class="m">$</span> <span class="c">corridorkit bootstrap --peg BRL</span>
  funded 4 accounts · issued 250000 tBRL · 3 trustlines
  maker offer 250000 tBRL @ 1.499279 XLM  <span class="a">(150 bps off mid)</span>
<span class="m">$</span> <span class="c">corridorkit quote 50</span>
  send    50 XLM  ($5.935376)
  receive 33.3493717 tBRL  ($5.847661)
  cost    <span class="a">150 bps</span> vs Reflector mid
<span class="m">$</span> <span class="c">corridorkit send 50 --dest-min 33.18</span>   <span class="m">→ path_payment_strict_send</span>
<span class="m">$</span> <span class="c">corridorkit escrow create 100 --deadline 600</span>
<span class="m">$</span> <span class="c">corridorkit doctor</span>   <span class="m">→ 8 checks, healthy</span></div>
    <p class="small" style="margin-top:7pt;">Real output from the recorded testnet run, 2026-12-06.</p>
  </div>
  <div class="col" style="flex:0 0 3.75in;">
    <div class="card">
      <div class="k">Who it is for</div>
      <p style="margin-top:4pt;">The engineer at an anchor, wallet or aggregator who must answer <i>“what does this corridor cost, and does settlement work?”</i> before writing product code.</p>
    </div>
    <div class="card">
      <div class="k">Reusable parts</div>
      <p style="margin-top:4pt; font-size:9.8pt;">Library + CLI · typed errors (<span class="mono">quote_error</span>, <span class="mono">stale_price</span>) · <span class="mono">--json</span> everywhere · oracle and pricing maths usable without a corridor.</p>
    </div>
  </div>
</div>""", 3)

# 4 — how it works
slide("""
<div class="eyebrow">How it works</div>
<h2>Five components, each one usable on its own</h2>
<div class="flow" style="margin-top:16pt;">
  <div class="step"><div class="n">01</div><h3>Bootstrap</h3><p>Friendbot funds four roles. The issuer mints the corridor token, trustlines open, and the maker publishes an offer at the oracle mid + corridor margin.</p></div>
  <div class="step"><div class="n">02</div><h3>Quote</h3><p>Horizon path finding returns the route; Reflector prices both ends in USD, so the gap to mid becomes the cost in bps.</p></div>
  <div class="step"><div class="n">03</div><h3>Send</h3><p><span class="mono">path_payment_strict_send</span> with the quoted destination minimum: a moved book fails the payment instead of paying less.</p></div>
  <div class="step"><div class="n">04</div><h3>Escrow</h3><p>Claimable balances carry absolute-time predicates: claim now, claim after payday, or reclaim after the refund window.</p></div>
  <div class="step"><div class="n">05</div><h3>Doctor · receipts</h3><p>Eight checks (routing, pricing tolerance, freshness of both feeds, depth, reserve) and a JSONL receipt per state change.</p></div>
</div>
<div class="card" style="margin-top:16pt;">
  <div class="k">Data path</div>
  <p class="mono" style="font-size:9.2pt; margin-top:4pt; color:#37455a;">Friendbot → issuer / maker / sender / recipient → classic DEX (sell offer, path finding) → path payment → claimable balance&nbsp;&nbsp;·&nbsp;&nbsp;Reflector SEP-40 over Soroban RPC (read-only simulation, no signing, no Rust)</p>
</div>
<div class="note" style="margin-top:13pt;">It stops at the sandbox edge on purpose: testnet accounts and a synthetic issuer, no SEP-24/SEP-31 anchor, no KYC, no custody. Escrow is a native claimable balance — ledger-enforced time, not contract logic.</div>""", 4)

# 5 — proof
slide("""
<div class="eyebrow">Proof · one real run</div>
<h2>12 receipted transactions on Stellar testnet, every hash public</h2>
<div class="body">
  <div class="col" style="flex:1.5;">
    <img class="shot" src="{receipts}" alt="Receipt table from the recorded run">
    <div class="cap">docs/receipts.json rendered by the demo page — bootstrap, issue, maker offer, path payment, escrow claim, escrow reclaim</div>
  </div>
  <div class="col" style="flex:0 0 3.5in;">
    <div class="card">
      <div class="kv"><span>path payment</span><b>7897d78f…c4570e</b></div>
      <div class="kv"><span>escrow claim</span><b>cec24870…48ec35</b></div>
      <div class="kv"><span>reclaim after window</span><b>84606904…0a7731</b></div>
      <div class="kv"><span>measured cost</span><b>150 bps</b></div>
      <div class="kv"><span>network fee</span><b>0.00001 XLM</b></div>
    </div>
    <ul class="dash" style="margin-top:11pt;">
      <li class="small">The refund is real: a 60-second window, nobody claimed, the sender reclaimed after the predicate opened — and the integration suite proves an early reclaim is refused.</li>
      <li class="small">Every receipt carries tx hash, ledger and explorer link, so a reviewer can check any step without trusting the page.</li>
    </ul>
  </div>
</div>""".replace("{receipts}", IMG["receipts"]), 5)

# 6 — live demo
slide("""
<div class="eyebrow">Working demo</div>
<h2>Open the page and quote the corridor live — no clone, no keys</h2>
<div class="body">
  <div class="col">
    <img class="shot" src="{hero}" alt="CorridorKit landing page">
    <div class="cap">simsue-labs.github.io/corridorkit — hero, terminal transcript of the real run</div>
  </div>
  <div class="col">
    <img class="shot" src="{quote}" alt="Live quote widget">
    <div class="cap">“Quote live on testnet” → Horizon strict-send path finding, answered 50 XLM → 33.3493717 tBRL</div>
  </div>
</div>
<p class="small" style="margin-top:10pt;">Re-verified 2026-12-09: the button still returns the maker offer from the testnet DEX, and the receipts table still loads from <span class="mono">receipts.json</span>. The same page embeds the 103-second narrated video.</p>""".replace("{hero}", IMG["hero"]).replace("{quote}", IMG["quote"]), 6)

# 7 — the number
slide("""
<div class="eyebrow">The number that matters</div>
<h2>Cost in basis points, measured against the mid — not “the rate”</h2>
<div class="body">
  <div class="col" style="flex:1.15;">
    <p>A corridor that routes but costs 400 bps is not a product. CorridorKit reports the all-in number on every quote, so the answer arrives before launch, not after.</p>
    <div class="card" style="margin-top:11pt;">
      <div class="k">Formula</div>
      <p class="mono" style="font-size:10.4pt; margin-top:4pt;">cost_bps = (send + network fee) / (dest × mid) − 1</p>
      <p class="small" style="margin-top:5pt;">on a 50 XLM quote the 0.00001 XLM fee moves it by 0.002 bps — small, but it is in the number, which is the point.</p>
    </div>
    <div class="note" style="margin-top:11pt;"><b>Strict send, enforced on chain:</b> pass the <span class="mono">dest_min</span> your quote printed and a book that moved fails the payment, instead of quietly paying the recipient less.</div>
  </div>
  <div class="col" style="flex:0 0 4in;">
    <div class="big">150 bps</div>
    <p class="small" style="margin-bottom:9pt;">measured corridor cost, XLM → tBRL, 2026-12-06</p>
    <div class="card">
      <div class="kv"><span>executed rate</span><b>0.666987434</b></div>
      <div class="kv"><span>Reflector mid</span><b>0.676992246</b></div>
      <div class="kv"><span>BRL (fx feed)</span><b>$0.175345</b></div>
      <div class="kv"><span>XLM (cex feed)</span><b>$0.118708</b></div>
      <div class="kv"><span>network fee</span><b>0.00001 XLM</b></div>
    </div>
    <p class="small" style="margin-top:7pt;">The 150 bps here is the configured maker margin — the tool isolates it, which is exactly what an anchor has to defend when it quotes a customer.</p>
  </div>
</div>""", 7)

# 8 — engineering
slide("""
<div class="eyebrow">Engineering</div>
<h2>A tool judges can run, not a demo that only looks finished</h2>
<div class="body">
  <div class="col">
    <div class="card"><h3>Tests</h3><p><b>88 offline tests</b> — amount precision, predicates, the all-in bps arithmetic, oracle wire decoding against a captured payload, freshness rules, Horizon error mapping, transaction recovery, state guards, and the Gaian rail's HMAC vector, canonical bodies, error map and XDR deposit checks — plus a <b>4-test testnet integration suite</b> that runs the whole corridor. CI: ruff + pytest on Python 3.12, green.</p></div>
    <div class="card"><h3>Correctness under failure</h3><p>Transactions are signed once; a lost response is checked by hash before any resend, so a payment that landed is never sent twice. A failed transaction is never reported as landed — that bug was found by the integration suite and fixed.</p></div>
  </div>
  <div class="col">
    <div class="card"><h3>Secrets and state</h3><p>The state file holds testnet secret keys: created <span class="mono">0600</span> before the first byte, replaced atomically, git-ignored, and written right after account creation so a half-run cannot strand funded accounts.</p></div>
    <div class="card"><h3>Honest limits</h3><p>Testnet only. The testnet FX feed carries BRL/EUR/MXN/… but not TRY or KRW, so the reference corridor is XLM → tBRL. One maker offer, enough to measure cost, not a market. No dispute logic beyond time.</p></div>
  </div>
</div>""", 8)

# 9 — stellar tools
slide("""
<div class="eyebrow">Which Stellar tools it uses</div>
<h2>Reflector for the price, the DEX for the route, claimable balances for time</h2>
<div class="body">
  <div class="col" style="flex:1.15;">
    <ul>
      <li><b>Reflector SEP-40 oracle</b> — read from Python by simulating <span class="mono">lastprice(Asset::Other("BRL"))</span> over Soroban RPC. Free, read-only, no signing, no Rust toolchain. Every quote is measured against it, and stale feeds raise <span class="mono">stale_price</span> instead of becoming the mid.</li>
      <li><b>Classic DEX</b> — <span class="mono">manage_sell_offer</span> for the maker, <span class="mono">strict_send_paths</span> / <span class="mono">strict_receive_paths</span> for quoting, <span class="mono">path_payment_strict_send</span> / <span class="mono">_receive</span> for settlement.</li>
      <li><b>Claimable balances</b> — time-bound escrow with absolute-time predicates on both claimants: claim now, claim after payday, or sender reclaim after the window.</li>
      <li><b>Friendbot + testnet</b> — free accounts, so anyone can rebuild this corridor in under a minute.</li>
    </ul>
  </div>
  <div class="col" style="flex:0 0 3.7in;">
    <div class="note">We use <b>one</b> ecosystem project, Reflector, and say so. Claimable balances are a Stellar protocol primitive, not a listed ecosystem project, so we do <b>not</b> claim the two-project bonus.</div>
    <div class="card" style="margin-top:11pt;">
      <div class="k">Why not bolt on a second one</div>
      <p style="margin-top:4pt; font-size:9.8pt;">A wrapper around Trustless Work or Passkey Kit that the SDK does not actually rely on would not make the tool better — it would make the demo bigger. The escrow API is on the roadmap, where it can be done properly.</p>
    </div>
  </div>
</div>""", 9)

# 10 — the payout rail (Fystack & Gaian track)
slide("""
<div class="eyebrow">The other half · Stellar Payments with Fystack &amp; Gaian</div>
<h2>A corridor is half a remittance. Someone still has to be paid in their own currency.</h2>
<div class="body">
  <div class="col">
    <div class="card"><h3>What was added</h3><p><span class="mono">corridorkit gaian</span> drives Gaian's v2 payout: <b>quote → order → verify → status</b>. On Stellar (<span class="mono">chainId 148</span>, USDC) with <span class="mono">sourceAsset: XLM</span> the deposit is a <b>path payment</b> — XLM leaves, exact USDC arrives, no USDC balance needed. The same rail the corridor already prices.</p></div>
    <div class="card"><h3>The deposit is checked before it is signed</h3><p>Gaian sends the transaction; we parse it and refuse it unless payer, deposit address, amount, asset, <span class="mono">MEMO_TEXT</span> and expiry all match the order. Every Stellar order pays into one shared address — the memo is the only thing saying whose money it is.</p></div>
  </div>
  <div class="col">
    <div class="card"><h3>What a judge can run now</h3><p><span class="mono">corridorkit gaian selftest</span> runs the whole flow offline — quote, order, deposit check, signing, verify, status — against replayed payloads, in one command, with no key and no money. <b>88 offline tests</b> in total (43 for this rail), CI green.</p></div>
    <div class="note"><b>Where it stops, on purpose.</b> <span class="mono">quote</span>/<span class="mono">order</span> need a KYC-verified user and this kit does not submit KYC — the documents and the identity are the account holder's decision, not a tool's. An unverified user gets <span class="mono">403 USER_NOT_ELIGIBLE</span>, surfaced as <span class="mono">gaian_kyc_required</span>. <span class="mono">parseQr</span> and <span class="mono">exchange-rate</span> are what run live.</div>
  </div>
</div>""", 10)

# 11 — roadmap / close
slide("""
<div class="eyebrow">What comes next</div>
<h2>A corridor is a product decision about basis points. Make it testable before launch.</h2>
<div class="body">
  <div class="col">
    <div class="card">
      <div class="k">Roadmap</div>
      <ul style="margin-top:6pt;">
        <li><b>Fystack MPC wallet</b> as the signer for the Gaian deposit, so the key stops living in an environment variable.</li>
        <li><b>Trustless Work escrow API</b> as a second escrow backend, for conditions beyond time.</li>
        <li><b>SEP-24 / SEP-31 adapter</b>, so a quote can run against a real anchor instead of a synthetic issuer.</li>
        <li><b>Multi-corridor runs</b>: bootstrap BRL, MXN and EUR at once and compare margin, depth and cost.</li>
        <li><b>Mainnet quoting</b> (endpoints already configured; bootstrap stays testnet-only by design).</li>
      </ul>
    </div>
    <p style="margin-top:11pt;">Built for the Open / Builder Tools track: it makes building on Stellar easier for the next wave of builders, and every number in it can be reproduced by anyone with a terminal.</p>
  </div>
  <div class="col" style="flex:0 0 4in;">
    <div class="card">
      <div class="k">Try it</div>
      <div class="linkrow" style="margin-top:5pt;">
        <div>repo&nbsp;&nbsp; github.com/simsue-labs/corridorkit</div>
        <div>demo&nbsp;&nbsp; simsue-labs.github.io/corridorkit</div>
        <div>video&nbsp; …/corridorkit/demo.mp4</div>
        <div>deck&nbsp;&nbsp; …/corridorkit/pitch-deck.pdf</div>
      </div>
    </div>
    <div class="card">
      <div class="k">Contact</div>
      <p style="margin-top:4pt;">Simsue Labs · Hyeokjun Jung<br><span class="mono" style="font-size:9.8pt;">simsue1234@gmail.com</span></p>
    </div>
  </div>
</div>""", 11)

html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>CorridorKit — pitch deck</title>
<style>{CSS}</style>
</head>
<body>
{chr(10).join(SLIDES)}
</body>
</html>
"""

OUT.write_text(html, encoding="utf-8")
print("wrote", OUT, len(html), "bytes,", len(SLIDES), "slides")
