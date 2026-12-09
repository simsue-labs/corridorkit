#!/usr/bin/env python3
"""Build docs/pitch-deck.html (10 slides, 16:9, print-ready) for CorridorKit.

Screenshots come from the live GitHub Pages site (taken 2026-12-09) and are
embedded as JPEG data URIs so the deck file is self-contained.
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


def data_uri(path, width=1500, quality=82):
    im = Image.open(path).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


IMG = {k: data_uri(v) for k, v in SHOTS.items()}

CSS = """
@page { size: 13.333in 7.5in; margin: 0; }
* { box-sizing: border-box; margin: 0; padding: 0; }
:root {
  --ink: #0d1524; --soft: #4b5b73; --line: #d5dde8; --teal: #0d7f74;
  --teal-soft: #e6f4f2; --amber: #a86412; --mono: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
  --sans: "Inter", "Helvetica Neue", -apple-system, "Segoe UI", sans-serif;
}
body { background: #e9edf3; font-family: var(--sans); color: var(--ink); -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.slide {
  width: 13.333in; height: 7.5in; background: #ffffff; padding: 0.62in 0.75in 0.55in;
  position: relative; page-break-after: always; overflow: hidden; display: flex; flex-direction: column;
}
.slide:last-child { page-break-after: auto; }
.eyebrow { font-family: var(--mono); font-size: 10.5pt; letter-spacing: .16em; text-transform: uppercase; color: var(--teal); }
h1 { font-size: 40pt; line-height: 1.02; letter-spacing: -0.02em; font-weight: 650; margin: 10pt 0 8pt; }
h1 .thin { color: var(--soft); font-weight: 400; }
h2 { font-size: 27pt; line-height: 1.08; letter-spacing: -0.015em; font-weight: 650; margin: 6pt 0 6pt; }
h3 { font-size: 12pt; font-weight: 650; margin-bottom: 3pt; }
p, li { font-size: 12.2pt; line-height: 1.42; color: #24303f; }
.lede { font-size: 15pt; line-height: 1.35; color: var(--soft); max-width: 8.1in; }
.mono { font-family: var(--mono); }
.small { font-size: 9.6pt; color: var(--soft); }
.foot { position: absolute; left: 0.75in; right: 0.75in; bottom: 0.3in; display: flex; justify-content: space-between;
        font-family: var(--mono); font-size: 8.4pt; color: #8b9ab0; border-top: 1px solid var(--line); padding-top: 5pt; }
.body { flex: 1; display: flex; gap: 0.42in; min-height: 0; }
.col { flex: 1; min-width: 0; }
ul { list-style: none; }
ul li { padding-left: 14pt; position: relative; margin-bottom: 7pt; }
ul li:before { content: ""; position: absolute; left: 0; top: 6.5pt; width: 5pt; height: 5pt; border-radius: 50%; background: var(--teal); }
ul.dash li:before { width: 8pt; height: 2px; border-radius: 0; top: 9pt; background: #9fb0c6; }
.card { border: 1px solid var(--line); border-radius: 8pt; padding: 12pt 14pt; background: #fbfcfe; }
.card + .card { margin-top: 9pt; }
.k { font-family: var(--mono); font-size: 9pt; letter-spacing: .1em; text-transform: uppercase; color: var(--teal); }
.kv { display: flex; justify-content: space-between; gap: 12pt; padding: 4.5pt 0; border-bottom: 1px dashed #e2e8f0; font-size: 11pt; }
.kv:last-child { border-bottom: 0; }
.kv span:first-child { color: var(--soft); }
.kv b { font-family: var(--mono); font-weight: 600; }
.term { background: #0d1524; border-radius: 8pt; padding: 11pt 13pt; font-family: var(--mono); font-size: 9.6pt;
        line-height: 1.55; color: #d9e4f2; white-space: pre; }
.term .c { color: #5eead4; } .term .a { color: #f5b95b; } .term .m { color: #8ea0bb; }
.shot { width: 100%; border: 1px solid #24304a; border-radius: 6pt; display: block; }
.cap { font-family: var(--mono); font-size: 8.4pt; color: #8b9ab0; margin-top: 4pt; }
.flow { display: flex; align-items: stretch; gap: 7pt; }
.step { flex: 1; border: 1px solid var(--line); border-radius: 7pt; padding: 9pt 9pt; background: #fbfcfe; }
.step .n { font-family: var(--mono); font-size: 8.5pt; color: var(--teal); }
.step h3 { font-size: 10.5pt; margin: 2pt 0 3pt; }
.step p { font-size: 9.2pt; line-height: 1.32; color: #37455a; }
.badge { display: inline-block; font-family: var(--mono); font-size: 8.6pt; color: var(--teal); background: var(--teal-soft);
         border: 1px solid #bfe3dd; border-radius: 20pt; padding: 2.5pt 8pt; margin: 0 5pt 5pt 0; }
.big { font-family: var(--mono); font-size: 40pt; font-weight: 600; letter-spacing: -0.02em; color: var(--teal); line-height: 1; }
.note { border-left: 3pt solid #f0c37a; background: #fdf7ec; padding: 7pt 10pt; font-size: 10.2pt; color: #5b4415; }
a { color: var(--teal); text-decoration: none; }
.title-rule { width: 1.1in; height: 3pt; background: var(--teal); margin: 16pt 0; }
.linkrow { font-family: var(--mono); font-size: 10.4pt; color: #24303f; }
.linkrow div { margin-bottom: 4pt; }
"""

SLIDES = []


def slide(inner, n, label="CorridorKit · Simsue Labs"):
    SLIDES.append(f"""<section class="slide">
{inner}
<div class="foot"><span>{label}</span><span>Build Your Bridge: Hackathon · Open / Builder Tools · {n}/10</span></div>
</section>""")


# 1 — title
slide(f"""
<div style="flex:1; display:flex; flex-direction:column; justify-content:center;">
  <div class="eyebrow">Build Your Bridge: Hackathon · Stellar Chile · Stellar Türkiye · Rise In</div>
  <h1>CorridorKit</h1>
  <div class="title-rule"></div>
  <div class="lede">A Python toolkit and CLI that builds, prices and settles a Stellar payment corridor in one command — and reports what the corridor costs in basis points against the Reflector SEP-40 oracle.</div>
  <div style="margin-top:26pt; display:flex; gap:26pt; align-items:flex-end;">
    <div class="card" style="flex:0 0 4.1in;">
      <div class="k">Team</div>
      <p style="margin-top:4pt;"><b>Simsue Labs</b> · Hyeokjun Jung<br><span class="small">github.com/simsue-labs · MIT licence</span></p>
    </div>
    <div class="card" style="flex:1;">
      <div class="k">Live now</div>
      <p class="mono" style="font-size:10.4pt; margin-top:4pt;">simsue-labs.github.io/corridorkit</p>
      <p class="small">testnet demo · 12 on-chain receipts · 103-second video</p>
    </div>
  </div>
</div>""", 1)

# 2 — problem
slide(f"""
<div class="eyebrow">The problem</div>
<h2>A week of plumbing before the first payment — and still no honest cost number</h2>
<div class="body" style="margin-top:14pt;">
  <div class="col">
    <p class="lede" style="font-size:13pt;">Anyone building remittances on Stellar starts with the same setup: fund accounts, issue the destination token, open trustlines on both sides, find a maker so path payments route at all, and then guess whether the rate they got is good.</p>
    <p style="margin-top:12pt; color:#4b5b73;">Every anchor, wallet and hackathon team rebuilds it. The question “is this rate fair?” usually stays untested until after launch — when it is a support ticket.</p>
  </div>
  <div class="col" style="flex:0 0 4.7in;">
    <div class="card">
      <div class="k">What actually blocks a builder</div>
      <ul style="margin-top:8pt;">
        <li><b>Four funded roles</b> — issuer, maker, sender, recipient — before anything routes.</li>
        <li><b>A market, not a rate</b>: no maker offer, no path; a thin book silently pays less.</li>
        <li><b>One invisible number</b>: FX margin + DEX spread + network fee, all inside “what the recipient got”.</li>
        <li><b>No proof</b>: what happened on chain is not written down, so it cannot be compared.</li>
      </ul>
    </div>
  </div>
</div>""", 2)

# 3 — solution
slide(f"""
<div class="eyebrow">The tool</div>
<h2>One bootstrap. One quote in bps. One receipt per action.</h2>
<div class="body" style="margin-top:10pt;">
  <div class="col" style="flex:1.25;">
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
    <p class="small" style="margin-top:8pt;">Real output from the recorded testnet run, 2026-12-06.</p>
  </div>
  <div class="col" style="flex:0 0 4.2in;">
    <div class="card">
      <div class="k">Who it is for</div>
      <p style="margin-top:5pt;">The engineer at an anchor, wallet or aggregator who must answer <i>“what does this corridor cost, and does settlement work?”</i> before writing product code.</p>
    </div>
    <div class="card">
      <div class="k">Reusable parts</div>
      <p style="margin-top:5pt; font-size:10.6pt;">Library + CLI · typed errors (<span class="mono">quote_error</span>, <span class="mono">stale_price</span>) · <span class="mono">--json</span> everywhere · oracle and pricing maths usable without a corridor.</p>
    </div>
  </div>
</div>""", 3)

# 4 — how it works
slide(f"""
<div class="eyebrow">How it works</div>
<h2>Five components, each one usable on its own</h2>
<div class="flow" style="margin-top:16pt;">
  <div class="step"><div class="n">01</div><h3>Bootstrap</h3><p>Friendbot funds four roles. The issuer mints the corridor token, trustlines open, and the maker publishes an offer at the oracle mid + corridor margin.</p></div>
  <div class="step"><div class="n">02</div><h3>Quote</h3><p>Horizon path finding returns the route; Reflector prices both ends in USD, so the gap to mid becomes the cost in bps.</p></div>
  <div class="step"><div class="n">03</div><h3>Send</h3><p><span class="mono">path_payment_strict_send</span> with the quoted destination minimum: a moved book fails the payment instead of paying less.</p></div>
  <div class="step"><div class="n">04</div><h3>Escrow</h3><p>Claimable balances carry absolute-time predicates: claim now, claim after payday, or reclaim after the refund window.</p></div>
  <div class="step"><div class="n">05</div><h3>Doctor · receipts</h3><p>Eight checks (routing, pricing tolerance, freshness of both feeds, depth, reserve) and a JSONL receipt per state change.</p></div>
</div>
<div style="margin-top:18pt;" class="card">
  <div class="k">Data path</div>
  <p class="mono" style="font-size:9.8pt; margin-top:5pt; color:#37455a;">Friendbot → issuer / maker / sender / recipient → classic DEX (sell offer, path finding) → path payment → claimable balance&nbsp;&nbsp;·&nbsp;&nbsp;Reflector SEP-40 over Soroban RPC (read-only simulation, no signing, no Rust)</p>
</div>
<div class="note" style="margin-top:14pt;">It stops at the sandbox edge on purpose: testnet accounts and a synthetic issuer, no SEP-24/SEP-31 anchor, no KYC, no custody. Escrow is a native claimable balance — ledger-enforced time, not contract logic.</div>""", 4)

# 5 — proof
slide(f"""
<div class="eyebrow">Proof · one real run</div>
<h2>12 receipted transactions on Stellar testnet, every hash public</h2>
<div class="body" style="margin-top:10pt;">
  <div class="col" style="flex:1.45;">
    <img class="shot" src="{IMG['receipts']}" alt="Receipt table from the recorded run">
    <div class="cap">docs/receipts.json rendered by the demo page — bootstrap, issue, maker offer, path payment, escrow claim, escrow reclaim</div>
  </div>
  <div class="col" style="flex:0 0 3.9in;">
    <div class="card">
      <div class="kv"><span>path payment</span><b>7897d78f…c4570e</b></div>
      <div class="kv"><span>escrow claim</span><b>cec24870…48ec35</b></div>
      <div class="kv"><span>reclaim after window</span><b>84606904…0a7731</b></div>
      <div class="kv"><span>measured cost</span><b>150 bps</b></div>
      <div class="kv"><span>network fee</span><b>0.00001 XLM</b></div>
    </div>
    <ul class="dash" class="small" style="margin-top:12pt;">
      <li>The refund is real: a 60-second window, nobody claimed, the sender reclaimed after the predicate opened — and the integration suite proves an early reclaim is refused.</li>
      <li>Every receipt carries tx hash, ledger and explorer link, so a reviewer can check any step without trusting the page.</li>
    </ul>
  </div>
</div>""", 5)

# 6 — live demo
slide(f"""
<div class="eyebrow">Working demo</div>
<h2>Open the page and quote the corridor live — no clone, no keys</h2>
<div class="body" style="margin-top:10pt;">
  <div class="col">
    <img class="shot" src="{IMG['hero']}" alt="CorridorKit landing page">
    <div class="cap">simsue-labs.github.io/corridorkit — hero, terminal transcript of the real run</div>
  </div>
  <div class="col">
    <img class="shot" src="{IMG['quote']}" alt="Live quote widget">
    <div class="cap">“Quote live on testnet” → Horizon strict-send path finding, answered 50 XLM → 33.3493717 tBRL</div>
  </div>
</div>
<p class="small" style="margin-top:12pt;">Re-verified 2026-12-09: the button still returns the maker offer from the testnet DEX, and the receipts table still loads from <span class="mono">receipts.json</span>. The same page embeds the 103-second narrated video.</p>""", 6)

# 7 — the number
slide(f"""
<div class="eyebrow">The number that matters</div>
<h2>Cost in basis points, measured against the mid — not “the rate”</h2>
<div class="body" style="margin-top:12pt;">
  <div class="col">
    <p>A corridor that routes but costs 400 bps is not a product. CorridorKit reports the all-in number on every quote, so the answer arrives before launch, not after.</p>
    <div class="card" style="margin-top:12pt;">
      <div class="k">Formula</div>
      <p class="mono" style="font-size:11pt; margin-top:5pt;">cost_bps = (send + network fee) / (dest × mid) − 1</p>
      <p class="small" style="margin-top:6pt;">on a 50 XLM quote the 0.00001 XLM fee moves it by 0.002 bps — small, but it is in the number, which is the point.</p>
    </div>
    <div class="note" style="margin-top:12pt;"><b>Strict send, enforced on chain:</b> pass the <span class="mono">dest_min</span> your quote printed and a book that moved fails the payment, instead of quietly paying the recipient less.</div>
  </div>
  <div class="col" style="flex:0 0 4.5in;">
    <div class="big">150 bps</div>
    <p class="small" style="margin-bottom:10pt;">measured corridor cost, XLM → tBRL, 2026-12-06</p>
    <div class="card">
      <div class="kv"><span>executed rate</span><b>0.666987434</b></div>
      <div class="kv"><span>Reflector mid</span><b>0.676992246</b></div>
      <div class="kv"><span>BRL (fx feed)</span><b>$0.175345</b></div>
      <div class="kv"><span>XLM (cex feed)</span><b>$0.118708</b></div>
      <div class="kv"><span>network fee</span><b>0.00001 XLM</b></div>
    </div>
    <p class="small" style="margin-top:8pt;">The 150 bps here is the configured maker margin — the tool isolates it, which is exactly what an anchor has to defend when it quotes a customer.</p>
  </div>
</div>""", 7)

# 8 — engineering
slide(f"""
<div class="eyebrow">Engineering</div>
<h2>A tool judges can run, not a demo that only looks finished</h2>
<div class="body" style="margin-top:12pt;">
  <div class="col">
    <div class="card"><h3>Tests</h3><p><b>45 offline tests</b> — amount precision, predicates, the all-in bps arithmetic, oracle wire decoding against a captured payload, freshness rules, Horizon error mapping, transaction recovery, state guards — plus a <b>4-test testnet integration suite</b> that runs the whole corridor. CI: ruff + pytest on Python 3.12, green.</p></div>
    <div class="card"><h3>Correctness under failure</h3><p>Transactions are signed once; a lost response is checked by hash before any resend, so a payment that landed is never sent twice. A failed transaction is never reported as landed — that bug was found by the integration suite and fixed.</p></div>
  </div>
  <div class="col">
    <div class="card"><h3>Secrets and state</h3><p>The state file holds testnet secret keys: created <span class="mono">0600</span> before the first byte, replaced atomically, git-ignored, and written right after account creation so a half-run cannot strand funded accounts.</p></div>
    <div class="card"><h3>Honest limits</h3><p>Testnet only. The testnet FX feed carries BRL/EUR/MXN/… but not TRY or KRW, so the reference corridor is XLM → tBRL. One maker offer, enough to measure cost, not a market. No dispute logic beyond time.</p></div>
  </div>
</div>""", 8)

# 9 — stellar tools
slide(f"""
<div class="eyebrow">Which Stellar tools it uses</div>
<h2>Reflector for the price, the DEX for the route, claimable balances for time</h2>
<div class="body" style="margin-top:14pt;">
  <div class="col">
    <ul>
      <li><b>Reflector SEP-40 oracle</b> — read from Python by simulating <span class="mono">lastprice(Asset::Other("BRL"))</span> over Soroban RPC. Free, read-only, no signing, no Rust toolchain. Every quote is measured against it, and stale feeds raise <span class="mono">stale_price</span> instead of becoming the mid.</li>
      <li><b>Classic DEX</b> — <span class="mono">manage_sell_offer</span> for the maker, <span class="mono">strict_send_paths</span> / <span class="mono">strict_receive_paths</span> for quoting, <span class="mono">path_payment_strict_send</span> / <span class="mono">_receive</span> for settlement.</li>
      <li><b>Claimable balances</b> — time-bound escrow with absolute-time predicates on both claimants: claim now, claim after payday, or sender reclaim after the window.</li>
      <li><b>Friendbot + testnet</b> — free accounts, so anyone can rebuild this corridor in under a minute.</li>
    </ul>
  </div>
  <div class="col" style="flex:0 0 4.0in;">
    <div class="note">We use <b>one</b> ecosystem project, Reflector, and say so. Claimable balances are a Stellar protocol primitive, not a listed ecosystem project, so we do <b>not</b> claim the two-project bonus.</div>
    <div class="card" style="margin-top:12pt;">
      <div class="k">Why not bolt on a second one</div>
      <p style="margin-top:5pt; font-size:10.4pt;">A wrapper around Trustless Work or Passkey Kit that the SDK does not actually rely on would not make the tool better — it would make the demo bigger. The escrow API is on the roadmap, where it can be done properly.</p>
    </div>
  </div>
</div>""", 9)

# 10 — roadmap / close
slide(f"""
<div class="eyebrow">What comes next</div>
<h2>A corridor is a product decision about basis points. Make it testable before launch.</h2>
<div class="body" style="margin-top:12pt;">
  <div class="col">
    <div class="card">
      <div class="k">Roadmap</div>
      <ul style="margin-top:7pt;">
        <li><b>Trustless Work escrow API</b> as a second escrow backend, for conditions beyond time.</li>
        <li><b>SEP-24 / SEP-31 adapter</b>, so a quote can run against a real anchor instead of a synthetic issuer.</li>
        <li><b>Multi-corridor runs</b>: bootstrap BRL, MXN and EUR at once and compare margin and depth.</li>
        <li><b>Mainnet quoting</b> (endpoints already configured; bootstrap stays testnet-only by design).</li>
      </ul>
    </div>
    <p style="margin-top:12pt;">Built for the Open / Builder Tools track: it makes building on Stellar easier for the next wave of builders, and every number in it can be reproduced by anyone with a terminal.</p>
  </div>
  <div class="col" style="flex:0 0 4.6in;">
    <div class="card">
      <div class="k">Try it</div>
      <div class="linkrow" style="margin-top:6pt;">
        <div>repo&nbsp;&nbsp; github.com/simsue-labs/corridorkit</div>
        <div>demo&nbsp; simsue-labs.github.io/corridorkit</div>
        <div>video simsue-labs.github.io/corridorkit/demo.mp4</div>
        <div>deck&nbsp;&nbsp; …/corridorkit/pitch-deck.pdf</div>
      </div>
    </div>
    <div class="card">
      <div class="k">Contact</div>
      <p style="margin-top:5pt;">Simsue Labs · Hyeokjun Jung<br><span class="mono" style="font-size:10.4pt;">simsue1234@gmail.com</span></p>
    </div>
  </div>
</div>""", 10)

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
print("wrote", OUT, len(html), "bytes")
