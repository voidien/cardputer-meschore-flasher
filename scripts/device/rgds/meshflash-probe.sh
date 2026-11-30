#!/bin/bash
# meshflash-probe: the DS-0 Apps probe (meshflash, scripts/device/rgds/meshflash-probe.sh)
#
# Started from the RG DS Plus's own menu (Applications -> Apps -> meshflash-probe), it writes what an Apps program
# sees to meshflash-probe.txt beside itself, then ends so the menu comes back (docs/rgdsplus-research.md C15). It
# reads: id, pwd, HOME, umask; the environment (values only for the owner's allowlist, every other variable by name
# alone); where its stdout and stderr go (/proc/$$/fd) and which signals it was started with ignored; its parents'
# command lines; /tmp/.next; which of dmenu.bin, loadapp, subscreen, portsCtrl and weston run; the vendor switches
# lcdswap, lcdoff, tpctrl and runapp (read, never written); which processes hold an input or DRM device open (from
# the links in /proc/<pid>/fd: no device is opened); whether the Wi-Fi is connected (nmcli's state words alone: no
# address and no network name); the time.
#
# While /tmp/meshflash-ds0/hold exists (make device-probe-rgds ACTION=hold) it then keeps running (C16): its pid in
# /tmp/meshflash-ds0/probe.pid, each TERM, HUP and INT it gets logged with the time to
# /tmp/meshflash-ds0/probe-signals.txt and to its output file, until the flag is gone or 15 minutes have passed;
# then it removes its pid file and ends, and the menu comes back. It holds only if each of those two files is a plain
# file or not there yet (never a link or a FIFO).
#
# It writes nothing else, draws nothing and changes no setting. Its output file is written only if it is absent or
# carries the line above as its first line, so a file that isn't the probe's is never overwritten, and only when
# the probe sits in TF1's Apps folder (so a launcher that starts it from another folder gets nothing written
# there). The mark is the first thing it writes, so whatever it leaves, even an error, is its own to replace. No
# here-document or here-string is used (older bash writes those to a temporary file), nor process substitution
# (it needs /dev/fd).
#
# How the menu runs it is unknown (L3). Run with sh rather than through its #! line, it does only what plain sh
# can before the bash-only code below: it writes the mark, a "shell" section saying so (with its own argv, from
# /proc/$$/cmdline, its first 120 characters), and "end", then ends. Sourced, by bash or by sh, it writes the same and
# returns rather than exits, so the launcher's own shell goes on; sourced by sh, $0 is the launcher's, so it writes
# nothing unless the launcher's name points into Apps. Read by bash on stdin or from -c (no file of its own), it writes
# only its shell line, and only if the working folder is Apps.
#
# MESHFLASH_PROBE_ROOT is for scripts/device/test_rgds.py alone: a fake DS+ tree that /proc (all but the probe's own
# entry and its parents'), /sys, /tmp and nmcli's answers are read from, as the check's --root and --fake do.

MARK='# meshflash-probe: the DS-0 Apps probe (meshflash, scripts/device/rgds/meshflash-probe.sh)'
R="${MESHFLASH_PROBE_ROOT:-}"
LIMIT=900  # s slept: the longest it holds, so a forgotten flag can't keep the menu away
APPS="$R/mnt/mmc/Roms/APPS"
out="$APPS/meshflash-probe.txt"
WORK="$R/tmp/meshflash-ds0"
HOLD="$WORK/hold"
PIDF="$WORK/probe.pid"
SIGS="$WORK/probe-signals.txt"

