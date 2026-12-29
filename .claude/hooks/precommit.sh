#!/bin/sh
# PreToolUse(Bash) hook: runs before every Bash command an agent issues and, when the command is a
# `git commit`, blocks it (exit 2) on either of:
#   1. anonymity findings from scripts/check-anon.sh (the index, plus .anon-patterns.local);
#   2. staged changes under src/ without a staged change under .agent/features/ (spec drift),
#      unless the command carries SPEC_NOT_NEEDED=1 (see AGENTS.md).
# The hook sees the index as it is *before* the command runs: stage in one command, commit in the next.
# POSIX sh; jq is used when present, otherwise the raw hook JSON is searched.
INPUT=$(cat)
if command -v jq >/dev/null 2>&1; then
    CMD=$(printf '%s' "$INPUT" | jq -r '.tool_input.command // empty' 2>/dev/null)
else
    CMD=$INPUT
fi
printf '%s' "$CMD" | grep -qE '(^|[^[:alnum:]_-])git([[:space:]]+-C[[:space:]]+[^[:space:]]+|[[:space:]]+-[^[:space:]]+)*[[:space:]]+commit([[:space:]]|$|")' || exit 0

cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
git rev-parse --git-dir >/dev/null 2>&1 || exit 0

if ! FINDINGS=$(scripts/check-anon.sh 2>&1); then
    printf 'BLOCKED: anonymity check failed — this repository is public.\n%s\n' "$FINDINGS" >&2
    exit 2
fi

STAGED=$(git diff --cached --name-only)
SRC=$(printf '%s\n' "$STAGED" | grep -c '^src/')
SPEC=$(printf '%s\n' "$STAGED" | grep -c '^\.agent/features/.*\.md$')
if [ "$SRC" -gt 0 ] && [ "$SPEC" -eq 0 ] && ! printf '%s' "$CMD" | grep -q 'SPEC_NOT_NEEDED=1'; then
    echo "BLOCKED: src/ is staged without a change under .agent/features/ (spec drift is a bug). Update the matching spec in this commit; for a change with no observable effect, prefix the command with SPEC_NOT_NEEDED=1." >&2
    exit 2
fi
exit 0
