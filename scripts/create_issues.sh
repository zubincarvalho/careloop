#!/usr/bin/env bash
# Sync BACKLOG.md to GitHub issues and a Projects board with the gh CLI.
# Run `gh auth refresh -s project` first. Safe to re-run: existing issues are skipped by title.
set -euo pipefail
cd "$(dirname "$0")/.."

OWNER="${GH_OWNER:-zubincarvalho}"
ASSIGNEE="${GH_ASSIGNEE:-zubincarvalho}"
PROJECT_TITLE="CareLoop Backlog"

for p in high medium low; do
  gh label create "priority:$p" --force >/dev/null
done
for m in Alpha Beta Final; do
  gh api "repos/{owner}/{repo}/milestones" -f title="$m" >/dev/null 2>&1 || true
done

project_number=$(gh project list --owner "$OWNER" --format json \
  --jq ".projects[] | select(.title==\"$PROJECT_TITLE\") | .number" | head -1)
if [[ -z "$project_number" ]]; then
  project_number=$(gh project create --owner "$OWNER" --title "$PROJECT_TITLE" --format json --jq .number)
fi
project_id=$(gh project view "$project_number" --owner "$OWNER" --format json --jq .id)
status_field=$(gh project field-list "$project_number" --owner "$OWNER" --format json \
  --jq '.fields[] | select(.name=="Status")')
status_field_id=$(jq -r .id <<<"$status_field")

milestone=""
while IFS= read -r line; do
  if [[ "$line" =~ ^##\ (Alpha|Beta|Final) ]]; then milestone="${BASH_REMATCH[1]}"; continue; fi
  [[ "$line" =~ ^\|\ CL- ]] || continue
  IFS='|' read -r _ id title desc status priority _ <<<"$line"
  id=$(xargs <<<"$id"); title=$(xargs -0 <<<"$title" | xargs); status=$(xargs <<<"$status")
  priority=$(xargs <<<"$priority" | tr '[:upper:]' '[:lower:]'); desc=$(sed 's/^ *//;s/ *$//' <<<"$desc")
  full="$id $title"
  url=$(gh issue list --state all --search "\"$full\" in:title" --json title,url \
    --jq ".[] | select(.title==\"$full\") | .url" | head -1)
  if [[ -z "$url" ]]; then
    url=$(gh issue create --title "$full" --body "$desc" --label "priority:$priority" \
      --milestone "$milestone" --assignee "$ASSIGNEE")
  fi
  item_id=$(gh project item-add "$project_number" --owner "$OWNER" --url "$url" --format json --jq .id)
  option_id=$(jq -r ".options[] | select(.name==\"$status\") | .id" <<<"$status_field")
  if [[ -n "$option_id" ]]; then
    gh project item-edit --id "$item_id" --project-id "$project_id" \
      --field-id "$status_field_id" --single-select-option-id "$option_id" >/dev/null
  fi
  if [[ "$status" == "Done" ]]; then gh issue close "$url" >/dev/null 2>&1 || true; fi
  echo "$full -> $status"
done < BACKLOG.md
