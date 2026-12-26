#!/usr/bin/env bash
# Runs at the start of `pnpm dev`: keeps the devcontainer's Python env and DB in step with the repo.
# The image installs requirements.txt only at build time, so a pull that adds a dependency or a
# migration would otherwise break runserver until a rebuild.
set -euo pipefail
cd "$(dirname "$0")/.."

# Reinstall only when requirements.txt changed: pip re-clones git dependencies on every run.
# The stamp lives in the container (not the repo), so a rebuild resets it.
stamp="${XDG_CACHE_HOME:-$HOME/.cache}/ecomm/requirements.sha256"
current="$(sha256sum requirements.txt | cut -d' ' -f1)"
if [[ ! -f "$stamp" || "$(cat "$stamp")" != "$current" ]]; then
  echo "requirements.txt changed: installing Python dependencies..."
  pip3 --disable-pip-version-check install -q -r requirements.txt
  mkdir -p "$(dirname "$stamp")"
  echo "$current" >"$stamp"
fi

python manage.py migrate --no-input
