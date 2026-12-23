#!/usr/bin/env bash
# Pick the next ticket for the daily agent: the oldest open `ready-for-agent`
# issue, bugs first, that the repo owner wrote, that has no open blocker or assignee, and
# that nobody is working on yet. Writes `number`, `title` and `body` to
# $GITHUB_OUTPUT, or nothing if there is no work.
#
# Only the issue body is passed on. Anyone can comment on a public repo, so
# comments must never reach the agent.
set -euo pipefail

repo="${GITHUB_REPOSITORY:?}"
owner="${repo%%/*}"
out="${GITHUB_OUTPUT:-/dev/stdout}"

prs="$(gh api "repos/$repo/pulls?state=open&per_page=100")"

# One agent PR at a time, so that reviews keep up.
open_pr="$(jq -r --arg repo "$repo" '
  [.[] | select((.head.repo.full_name // "" | ascii_downcase) == ($repo | ascii_downcase))
       | select(.head.ref | startswith("agent/issue-")) | .number] | first // empty' <<<"$prs")"
if [[ -n "$open_pr" ]]; then
  echo "Agent PR #$open_pr is still open, nothing to do." >&2
  exit 0
fi

# Issues that an open PR says it closes, whoever opened it.
taken="$(jq -r '.[].body // "" | scan("(?i)\\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\\s+#([0-9]+)") | .[0]' <<<"$prs")"

# A leftover branch means the agent already tried. Delete it to allow a retry.
tried="$(gh api "repos/$repo/git/matching-refs/heads/agent/issue-" --jq '.[].ref | ltrimstr("refs/heads/agent/issue-")')"

issues="$(gh api "repos/$repo/issues?state=open&labels=ready-for-agent&sort=created&direction=asc&per_page=100")"
issue="$(jq -c --arg owner "$owner" --arg skip "$taken"$'\n'"$tried" '
  ($skip | split("\n")) as $skip
  | [.[] | select(.pull_request | not)
         | select((.user.login | ascii_downcase) == ($owner | ascii_downcase))
         | select(.assignees | length == 0)
         | select((.issue_dependencies_summary.blocked_by // 0) == 0)
         | select(.number | tostring | IN($skip[]) | not)]
  | sort_by((any(.labels[]?; .name == "bug") | not), .number)
  | first // empty' <<<"$issues")"
if [[ -z "$issue" ]]; then
  echo "No ticket is ready." >&2
  exit 0
fi

delimiter="EOF_$(openssl rand -hex 16)"
{
  jq -r '"number=\(.number)"' <<<"$issue"
  jq -r '"title=\(.title)"' <<<"$issue"
  echo "body<<$delimiter"
  jq -r '.body // ""' <<<"$issue"
  echo "$delimiter"
} >>"$out"
jq -r '"Picked #\(.number): \(.title)"' <<<"$issue" >&2
