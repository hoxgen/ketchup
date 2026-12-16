#!/usr/bin/env bash
# Install or update Ketchup as systemd user services, reachable only over Tailscale.
#   deploy/install.sh            (run from a checkout; deploys into ~/apps/ketchup)
# Update later: git -C ~/apps/ketchup pull && deploy/install.sh
set -euo pipefail

APP_DIR="$HOME/apps/ketchup"
ENV_FILE="$HOME/.config/ketchup/env"
DATA_DIR="$HOME/.local/share/ketchup"
UNIT_DIR="$HOME/.config/systemd/user"
PORT=8200
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UV="$(command -v uv || echo "$HOME/.local/share/mise/shims/uv")"
[ -x "$UV" ] || { echo "uv not found: install it (mise use -g uv) and rerun." >&2; exit 1; }

if [ ! -d "$APP_DIR/.git" ]; then
    git clone "$(git -C "$SRC_DIR" remote get-url origin)" "$APP_DIR"
fi
(cd "$APP_DIR" && "$UV" sync --no-dev --frozen -q)

mkdir -p "$DATA_DIR" "$(dirname "$ENV_FILE")" "$UNIT_DIR"
if [ ! -f "$ENV_FILE" ]; then
    install -m 600 "$APP_DIR/.env.example" "$ENV_FILE"
    echo "DATABASE_PATH=$DATA_DIR/ketchup.db" >> "$ENV_FILE"
    echo "Created $ENV_FILE: put your LLM_API_KEY there."
fi
# Manual runs in $APP_DIR read the same settings as the services.
ln -sfn "$ENV_FILE" "$APP_DIR/.env"

cp "$APP_DIR"/deploy/ketchup-{web.service,digest.service,digest.timer} "$UNIT_DIR/"
systemctl --user daemon-reload
systemctl --user enable --now ketchup-web.service ketchup-digest.timer
systemctl --user restart ketchup-web.service

# HTTPS on https://<host>.<tailnet>.ts.net:$PORT, tailnet only
if tailscale serve status 2>/dev/null | grep -q "ts.net:$PORT "; then
    :  # already published
elif ! tailscale serve --bg --https="$PORT" "http://127.0.0.1:$PORT" >/dev/null; then
    echo "tailscale serve failed. Allow it once: sudo tailscale set --operator=\$USER, then rerun." >&2
    exit 1
fi
echo "Ketchup: https://$(tailscale status --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))'):$PORT"
