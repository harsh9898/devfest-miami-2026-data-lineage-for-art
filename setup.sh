#!/usr/bin/env bash
# setup.sh: get this kit ready to run, installing only what's missing.
#
#   bash setup.sh           check everything, install what's missing, test offline
#
# What it does, in order:
#   1. Python 3.10+         (installs with Homebrew on a Mac if missing)
#   2. Google Cloud CLI     (installs with Homebrew, or Google's installer)
#   3. .venv                (creates it once, then reuses it)
#   4. Python packages      (pip installs only if an import fails)
#   5. .env                 (checks your key, project and name are set; never prints the key)
#   6. Google Cloud sign-in (for BigQuery; asks before opening a browser)
#   7. BigQuery API         (turns it on in your project if it's off)
#   8. Offline smoke test   (makes a placeholder piece; no API call, no cost)
#
# Safe to run again any time. Run the demo afterwards with: bash run_demo.sh

set -u
cd "$(dirname "$0")"

ok()   { printf "  \033[32mOK\033[0m    %s\n" "$1"; }
warn() { printf "  \033[33mTODO\033[0m  %s\n" "$1"; }
fail() { printf "  \033[31mSTOP\033[0m  %s\n" "$1"; exit 1; }
step() { printf "\n\033[1m%s\033[0m\n" "$1"; }
has()  { command -v "$1" >/dev/null 2>&1; }
OS="$(uname -s)"

# ---------------------------------------------------------------- 1. Python
step "1. Python 3.10 or newer"
PY=""
for c in python3.13 python3.12 python3.11 python3.14 python3.10 python3.15 python3; do
  if has "$c" && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  if [ "$OS" = "Darwin" ] && has brew; then
    echo "  Installing Python with Homebrew..."
    brew install python@3.12 || fail "Homebrew couldn't install Python."
    PY="$(brew --prefix)/bin/python3.12"
  else
    fail "Install Python 3.10+ from python.org (Mac: or install Homebrew from brew.sh), then run bash setup.sh again."
  fi
fi
ok "$($PY --version)"

# --------------------------------------------------------- 2. Google Cloud CLI
step "2. Google Cloud CLI (gcloud)"
if ! has gcloud && [ -x "$HOME/google-cloud-sdk/bin/gcloud" ]; then
  export PATH="$HOME/google-cloud-sdk/bin:$PATH"
fi
if has gcloud; then
  ok "$(gcloud --version 2>/dev/null | head -1)"
else
  if [ "$OS" = "Darwin" ] && has brew; then
    echo "  Installing the Google Cloud CLI with Homebrew..."
    brew install --cask google-cloud-sdk || fail "Homebrew couldn't install gcloud."
    [ -d "$(brew --prefix)/share/google-cloud-sdk/bin" ] && export PATH="$(brew --prefix)/share/google-cloud-sdk/bin:$PATH"
  else
    echo "  Installing the Google Cloud CLI with Google's installer into ~/google-cloud-sdk ..."
    curl -sSL https://sdk.cloud.google.com | bash -s -- --disable-prompts --install-dir="$HOME" \
      || fail "The installer failed. Install it from cloud.google.com/sdk/docs/install, then run bash setup.sh again."
    export PATH="$HOME/google-cloud-sdk/bin:$PATH"
  fi
  has gcloud || fail "gcloud installed but isn't on PATH. Open a new terminal and run bash setup.sh again."
  ok "$(gcloud --version 2>/dev/null | head -1) (new terminals will find it too)"
fi

# ------------------------------------------------------------------- 3. venv
step "3. Python environment (.venv)"
if [ ! -x ".venv/bin/python" ]; then
  "$PY" -m venv .venv || fail "Couldn't create .venv."
  ok "created .venv"
else
  ok ".venv already exists"
fi
VPY=".venv/bin/python"

# --------------------------------------------------------------- 4. packages
step "4. Python packages"
if "$VPY" -c "import google.genai, PIL, google.cloud.bigquery, qrcode" 2>/dev/null; then
  ok "all installed"
else
  echo "  Installing from requirements.txt..."
  "$VPY" -m pip install --quiet --upgrade pip
  "$VPY" -m pip install --quiet -r requirements.txt || fail "pip install failed (check your internet)."
  ok "installed"
fi

