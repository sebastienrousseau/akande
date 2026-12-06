#!/usr/bin/env zsh
# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
#
# Tag and publish an akande release after its release-please PR merges.
#
# release-please only maintains the release PR ("skip-github-release"
# in release-please-config.json). This script does the rest, from the
# maintainer's machine, so the tag is signed by the maintainer's key and
# the GitHub release is created by a user identity (which, unlike
# GITHUB_TOKEN, triggers .github/workflows/publish.yml):
#
#   1. find the merged release PR for the version in
#      .release-please-manifest.json on main;
#   2. gate: main's HEAD is that merge, 0 open Dependabot alerts,
#      0 open issues, every check on the merge commit passed, and the
#      Highlights file exists;
#   3. create the signed annotated tag v<ver> ("akande v<ver>"),
#      verify it, push it;
#   4. create the GitHub release "akande <ver>" (Highlights + What's
#      Changed), which triggers publish.yml;
#   5. wait for publish.yml, download its dist artifact, check the
#      files against PyPI's SHA-256, attach them to the release;
#   6. rewrite the notes with the Checksums block and Full Changelog
#      line, and audit the live release;
#   7. relabel the release PR "autorelease: pending" ->
#      "autorelease: tagged", which lets release-please open the next
#      release PR on the next push to main.
#
# Every step checks what already exists first, so a failed run can be
# rerun and resumes where it stopped.
#
# Usage:
#   zsh scripts/release.sh --preflight      # read-only checks
#   zsh scripts/release.sh [--highlights FILE]
#
# The Highlights file holds 2 to 4 bullets, "* **Headline**: text",
# without a heading. Default: /tmp/akande/highlights-v<ver>.md
#
# Environment:
#   AKANDE_REMOTE       git remote to fetch from and push to (origin)
#   AKANDE_SIGNING_KEY  SSH key that signs the tag (~/.ssh/id_ed25519)
#   AKANDE_WAIT_SECS    how long to wait for publish.yml and PyPI (1800)
#
# Written to run under zsh and bash alike (shellcheck checks it as bash).

set -euo pipefail

SCRIPT=$0
REPO=sebastienrousseau/akande
PROJECT=akande
REMOTE=${AKANDE_REMOTE:-origin}
SIGNING_KEY=${AKANDE_SIGNING_KEY:-$HOME/.ssh/id_ed25519}
WAIT_SECS=${AKANDE_WAIT_SECS:-1800}
PENDING_LABEL="autorelease: pending"
TAGGED_LABEL="autorelease: tagged"

PREFLIGHT=0
HIGHLIGHTS=""
FAILS=0
VERSION=""
TAG=""
MAIN_SHA=""
PR_NUMBER=""
MERGE_SHA=""
PR_LABELS=""
PREV_TAG=""
PUBLISH_RUN=""
WORKDIR=""
WHEEL=""
SDIST=""

die() { printf 'release: %s\n' "$*" >&2; exit 1; }
say() { printf '==> %s\n' "$*"; }
pass() { printf '  ok    %s\n' "$*"; }
fail() { printf '  FAIL  %s\n' "$*" >&2; FAILS=$((FAILS + 1)); }

usage() {
  sed -n '/^# Usage:/,/^# Environment:/p' "$1" | sed -e 's/^# \{0,1\}//' -e '$d'
}

parse_args() {
  local script=$1
  shift
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --preflight) PREFLIGHT=1 ;;
      --highlights) [[ $# -ge 2 ]] || die "--highlights needs a file"; HIGHLIGHTS=$2; shift ;;
      -h | --help) usage "$script"; exit 0 ;;
      *) die "unknown argument: $1 (see --help)" ;;
    esac
    shift
  done
}

need_tools() {
  local tool
  for tool in git gh curl python3 shasum ssh-keygen; do
    command -v "$tool" >/dev/null 2>&1 || die "missing tool: $tool"
  done
  gh auth status >/dev/null 2>&1 || die "gh is not authenticated (gh auth login)"
}

# ---------------------------------------------------------------- state

read_version() {
  git show "$REMOTE/main:.release-please-manifest.json" |
    sed -n 's/.*"\.": *"\([0-9][0-9.]*\)".*/\1/p'
}

