#!/usr/bin/env bash
# One command that proves the prototype: unit tests, offline replay, live check.
set -euo pipefail
cd "$(dirname "$0")"

echo "== unit tests =="
python3 -m unittest discover -s tests -t . 2>&1 | tail -4

echo
echo "== offline replay =="
python3 -m notary.cli replay | tail -3

echo
echo "== live check against the bundled demo peer =="
python3 tools/serve.py --root peer-demo --port 8081 >/tmp/notary-peer.log 2>&1 &
peer=$!
trap 'kill "$peer" 2>/dev/null || true' EXIT
sleep 1
python3 -m notary.cli run http://127.0.0.1:8081 --network menu --approve --out /tmp/notary-live-receipt.json | tail -4
python3 -m notary.cli verify /tmp/notary-live-receipt.json

echo
echo "All checks finished."
