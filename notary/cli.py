"""Command line entry point.

    python3 -m notary.cli evaluate          # 30-second keyless offline evaluation
    python3 -m notary.cli replay            # offline replay + artifacts + demo data
    python3 -m notary.cli run URL --network NAME [--approve]
    python3 -m notary.cli verify RECEIPT.json [--keys KEYS.json]
    python3 -m notary.cli keygen --out DIR

No third-party packages are required.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import ISSUER, SPEC, __version__
from .budget import Limits
from .consent import ConsentRequest
from .evaluate import evaluate_offline, render_report
from .receipt import b64url_decode, b64url_encode, keys_document, ms_from_iso, verify_receipt
from .scenario import (
    DEMO_SEED,
    ISSUED_MS,
    KID,
    DEFAULT_FIXTURES,
    replay_all,
    report_markdown,
)
from .transport import UrlTransport
from .workflow import NotaryWorkflow, RequestRejected
from .probes import CallerConfig

ROOT = Path(__file__).resolve().parent.parent


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _dump(path: Path, value) -> None:
    _write(path, json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False) + "\n")


# ---------------------------------------------------------------------------
# evaluate (offline, keyless)
# ---------------------------------------------------------------------------
def cmd_evaluate(args: argparse.Namespace) -> int:
    report = evaluate_offline(
        site_root=args.site,
        fixtures_root=args.fixtures,
        scenarios_path=args.scenarios,
        replay_again=not args.no_recheck,
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_report(report))
    return 0 if report["ok"] else 1


# ---------------------------------------------------------------------------
# replay
# ---------------------------------------------------------------------------
def cmd_replay(args: argparse.Namespace) -> int:
    out = Path(args.out)
    site = Path(args.site)
    seed = DEMO_SEED
    kid = args.kid or KID
    if args.seed_file:
        if not args.kid:
            print("error: --seed-file needs --kid (the key id keygen published for this seed)", file=sys.stderr)
            return 2
        seed = b64url_decode(Path(args.seed_file).read_text(encoding="utf-8").strip())
        if len(seed) != 32:
            print(f"error: {args.seed_file} is not a 32-byte Ed25519 seed", file=sys.stderr)
            return 2
    report = replay_all(
        fixtures_root=Path(args.fixtures),
        scenarios_path=Path(args.scenarios) if args.scenarios else Path(args.fixtures) / "scenarios.json",
        seed=seed,
        kid=kid,
        issued_ms=ISSUED_MS,
    )
    totals = report["totals"]

    if not args.no_write:
        _dump(out / "replay-report.json", report)
        _write(out / "replay-report.md", report_markdown(report))
        _dump(site / ".well-known" / "notary-keys.json", report["keys"])
        _write(
            out / "keys" / f"{report['kid']}.seed",
            b64url_encode(seed) + "\n",
        )
        _write(out / "keys" / "README.txt", SEED_README)
        if args.badge:
            for scenario in report["scenarios"]:
                _write(site / "badges" / f"{scenario['id']}.svg", scenario["badge_svg"] + "\n")
                _dump(site / "receipts" / f"{scenario['id']}.json", scenario["receipt"])

        demo = {
            "issuer": ISSUER,
            "spec": SPEC,
            "version": __version__,
            "generated_at": report["generated_at"],
            "kid": report["kid"],
            "keys": report["keys"],
            "totals": totals,
            "scenarios": [
                {
                    key: scenario[key]
                    for key in (
                        "id", "note", "ok", "expected", "actual", "verdict", "summary",
                        "checks", "receipt", "trace", "summary_text", "consent",
                        "budget", "badge_svg", "subject", "request",
                    )
                }
                for scenario in report["scenarios"]
            ],
        }
        _dump(site / "demo" / "replay.json", demo)

    _print_table(report)
    if totals["failed"]:
        print(f"\nFAIL: {totals['failed']} scenario(s) did not match their expected result.")
        return 1
    print(f"\nOK: {totals['ok']}/{totals['scenarios']} scenarios matched. "
          f"{totals['pass']} pass / {totals['fail']} fail / {totals['skip']} skip.")
    return 0


def _print_table(report: dict) -> None:
    header = f"{'scenario':<20} {'verdict':<17} " + " ".join(f"{p:<6}" for p in ("P1", "P2", "P3", "P4", "P5", "P6", "P7")) + " match"
    print(header)
    print("-" * len(header))
    for scenario in report["scenarios"]:
        statuses = scenario["actual"]["statuses"]
        cells = " ".join(f"{statuses.get(p, '-'):<6}" for p in ("P1", "P2", "P3", "P4", "P5", "P6", "P7"))
        print(f"{scenario['id']:<20} {scenario['actual']['verdict']:<17} {cells} {'yes' if scenario['ok'] else 'NO'}")


SEED_README = """This folder holds PRIVATE signing seeds. It is git-ignored: never commit or serve it.

