# Sourced by agent-wrappers.sh and agy-delegate.sh.
# agy_project_for <git-root>: print the id of the agy project registered for that folder, if any.
agy_project_for() {
  jq -r --arg u "file://$1" '
    select([.projectResources.resources[]? | (.folderUri // .gitFolder.folderUri)] | index($u)) | .id
  ' "${GEMINI_HOME:-$HOME/.gemini}"/config/projects/*.json 2>/dev/null | head -n 1 || true
}
