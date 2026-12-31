#!/usr/bin/env bash
set -euo pipefail

# Pre-push safety check for public repositories.
# Scans tracked files and every added line in history for local home paths, private
# workspace paths, email addresses, secret patterns, and optional literal terms listed
# one per line in ~/.config/public-check-private.txt. Also checks commit identities.
# Run it after `git add` and `git commit`: untracked files are not scanned.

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
  # Added lines anywhere in history, so text removed in a later commit still fails.
  local past
  past="$(git log --all -p --no-color --format='commit %h' -- . ":(exclude)$SELF_REL" \
    | grep -E '^\+[^+]' | grep -E -- "$pattern" | sed 's/^/history: /' || true)"
  hits="$(printf '%s\n%s' "$hits" "$past" | sed '/^$/d')"
  if [[ -n "$hits" && -n "$ignore_pattern" ]]; then
    # Remove only the allowed text, then keep lines that still match.
    hits="$(printf '%s\n' "$hits" | sed -E "s#$ignore_pattern##g" | grep -E -- "$pattern" || true)"
  fi
  if [[ -n "$hits" ]]; then
    local count
    count="$(printf '%s\n' "$hits" | wc -l | tr -d ' ')"
    printf 'FAIL [%s]: %s matching line(s) in tracked files or history. Matched text is hidden.\n' "$label" "$count" >&2
    FAIL=1
  fi
}

report_matches "home-path" '(/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+|[A-Za-z]:\\Users\\[A-Za-z0-9._-]+)' '/(Users|home)/example(/|$)'
report_matches "private-workspace-path" '(~/\.t3/|~/\.local/share/|/\.git/worktrees/|smb://|/Volumes/|[A-Za-z0-9-]+\.ts\.net)'
report_matches "email-address" '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' '[A-Za-z0-9._%+-]+@(users\.noreply\.github\.com|example\.(com|org))'
report_matches "secret-token" '(sk-[A-Za-z0-9_-]{20,}|[rs]k_(live|test)_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{35}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----)'

bad_ids="$(git log --all --format='%ae%n%ce' | sort -u | grep -v -E '(^noreply@github\.com|@users\.noreply\.github\.com)$' || true)"
if [[ -n "$bad_ids" ]]; then
  printf 'FAIL [commit-identity]: %s commit email(s) are not a GitHub noreply address. See: git log --all --format="%%ae %%ce"\n' "$(printf '%s\n' "$bad_ids" | wc -l | tr -d ' ')" >&2
  FAIL=1
fi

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
