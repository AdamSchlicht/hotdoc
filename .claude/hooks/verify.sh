#!/usr/bin/env bash
# Stop hook: Claude can't declare the work done while the build, the dbt tests
# or the output checks are failing. Exit code 2 blocks the stop and sends the
# message below back to Claude.

input=$(cat)

# If this hook has already sent Claude back once in this turn, let it stop,
# so a problem it can't fix doesn't loop forever. It will be checked again next turn.
if echo "$input" | grep -Eq '"stop_hook_active"[[:space:]]*:[[:space:]]*true'; then
  exit 0
fi

cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/../..}" || exit 0

# Only check when something that affects the output has changed since the last
# commit. Planning and profiling turns don't touch these, and the committed state
# was already checked before it was committed. Untracked files count as changes.
if [ -z "$(git status --porcelain -- dbt_project data run.py 2>/dev/null)" ]; then
  exit 0
fi

# Use the project's virtual environment if there is one.
if [ -x .venv/bin/python ]; then
  PY=.venv/bin/python
elif [ -x venv/bin/python ]; then
  PY=venv/bin/python
else
  PY=python3
fi

export DBT_USE_COLORS=false
mkdir -p logs
BUILD_LOG=logs/verify-hook-build.log
CHECK_LOG=logs/verify-hook-check.log

if ! "$PY" run.py > "$BUILD_LOG" 2>&1; then
  echo "Build failed: python run.py (dbt models and tests). Fix it before finishing. Last lines of the log:" >&2
  tail -n 40 "$BUILD_LOG" >&2
  exit 2
fi

if ! "$PY" check_output.py > "$CHECK_LOG" 2>&1; then
  echo "Output check failed: python check_output.py. Fix it before finishing:" >&2
  cat "$CHECK_LOG" >&2
  exit 2
fi

exit 0
