"""``corridorkit`` command line.

    corridorkit bootstrap --peg BRL
    corridorkit quote 50
    corridorkit send 50 --memo salary
    corridorkit escrow create 100 --deadline 600
    corridorkit doctor

Every command that writes also appends a receipt, so ``corridorkit receipts``
is a full, verifiable history of the corridor.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from .config import get_network
from .errors import CorridorKitError, EscrowError
from .gaian import STELLAR_CHAIN_ID, GaianClient
from .gaian import doctor as gaian_doctor
from .gaian import selftest as gaian_selftest
from .harness import DEFAULT_STATE_PATH, Corridor
from .receipts import ReceiptStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="corridorkit",
        description="Bootstrap, price and settle a Stellar remittance corridor.",
    )
    parser.add_argument("--state", default=DEFAULT_STATE_PATH, help="corridor state file")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")

    # The same two flags are accepted after the subcommand too, so both
    # `corridorkit --json quote 50` and `corridorkit quote 50 --json` work.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--state", default=argparse.SUPPRESS, help="corridor state file")
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="print machine-readable JSON")

    sub = parser.add_subparsers(dest="command", required=True)

    bootstrap = sub.add_parser("bootstrap", parents=[common], help="build a corridor from scratch on testnet")
    bootstrap.add_argument("--network", default="testnet", choices=["testnet", "public"])
    bootstrap.add_argument("--code", default="tBRL", help="corridor token code")
    bootstrap.add_argument("--peg", default="BRL", help="ISO currency the token tracks")
    bootstrap.add_argument("--spread-bps", type=int, default=150, help="maker margin vs oracle mid")
    bootstrap.add_argument("--liquidity", default="300000", help="token amount the maker quotes")
    bootstrap.add_argument("--receipts", default=None, help="receipt file (default beside state)")
    bootstrap.add_argument("--force", action="store_true", help="overwrite an existing state file")
    bootstrap.add_argument("--quiet", action="store_true")

    quote = sub.add_parser("quote", parents=[common], help="quote a payment through the corridor")
    quote.add_argument("amount", help="amount of XLM to send")

    send = sub.add_parser("send", parents=[common], help="execute a quoted path payment")
    send.add_argument("amount", help="amount of XLM to send")
    send.add_argument(
        "--dest-min",
        default=None,
        help="minimum the recipient must receive (the `dest_min` a quote printed); "
        "the payment fails if the book moved below it",
    )
    send.add_argument("--memo", default=None)

    escrow = sub.add_parser("escrow", parents=[common], help="time-bound escrow operations")
    escrow_sub = escrow.add_subparsers(dest="escrow_command", required=True)
    escrow_create = escrow_sub.add_parser("create", help="lock tokens for the recipient")
    escrow_create.add_argument("amount")
    escrow_create.add_argument("--deadline", type=int, default=3600, help="sender refund window in seconds")
    escrow_create.add_argument("--release-in", type=int, default=None, help="recipient may claim only after N seconds")
    escrow_create.add_argument("--memo", default=None)
    escrow_claim = escrow_sub.add_parser("claim", help="recipient claims a balance")
    escrow_claim.add_argument("id")
    escrow_reclaim = escrow_sub.add_parser("reclaim", help="sender refunds a balance")
    escrow_reclaim.add_argument("id")
    escrow_sub.add_parser("list", help="claimable balances for the recipient")

    doctor = sub.add_parser("doctor", parents=[common], help="score the corridor")
    doctor.add_argument("--max-spread-bps", type=int, default=400)

    receipts = sub.add_parser("receipts", parents=[common], help="show the corridor's receipt log")
    receipts.add_argument("--limit", type=int, default=20)

    # -- Gaian payout rail ------------------------------------------------
    gaian = sub.add_parser(
        "gaian",
        parents=[common],
        help="the Gaian stablecoin → local-currency payout rail (quote → order → verify → status)",
    )
    gaian_sub = gaian.add_subparsers(dest="gaian_command", required=True)

    gaian_sub.add_parser("doctor", parents=[common], help="check credentials, signing, QR decoding and the KYC gate")

    gaian_sub.add_parser(
        "selftest",
        parents=[common],
        help="run quote → order → sign → verify → status offline against replayed payloads (no key)",
    )

    gaian_rates = gaian_sub.add_parser("rates", parents=[common], help="indicative fiat-per-USDC rates")
    gaian_rates.add_argument("--country", default=None, help="ISO 3166-1 alpha-2 (VN, PH, BR, …)")
    gaian_rates.add_argument("--settlement", default=None, help="settlement token (default USDC)")

    gaian_qr = gaian_sub.add_parser("qr", parents=[common], help="decode a payment QR (VietQR, PIX, …)")
    gaian_qr.add_argument("qr", help="the QR string")
    gaian_qr.add_argument("--country", default=None)
    gaian_qr.add_argument("--user", default=None, help="userId")
    gaian_qr.add_argument("--email", default=None)

    gaian_user = gaian_sub.add_parser("user", parents=[common], help="create a user and read its market access")
    gaian_user.add_argument("--id", default=None, help="an existing userId; omit to create one")

    gaian_quote = gaian_sub.add_parser("quote", parents=[common], help="price a payout (needs a KYC-verified user)")
    gaian_quote.add_argument("--qr", required=True)
    gaian_quote.add_argument("--amount", required=True, help="amount the beneficiary receives, in fiat")
    gaian_quote.add_argument("--user", default=None, help="userId")
    gaian_quote.add_argument("--email", default=None)
    gaian_quote.add_argument("--country", default=None)
    gaian_quote.add_argument("--chain", type=int, default=STELLAR_CHAIN_ID)
    gaian_quote.add_argument("--settlement", default="USDC")
    gaian_quote.add_argument("--from", dest="from_address", default=None, help="payer Stellar account (G…)")

    gaian_order = gaian_sub.add_parser("order", parents=[common], help="consume a quote; returns the Stellar XDR to sign")
    gaian_order.add_argument("--quote", required=True)
    gaian_order.add_argument("--xlm", action="store_true", help="pay in XLM (path payment, exact USDC delivered)")

    gaian_verify = gaian_sub.add_parser("verify", parents=[common], help="submit the broadcast hash to Gaian")
    gaian_verify.add_argument("--order", required=True)
    gaian_verify.add_argument("--tx", required=True, help="the Stellar transaction hash")

    gaian_status = gaian_sub.add_parser("status", parents=[common], help="order status (optionally until terminal)")
    gaian_status.add_argument("--order", required=True)
    gaian_status.add_argument("--wait", type=float, default=0, help="poll up to N seconds")

    gaian_pay = gaian_sub.add_parser(
        "pay", parents=[common], help="sign + broadcast the order's XDR from the corridor sender, verify, poll"
    )
    gaian_pay.add_argument("--order", required=True)
    gaian_pay.add_argument("--wait", type=float, default=120, help="poll up to N seconds after verify")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "gaian":
            return _dispatch_gaian(args)
        return _dispatch(args, parser)
    except CorridorKitError as exc:
        if args.json:
            print(json.dumps(exc.to_dict(), indent=2))
        else:
            print(f"error [{exc.code}]: {exc.message}", file=sys.stderr)
        return 2


def _dispatch(args, parser) -> int:
    if args.command == "bootstrap":
        network = get_network(args.network)
        if network.name != "testnet":
            raise CorridorKitError(
                "bootstrap funds its four accounts from Friendbot, which exists on testnet "
                "only; mainnet endpoints are configured for quoting, but a mainnet bootstrap "
                "needs pre-funded accounts and is not supported yet"
            )
        receipts = args.receipts or str(Path(args.state).with_name("receipts.jsonl"))
        corridor = Corridor.bootstrap(
            network=network,
            code=args.code,
            peg=args.peg,
            spread_bps=args.spread_bps,
            liquidity=args.liquidity,
            state_path=args.state,
            receipts_path=receipts,
            quiet=args.quiet,
            force=args.force,
        )
        return _emit(args, _corridor_summary(corridor), _print_summary)

    corridor = Corridor.load(args.state)

    if args.command == "quote":
        quote = corridor.quote(args.amount)
        return _emit(args, quote.to_dict(), _print_quote)

    if args.command == "send":
        result = corridor.send(args.amount, memo=args.memo, dest_min=args.dest_min)
        return _emit(args, result, _print_send)

    if args.command == "escrow":
        if args.escrow_command == "create":
            if args.release_in is not None and args.release_in < 0:
                raise EscrowError("release-in cannot be negative; it is a delay in seconds")
            if args.deadline is not None and args.deadline < 0:
                raise EscrowError("deadline cannot be negative; use 0 for no refund window")
            release_at = (
                corridor.ledger_time() + args.release_in if args.release_in else None
            )
            escrow = corridor.escrow(
                args.amount, deadline_seconds=args.deadline, release_at=release_at, memo=args.memo
            )
            return _emit(args, escrow.to_dict(), _print_escrow)
        if args.escrow_command == "claim":
            return _emit(args, corridor.claim(args.id), _print_tx)
        if args.escrow_command == "reclaim":
            return _emit(args, corridor.reclaim(args.id), _print_tx)
        if args.escrow_command == "list":
            items = corridor.claimable()
            return _emit(args, {"claimable": items}, _print_claimable)

    if args.command == "doctor":
        report = corridor.doctor(max_spread_bps=args.max_spread_bps)
        return _emit(args, report, _print_doctor)

    if args.command == "receipts":
        store = ReceiptStore(corridor.state.receipts_path)
        everything = store.all()
        items = everything[-args.limit :] if args.limit > 0 else everything
        return _emit(args, {"summary": store.summary(), "receipts": items}, _print_receipts)

    parser.error(f"unknown command {args.command}")


def _dispatch_gaian(args) -> int:
    client = GaianClient.from_env()

    if args.gaian_command == "doctor":
        report = gaian_doctor(client)
        _emit(args, report, _print_gaian_doctor)
        return 0 if report["ok"] else 2

    if args.gaian_command == "selftest":
        report = gaian_selftest()
        _emit(args, report, _print_gaian_selftest)
        return 0 if report["ok"] else 2

    if args.gaian_command == "rates":
        rates = client.exchange_rates(country=args.country, settlement_currency=args.settlement)
        return _emit(args, {"rates": rates}, _print_gaian_rates)

    if args.gaian_command == "qr":
        info = client.parse_qr(args.qr, country=args.country, user_id=args.user, email=args.email)
        return _emit(args, info, _print_gaian_qr)

    if args.gaian_command == "user":
        if args.id:
            payload = {"userId": args.id, "markets": client.market_access(args.id)}
        else:
            user = client.create_user()
            user_id = user.get("userId")
            payload = {**user, "markets": client.market_access(user_id)} if user_id else user
        return _emit(args, payload, _print_gaian_user)

    if args.gaian_command == "quote":
        quote = client.create_quote(
            qr_string=args.qr,
            amount=args.amount,
            user_id=args.user,
            email=args.email,
            country=args.country,
            chain_id=args.chain,
            settlement_currency=args.settlement,
            from_address=args.from_address,
        )
        return _emit(args, quote.to_dict(), _print_gaian_quote)

    if args.gaian_command == "order":
        order = client.place_order(args.quote, source_asset="XLM" if args.xlm else None)
        return _emit(args, order.to_dict(), _print_gaian_order)

    if args.gaian_command == "verify":
        verification = client.verify_order(args.order, args.tx)
        return _emit(args, verification, _print_gaian_verify)

    if args.gaian_command == "status":
        if args.wait and args.wait > 0:
            order = client.wait_for_settlement(args.order, timeout_s=args.wait)
        else:
            order = client.order_status(args.order)
        return _emit(args, order.to_dict(), _print_gaian_status)

    if args.gaian_command == "pay":
        corridor = Corridor.load(args.state)
        order = client.order_status(args.order)
        result = client.pay(
            order,
            network=corridor.network,
            keypair=corridor.keypair("sender"),
            store=corridor.store,
            timeout_s=args.wait,
        )
        return _emit(args, result, _print_gaian_pay)

    raise CorridorKitError(f"unknown gaian command {args.gaian_command}")


# -- rendering ----------------------------------------------------------


def _emit(args, payload: dict, renderer) -> int:
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        renderer(payload)
    return 0


def _corridor_summary(corridor: Corridor) -> dict:
    return {
        "network": corridor.network.name,
        "corridor": f"XLM → {corridor.asset}",
        "asset": corridor.asset.to_dict(),
        "market": corridor.state.market,
        "accounts": {
            role: {"public_key": account["public_key"]}
            for role, account in corridor.state.accounts.items()
        },
        "receipts": corridor.store.summary(),
    }


def _print_summary(payload: dict) -> None:
    print(f"network   {payload['network']}")
    print(f"corridor  {payload['corridor']}")
    print(f"maker     1 {payload['asset']['code']} = {payload['market']['price_xlm_per_asset']} XLM "
          f"({payload['market']['spread_bps']} bps off mid)")
    for role, account in payload["accounts"].items():
        print(f"  {role:<9} {account['public_key']}")
    print(f"receipts  {payload['receipts']['path']} ({payload['receipts']['total']} so far)")


def _print_quote(payload: dict) -> None:
    usd = f" (${payload['send_usd']})" if payload["send_usd"] else ""
    print(f"send      {payload['send_amount']} XLM{usd}")
    print(f"receive   {payload['dest_amount']} ({payload['destination'].split(':')[0]}) min {payload['dest_min']}")
    print(f"rate      {payload['rate']}")
    if payload["mid_rate"]:
        print(f"mid rate  {payload['mid_rate']}")
        print(f"cost      {payload['cost_bps']} bps vs oracle mid")
    print(f"net fee   {payload['network_fee_xlm']} XLM")
    if payload.get("note"):
        print(f"note      {payload['note']}")


def _print_send(payload: dict) -> None:
    _print_quote(payload["quote"])
    source = "pinned from your quote" if payload.get("pinned") else "from the fresh quote"
    print(f"min       {payload['dest_min']} ({source})")
    print(f"tx        {payload['tx_hash']}")
    print(f"explorer  {payload['explorer']}")
    print(f"recipient {payload['recipient_balance']}")


def _print_escrow(payload: dict) -> None:
    print(f"balance   {payload['balance_id']}")
    print(f"locked    {payload['amount']} {payload['asset']}")
    print(f"claimant  {payload['claimant']}")
    if payload["release_at"]:
        print(f"release   {time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime(payload['release_at']))}")
    if payload["refund_at"]:
        print(f"refund    {time.strftime('%Y-%m-%d %H:%M:%SZ', time.gmtime(payload['refund_at']))}")
    print(f"tx        {payload['tx_hash']}")


def _print_tx(payload: dict) -> None:
    print(f"tx        {payload['tx_hash']}")
    print(f"explorer  {payload['explorer']}")


def _print_claimable(payload: dict) -> None:
    if not payload["claimable"]:
        print("no claimable balances for the recipient")
        return
    for item in payload["claimable"]:
        print(f"{item['amount']:>14} {item['asset']:<12} {item['id']}")


def _print_doctor(payload: dict) -> None:
    print(f"corridor  {payload['corridor']} ({payload['network']})")
    for check in payload["checks"]:
        mark = "ok  " if check["ok"] else "FAIL"
        print(f"  [{mark}] {check['name']:<26} {check['detail']}")
    print(f"result    {'healthy' if payload['ok'] else 'needs attention'}")


def _print_gaian_doctor(payload: dict) -> None:
    print(f"gaian     {payload['base_url']}")
    for check in payload["checks"]:
        mark = "ok  " if check["ok"] else "FAIL"
        print(f"  [{mark}] {check['name']:<18} {check['detail']}")
    print(f"result    {'ready' if payload['ok'] else 'not ready'}")


def _print_gaian_selftest(payload: dict) -> None:
    for step in payload["steps"]:
        mark = "ok  " if step["ok"] else "FAIL"
        print(f"  [{mark}] {step['name']:<14} {step['detail']}")
    print(f"result    {'the whole flow runs' if payload['ok'] else 'a step failed'} (offline, no key, no money)")


def _print_gaian_rates(payload: dict) -> None:
    if not payload["rates"]:
        print("no quotable corridor right now")
        return
    print(f"{'country':<8}{'fiat':<6}{'settle':<8}{'rate':>14}  captured")
    for rate in payload["rates"]:
        print(
            f"{rate.get('country', ''):<8}{rate.get('fiatCurrency', ''):<6}"
            f"{rate.get('settlementCurrency', ''):<8}{rate.get('exchangeRate', ''):>14}  "
            f"{rate.get('capturedAt', '')}"
        )
    print("indicative only — Create Quote is the binding number")


def _print_gaian_qr(payload: dict) -> None:
    print(f"provider  {payload.get('qrProvider')} ({payload.get('country')})")
    print(f"bank bin  {payload.get('bankBin')}")
    print(f"account   {payload.get('accountNumber')}")
    if payload.get("beneficiaryName"):
        print(f"name      {payload['beneficiaryName']}")
    if payload.get("amount"):
        print(f"amount    {payload.get('amount')} {payload.get('currency', '')}")
    if payload.get("purpose"):
        print(f"purpose   {payload['purpose']}")


def _print_gaian_user(payload: dict) -> None:
    print(f"user      {payload.get('userId')}")
    if payload.get("kycStatus"):
        print(f"kyc       {payload['kycStatus']}")
    markets = payload.get("markets") or {}
    if markets:
        opened = [code for code, value in markets.items() if (value or {}).get("status") == "APPROVED"]
        print(f"markets   {len(opened)} approved of {len(markets)} — {', '.join(opened) or 'none'}")
        for code, value in markets.items():
            status = (value or {}).get("status", "?")
            if status != "NOT_STARTED":
                print(f"  {code}  {status}")


def _print_gaian_quote(payload: dict) -> None:
    print(f"quote     {payload['quote_id']}  ({payload['fiat_amount']} {payload['fiat_currency']} → "
          f"{payload['settlement_amount']} {payload['settlement_currency']})")
    print(f"rate      {payload['exchange_rate']} {payload['fiat_currency']} per {payload['settlement_currency']}")
    print(f"fee       ${payload['protocol_fee_usd']} (floor ${payload['minimum_fee_usd']})")
    left = payload.get("seconds_left")
    print(f"expires   {payload['expires_at']}" + (f"  ({left:.0f}s left)" if left is not None else ""))
    beneficiary = payload.get("beneficiary") or {}
    print(f"payee     {beneficiary.get('name') or '(no name)'} · {beneficiary.get('provider')} "
          f"{beneficiary.get('country')} · {beneficiary.get('account')}")


def _print_gaian_order(payload: dict) -> None:
    print(f"order     {payload['order_id']}  {payload['status_label']}")
    print(f"deposit   {payload['deposit_address']}")
    print(f"memo      {payload['memo']}")
    print(f"amount    {payload['settlement_amount']} {payload['settlement_currency']}" +
          (f"  (pay {payload['send_max']} XLM at most)" if payload.get("send_max") else ""))
    print(f"expires   {payload['expires_at']}")
    print("next      sign the returned XDR and broadcast it, then `corridorkit gaian verify`")


def _print_gaian_verify(payload: dict) -> None:
    status = payload.get("status")
    label = payload.get("statusLabel") or payload.get("status_label")
    print(f"verify    {status} ({label})")
    if payload.get("reasonCode"):
        print(f"reason    {payload['reasonCode']}")
    if status == 0:
        print("note      not seen on chain yet (propagation lag) — resubmit the same hash")
    elif status == 1:
        print("note      verified; the payout is queued for settlement")
    elif status == 2:
        print("note      the transaction was found but rejected (amount, recipient or memo)")


def _print_gaian_status(payload: dict) -> None:
    print(f"order     {payload['order_id']}  {payload['status']} {payload['status_label']}")
    if payload.get("settlement_amount"):
        print(f"amount    {payload['settlement_amount']} {payload['settlement_currency']}")
    print(f"terminal  {'yes' if payload.get('terminal') else 'no'}")


def _print_gaian_pay(payload: dict) -> None:
    print(f"order     {payload['order']['order_id']}")
    print(f"tx        {payload['tx_hash']}")
    print(f"explorer  {payload['explorer']}")
    _print_gaian_verify(payload.get("verification") or {})
    _print_gaian_status(payload["status"])


def _print_receipts(payload: dict) -> None:
    summary = payload["summary"]
    print(f"{summary['total']} receipts in {summary['path']}")
    for item in payload["receipts"]:
        print(f"  {item['at']}  {item['kind']:<18} {item['tx_hash'][:12]}…  {item['summary']}")


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
