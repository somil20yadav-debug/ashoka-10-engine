#!/usr/bin/env bash
# Ashoka-10 Engine (A10) — one-line installer for Linux / macOS.
#
#   curl -fsSL https://raw.githubusercontent.com/somil20yadav-debug/ashoka-10-engine/main/install.sh | bash
#
# What it does: clones the repo (or pulls if it is already here), creates a
# local .venv, installs A10 into it, and runs `a10 doctor`. Re-running the
# same command updates an existing install. Nothing is installed globally.
#
# Options:  --dry-run    print the steps without changing anything
#           --skip-deps  clone/update + venv only, skip pip install + doctor
# Env:      A10_REPO_URL  override the git URL (forks / local mirrors)
#           A10_DIR       install directory (default: ./ashoka-10-engine)
set -eu

REPO_URL="${A10_REPO_URL:-https://github.com/somil20yadav-debug/ashoka-10-engine.git}"
INSTALL_DIR="${A10_DIR:-ashoka-10-engine}"
DRY_RUN=0
SKIP_DEPS=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --skip-deps) SKIP_DEPS=1 ;;
    *) echo "Unknown option: $arg (use --dry-run or --skip-deps)" >&2; exit 2 ;;
  esac
done

run() {
  echo "+ $*"
  if [ "$DRY_RUN" -eq 0 ]; then "$@"; fi
}

# --- Python >= 3.10 (pyproject.toml requires-python) -----------------------
PYTHON=""
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1; then PYTHON="$candidate"; break; fi
done
if [ -z "$PYTHON" ]; then
  echo "Python not found. Install Python 3.10+ from https://www.python.org/downloads/ and re-run." >&2
  exit 1
fi
if ! "$PYTHON" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "A10 needs Python 3.10+; found $("$PYTHON" --version 2>&1). Please upgrade and re-run." >&2
  exit 1
fi
echo "Using $("$PYTHON" --version 2>&1)"

# --- Get the code -----------------------------------------------------------
if [ -f pyproject.toml ] && grep -q 'name = "ashoka-10-engine"' pyproject.toml; then
  echo "Already inside the A10 repo — installing in place."
elif [ -d "$INSTALL_DIR/.git" ]; then
  echo "Existing install found in ./$INSTALL_DIR — updating it."
  run git -C "$INSTALL_DIR" pull --ff-only
  cd "$INSTALL_DIR"
else
  run git clone "$REPO_URL" "$INSTALL_DIR"
  if [ "$DRY_RUN" -eq 0 ]; then cd "$INSTALL_DIR"; fi
fi

# --- Virtual environment + install -----------------------------------------
if [ ! -x .venv/bin/python ]; then
  run "$PYTHON" -m venv .venv
fi
if [ "$SKIP_DEPS" -eq 0 ]; then
  run .venv/bin/python -m pip install --upgrade pip
  run .venv/bin/python -m pip install -e .
  echo
  echo "Running a10 doctor (health check)..."
  if [ "$DRY_RUN" -eq 0 ]; then
    .venv/bin/a10 doctor || echo "Doctor reported something to fix — see above. The install itself finished."
  else
    echo "+ .venv/bin/a10 doctor"
  fi
fi

echo
echo "Done. Next steps:"
echo "  cd ${INSTALL_DIR}        # if you are not already there"
echo "  .venv/bin/a10 demo       # offline demo, no API key needed"
echo "  .venv/bin/a10 wizard     # write a script, one question at a time"
echo "Update later by re-running the same one-line install command."