# -------------------------------------------------------------------- 5. .env
step "5. Settings (.env)"
envval() { [ -f .env ] && grep -E "^[[:space:]]*$1=" .env | tail -1 | cut -d= -f2- | tr -d '"'"'"' '; }
if [ ! -f .env ]; then
  cp .env.example .env
  warn "made .env from .env.example. Fill in GEMINI_API_KEY and GOOGLE_CLOUD_PROJECT, then run bash setup.sh again."
fi
KEY="$(envval GEMINI_API_KEY)"
PROJECT="$(envval GOOGLE_CLOUD_PROJECT)"
VERTEX="$(envval GOOGLE_GENAI_USE_VERTEXAI)"
if [ -n "$KEY" ] && [ "${KEY#paste}" = "$KEY" ]; then
  ok "GEMINI_API_KEY is set (not shown)"
elif [ "$VERTEX" = "true" ]; then
  ok "using Vertex AI"
else
  warn "GEMINI_API_KEY is empty in .env. Live images won't work until it's set (offline still will)."
fi
if [ -n "$PROJECT" ] && [ "${PROJECT#your-}" = "$PROJECT" ]; then
  ok "GOOGLE_CLOUD_PROJECT = $PROJECT"
else
  PROJECT=""
  warn "GOOGLE_CLOUD_PROJECT is empty in .env. BigQuery steps will be skipped until it's set."
fi
OWNER="$(envval DEMO_OWNER)"
if [ -n "$OWNER" ] && [ "$OWNER" != "YourName" ]; then
  ok "DEMO_OWNER is set"
else
  warn "DEMO_OWNER is empty in .env. Add DEMO_OWNER=Your Name (the guided demo needs it)."
fi

# ------------------------------------------------------- 6. Google sign-in
step "6. Google Cloud sign-in (for BigQuery)"
if [ -z "$PROJECT" ]; then
  warn "skipped: no project in .env"
elif gcloud auth application-default print-access-token >/dev/null 2>&1; then
  ok "signed in"
else
  printf "  Not signed in yet. This opens your browser twice. Sign in now? [y/N] "
  read -r yn
  case "$yn" in
    [Yy]*)
      gcloud auth login --quiet && gcloud config set project "$PROJECT" --quiet \
        && gcloud auth application-default login --quiet \
        && gcloud auth application-default set-quota-project "$PROJECT" --quiet \
        && ok "signed in" || warn "sign-in didn't finish. Run bash setup.sh again to retry."
      ;;
    *) warn "skipped. Run bash setup.sh again when you're ready to sign in." ;;
  esac
fi

# -------------------------------------------------------- 7. BigQuery API
step "7. BigQuery API"
if [ -n "$PROJECT" ] && gcloud auth print-access-token >/dev/null 2>&1; then
  if gcloud services list --enabled --project "$PROJECT" --format="value(config.name)" 2>/dev/null | grep -q '^bigquery.googleapis.com$'; then
    ok "already on in $PROJECT"
  else
    gcloud services enable bigquery.googleapis.com --project "$PROJECT" && ok "turned on in $PROJECT" \
      || warn "couldn't turn it on. Check the project id and that you own it."
  fi
else
  warn "skipped: needs the project and sign-in from steps 5 and 6"
fi

# ---------------------------------------------------- 8. offline smoke test
step "8. Offline smoke test (no API call, no cost)"
if LINEAGE_STORE=lineage_rehearsal "$VPY" lineage_demo.py generate --prompt-id miami_deco --offline >/dev/null; then
  ok "the pipeline works (placeholder saved in lineage_rehearsal/)"
else
  fail "the offline test failed. Run: LINEAGE_STORE=lineage_rehearsal .venv/bin/python lineage_demo.py generate --prompt-id miami_deco --offline"
fi
if [ -f assets/my_photo.jpg ]; then ok "assets/my_photo.jpg found"; else warn "add a photo you took as assets/my_photo.jpg (the remix step needs it)"; fi

printf "\n\033[1mNext:\033[0m\n"
echo "  bash run_demo.sh --offline --skip-bq     the guided demo with placeholder images, free"
echo "  bash run_demo.sh lineage generate --prompt-id miami_deco --open    one real image (about 7 cents)"
echo "  bash run_demo.sh                          the guided demo, live"
