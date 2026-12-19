#!/bin/sh
# Runs every docket page browser test (tests/test_*_browser.py). Run it after any change to docket.html,
# before committing. It fails loudly, never skips: a missing uv or browser is an error, not a pass.
set -u
cd "$(dirname "$0")/.." || exit 2
PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "FAIL: uv is not installed, so the browser tests can't run. Install it: curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
  exit 2
fi
if ! uv run -q --with 'playwright>=1.50,<2' python -c 'from playwright.sync_api import sync_playwright as s
with s() as p:
    try: p.chromium.launch(channel="chrome").close()
    except Exception: p.chromium.launch().close()' >/dev/null 2>&1; then
  echo "FAIL: no browser Playwright can launch. Install one: uv run --with playwright playwright install chromium" >&2
  exit 2
fi
failed=""
for t in tests/test_*_browser.py; do
  echo "== $t"
  uv run -q "$t" || failed="$failed $t"
done
if [ -n "$failed" ]; then echo "FAIL:$failed" >&2; exit 1; fi
echo "All browser tests passed."
