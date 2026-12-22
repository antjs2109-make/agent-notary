#!/usr/bin/env bash
# Agent Notary — one command, local demo.
#
#   ./demo.sh --eval       # 30-second keyless offline evaluation, no servers (needs no network)
#   ./demo.sh              # replay + both origins + a live 7-probe check, then keep the site up
#   ./demo.sh --check-only # replay + live check, no servers kept running
#   ./demo.sh --no-open    # do not try to open a browser
#
# What it does, in order:
#   1. proves the engine: 146 unit tests, twelve recorded peers replayed offline
#   2. starts the notary site   (http://127.0.0.1:8080) — the page a judge opens
#   3. starts the demo peer     (http://127.0.0.1:8081) — the second origin P5/P6 need
#   4. runs a live check against that peer and verifies the receipt offline
#   5. keeps both servers up until Ctrl-C, so the page stays usable
#
# No dependencies, no keys, no network: Python 3.9+ standard library only.

set -uo pipefail
cd "$(dirname "$0")"

PORT="${NOTARY_PORT:-8080}"
PEER_PORT="${NOTARY_PEER_PORT:-8081}"
HOST="${NOTARY_HOST:-127.0.0.1}"
OPEN_BROWSER=1
KEEP_SERVING=1
EVAL_ONLY=0

for arg in "$@"; do
  case "$arg" in
    --eval)       EVAL_ONLY=1 ;;
    --no-open)    OPEN_BROWSER=0 ;;
    --check-only) KEEP_SERVING=0 ;;
    -h|--help)    sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $arg (try --help)" >&2; exit 2 ;;
  esac
done

say()  { printf '\n\033[1m== %s ==\033[0m\n' "$*"; }
fail() { printf '\033[31m%s\033[0m\n' "$*" >&2; }

PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null 2>&1 || { fail "python3 not found. Install Python 3.9+ (no packages needed)."; exit 1; }
"$PY" - <<'EOF' || { fail "Python 3.9 or newer is required."; exit 1; }
import sys
sys.exit(0 if sys.version_info >= (3, 9) else 1)
EOF

# ----------------------------------------------------- 0. keyless offline eval
if [ "$EVAL_ONLY" -eq 1 ]; then
  say "offline keyless evaluation: artifacts, 12 recorded peers, 7 probes, receipts, gate"
  "$PY" -m notary.cli evaluate
  exit $?
fi

# --------------------------------------------------------------------- 1. engine
say "1/4 engine: unit tests"
"$PY" -m unittest discover -s tests -t . 2>&1 | tail -3

say "2/4 engine: offline replay of twelve recorded peers"
"$PY" -m notary.cli replay 2>&1 | tail -2

if [ ! -f site/.well-known/notary-keys.json ]; then
  fail "site/.well-known/notary-keys.json is missing — the replay step should have written it."
  exit 1
fi

# --------------------------------------------------------------------- 2. servers
PEER_PID=""; SITE_PID=""
cleanup() {
  [ -n "$PEER_PID" ] && kill "$PEER_PID" 2>/dev/null
  [ -n "$SITE_PID" ] && kill "$SITE_PID" 2>/dev/null
  wait 2>/dev/null
  printf '\nservers stopped.\n'
}
trap cleanup EXIT INT TERM

port_busy() { "$PY" - "$1" <<'EOF'
import socket, sys
s = socket.socket()
s.settimeout(0.3)
sys.exit(0 if s.connect_ex(("127.0.0.1", int(sys.argv[1]))) == 0 else 1)
EOF
}

say "3/4 servers"
if port_busy "$PEER_PORT"; then
  fail "port $PEER_PORT is already in use. Stop that process or set NOTARY_PEER_PORT."
  fail "  (a live check needs the peer on 8081: the published network names that URL)"
  exit 1
fi
"$PY" tools/serve.py --root peer-demo --host "$HOST" --port "$PEER_PORT" >/tmp/notary-peer.log 2>&1 &
PEER_PID=$!
sleep 1

if port_busy "$PORT"; then
  fail "port $PORT is already in use. Stop that process or set NOTARY_PORT."
  exit 1
fi
"$PY" tools/serve.py --root site --host "$HOST" --port "$PORT" >/tmp/notary-site.log 2>&1 &
SITE_PID=$!
sleep 1

printf '  site   http://%s:%s/            (logs: /tmp/notary-site.log)\n' "$HOST" "$PORT"
printf '  peer   http://%s:%s/            (logs: /tmp/notary-peer.log)\n' "$HOST" "$PEER_PORT"

if command -v curl >/dev/null 2>&1; then
  printf '  manifest: '; curl -s -o /dev/null -w 'HTTP %{http_code}\n' "http://$HOST:$PORT/agent-manifest.json"
fi

# --------------------------------------------------------------------- 3. live check
say "4/4 live check: seven probes against the demo peer, then offline verify"
RECEIPT="${TMPDIR:-/tmp}/notary-live-$$.json"   # portable across GNU and BSD mktemp
set +e
"$PY" -m notary.cli run "http://127.0.0.1:$PEER_PORT" --network menu --approve --out "$RECEIPT" 2>&1 | tail -12
"$PY" -m notary.cli verify "$RECEIPT" 2>&1 | tail -2
LIVE_RC=$?
set -e

if [ "$LIVE_RC" -ne 0 ]; then
  fail "the live check did not pass; see the lines above. The offline replay and the site still work."
fi

if [ "$KEEP_SERVING" -eq 1 ]; then
  if [ "$OPEN_BROWSER" -eq 1 ]; then
    URL="http://$HOST:$PORT/"
    for opener in open xdg-open; do
      command -v "$opener" >/dev/null 2>&1 && { "$opener" "$URL" >/dev/null 2>&1 & break; }
    done
  fi
  cat <<EOF

$(printf '\033[1mOpen http://%s:%s/ and press a recorded peer to watch the seven probes run.\033[0m' "$HOST" "$PORT")

  In the page:  pick a peer -> read the consent dialog -> Start -> watch P1-P7
                -> "Verify this receipt" -> "Copy badge" -> the run is kept in History.
  In a shell:   python3 -m notary.cli run http://127.0.0.1:$PEER_PORT --network menu --approve
                python3 -m notary.cli verify site/receipts/good-peer.json

  The page replays recorded peers (deterministic, offline). The CLI runs the same
  seven probes against a live origin — that is the one that just passed 7 of 7.

  Press Ctrl-C here to stop both servers.
EOF
  wait
fi
