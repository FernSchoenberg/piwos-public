#!/usr/bin/env bash
# Launch the display and apply new fast-forward GitHub updates while it runs.
# Public HTTPS clone: no deploy key or GitHub account required.
set -u
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
export GIT_TERMINAL_PROMPT=0
ssh_cmd="$(git config --get core.sshCommand || printf '%s' ssh)"
export GIT_SSH_COMMAND="${GIT_SSH_COMMAND:-$ssh_cmd -o BatchMode=yes -o ConnectTimeout=10}"
PYTHON="${WEATHER_PYTHON:-/usr/bin/python3}"
INTERVAL="${WEATHER_UPDATE_INTERVAL:-300}"
BRANCH="${WEATHER_BRANCH:-main}"
APP="piwos.py"
APP_PID=
LAST_FAILED=
TMP=
# Private per-launch mailbox: the GUI requests a check, never runs Git itself.
UPDATE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/piwos-update.XXXXXXXX")" || UPDATE_DIR=
if [[ -n "$UPDATE_DIR" ]]; then
    export PIWOS_UPDATE_DIR="$UPDATE_DIR"
else
    unset PIWOS_UPDATE_DIR
fi
LAUNCHER_PATH="$PWD/run-weather.sh"
LAUNCHER_BLOB="$(git hash-object "$LAUNCHER_PATH")"
LAST_FAILURE_STATUS=
update_status() {
    if [[ -n "$UPDATE_DIR" ]]; then
        printf '%s\n' "$1" > "$UPDATE_DIR/status.tmp" &&
            mv -f -- "$UPDATE_DIR/status.tmp" "$UPDATE_DIR/status"
    fi
}
log() { printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >&2; }

stop_app() {
    if [[ -n "${APP_PID}" ]] && kill -0 "$APP_PID" 2>/dev/null; then
        kill "$APP_PID" 2>/dev/null || true
        wait "$APP_PID" 2>/dev/null || true
    fi
    APP_PID=
}
cleanup() {
    stop_app
    if [[ -n "$TMP" ]]; then rm -f -- "$TMP"; fi
    if [[ -n "$UPDATE_DIR" ]]; then rm -rf -- "$UPDATE_DIR"; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

start_app() {
    "$PYTHON" "$APP" "$@" &
    APP_PID=$!
}

check_update() {
    local current target
    update_status checking
    # Consume a coalesced request before fetching; a user click during a check
    # never starts a second Git process.
    if [[ -n "$UPDATE_DIR" ]]; then rm -f -- "$UPDATE_DIR/request"; fi
    if ! git diff --quiet || ! git diff --cached --quiet; then
        log "Local tracked edits found; skipping automatic update."
        update_status local-edits
        return 1
    fi
    if ! timeout 30s git fetch --quiet origin "$BRANCH"; then
        log "Update check failed; keeping the existing weather program."
        update_status fetch-failed
        return 1
    fi
    current="$(git rev-parse HEAD)" || { update_status error; return 1; }
    target="$(git rev-parse FETCH_HEAD)" || { update_status error; return 1; }
    if [[ "$current" == "$target" ]]; then
        update_status up-to-date
        return 1
    fi
    if [[ "$target" == "$LAST_FAILED" && "${1:-auto}" != manual ]]; then
        update_status "${LAST_FAILURE_STATUS:-test-failed}"
        return 1
    fi
    if ! git merge-base --is-ancestor "$current" "$target"; then
        log "Update is not a fast-forward; refusing to overwrite anything."
        LAST_FAILED="$target"
        LAST_FAILURE_STATUS=diverged
        update_status "$LAST_FAILURE_STATUS"
        return 1
    fi
    TMP="$(mktemp --suffix=.py)" || { update_status error; return 1; }
    if ! git show "$target:$APP" > "$TMP" || ! "$PYTHON" "$TMP" --test; then
        log "New version failed its tests; retaining the existing version."
        LAST_FAILED="$target"
        LAST_FAILURE_STATUS=test-failed
        rm -f -- "$TMP"
        TMP=
        update_status "$LAST_FAILURE_STATUS"
        return 1
    fi
    rm -f -- "$TMP"
    TMP=
    if ! git merge --ff-only --quiet "$target"; then
        log "Could not update cleanly; retaining the running display."
        update_status merge-failed
        return 1
    fi
    LAST_FAILED=
    LAST_FAILURE_STATUS=
    log "Installed tested update $(git rev-parse --short HEAD)."
    update_status updated
    return 0
}

# Once this version is running, future launcher changes take effect without
# needing a separate user restart.
reload_launcher_if_changed() {
    local new_blob
    new_blob="$(git hash-object "$LAUNCHER_PATH")" || return 0
    if [[ "$new_blob" != "$LAUNCHER_BLOB" ]]; then
        cleanup
        trap - EXIT INT TERM
        exec bash "$LAUNCHER_PATH" "$@"
    fi
}

# Check once at launch, then on either a GUI request or the periodic timer.
if check_update; then reload_launcher_if_changed "$@"; fi
start_app "$@"
next_check=$(( $(date +%s) + INTERVAL ))
while kill -0 "$APP_PID" 2>/dev/null; do
    sleep 1
    kill -0 "$APP_PID" 2>/dev/null || break
    reason=
    if [[ -n "$UPDATE_DIR" && -e "$UPDATE_DIR/request" ]]; then
        reason=manual
    elif (( $(date +%s) >= next_check )); then
        reason=auto
    fi
    if [[ -n "$reason" ]]; then
        if check_update "$reason"; then
            # Only a tested, successfully installed update triggers a restart.
            if kill -0 "$APP_PID" 2>/dev/null; then
                reload_launcher_if_changed "$@"
                stop_app
                start_app "$@"
            fi
        fi
        next_check=$(( $(date +%s) + INTERVAL ))
    fi
done
wait "$APP_PID" 2>/dev/null
status=$?
APP_PID=
exit "$status"