find_release_pr() {
  local title="chore(main): release $VERSION"
  gh pr list -R "$REPO" --state merged --base main --limit 10 \
    --search "\"$title\" in:title" --json number,title,mergeCommit,labels \
    --jq ".[] | select(.title == \"$title\")
      | [.number, .mergeCommit.oid, (.labels | map(.name) | join(\",\"))] | @tsv" |
    head -n 1
}

load_state() {
  local line
  git fetch --quiet --force "$REMOTE" main --tags
  VERSION=$(read_version)
  [[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "cannot read the version from .release-please-manifest.json"
  TAG="v$VERSION"
  MAIN_SHA=$(git rev-parse "$REMOTE/main")
  HIGHLIGHTS=${HIGHLIGHTS:-/tmp/$PROJECT/highlights-$TAG.md}
  line=$(find_release_pr)
  [[ -n "$line" ]] || return 0
  IFS=$'\t' read -r PR_NUMBER MERGE_SHA PR_LABELS <<<"$line"
  PREV_TAG=$(git describe --tags --abbrev=0 --match 'v[0-9]*' "$MERGE_SHA^")
}

has_label() { [[ ",$PR_LABELS," == *",$1,"* ]]; }

# ---------------------------------------------------------------- tag

# Prints why the tag is not a valid release tag; returns 1 if so.
verify_tag() {
  local kind subject target
  kind=$(git cat-file -t "refs/tags/$TAG" 2>/dev/null) || { echo "missing"; return 1; }
  [[ "$kind" == tag ]] || { echo "lightweight, not annotated"; return 1; }
  subject=$(git for-each-ref --format='%(contents:subject)' "refs/tags/$TAG")
  [[ "$subject" == "$PROJECT $TAG" ]] || { echo "message is '$subject'"; return 1; }
  target=$(git rev-parse "$TAG^{commit}")
  [[ "$target" == "$MERGE_SHA" ]] || { echo "points at $target, not $MERGE_SHA"; return 1; }
  git verify-tag "$TAG" >/dev/null 2>&1 || { echo "signature does not verify (git verify-tag)"; return 1; }
}

remote_tag_object() {
  git ls-remote --tags "$REMOTE" "refs/tags/$TAG" | cut -f1
}

create_tag() {
  say "Creating signed annotated tag $TAG on $MERGE_SHA"
  [[ -f "$SIGNING_KEY" ]] || die "signing key not found: $SIGNING_KEY"
  git -c gpg.format=ssh -c user.signingkey="$SIGNING_KEY" \
    tag -s "$TAG" -m "$PROJECT $TAG" "$MERGE_SHA"
}

ensure_tag() {
  local reason
  git rev-parse -q --verify "refs/tags/$TAG" >/dev/null || create_tag
  reason=$(verify_tag) || die "tag $TAG: $reason; delete or repair it by hand before rerunning"
  pass "tag $TAG is signed, annotated, '$PROJECT $TAG', on $MERGE_SHA"
  if [[ -z "$(remote_tag_object)" ]]; then
    say "Pushing $TAG to $REMOTE"
    git push "$REMOTE" "refs/tags/$TAG"
  fi
  [[ "$(remote_tag_object)" == "$(git rev-parse "refs/tags/$TAG")" ]] ||
    die "$REMOTE has a different $TAG object than the local signed tag"
  pass "$REMOTE has the same $TAG object"
}

# ---------------------------------------------------------------- gates

gate_main_head() {
  if git rev-parse -q --verify "refs/tags/$TAG" >/dev/null; then
    pass "$TAG already exists; main may have moved on"
  elif [[ "$MAIN_SHA" == "$MERGE_SHA" ]]; then
    pass "main HEAD is the merge of #$PR_NUMBER ($MERGE_SHA)"
  else
    fail "main HEAD is $MAIN_SHA, not the merge of #$PR_NUMBER ($MERGE_SHA)"
  fi
}

gate_count() { # $1 = label, $2 = count
  if [[ "$2" == 0 ]]; then pass "0 $1"; else fail "$2 $1"; fi
}

gate_checks() {
  local bad
  bad=$(gh api "repos/$REPO/commits/$MERGE_SHA/check-runs?per_page=100" \
    --jq '[.check_runs[] | select(.status != "completed"
      or ([.conclusion] - ["success", "skipped", "neutral"] | length > 0))
      | "\(.name)=\(.conclusion // .status)"] | join(", ")')
  if [[ -z "$bad" ]]; then pass "all checks on $MERGE_SHA passed"; else fail "checks not green: $bad"; fi
}

gate_highlights() {
  local bullets
  if [[ ! -s "$HIGHLIGHTS" ]]; then
    fail "Highlights file missing: $HIGHLIGHTS (2 to 4 lines '* **Headline**: text')"
    return 0
  fi
  bullets=$(grep -c '^\* \*\*' "$HIGHLIGHTS" || true)
  if [[ "$bullets" -lt 2 || "$bullets" -gt 4 ]]; then
    fail "$HIGHLIGHTS has $bullets bullets, needs 2 to 4"
  elif grep -q -e '—' -e '^#' "$HIGHLIGHTS"; then
    fail "$HIGHLIGHTS holds an em dash or a heading"
  else
    pass "Highlights: $HIGHLIGHTS ($bullets bullets)"
  fi
}

run_gates() {
  local alerts issues
  say "Gates for $TAG (release PR #$PR_NUMBER, previous tag $PREV_TAG)"
  alerts=$(gh api "repos/$REPO/dependabot/alerts?state=open&per_page=100" --jq length)
  issues=$(gh issue list -R "$REPO" --state open --limit 100 --json number --jq length)
  gate_main_head
  gate_count "open Dependabot alerts" "$alerts"
  gate_count "open issues" "$issues"
  gate_checks
  gate_highlights
  [[ "$FAILS" == 0 ]] || die "$FAILS gate(s) failed"
}

# ---------------------------------------------------------------- notes

trim_blank_tail() { awk 'NF { for (; n > 0; n--) print ""; print; next } { n++ }'; }

whats_changed() {
  gh api -X POST "repos/$REPO/releases/generate-notes" \
    -f tag_name="$TAG" -f previous_tag_name="$PREV_TAG" --jq .body |
    grep -v -e '^\*\*Full Changelog\*\*' -e '^<!--' | trim_blank_tail
}

# $1 = output file; $2 = checksums file (optional)
compose_notes() {
  {
    printf '## Highlights ⭐️\n\n'
    trim_blank_tail <"$HIGHLIGHTS"
    printf '\n'
    whats_changed
    printf '\n'
    if [[ -n "${2:-}" ]]; then
      printf '## Checksums\n\nSHA-256 of every asset attached to this release:\n\n```text\n'
      cat "$2"
      printf '```\n\n'
    fi
    printf '**Full Changelog**: https://github.com/%s/compare/%s...%s\n' "$REPO" "$PREV_TAG" "$TAG"
  } >"$1"
  if grep -q '—' "$1"; then die "release notes contain an em dash; fix the source (a PR title?): $1"; fi
}

# ---------------------------------------------------------------- release

ensure_release() {
  if gh release view "$TAG" -R "$REPO" >/dev/null 2>&1; then
    pass "GitHub release $TAG exists"
    return 0
  fi
  say "Creating GitHub release '$PROJECT $VERSION' (triggers publish.yml)"
  compose_notes "$WORKDIR/notes.md"
  gh release create "$TAG" -R "$REPO" --verify-tag \
    --title "$PROJECT $VERSION" --notes-file "$WORKDIR/notes.md"
}

find_publish_run() {
  gh run list -R "$REPO" --workflow publish.yml --limit 20 \
    --json databaseId,headBranch,conclusion \
    --jq "[.[] | select(.headBranch == \"$TAG\")]
      | (map(select(.conclusion == \"success\")) + .) | .[0].databaseId // empty"
}

wait_publish() {
  local waited=0
  say "Waiting for publish.yml on $TAG"
  PUBLISH_RUN=$(find_publish_run)
  while [[ -z "$PUBLISH_RUN" ]]; do
    [[ "$waited" -lt "$WAIT_SECS" ]] ||
      die "no publish.yml run for $TAG; start one: gh workflow run publish.yml -R $REPO --ref $TAG"
    sleep 15
    waited=$((waited + 15))
    PUBLISH_RUN=$(find_publish_run)
  done
  gh run watch "$PUBLISH_RUN" -R "$REPO" --exit-status --interval 30 >/dev/null ||
    die "publish.yml run $PUBLISH_RUN failed: gh run view $PUBLISH_RUN -R $REPO --log-failed"
  pass "publish.yml run $PUBLISH_RUN succeeded"
}

fetch_dist() {
  local count
  WHEEL="$PROJECT-$VERSION-py3-none-any.whl"
  SDIST="$PROJECT-$VERSION.tar.gz"
  gh run download "$PUBLISH_RUN" -R "$REPO" -n dist -D "$WORKDIR/dist"
  count=$(find "$WORKDIR/dist" -type f | wc -l | tr -d ' ')
  [[ "$count" == 2 && -f "$WORKDIR/dist/$WHEEL" && -f "$WORKDIR/dist/$SDIST" ]] ||
    die "dist artifact of run $PUBLISH_RUN is not exactly $WHEEL and $SDIST"
  (cd "$WORKDIR/dist" && shasum -a 256 "$WHEEL" "$SDIST") >"$WORKDIR/checksums.txt"
}

pypi_sha256() { # $1 = file name
  curl -fsSL "https://pypi.org/pypi/$PROJECT/$VERSION/json" 2>/dev/null |
    python3 -I -c 'import json, sys
d = json.load(sys.stdin)
print(next((u["digests"]["sha256"] for u in d["urls"] if u["filename"] == sys.argv[1]), ""))' "$1" ||
    true
}

verify_pypi() {
  local sum name waited=0
  while IFS=' ' read -r sum name; do
    name=${name#\*}
    until [[ "$(pypi_sha256 "$name")" == "$sum" ]]; do
      [[ "$waited" -lt "$WAIT_SECS" ]] || die "PyPI does not serve $name with SHA-256 $sum"
      sleep 15
      waited=$((waited + 15))
    done
    pass "PyPI serves $name with the same SHA-256"
  done <"$WORKDIR/checksums.txt"
}

finish_release() {
  say "Attaching assets and checksums to $TAG"
  gh release upload "$TAG" -R "$REPO" --clobber "$WORKDIR/dist/$WHEEL" "$WORKDIR/dist/$SDIST"
  compose_notes "$WORKDIR/notes.md" "$WORKDIR/checksums.txt"
  gh release edit "$TAG" -R "$REPO" --title "$PROJECT $VERSION" --notes-file "$WORKDIR/notes.md"
}

audit_release() {
  local name body section
  name=$(gh release view "$TAG" -R "$REPO" --json name --jq .name)
  body=$(gh release view "$TAG" -R "$REPO" --json body --jq .body)
  [[ "$name" == "$PROJECT $VERSION" ]] || die "release title is '$name'"
  for section in '## Highlights ⭐️' "## What's Changed" '## Checksums' '**Full Changelog**'; do
    [[ "$body" == *"$section"* ]] || die "release notes lack '$section'"
  done
  [[ "$body" != *'—'* ]] || die "release notes contain an em dash"
  pass "release '$name' has every section, no em dash"
}

relabel_pr() {
  if has_label "$PENDING_LABEL"; then
    gh pr edit "$PR_NUMBER" -R "$REPO" --remove-label "$PENDING_LABEL" --add-label "$TAGGED_LABEL" >/dev/null
  fi
  pass "#$PR_NUMBER is labelled '$TAGGED_LABEL'; release-please opens the next PR on the next push to main"
}

# ---------------------------------------------------------------- reports

report_released() {
  local reason assets
  say "$TAG: release PR #$PR_NUMBER is labelled '$TAGGED_LABEL'"
  if reason=$(verify_tag); then
    pass "tag $TAG is signed, annotated, '$PROJECT $TAG', on $MERGE_SHA"
  else
    fail "tag $TAG: $reason"
  fi
  assets=$(gh release view "$TAG" -R "$REPO" --json name,assets \
    --jq '"\(.name), \(.assets | length) assets"' 2>/dev/null || true)
  if [[ -n "$assets" ]]; then pass "GitHub release: $assets"; else fail "no GitHub release for $TAG"; fi
  [[ "$FAILS" == 0 ]] || die "$TAG is released but not to standard"
}

report_next() {
  local open
  open=$(gh pr list -R "$REPO" --state open --label "$PENDING_LABEL" \
    --json number,title --jq '.[] | "#\(.number) \(.title)"')
  say "No release pending. Open release PR: ${open:-none}"
}

main() {
  parse_args "$SCRIPT" "$@"
  cd "$(dirname "$SCRIPT")/.."
  need_tools
  load_state
  if [[ -z "$PR_NUMBER" ]]; then
    say "$TAG: no merged release PR titled 'chore(main): release $VERSION'"
    report_next
    return 0
  fi
  if has_label "$TAGGED_LABEL"; then
    report_released
    report_next
    return 0
  fi
  has_label "$PENDING_LABEL" || die "#$PR_NUMBER has neither '$PENDING_LABEL' nor '$TAGGED_LABEL'"
  run_gates
  if [[ "$PREFLIGHT" == 1 ]]; then
    say "Preflight passed; run without --preflight to release $TAG"
    return 0
  fi
  WORKDIR=$(mktemp -d)
  ensure_tag
  ensure_release
  wait_publish
  fetch_dist
  verify_pypi
  finish_release
  audit_release
  relabel_pr
  say "$PROJECT $VERSION released"
}

main "$@"
