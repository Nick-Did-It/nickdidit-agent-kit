#!/usr/bin/env bash
set -euo pipefail

# Pre-push safety check for public repositories.
# Scans tracked files for local home paths, private workspace paths, secret patterns,
# and optional literal terms listed one per line in ~/.config/public-check-private.txt.

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"

SELF_REL="scripts/check-public.sh"
FAIL=0

report_matches() {
  local label="$1"
  local pattern="$2"
  local ignore_pattern="${3:-}"
  local hits
  hits="$(git grep -n -I -E "$pattern" -- . ":(exclude)$SELF_REL" || true)"
  if [[ -n "$hits" && -n "$ignore_pattern" ]]; then
    hits="$(printf '%s\n' "$hits" | grep -v -E "$ignore_pattern" || true)"
  fi
  if [[ -n "$hits" ]]; then
    printf 'FAIL [%s]:\n%s\n\n' "$label" "$hits" >&2
    FAIL=1
  fi
}

report_matches "home-path" '(/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+|[A-Za-z]:\\Users\\[A-Za-z0-9._-]+)' '/(Users|home)/example(/|$)'
report_matches "private-workspace-path" '(~/\.t3/|~/\.local/share/|/\.git/worktrees/|smb://|/Volumes/)'
report_matches "secret-token" '(sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----)'

PRIVATE_LIST="${PUBLIC_CHECK_PRIVATE_FILE:-$HOME/.config/public-check-private.txt}"
if [[ -f "$PRIVATE_LIST" ]]; then
  while IFS= read -r term || [[ -n "$term" ]]; do
    [[ -z "$term" || "$term" == \#* ]] && continue
    hits="$(git grep -n -I -i -F -- "$term" . ":(exclude)$SELF_REL" || true)"
    if [[ -n "$hits" ]]; then
      printf 'FAIL [private-term matched in %s line count: %s]\n' "$ROOT" "$(printf '%s\n' "$hits" | wc -l | tr -d ' ')" >&2
      FAIL=1
    fi
  done < "$PRIVATE_LIST"
fi

if [[ "$FAIL" -ne 0 ]]; then
  printf 'Public safety check failed. Review matches before pushing.\n' >&2
  exit 1
fi

printf 'Public safety check passed (%s tracked files checked).\n' "$(git ls-files | wc -l | tr -d ' ')"