# Plain sh from here to the bash test (no array, no local, no (( ))): sh may be what runs it.
ours() {  # 0 if $out may be written: not a link, and absent or carrying the mark as its first line
    [ -L "$out" ] && return 1
    [ -e "$out" ] || return 0
    first=
    IFS= read -r first 2>/dev/null < "$out"
    [ "$first" = "$MARK" ]
}
if [ -z "$BASH_VERSION" ]; then
    # Each ending is a return first: sourced by sh, an exit would end the launcher's own shell, and run, a top-level
    # return ends the script (ash, dash) or fails, and the exit after it runs.
    case "$0" in */*) here="${0%/*}" ;; *) here=. ;; esac
    [ "$here" -ef "$APPS" ] || { return 5 2>/dev/null || exit 5; }
    ours || { return 3 2>/dev/null || exit 3; }
    argv=$(tr '\0' ' ' < "/proc/$$/cmdline" 2>/dev/null | cut -c1-120)
    { echo "$MARK"; echo "@@ shell"; echo "not bash: run by sh, \$0=$0, argv ${argv% }"; echo "@@ end"; } > "$out"
    return 0 2>/dev/null || exit 0
fi
if [ -z "${BASH_SOURCE[0]}" ]; then
    # Read on stdin or from -c: there is no file to stand beside, so the working folder must be Apps. Its line is
    # all it writes (the full run would need its own path); return-or-exit as in the sh branch.
    [ . -ef "$APPS" ] || { return 5 2>/dev/null || exit 5; }
    ours || { return 3 2>/dev/null || exit 3; }
    argv=$(tr '\0' ' ' < "/proc/$$/cmdline" 2>/dev/null | cut -c1-120)
    { echo "$MARK"; echo "@@ shell"; echo "not a file: bash $BASH_VERSION read it (stdin or -c), \$0=$0, argv ${argv% }"
      echo "@@ end"; } > "$out"
    return 0 2>/dev/null || exit 0
fi
if [ "${BASH_SOURCE[0]}" != "$0" ]; then
    here="${BASH_SOURCE[0]%/*}"
    [ "$here" = "${BASH_SOURCE[0]}" ] && here=.
    if [ "$here" -ef "$APPS" ] && ours; then
        { echo "$MARK"; echo "@@ shell"; echo "sourced by bash $BASH_VERSION, \$0=$0"; echo "@@ end"; } > "$out"
    fi
    return 0
fi
here="${BASH_SOURCE[0]%/*}"
[ "$here" = "${BASH_SOURCE[0]}" ] && here=.
[ "$here" -ef "$APPS" ] || exit 5

# Never someone else's file, and never through a link.
ours || exit 3

# Where stdout and stderr go is read before they are sent to the output file. The list also shows the pipe this
# command substitution reads from.
fdlist=$(ls -l "/proc/$$/fd" 2>&1)

echo "$MARK" > "$out" || exit 4  # the mark first: any file the probe leaves is marked as its own
exec >>"$out" 2>&1  # appended, so the signal lines written later land after everything else

TO=
command -v timeout >/dev/null 2>&1 && TO="timeout 5"

sec() { echo "@@ $1"; }

cmdline() {  # $1: a /proc/<pid> folder; cut at 400 characters, which the stock processes' lines are well under
    local a s=
    while IFS= read -r -d '' a; do s="$s$a "; done 2>/dev/null < "$1/cmdline"
    s="$s$a"
    s="${s% }"
    echo "${s:0:400}"
}

env_list() {  # the owner's allowlist with values; every other variable by name only
    local n v
    for n in $(compgen -e); do
        case "$n" in
            HOME|USER|LOGNAME|PATH|PWD|SHELL|TERM|LANG|LD_LIBRARY_PATH|DISPLAY|WESTON_OUTPUT_FLOW|\
            LC_*|XDG_*|WAYLAND_*|SDL_*)
                v="${!n}"
                echo "$n=${v//$'\n'/\\n}" ;;
            *) echo "$n" ;;
        esac
    done
}

self_info() {  # its own process group and session, and the signals it was started with blocked or ignored
    local s k v n names
    s=$(< "/proc/$$/stat")
    s=${s##*\)}
    set -f
    set -- $s
    set +f
    echo "pid $$ ppid $2 pgrp $3 session $4 tty_nr $5"
    while IFS=$': \t' read -r k v; do
        case "$k" in
            SigBlk|SigIgn|SigCgt)
                names=
                for n in 1:HUP 2:INT 3:QUIT 13:PIPE 15:TERM; do
                    if (( (16#$v >> (${n%%:*} - 1)) & 1 )); then names="$names ${n#*:}"; fi
                done
                echo "$k $v${names:+ (${names# })}" ;;
        esac
    done 2>/dev/null < "/proc/$$/status"
}

ancestors() {  # the parent's parent and on up, to init
    local p=$PPID n=0 k v
    while [ "$p" -gt 1 ] 2>/dev/null && [ "$n" -lt 8 ]; do
        echo "$p $(cmdline "/proc/$p")"
        k=
        while IFS=$': \t' read -r k v; do [ "$k" = PPid ] && break; done 2>/dev/null < "/proc/$p/status"
        [ "$k" = PPid ] || break
        p=$v
        n=$((n + 1))
    done
}

dot_next() {
    local line
    if [ -e "$R/tmp/.next" ]; then
        while IFS= read -r line || [ -n "$line" ]; do echo "$line"; done 2>/dev/null < "$R/tmp/.next"
    else
        echo "(no /tmp/.next)"
    fi
}

menu_procs() {  # "<name> <pid> <command line>" for each that runs, "<name> -" for each that doesn't
    local p comm c name hits=" "
    for p in "$R"/proc/[0-9]*; do
        [ "${p##*/}" = "$$" ] && continue
        IFS= read -r comm 2>/dev/null < "$p/comm" || continue
        case "$comm" in *dmenu*|*loadapp*|*subscreen*|*portsCtrl*|*weston*|sh|bash|ash|busybox) ;; *) continue ;; esac
        c=$(cmdline "$p")
        for name in dmenu.bin loadapp subscreen portsCtrl weston; do
            case "$comm $c" in *"$name"*) echo "$name ${p##*/} ${c:-[$comm]}"; hits="$hits$name " ;; esac
        done
    done
    for name in dmenu.bin loadapp subscreen portsCtrl weston; do
        case "$hits" in *" $name "*) ;; *) echo "$name -" ;; esac
    done
}

