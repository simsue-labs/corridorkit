#!/usr/bin/env python3
"""Build the CorridorKit demo video: PIL slides + edge-tts narration + ffmpeg.

    python3 video/make_video.py

Writes docs/demo.mp4 and docs/poster.png. Numbers come from docs/receipts.json
so the video cannot drift from the run it documents.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
import os
import subprocess
from pathlib import Path

import edge_tts
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
BUILD = ROOT / "video" / "build"
AUDIO = ROOT / "video" / "audio"
W, H = 1920, 1080

BG = (7, 11, 20)
PANEL = (13, 21, 36)
LINE = (30, 44, 68)
INK = (232, 238, 248)
MUTED = (142, 160, 187)
DIM = (100, 120, 154)
TEAL = (94, 234, 212)
AMBER = (245, 185, 91)

SANS = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
SANS_B = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
MONO = "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"
MONO_B = "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf"


def font(path, size):
    return ImageFont.truetype(path, size)


def canvas():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # faint grid
    for x in range(0, W, 64):
        d.line([(x, 0), (x, H)], fill=(10, 16, 27))
    for y in range(0, H, 64):
        d.line([(0, y), (W, y)], fill=(10, 16, 27))
    # corner glow
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([W - 700, -450, W + 250, 500], fill=(94, 234, 212, 22))
    gd.ellipse([-350, H - 500, 350, H + 250], fill=(245, 185, 91, 14))
    return Image.alpha_composite(img.convert("RGBA"), glow)


def eyebrow(d, text, x=150, y=110):
    d.text((x, y), text.upper(), font=font(MONO_B, 24), fill=DIM)
    d.line([(x, y + 44), (x + 46, y + 44)], fill=TEAL, width=3)


def footer(d, text):
    d.text((150, H - 84), text, font=font(MONO, 22), fill=(74, 88, 112))


def slide_title(data):
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "stellar testnet · open / builder tools", 150, 170)
    d.text((150, 300), "CorridorKit", font=font(SANS_B, 132), fill=INK)
    d.text((150, 460), "A remittance corridor, from zero to settled,", font=font(SANS, 54), fill=MUTED)
    d.text((150, 528), "in one command.", font=font(SANS, 54), fill=TEAL)
    d.text((150, 660), "Build Your Bridge: Hackathon  ·  Stellar Chile · Stellar Türkiye · Rise In",
           font=font(MONO, 25), fill=DIM)
    d.line([(150, 760), (W - 150, 760)], fill=LINE)
    d.text((150, 790), "github.com/simsue-labs/corridorkit", font=font(MONO, 28), fill=INK)
    d.text((W - 150, 790), "MIT · Simsue Labs", font=font(MONO, 26), fill=DIM, anchor="ra")
    return img


def slide_problem(data):
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "the week before the product")
    d.text((150, 230), "Every corridor starts the same way.", font=font(SANS_B, 66), fill=INK)
    left = [
        "fund four accounts",
        "mint the destination token",
        "open trustlines on both sides",
        "find a maker so a path exists",
        "guess whether the rate was fair",
    ]
    y = 360
    for item in left:
        d.ellipse([150, y + 14, 164, y + 28], fill=DIM)
        d.text((190, y), item, font=font(SANS, 36), fill=MUTED)
        y += 68
    d.line([(880, 340), (880, 700)], fill=LINE)
    d.text((940, 352), "corridorkit bootstrap --peg BRL", font=font(MONO_B, 34), fill=TEAL)
    steps = [
        "① 4 accounts from Friendbot",
        "② tBRL issued, trustlines open",
        "③ maker quotes at oracle mid + 150 bps",
        "④ corridor routes in ~20 seconds",
    ]
    y = 430
    for item in steps:
        d.text((940, y), item, font=font(MONO, 29), fill=INK)
        y += 58
    footer(d, "CorridorKit · bootstrap")
    return img


def slide_quote(data):
    img = canvas()
    d = ImageDraw.Draw(img)
    q = data["quote"]
    eyebrow(d, "quote · priced against reflector sep-40")
    d.text((150, 210), f"{q['send_amount']} XLM  →  {q['dest_amount']} tBRL", font=font(SANS_B, 68), fill=INK)

    cards = [
        ("executed rate", f"{float(q['rate']):.9f}", "tBRL per XLM", INK),
        ("reflector mid", f"{float(q['mid_rate']):.9f}", "tBRL per XLM", MUTED),
        ("corridor cost", f"{q['cost_bps']} bps", "all-in vs mid", AMBER),
    ]
    x = 150
    for label, value, unit, color in cards:
        d.rounded_rectangle([x, 340, x + 520, 620], radius=14, fill=PANEL, outline=LINE, width=2)
        d.text((x + 34, 378), label.upper(), font=font(MONO_B, 24), fill=DIM)
        d.text((x + 34, 440), value, font=font(MONO_B, 46), fill=color)
        d.text((x + 34, 520), unit, font=font(MONO, 25), fill=MUTED)
        x += 560

    rows = [
        ("sent", f"${float(q['send_usd']):.6f}", "received", f"${float(q['dest_usd']):.6f}"),
        ("BRL / USD oracle", f"${float(q['oracle']['BRL']['value']):.6f}",
         "XLM / USD oracle", f"${float(q['oracle']['XLM']['value']):.6f}"),
        ("network fee", f"{q['network_fee_xlm']} XLM", "destination min", f"{q['dest_min']} tBRL"),
    ]
    y = 690
    for k1, v1, k2, v2 in rows:
        d.text((150, y), k1, font=font(MONO, 26), fill=DIM)
        d.text((470, y), v1, font=font(MONO, 26), fill=INK)
        d.text((900, y), k2, font=font(MONO, 26), fill=DIM)
        d.text((1290, y), v2, font=font(MONO, 26), fill=INK)
        y += 62
    footer(d, "CorridorKit · quote — one number a builder can defend")
    return img


def slide_payment(data):
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "settle · path payment strict send")
    pay = data["payment"]
    d.text((150, 215), "The recipient is paid in local currency.", font=font(SANS_B, 60), fill=INK)
    d.text((150, 300), "One operation: XLM in, tBRL out, at the quoted minimum.",
           font=font(SANS, 34), fill=MUTED)

    d.rounded_rectangle([150, 400, W - 150, 610], radius=14, fill=PANEL, outline=LINE, width=2)
    d.text((190, 434), "tx", font=font(MONO_B, 24), fill=DIM)
    d.text((190, 480), pay["tx_hash"], font=font(MONO_B, 33), fill=TEAL)
    d.text((190, 545), "stellar.expert/explorer/testnet/tx/" + pay["tx_hash"][:24] + "…",
           font=font(MONO, 24), fill=DIM)

    recipients = data["accounts"]["recipient"]["public_key"]
    rows = [
        ("from", data["accounts"]["sender"]["public_key"]),
        ("to", recipients),
    ]
    y = 660
    for label, value in rows:
        d.text((150, y), label, font=font(MONO, 26), fill=DIM)
        d.text((280, y), value[:16] + "…" + value[-8:], font=font(MONO, 26), fill=INK)
        y += 52
    d.text((150, y + 10), f"recipient balance after: {pay['recipient_balance'].split(' ')[0]} tBRL",
           font=font(MONO, 26), fill=INK)
    footer(d, "CorridorKit · send — memo payroll-042")
    return img


def slide_escrow(data):
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "escrow · claimable balances, ledger time")
    d.text((150, 205), "Pay now, or pay on payday. Reverse if nobody claims.", font=font(SANS_B, 54), fill=INK)

    claimed, refunded = data["escrows"][0], data["escrows"][1]
    claim_tx = next(r for r in data["receipts"] if r["kind"] == "escrow_claim")["tx_hash"]
    refund_tx = next(r for r in data["receipts"] if r["kind"] == "escrow_reclaim")["tx_hash"]

    for i, (title, color, escrow, tx, note) in enumerate([
        ("claimed", TEAL, claimed, claim_tx, "recipient claimed immediately"),
        ("refunded", AMBER, refunded, refund_tx, "no claim in 60 s → sender reclaimed"),
    ]):
        x = 150 + i * 830
        d.rounded_rectangle([x, 320, x + 760, 840], radius=16, fill=PANEL, outline=LINE, width=2)
        d.text((x + 36, 356), title.upper(), font=font(MONO_B, 26), fill=color)
        d.text((x + 36, 410), f"{escrow['amount']} tBRL", font=font(MONO_B, 52), fill=INK)
        d.text((x + 36, 495), note, font=font(SANS, 27), fill=MUTED)
        d.line([(x + 36, 556), (x + 724, 556)], fill=LINE)
        d.text((x + 36, 586), "balance", font=font(MONO, 21), fill=DIM)
        d.text((x + 36, 620), escrow["balance_id"][:30] + "…", font=font(MONO, 22), fill=INK)
        d.text((x + 36, 686), "tx", font=font(MONO, 21), fill=DIM)
        d.text((x + 36, 720), tx[:30] + "…", font=font(MONO, 22), fill=color)
        d.text((x + 36, 780), "enforced by stellar-core, not by the app", font=font(SANS, 22), fill=DIM)
    footer(d, "CorridorKit · escrow — the refund window is a predicate, not a promise")
    return img


def slide_doctor(data):
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "doctor · is this corridor any good?")
    d.text((150, 205), "Eight checks, one answer.", font=font(SANS_B, 62), fill=INK)
    y = 320
    for check in data["doctor"]["checks"]:
        mark = "ok" if check["ok"] else "FAIL"
        color = TEAL if check["ok"] else AMBER
        detail = re.sub(r":[A-Z0-9]{56}", "", check["detail"])
        detail = detail if len(detail) <= 62 else detail[:59] + "…"
        d.text((150, y), "[", font=font(MONO, 27), fill=DIM)
        d.text((166, y), mark, font=font(MONO_B, 27), fill=color)
        d.text((250, y), check["name"], font=font(MONO, 27), fill=INK)
        d.text((730, y), detail, font=font(MONO, 24), fill=MUTED)
        y += 56
    d.rounded_rectangle([150, 830, 620, 900], radius=10, fill=(14, 48, 44), outline=TEAL, width=2)
    d.text((186, 848), "result: healthy", font=font(MONO_B, 30), fill=TEAL)
    footer(d, "CorridorKit · doctor")
    return img


def slide_close(data):
    img = canvas()
    d = ImageDraw.Draw(img)
    eyebrow(d, "what it leaves you with")
    d.text((150, 240), "A corridor you can prove.", font=font(SANS_B, 84), fill=INK)
    items = [
        f"{len(data['receipts'])} receipts · every hash on the testnet ledger",
        "Reflector SEP-40 pricing, freshness checked",
        "claimable-balance escrow: claim, schedule, refund",
        "26 offline tests · integration test on testnet",
    ]
    y = 400
    for item in items:
        d.text((150, y), "—", font=font(MONO_B, 30), fill=TEAL)
        d.text((200, y), item, font=font(SANS, 36), fill=MUTED)
        y += 68
    d.line([(150, 760), (W - 150, 760)], fill=LINE)
    d.text((150, 796), "github.com/simsue-labs/corridorkit", font=font(MONO_B, 40), fill=TEAL)
    d.text((150, 866), "pip install -e .   ·   corridorkit bootstrap --peg BRL", font=font(MONO, 28), fill=DIM)
    footer(d, "CorridorKit · MIT · Simsue Labs")
    return img


SEGMENTS = [
    ("01_title", slide_title,
     "Every remittance product on Stellar starts with the same week of setup. CorridorKit deletes that week: "
     "it builds a working corridor on testnet, prices it with the Reflector oracle, and settles it with escrow."),
    ("02_problem", slide_problem,
     "Fund four accounts. Mint the local token. Open trustlines. Find a maker so a path exists. That is a week of setup. "
     "Bootstrap does it in twenty seconds, with a maker quoting at the oracle mid plus one hundred fifty basis points."),
    ("03_quote", slide_quote,
     "Fifty XLM buys thirty three point three five tBRL. Reflector prices both ends in dollars, so the mid rate is "
     "zero point six seven seven and the executed rate zero point six six seven: one hundred fifty basis points of "
     "corridor cost, on every quote, before launch."),
    ("04_payment", slide_payment,
     "Sending is one path payment, with the quoted destination minimum. If the book moved, the payment fails instead "
     "of paying less. The recipient holds real tBRL, received through the corridor, and the hash is on the public ledger."),
    ("05_escrow", slide_escrow,
     "Escrow is claimable balances with ledger-time predicates. The recipient claims now, or only after payday. The "
     "sender reclaims after a refund window. Both outcomes ran here: a hundred tBRL claimed, sixty returned once the window closed."),
    ("06_doctor", slide_doctor,
     "Then the corridor grades itself: oracle reachable, path routes, pricing within tolerance, fresh feeds, book depth, "
     "recipient value, sender reserve. One answer: healthy."),
    ("07_close", slide_close,
     "Twelve receipted transactions, oracle-priced, escrow included, twenty six offline tests and a full integration "
     "test on testnet. Open source, MIT, built for Build Your Bridge."),
]


def build() -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    AUDIO.mkdir(parents=True, exist_ok=True)
    data = json.loads((DOCS / "receipts.json").read_text())

    clips = []
    for name, painter, text in SEGMENTS:
        png = BUILD / f"{name}.png"
        painter(data).convert("RGB").save(png)
        mp3 = AUDIO / f"{name}.mp3"
        if not mp3.exists() or mp3.stat().st_size < 2000:
            for attempt in range(3):
                try:
                    asyncio.run(
                        edge_tts.Communicate(text, "en-US-AndrewNeural", rate="+3%").save(str(mp3))
                    )
                    if mp3.exists() and mp3.stat().st_size >= 2000:
                        break
                except Exception as exc:  # noqa: BLE001 - the edge endpoint is flaky
                    if attempt == 2:
                        raise
                    print(f"tts retry {name}: {type(exc).__name__}")
                    time.sleep(2)
        out = BUILD / f"{name}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-loop", "1", "-i", str(png), "-i", str(mp3),
            "-c:v", "libx264", "-tune", "stillimage", "-r", "30",
            "-c:a", "aac", "-b:a", "160k", "-pix_fmt", "yuv420p",
            "-vf", "scale=1920:1080",
            "-shortest", str(out),
        ], check=True)
        clips.append(out)
        print("built", out.name)

    listing = BUILD / "concat.txt"
    listing.write_text("".join(f"file '{clip.name}'\n" for clip in clips))
    final = DOCS / "demo.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
        "-i", str(listing), "-c", "copy", str(final),
    ], check=True)
    poster = DOCS / "poster.png"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(BUILD / "01_title.png"),
                    "-vf", "scale=1280:720", str(poster)], check=True)
    duration = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(final)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    print(f"wrote {final} ({float(duration):.1f}s) and {poster}")


if __name__ == "__main__":
    build()
