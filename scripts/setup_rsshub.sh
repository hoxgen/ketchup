#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
ENV_FILE="$PROJECT_DIR/.env"

echo "=== Ketchup RSSHub Setup ==="

# Check Docker
if ! command -v docker &>/dev/null; then
    echo ""
    echo "ERROR: Docker is not installed."
    echo "Install it with:"
    echo "  sudo apt-get update && sudo apt-get install -y docker.io docker-compose-plugin"
    echo "  sudo usermod -aG docker \$USER  # then log out and back in"
    exit 1
fi

if ! docker compose version &>/dev/null 2>&1; then
    echo ""
    echo "ERROR: 'docker compose' (v2 plugin) is not available."
    echo "Install with: sudo apt-get install -y docker-compose-plugin"
    exit 1
fi

echo "Docker found: $(docker --version)"

# Check Twitter cookies in .env
if [ ! -f "$ENV_FILE" ]; then
    echo "ERROR: .env file not found at $ENV_FILE"
    exit 1
fi

AUTH_TOKEN=$(grep -E '^TWITTER_AUTH_TOKEN=' "$ENV_FILE" | cut -d= -f2- | tr -d '[:space:]')
CT0=$(grep -E '^TWITTER_CT0=' "$ENV_FILE" | cut -d= -f2- | tr -d '[:space:]')

if [ -z "$AUTH_TOKEN" ] || [ -z "$CT0" ]; then
    echo ""
    echo "WARNING: Twitter cookies are not set in .env"
    echo "To get them:"
    echo "  1. Log in to x.com in your browser"
    echo "  2. Open DevTools -> Application -> Cookies -> https://x.com"
    echo "  3. Copy the value of 'auth_token' into TWITTER_AUTH_TOKEN"
    echo "  4. Copy the value of 'ct0' into TWITTER_CT0"
    echo ""
    echo "RSSHub will start but Twitter feeds will return errors until cookies are set."
fi

# Start RSSHub
echo ""
echo "Starting RSSHub..."
cd "$PROJECT_DIR"
docker compose up -d rsshub

echo "Waiting for RSSHub to be ready..."
for i in $(seq 1 15); do
    if curl -sf http://localhost:1200 -o /dev/null 2>/dev/null; then
        echo "RSSHub is up."
        break
    fi
    if [ "$i" -eq 15 ]; then
        echo "ERROR: RSSHub did not respond after 15 seconds."
        docker compose logs rsshub
        exit 1
    fi
    sleep 1
done

# Smoke-test one feed (doesn't require auth)
echo ""
echo "Testing RSSHub endpoint..."
STATUS=$(curl -s -o /dev/null -w "%{http_code}" "http://localhost:1200/")
echo "  GET http://localhost:1200/ -> HTTP $STATUS"

if [ -n "$AUTH_TOKEN" ] && [ -n "$CT0" ]; then
    echo "  Testing Twitter feed for lukew..."
    FEED_STATUS=$(curl -s -o /dev/null -w "%{http_code}" "http://localhost:1200/twitter/user/lukew")
    echo "  GET http://localhost:1200/twitter/user/lukew -> HTTP $FEED_STATUS"
    if [ "$FEED_STATUS" != "200" ]; then
        echo "  WARNING: Twitter feed returned non-200. Check cookie values in .env."
    fi
fi

echo ""
echo "Done. RSSHub is running on http://localhost:1200"
echo "Manage with: docker compose up/down/logs rsshub"