switches() {
    local f v
    for f in lcdswap lcdoff tpctrl runapp; do
        v=-
        IFS= read -r v 2>/dev/null < "$R/sys/class/anbernic_misc/$f" || v=${v:--}
        echo "$f=$v"
    done
}

holders() {  # "<pid> <comm> <devices> <command line>": the links in /proc/<pid>/fd are listed, never opened
    local line t p= devs=
    flush() {
        local comm=
        [ -n "$p" ] && [ -n "$devs" ] || return 0
        IFS= read -r comm 2>/dev/null < "$R/proc/$p/comm"
        echo "$p ${comm:-?} $devs $(cmdline "$R/proc/$p")"
    }
    ls -l "$R"/proc/[0-9]*/fd 2>/dev/null | grep -E ':$| -> /dev/(input/event|dri/card)' | {
        while IFS= read -r line; do
            case "$line" in
                */proc/*/fd:) flush; p=${line%/fd:}; p=${p##*/}; devs= ;;
                *" -> /dev/input/event"*|*" -> /dev/dri/card"*) t=${line##* -> }; devs="$devs${devs:+,}${t#/dev/}" ;;
            esac
        done
        flush
    }
}

wifi() {  # only the state words: an address or a network name never gets past the case below
    local line
    {
        if [ -n "$R" ]; then
            cat "$R/.fake-run/nmcli" 2>/dev/null
        elif command -v nmcli >/dev/null 2>&1; then
            $TO nmcli -t -f STATE general 2>/dev/null
            $TO nmcli radio wifi 2>/dev/null
        else
            echo "(no nmcli)"
        fi
    } | while IFS= read -r line; do
        case "$line" in
            connected|connecting|disconnected|disconnecting|asleep|unknown|enabled|disabled) echo "$line" ;;
            "connected (local only)"|"connected (site only)"|"(no nmcli)") echo "$line" ;;
        esac
    done
}

sec shell; echo "bash $BASH_VERSION, \$0=$0"
sec date; date -u; date +%s
sec id; id
sec pwd; pwd
sec home; echo "HOME=[$HOME]"
sec umask; umask
sec env; env_list
sec fd; echo "$fdlist"
sec self; self_info
sec parent; cmdline "/proc/$PPID"
sec ancestors; ancestors
sec next; dot_next
sec ps; menu_procs
sec misc; switches
sec holders; holders
sec wifi; wifi
sec end

# Without the hold flag, that's all: the menu comes back.
[ -e "$HOLD" ] || exit 0
[ -d "$WORK" ] && [ ! -L "$WORK" ] && [ ! -L "$PIDF" ] && [ ! -L "$SIGS" ] || exit 0
# Each of the two it writes is a plain file or not there yet: a FIFO would block its write before the limit counts.
{ [ ! -e "$PIDF" ] || [ -f "$PIDF" ]; } && { [ ! -e "$SIGS" ] || [ -f "$SIGS" ]; } || exit 0

now() { echo "${EPOCHSECONDS:-$(date +%s)}"; }
got() {
    local t
    t=$(now)
    echo "$t $1" >> "$SIGS"
    echo "$t $1"
}
tick() {
    if [ -z "$R" ]; then
        sleep 1
    elif [ -x "$R/.fake-run/tick" ]; then
        "$R/.fake-run/tick"
    fi
}

echo $$ > "$PIDF"
# Each is logged and the hold goes on, so a later KILL (or nothing) shows too.
trap 'got TERM' TERM
trap 'got HUP' HUP
trap 'got INT' INT
if [ -n "$R" ]; then
    LIMIT=0
    [ -r "$R/.fake-run/limit" ] && read -r LIMIT < "$R/.fake-run/limit"
fi
sec hold
echo "start $(now) pid $$ limit $LIMIT"
why="the time limit ($LIMIT s) passed"
# Counted in seconds slept, not by the wall clock: a clock set back mid-hold (NTP after the Wi-Fi joins) can't
# make the hold longer.
n=0
while :; do
    if [ ! -e "$HOLD" ]; then why="the hold flag was removed"; break; fi
    if [ "$n" -ge "$LIMIT" ]; then break; fi
    tick
    n=$((n + 1))
done
echo "stop $(now) $why"
[ "$(cat "$PIDF" 2>/dev/null)" = "$$" ] && rm -f "$PIDF"
exit 0
