#!/bin/sh
# Anonymity check for this public repository.
#
# Scans the git index (every tracked file plus whatever is staged) for:
#   - IPv4 addresses other than 127.0.0.1, 0.0.0.0, 255.255.255.255 and the documentation
#     ranges 192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24;
#   - email addresses other than noreply and example.com/org/net ones;
#   - private keys and token-shaped strings;
#   - every extended regex in the optional, untracked .anon-patterns.local (one per line,
#     blank lines and lines starting with # ignored, matched case-insensitively), so an
#     operator can block their own hostnames without publishing them.
# Prints file:line findings and exits 1 when there are any, 0 otherwise.
set -u
cd "$(git rev-parse --show-toplevel)" || exit 2

LOCAL=.anon-patterns.local
tmp=$(mktemp) || exit 2
out=$(mktemp) || exit 2
trap 'rm -f "$tmp" "$out"' EXIT
report() { # $1 = reason; findings as file:line:text on stdin
    while IFS= read -r line; do
        printf '%s: %s\n' "$1" "$line" >> "$out"
    done
}

# Search the index, not the work tree: that is exactly what a commit (or a CI checkout) contains.
scan() { git grep --cached -n -I "$@" -- . 2>/dev/null; }

IP_ALLOWED='^(127\.0\.0\.1|0\.0\.0\.0|255\.255\.255\.255|192\.0\.2\.[0-9]+|198\.51\.100\.[0-9]+|203\.0\.113\.[0-9]+)$'
scan -o -w -E '([0-9]{1,3}\.){3}[0-9]{1,3}' > "$tmp"
while IFS= read -r line; do
    ip=${line##*:}
    printf '%s\n' "$ip" | grep -qE "$IP_ALLOWED" || printf '%s\n' "$line"
done < "$tmp" | report "ip address"

scan -o -E '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' > "$tmp"
grep -viE ':(noreply@[A-Za-z0-9.-]+|[A-Za-z0-9._%+-]+@users\.noreply\.github\.com|[A-Za-z0-9._%+-]+@example\.(com|org|net)|git@github\.com)$' "$tmp" \
    | report "email address"

scan -E -e '-----BEGIN [A-Z ]*PRIVATE KEY-----' \
    -e 'gh[pousr]_[A-Za-z0-9]{36}' -e 'github_pat_[A-Za-z0-9_]{22,}' \
    -e 'AKIA[0-9A-Z]{16}' -e 'xox[abprs]-[A-Za-z0-9-]{10,}' -e 'sk-[A-Za-z0-9_-]{20,}' \
    -e '[0-9]{8,10}:AA[A-Za-z0-9_-]{33}' -e 'glpat-[A-Za-z0-9_-]{20}' \
    | report "secret-looking string"

if [ -f "$LOCAL" ]; then
    grep -vE '^[[:space:]]*(#|$)' "$LOCAL" > "$tmp"
    if [ -s "$tmp" ]; then
        git grep --cached -n -I -i -E -f "$tmp" -- . 2>/dev/null | report "local deny-list"
    fi
fi

if [ -s "$out" ]; then
    cat "$out"
    echo "check-anon: findings above; remove them before committing." >&2
    exit 1
fi
echo "check-anon: clean"
