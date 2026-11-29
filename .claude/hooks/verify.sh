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

# Skip the checks only when the inputs are exactly as they were at the last
# green run. The fingerprint covers what's committed, uncommitted edits and
# untracked files in the paths that affect the output. That way a red commit
# (for example tests committed ahead of their model) is still checked, and
# commits that touch only docs don't trigger a rebuild.
WATCHED="dbt_project data run.py check_output.py requirements.txt"
LAST_GREEN=logs/verify-hook-last-green

fingerprint() {
  {
    git ls-tree -r HEAD -- $WATCHED
    git diff HEAD -- $WATCHED
    git ls-files --others --exclude-standard -- $WATCHED | while IFS= read -r f; do
      echo "$f $(git hash-object "$f")"
    done
  } | git hash-object --stdin
}

CURRENT=$(fingerprint 2>/dev/null)
if [ -n "$CURRENT" ] && [ -f "$LAST_GREEN" ] && [ "$(cat "$LAST_GREEN")" = "$CURRENT" ]; then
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

# Record this state as green so later turns that change nothing can skip.
[ -n "$CURRENT" ] && echo "$CURRENT" > "$LAST_GREEN"
exit 0