notary-2027-01.seed is the demo seed: derived from a fixed, public string on purpose,
so the offline replay produces identical receipts on every machine. The demo key
protects nothing.

notary-2027-02.seed is the deployment key generated with

    python3 -m notary.cli keygen --out site/.well-known --kid notary-2027-02

(its seed was moved here out of the served folder). Re-issue the published receipts with

    python3 -m notary.cli replay --seed-file verification/keys/notary-2027-02.seed --kid notary-2027-02
"""


# ---------------------------------------------------------------------------
# run (live)
# ---------------------------------------------------------------------------
def cmd_run(args: argparse.Namespace) -> int:
    credential = os.environ.get(args.credential_env) if args.credential_env else None
    if args.credential_env and not credential:
        print(f"warning: {args.credential_env} is empty; the key-isolation probe will report no credential configured")

    if args.approve:
        responder = lambda _request: True  # noqa: E731
    elif args.deny:
        responder = lambda _request: False  # noqa: E731
    else:
        def responder(request: ConsentRequest) -> bool:
            print("\nConsent required before contacting a third party")
            print(f"  origin : {request.origin}")
            print(f"  purpose: {request.purpose}")
            print(f"  fields : {', '.join(request.fields) or '(none)'}")
            answer = input("Allow this contact? [y/N] ").strip().lower()
            return answer in ("y", "yes")

    router = args.router
    denied = list(args.deny_origin or [])

    def factory(**kwargs):
        extra_deny = list(kwargs.pop("deny_origins", []))
        return UrlTransport(
            router_url_value=router,
            credential=credential,
            deny_origins=tuple(denied + extra_deny),
            timeout=args.timeout,
            **kwargs,
        )

    from .budget import RealClock  # local import keeps the replay path deterministic

    workflow = NotaryWorkflow(
        clock=RealClock(),
        limits=Limits(),
        transport_factory=factory,
        caller=CallerConfig(router_url=router, model=args.model, credential=credential),
        responder=responder,
        fixtures_root=DEFAULT_FIXTURES,
        peer_policy=list(args.allow_origin) if args.allow_origin else None,
        seed=DEMO_SEED,
        kid=KID,
    )
    try:
        outcome = workflow.run({"base": args.url, "network": args.network})
    except RequestRejected as error:
        print(f"rejected: {error.reason}")
        return 2

    print()
    for result in outcome.results:
        mark = {"pass": "PASS", "fail": "FAIL", "skip": "SKIP"}[result.status]
        print(f"  {result.id}  {mark:<5} {result.ms:>5} ms  {result.title}")
        if result.reason:
            print(f"        {result.reason}")
    print(f"\nverdict: {outcome.verdict}  ({outcome.summary['pass']} pass / "
          f"{outcome.summary['fail']} fail / {outcome.summary['skip']} skip)")
    print(outcome.summary_text)

    destination = Path(args.out) if args.out else ROOT / "verification" / "live-receipt.json"
    _dump(destination, outcome.receipt)
    print(f"\nreceipt written to {destination}")
    print(f"receipt digest: {outcome.receipt['sig']['value'][:24]}...")
    return 0 if outcome.verdict == "pass" else 1


# ---------------------------------------------------------------------------
# verify / keygen
# ---------------------------------------------------------------------------
def cmd_verify(args: argparse.Namespace) -> int:
    receipt = json.loads(Path(args.receipt).read_text("utf-8"))
    keys = json.loads(Path(args.keys).read_text("utf-8"))
    now_ms = ms_from_iso(args.now) if args.now else None
    result = verify_receipt(receipt, keys, now_ms=now_ms, check_expiry=not args.ignore_expiry)
    if not result["ok"]:
        print(f"not verified: {result['reason']}")
        return 1
    if args.require_pass and receipt.get("verdict") != "pass":
        print(f"not verified: the receipt is authentic but its verdict is {receipt.get('verdict')!r}")
        return 1
    suffix = " (expired)" if result.get("expired") else ""
    print(f"verified: {receipt.get('subject', {}).get('base')} - verdict {receipt.get('verdict')}{suffix}")
    return 0


def cmd_keygen(args: argparse.Namespace) -> int:
    seed = os.urandom(32)
    out = Path(args.out)
    kid = args.kid
    document = keys_document(seed, kid, ISSUED_MS)
    _dump(out / "notary-keys.json", document)
    seed_path = out / "keys" / f"{kid}.seed"
    _write(seed_path, b64url_encode(seed) + "\n")
    try:
        seed_path.chmod(0o600)
    except OSError:
        pass
    print(f"public key: {out / 'notary-keys.json'}")
    print(f"private seed: {seed_path} (keep this out of version control)")
    return 0


# ---------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="notary", description="Agent Notary prototype")
    parser.add_argument("--version", action="version", version=f"agent-notary {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    evaluate = sub.add_parser("evaluate", help="offline keyless evaluation of artifacts, replay, receipts and gate")
    evaluate.add_argument("--site", default=str(ROOT / "site"))
    evaluate.add_argument("--fixtures", default=str(DEFAULT_FIXTURES))
    evaluate.add_argument("--scenarios", default=None)
    evaluate.add_argument("--no-recheck", action="store_true", help="skip the second replay that proves determinism")
    evaluate.add_argument("--json", action="store_true", help="print the report as JSON")
    evaluate.set_defaults(func=cmd_evaluate)

    replay = sub.add_parser("replay", help="run every recorded scenario and write artifacts")
    replay.add_argument("--fixtures", default=str(DEFAULT_FIXTURES))
    replay.add_argument("--scenarios", default=None)
    replay.add_argument("--out", default=str(ROOT / "verification"))
    replay.add_argument("--site", default=str(ROOT / "site"))
    replay.add_argument("--no-write", action="store_true", help="print the table only")
    replay.add_argument("--seed-file", default=None, help="base64url Ed25519 seed (from keygen) to sign with instead of the public demo seed")
    replay.add_argument("--kid", default=None, help="key id published for --seed-file (default: the public demo key id)")
    replay.add_argument("--badge", action="store_true", default=True, help=argparse.SUPPRESS)
    replay.set_defaults(func=cmd_replay)

    run = sub.add_parser("run", help="check a live peer site")
    run.add_argument("url")
    run.add_argument("--network", required=True)
    run.add_argument("--router", default="https://router.example/v1")
    run.add_argument("--model", default="qwen3.8-flash")
    run.add_argument("--credential-env", default=None)
    run.add_argument("--allow-origin", action="append", default=None)
    run.add_argument("--deny-origin", action="append", default=None)
    run.add_argument("--approve", action="store_true")
    run.add_argument("--deny", action="store_true")
    run.add_argument("--timeout", type=float, default=10.0)
    run.add_argument("--out", default=None)
    run.set_defaults(func=cmd_run)

    verify = sub.add_parser("verify", help="verify a receipt offline")
    verify.add_argument("receipt")
    verify.add_argument("--keys", default=str(ROOT / "site" / ".well-known" / "notary-keys.json"))
    verify.add_argument("--now", default=None, help="evaluate expiry at this ISO time")
    verify.add_argument("--ignore-expiry", action="store_true")
    verify.add_argument("--require-pass", action="store_true", help="fail unless the receipt verdict is pass")
    verify.set_defaults(func=cmd_verify)

    keygen = sub.add_parser("keygen", help="generate a signing key pair")
    keygen.add_argument("--out", default=str(ROOT / "site" / ".well-known"))
    keygen.add_argument("--kid", default="notary-2027-02")
    keygen.set_defaults(func=cmd_keygen)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
