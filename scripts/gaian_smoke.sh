#!/usr/bin/env bash
# Live smoke for the Gaian rail: signature accepted, VietQR decoded, rates read,
# a user created and its market status shown. Needs only the sandbox key.
#
#   printf 'GAIAN_API_KEY=gaian_pub_…\nGAIAN_API_SECRET=…\n' >> .env
#   scripts/gaian_smoke.sh
#
# The key pair comes from client-admin.gaian.network → API Keys. `.env` is
# git-ignored; nothing here prints the secret.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi
if [ -z "${GAIAN_API_KEY:-}" ] || [ -z "${GAIAN_API_SECRET:-}" ]; then
  echo "no key: put GAIAN_API_KEY and GAIAN_API_SECRET in .env (or export them)" >&2
  exit 2
fi
PYTHONPATH=src exec python3 -m corridorkit.cli gaian doctor "$@"
