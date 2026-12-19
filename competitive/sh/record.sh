# Bash interactive command recording.
[[ $- == *i* ]] || return 0
__ecpp_record_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
__ecpp_record_file="$__ecpp_record_root/log.txt"

record() {
    (umask 077; python3 "$__ecpp_record_root/sh/record_log.py" "$__ecpp_record_file" start) || return
    __ecpp_record_skip=1
    __ecpp_record_history_settings
}

unrecord() {
    rm -f -- "$__ecpp_record_file" || return
    __ecpp_record_history_settings
}

log() {
    python3 "$__ecpp_record_root/sh/record_log.py" "$__ecpp_record_file" show "$@"
}

__ecpp_record_history_settings() {
    if [[ -f "$__ecpp_record_file" ]]; then
        if [[ ${__ecpp_record_history_active:-} != 1 ]]; then
            __ecpp_record_old_histcontrol=${HISTCONTROL-}
            __ecpp_record_old_histignore=${HISTIGNORE-}
            __ecpp_record_history_active=1
        fi
        HISTCONTROL=
        HISTIGNORE=
    elif [[ ${__ecpp_record_history_active:-} == 1 ]]; then
        HISTCONTROL=$__ecpp_record_old_histcontrol
        HISTIGNORE=$__ecpp_record_old_histignore
        __ecpp_record_history_active=0
    fi
}

__ecpp_record_prompt() {
    local status=$? entry number stamp command
    entry=$(HISTTIMEFORMAT='%s ' builtin history 1)
    if [[ $entry =~ ^[[:space:]]*([0-9]+)[[:space:]]+([0-9]+)[[:space:]](.*)$ ]]; then
        number=${BASH_REMATCH[1]}
        stamp=${BASH_REMATCH[2]}
        command=${BASH_REMATCH[3]}
        if [[ $number != "${__ecpp_record_last_number:-}" && -n ${__ecpp_record_last_number:-} &&
              -f "$__ecpp_record_file" && ${__ecpp_record_skip:-0} != 1 ]]; then
            python3 "$__ecpp_record_root/sh/record_log.py" "$__ecpp_record_file" append "$stamp" "$command" "${__ecpp_record_verdict:-}"
        fi
        __ecpp_record_last_number=$number
    fi
    unset __ecpp_record_skip __ecpp_record_verdict
    __ecpp_record_history_settings
    return "$status"
}

unalias b 2>/dev/null || true
b() {
    if [[ ! -f "$__ecpp_record_file" ]]; then
        "$__ecpp_record_root/sh/bo.sh" "$@"
        return $?
    fi
    local verdict_file status=0
    verdict_file=$(mktemp) || return
    ECPP_RECORD_VERDICT="$verdict_file" "$__ecpp_record_root/sh/bo.sh" "$@" || status=$?
    __ecpp_record_verdict=$(<"$verdict_file")
    rm -f -- "$verdict_file"
    return "$status"
}

__ecpp_record_history_settings
if [[ ${__ecpp_record_loaded:-} != 1 ]]; then
    PROMPT_COMMAND=(__ecpp_record_prompt "${PROMPT_COMMAND[@]}")
    __ecpp_record_loaded=1
fi
