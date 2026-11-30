"""What the RG DS Plus's DS-0 scripts share, on top of devicelib.py: the identity gate, the device-side helpers, the
DS+ wording of ssh failures, the probe's names and file format, and the output folder dist/rgds-ds0/.

The DS+ is reached as root@<address> (its stock sshd, docs/rgdsplus-research.md L21), with devicelib's ssh options:
BatchMode=yes, so never a password prompt. The address the owner gives is printed and saved here as they gave it
("these are all local", SPEC 11): show(text, host) is what every line the owner reads or this PC saves goes through,
scrubbed of every other address, with each root@<address> in a command filled in (fill), so the commands the words
give can be pasted as they are. The device side never knows the address. Every program sent to the DS+ is built by
device_source(body):
devicelib.DEVICE_HELPERS (emit) + DEVICE_LIB (below) + the body. Standard library only; the PC side runs on Python
3.9 or newer, the device side on the DS+'s Python 3.11 and on 3.9 (for --local on a PC).

The device side (DEVICE_LIB), for the next builder:

- start(extra=None, argv=None) parses the common arguments and runs the identity gate FIRST, before anything else is
  read: it reads those two and the device tree's model (for the refusal's words: "it looks like the CardputerZero"),
  and unless /sys/class/anbernic_misc exists and /proc/device-tree/compatible lists rockchip,rk3568, it emits
  {"refused": True, "gate": {...}} and exits, having read nothing more (so a program can never run on the Cardputer
  by mistake). It returns (args, gate). The arguments: --root R (default "/": the folder every device path is joined
  to; the tests build a fake DS+ tree in a temp folder and pass it here), --fake (run no program: run() answers from
  R/.fake-run/<program name> if the tree has one, else 127), --local (this machine, not a DS+: the gate is still
  read and reported but not enforced; only `check --local` passes it). extra(ap) adds a program's own arguments.
- Paths are always absolute device paths ("/sys/..."): P(path) is where this machine opens one, unP() the way back.
  read(path, limit) -> bytes or None, text(), text0() (device-tree strings), strings() (NUL lists), u32s()
  (big-endian u32 properties: linux,code, phandle), listdir() -> sorted names or None, glob() -> device paths,
  exists(), isdir(), isfile(), readlink(), realpath(), lstat() -> {type, mode, size, owner, group[, target]},
  text_file(path, limit) -> (text, why_not) for text files only, tail(path, n), statvfs(path).
- read() refuses, whatever the caller asks: anything under /dev (so no tty, input, DRM or framebuffer node is ever
  opened, even through a symlink), /etc/shadow, /etc/gshadow and /root/.ssh. /proc/<pid>/fd links are only readlink()ed.
- run(cmd, timeout=10, env=None, limit=65536, tail=False) -> (exit code, output): stdin closed, stderr merged,
  always time-limited; nothing in --fake. which(name) -> the device path of a program, or None. bits() reads a
  capability bitmap.
- processes() -> [{pid, comm, args, ppid, uid}] from /proc (ps without ps); cmdline(p); fd_targets(pid);
  environ(pid) -> [(name, value)].
- Privacy: env_safe(pairs) -> {"values": {...}, "names_only": [...]}: values only for ENV_NAMES and ENV_PREFIXES
  (the owner's allowlist), every other variable by name only. scrub(text) masks IP and MAC addresses, by-id serial
  numbers, serial-number and Wi-Fi network assignments and anything assigned to a password/token/secret-like name.
  finish(obj) scrubs every string in obj, then emits it: use it, not emit(), for every result.
- parse_probe(text) reads the probe's output file (the format is below).

The probe (scripts/device/rgds/meshflash-probe.sh; its header says what it reads and writes; check folds its output
into its summary):

- Installed as PROBE_SCRIPT; it writes PROBE_OUT beside itself, and its pid (PROBE_PID) and the signals it got
  (PROBE_SIGNALS, one "<epoch seconds> <SIGNAME>" a line) under WORK. While HOLD exists it stays running, so C16 can
  see what signals or kills an app. Both files on the card carry PROBE_MARK as a line of their own (the script's
  second line, the output's first): `probe install`/`remove` overwrite or remove only a file that carries it.
- PROBE_OUT: PROBE_MARK (the first thing the probe writes), then sections, each a line "@@ <name>" followed by its
  text, ending with "@@ end" (a file without it was cut short). The sections check reads: shell ("bash <version>,
  $0=<how it was named>", or "not bash: run by sh, ..." or "sourced by bash ...": then nothing more follows, L3),
  date (`date -u`, then `date +%s`), id (`id`), pwd, home
  (`HOME=[$HOME]`), env (one variable a line: NAME=value for the allowlist, NAME alone for any other; check filters
  again), fd (`ls -l /proc/$$/fd`), parent (the parent's cmdline), next (/tmp/.next), ps (dmenu, loadapp,
  subscreen, portsCtrl, weston lines), misc (lcdswap=, lcdoff=, tpctrl=, runapp=), holders ("<pid> <cmdline>" of
  processes holding input/event* or dri/card*), wifi (only `nmcli -t -f STATE general` and `nmcli radio wifi`:
  check keeps only their state words). Any other section is kept, scrubbed, in the log and the JSON only. Never an
  IP address, `ip addr`, an SSID or a password.
- The probe's own format, which check reads: ps is "<name> <pid> <command line>" for each of dmenu.bin, loadapp,
  subscreen, portsCtrl and weston that runs and "<name> -" for each that doesn't; holders is "<pid> <comm>
  <devices, comma-separated> <command line>"; umask; self (its pid, pgrp, session, and SigBlk, SigIgn, SigCgt with
  HUP INT QUIT PIPE TERM named); ancestors. After "@@ end", while it holds, a section "@@ hold": "start <epoch> pid
  <pid> limit <seconds>", each "<epoch> <SIGNAME>" it got, and "stop <epoch> <why>" (none if it was killed).

The hands steps (check_rgds.py hands <step>) add, on the device side, HANDS_LIB (hands_source(body) puts it before
the body): out(kind, **kw) prints a structured line (LINE_MARK and JSON, scrubbed) for the PC; Ctl reads the PC's
lines on stdin (go, stop, quit, a step's own words; its end is quit) and wait_go() holds everything until go (up
to GO_WAIT), from which the step's own deadline counts; on_signals() turns TERM, HUP, INT and the deadline into
Stop, so a step's finally runs, and only the first: after it every such signal is ignored (poll=True, hands touch:
a handler only sets a flag, which Ctl.wait turns into Stop, so no signal ever lands inside a finally);
probe_state() says whether the probe holds, how long it has left, its own stop line, its shell line and the signals it
was started with ignored (probe.pid and probe-signals.txt read only as plain files: a FIFO there can't block it); the
evdev helpers (decode_events with EVENT_FMT, the 24-byte aarch64 struct input_event; EVIOCGABS and absinfo, the only
ioctl, checked by read_only_ioctl; open_event, read-only and non-blocking, /dev/input/event<N> only); input_devices,
probe_state, misc, backlights, supplies; by_id (masked), serial_ttys (names only), tty_usb (each port's USB device and
its devnum, never a serial), tty_holders, usb_snapshot, dt_dr_modes; dmesg_lines (plain dmesg, never -c), dmesg_new,
dmesg_safe (Wi-Fi lines dropped); clocks, wakeup_count (in a thread given 2 s), suspend_stats; and the only writes:
work_write (a file of its own under WORK) and write_tpctrl (hands touch alone). In --fake, absinfo comes from
ROOT/.fake-run/absinfo/<event>-<code> ("value min max fuzz flat resolution") and an event device is a regular file of
recorded events, read to its end.

On this side, Session runs such a program over one ssh (python3 -B -c BOOT, the program on stdin, then stdin kept
as the line channel), in its own process session so the owner's Ctrl+C reaches only this script, which then asks
the program to end its own way. Every DS+ program runs with PY_FLAGS (-B): no __pycache__ is written there.
"""

import json
import os
import re
import shlex
import subprocess
import sys
import threading

sys.dont_write_bytecode = True  # no __pycache__ in the repository
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devicelib as dl  # noqa: E402

OUT = os.path.join(dl.REPO, "dist", "rgds-ds0")

# The probe's names, shared by check (which reads them), probe install|remove|hold|release and the probe itself.
APPS = "/mnt/mmc/Roms/APPS"  # TF1's Apps folder: the menu lists every *.sh there (L1)
PROBE_SCRIPT = APPS + "/meshflash-probe.sh"
PROBE_OUT = APPS + "/meshflash-probe.txt"  # not .sh: every .sh in APPS shows in the menu
PROBE_MARK = "# meshflash-probe: the DS-0 Apps probe (meshflash, scripts/device/rgds/meshflash-probe.sh)"
WORK = "/tmp/meshflash-ds0"
HOLD = WORK + "/hold"
# s: how long a hands step waits for the owner's Enter before it gives up (the PC's prompt waits a minute less, so
# it is the PC that says so).
GO_WAIT = 1200
PROBE_PID = WORK + "/probe.pid"
PROBE_SIGNALS = WORK + "/probe-signals.txt"
# The menu, as /mnt/vendor/ctrl/dmenu_ln picks it: muos2.bin when /mnt/vendor/res2.ini exists (the owner's DS+, DS-0's
# check on 30 Nov 2026), muos3.bin for res3.ini, else dmenu.bin (/mnt/mmc's own copy first). The hands steps name
# whichever runs, so a step at the menu knows its presses also move it.
MENU_BINS = ("dmenu.bin", "muos2.bin", "muos3.bin")

# Every DS+ program runs with -B: as root, Python would otherwise write __pycache__/*.pyc beside any standard module
# whose cache is missing or stale (a py-only Buildroot image), and DS-0 writes nothing outside the owner's list.
PY_FLAGS = ["-B"]

# What the DS+ says when python3 is missing: the stock firmware has 3.11 (H12, L19).
NO_PYTHON = ("the DS+ has no python3: the stock firmware has Python 3.11 (H12), so this may not be the stock "
             "firmware, or its PATH lacks /usr/bin")

# The device-side helpers. No triple quotes inside: it is one r-string. Kept to Python 3.9 (check --local on a PC).
DEVICE_LIB = r'''
import errno as _errno, glob as _glob, gzip, os, re, stat, struct, subprocess, sys, time

ROOT, FAKE, LOCAL = "/", False, False

def P(path):
    # Every device path is absolute; the tests join it under a fake DS+ tree.
    return path if ROOT == "/" else ROOT.rstrip("/") + path

def unP(path):
    base = ROOT.rstrip("/")
    if ROOT != "/" and (path == base or path.startswith(base + "/")):
        return path[len(base):] or "/"
    return path

def _forbidden(path):
    # Checked on the path asked for and on where it really leads, so a symlink into /dev is refused too.
    for p in (path, unP(os.path.realpath(P(path)))):
        if p == "/dev" or p.startswith("/dev/") or p in ("/etc/shadow", "/etc/gshadow", "/etc/shadow-"):
            return True
        if p == "/root/.ssh" or p.startswith("/root/.ssh/"):
            return True
    return False

def read(path, limit=65536):
    if _forbidden(path):
        return None
    try:
        with open(P(path), "rb") as f:
            return f.read(limit)
    except OSError:
        return None

def tail(path, n=262144):
    if _forbidden(path):
        return None
    try:
        with open(P(path), "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - n))
            return f.read(n).decode("utf-8", "replace")
    except OSError:
        return None

def text(path, limit=65536):
    b = read(path, limit)
    return None if b is None else b.decode("utf-8", "replace").strip()

def text0(path, limit=4096):
    b = read(path, limit)
    return None if b is None else b.replace(b"\0", b"").decode("utf-8", "replace").strip()

def strings(path, limit=4096):
    b = read(path, limit)
    return None if b is None else [s.decode("utf-8", "replace") for s in b.split(b"\0") if s]

def u32s(path):
    b = read(path, 4096)
    if not b or len(b) % 4:
        return None
    return list(struct.unpack(">%dI" % (len(b) // 4), b))

def exists(path):
    return os.path.lexists(P(path))

def isdir(path):
    return os.path.isdir(P(path))

def isfile(path):
    return os.path.isfile(P(path))

def listdir(path):
    try:
        return sorted(os.listdir(P(path)))
    except OSError:
        return None

def glob(pattern):
    base = "" if ROOT == "/" else _glob.escape(ROOT.rstrip("/"))
    return sorted(unP(p) for p in _glob.glob(base + pattern))

def readlink(path):
    try:
        return os.readlink(P(path))
    except OSError:
        return None

def realpath(path):
    return unP(os.path.realpath(P(path)))

_NAMES = {}

def _names(path):
    if path not in _NAMES:
        m = {}
        for line in (text(path, 262144) or "").splitlines():
            f = line.split(":")
            if len(f) >= 3 and f[2].isdigit():
                m[int(f[2])] = f  # never printed whole: only the name, and from passwd the home and shell
        _NAMES[path] = m
    return _NAMES[path]

def user_name(uid):
    f = _names("/etc/passwd").get(uid)
    return f[0] if f else str(uid)

def group_name(gid):
    f = _names("/etc/group").get(gid)
    return f[0] if f else str(gid)

def passwd_entry(uid):
    f = _names("/etc/passwd").get(uid)
    if not f or len(f) < 7:
        return None
    return {"name": f[0], "home": f[5], "shell": f[6]}

def lstat(path):
    try:
        st = os.lstat(P(path))
    except OSError as e:
        return {"error": e.strerror}
    m = st.st_mode
    kind = ("socket" if stat.S_ISSOCK(m) else "link" if stat.S_ISLNK(m) else "dir" if stat.S_ISDIR(m) else
            "file" if stat.S_ISREG(m) else "fifo" if stat.S_ISFIFO(m) else "char" if stat.S_ISCHR(m) else
            "block" if stat.S_ISBLK(m) else "other")
    d = {"type": kind, "mode": stat.filemode(m), "size": st.st_size, "owner": user_name(st.st_uid),
         "group": group_name(st.st_gid)}
    if kind == "link":
        d["target"] = readlink(path)
    return d

def text_file(path, limit=1 << 20):
    # A text file's contents, or (None, why not): only regular files under limit bytes, with no NUL near the start.
    try:
        st = os.stat(P(path))
    except OSError as e:
        return None, e.strerror
    if not stat.S_ISREG(st.st_mode):
        return None, "not a regular file"
    if st.st_size > limit:
        return None, "%d bytes, over %d" % (st.st_size, limit)
    b = read(path, limit)
    if b is None:
        return None, "can't be read"
    if b"\0" in b[:8192]:
        return None, "binary"
    return b.decode("utf-8", "replace"), None

def statvfs(path):
    try:
        s = os.statvfs(P(path))
    except OSError:
        return None
    return {"total": s.f_blocks * s.f_frsize, "free": s.f_bavail * s.f_frsize}

BIN_DIRS = ("/usr/bin", "/bin", "/usr/sbin", "/sbin", "/usr/local/bin", "/usr/libexec")

def which(name):
    dirs = list(BIN_DIRS) + [d for d in os.environ.get("PATH", "").split(":") if d.startswith("/")]
    for d in dirs:
        p = d.rstrip("/") + "/" + name
        if os.path.isfile(P(p)) and os.access(P(p), os.X_OK):
            return p
    return None

def run(cmd, timeout=10, env=None, limit=65536, tail=False):
    # Every program is time-limited and gets no stdin; in --fake mode none runs (the tests' tree answers). tail keeps
    # the output's end rather than its start (dmesg: the newest lines are last).
    name = os.path.basename(cmd[0])
    if FAKE:
        b = read("/.fake-run/" + name, limit)
        if b is None:
            return 127, "%s: not run (fake mode)" % name
        return 0, b.decode("utf-8", "replace").strip()
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=timeout, env=env)
        b = p.stdout[-limit:] if tail else p.stdout[:limit]
        return p.returncode, b.decode("utf-8", "replace").strip()
    except FileNotFoundError:
        return 127, "%s: not installed" % name
    except subprocess.TimeoutExpired:
        return 124, "%s: no answer in %d s" % (name, timeout)
    except OSError as e:
        return 126, "%s: %s" % (name, e.strerror)

LONG_BITS = struct.calcsize("l") * 8  # capability bitmaps are words of the kernel's long, most significant first

def bits(s):
    if not s:
        return []
    n = 0
    for w in s.split():
        n = (n << LONG_BITS) | int(w, 16)
    return [i for i in range(n.bit_length()) if n >> i & 1]

def processes():
    out = []
    for n in listdir("/proc") or []:
        if not n.isdigit():
            continue
        base = "/proc/" + n
        comm = text(base + "/comm", 256)
        if comm is None:
            continue
        raw = read(base + "/cmdline", 4096) or b""
        args = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
        ppid = uid = None
        for line in (text(base + "/status", 8192) or "").splitlines():
            # An odd line leaves None rather than lose the whole check (a kernel always prints numbers here).
            try:
                if line.startswith("PPid:"):
                    ppid = int(line.split()[1])
                elif line.startswith("Uid:"):
                    uid = int(line.split()[1])
            except (ValueError, IndexError):
                pass
        out.append({"pid": int(n), "comm": comm, "args": args, "ppid": ppid, "uid": uid})
    return out

def cmdline(p, limit=160):
    s = " ".join(p["args"]) or "[%s]" % p["comm"]
    return s if len(s) <= limit else s[:limit - 3] + "..."

def fd_targets(pid):
    # Where a process's open files lead, by readlink only: none of them is opened. None if /proc won't say.
    names = listdir("/proc/%d/fd" % pid)
    if names is None:
        return None
    out = []
    for fd in names:
        t = readlink("/proc/%d/fd/%s" % (pid, fd))
        if t is not None:
            out.append(t)
    return out

def environ(pid):
    b = read("/proc/%d/environ" % pid, 65536)
    if b is None:
        return None
    pairs = []
    for item in b.split(b"\0"):
        if item:
            n, _, v = item.decode("utf-8", "replace").partition("=")
            pairs.append((n, v))
    return pairs

# WESTON_OUTPUT_FLOW joined the owner's list with its value (their answer, SPEC 11): it lays out the two panels (D8).
ENV_NAMES = ("HOME", "USER", "LOGNAME", "PATH", "PWD", "SHELL", "TERM", "LANG", "LD_LIBRARY_PATH", "DISPLAY",
             "WESTON_OUTPUT_FLOW")
ENV_PREFIXES = ("LC_", "XDG_", "WAYLAND_", "SDL_")

def env_allowed(name):
    return name in ENV_NAMES or name.startswith(ENV_PREFIXES)

def env_safe(pairs):
    values, names = {}, set()
    for n, v in pairs or []:
        if env_allowed(n):
            values[n] = scrub(v)
        else:
            names.add(n)
    return {"values": dict(sorted(values.items())), "names_only": sorted(names)}

_HEX = "[0-9A-Fa-f]"
_VERSIONISH = re.compile(r"(?i)(?<![A-Za-z])(?:version|ver|firmware|fw|release|build|kernel)[\s=:]*$")

def _ipv4(m):
    # A dotted quad is masked unless it can't be an address (an octet over 255) or reads as a version number
    # ("version=1.0.0.1", "firmware 2.0.1.3": C1's firmware version must survive; "V1.0.0.1" never matches).
    if any(int(o) > 255 for o in m.group(0).split(".")):
        return m.group(0)
    if _VERSIONISH.search(m.string[max(0, m.start() - 24):m.start()]):
        return m.group(0)
    return "<ip>"

_SCRUB = [
    # /dev/serial/by-id names are usb-<maker>_<product>_<SERIAL>-if00[-port0], and udev turns a space or an odd
    # character in any of the three into "_", so the serial can't be told from the product: only the maker stays.
    # VID:PID and the product string, from sysfs, name the board.
    (re.compile(r"(usb-[^\s/'\"_]+_)[^\s/'\"]+?(-if\d+(?:-port\d+)?)"), r"\1<serial>\2"),
    (re.compile(r"(?<![0-9A-Fa-f:])%s{2}(?:[:-]%s{2}){5}(?![0-9A-Fa-f:])" % (_HEX, _HEX)), "<mac>"),
    (re.compile(r"(?<![\w:])(?:%s{1,4}:){7}%s{1,4}(?![\w:])" % (_HEX, _HEX)), "<ip>"),
    (re.compile(r"(?<![\w:])(?:%s{1,4}:){1,7}:(?:%s{1,4}(?::%s{1,4}){0,6})?(?![\w:])" % (_HEX, _HEX, _HEX)), "<ip>"),
    (re.compile(r"(?<![\w:])::%s{1,4}(?::%s{1,4}){0,6}(?![\w:])" % (_HEX, _HEX)), "<ip>"),
    # Not after a letter, digit or dot (V1.0.0.1 is a version), and a full stop may end it ("at 192.168.1.5.").
    (re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?!\w)(?!\.\d)"), _ipv4),
    (re.compile(r"(?i)\b((?:androidboot\.)?(?:serialno|serial_?number|serial-number|snum))(\s*[=:]\s*)(\S+)"),
     r"\1\2<serial>"),
    # A network name may hold spaces: a quoted one is masked to its closing quote, an unquoted one to the line's end.
    # Not after a letter, so WIFI_SSID= is caught but BSSID (a MAC, masked above) isn't taken for it.
    (re.compile(r"(?i)(?<![A-Za-z])(e?ssid|wpa_ssid)([ \t]*[=:][ \t]*)(\"[^\"\n]*\"?|'[^'\n]*'?|[^\s\"'][^\n]*)"),
     r"\1\2<ssid>"),
    # The name must end at the word (or go on after _ or -): "passed:" and "PasswordAuthentication yes" stay.
    (re.compile(r"(?i)\b([\w.-]*?(?:password|passwd|passphrase|pass|psk|secret|token|api[_-]?key|private[_-]?key|"
                r"credentials?)(?:[_-][\w-]*)?)(\s*[=:]\s*)(\"[^\"]*\"|'[^']*'|\S+)"), r"\1\2<masked>"),
]

def scrub(s):
    if not isinstance(s, str):
        return s
    for rx, sub in _SCRUB:
        s = rx.sub(sub, s)
    return s

def scrub_obj(o):
    if isinstance(o, str):
        return scrub(o)
    if isinstance(o, dict):
        return {k: scrub_obj(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [scrub_obj(v) for v in o]
    return o

def gate():
    misc = isdir("/sys/class/anbernic_misc")
    compat = strings("/proc/device-tree/compatible") or []
    return {"ok": misc and "rockchip,rk3568" in compat, "anbernic_misc": misc, "compatible": compat,
            "model": text0("/proc/device-tree/model")}

def finish(obj):
    emit(scrub_obj(obj))

def start(extra=None, argv=None):
    global ROOT, FAKE, LOCAL
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/")
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--local", action="store_true")
    if extra:
        extra(ap)
    a = ap.parse_args(argv)
    # A fake tree's own path resolved, so the realpath() of a path in it maps back (a temp folder may be a link).
    ROOT, FAKE, LOCAL = a.root if a.root == "/" else os.path.realpath(a.root), a.fake, a.local
    g = gate()
    if not g["ok"] and not LOCAL:
        finish({"refused": True, "gate": g})
        sys.exit(0)
    return a, g

PROBE_WIFI_WORDS = ("connected", "connecting", "disconnected", "disconnecting", "asleep", "unknown", "enabled",
                    "disabled", "connected (local only)", "connected (site only)")

def parse_probe(t):
    lines = t.splitlines()
    d = {"marked": bool(lines) and lines[0].strip() == PROBE_MARK, "sections": {}, "order": []}
    if not d["marked"]:
        return d
    cur = None
    for line in lines[1:]:
        if line.startswith("@@ "):
            cur = line[3:].strip()
            d["order"].append(cur)
            d["sections"].setdefault(cur, [])
        elif cur is not None:
            d["sections"][cur].append(line)
    s = d["sections"]
    d["complete"] = "end" in s
    env = []
    for line in s.get("env", []):
        n, eq, v = line.partition("=")
        if n.strip():
            env.append((n.strip(), v if eq else ""))
    d["env"] = env_safe(env)
    s.pop("env", None)  # filtered again here: only env_safe's answer leaves the device
    d["wifi"] = [w.strip() for w in s.pop("wifi", []) if w.strip().lower() in PROBE_WIFI_WORDS]
    fds = {}
    for line in s.get("fd", []):
        m = re.search(r"\s(\d+) -> (.*)$", line)
        if m:
            fds[m.group(1)] = m.group(2).strip()
    d["fd"] = fds
    misc = {}
    for line in s.get("misc", []):
        k, eq, v = line.partition("=")
        if eq:
            misc[k.strip()] = v.strip()
    d["misc"] = misc
    return d
'''

# The hands steps' device side, after DEVICE_LIB (see hands_source). One r-string, no triple quotes, Python 3.9.
HANDS_LIB = r'''
import fcntl, json as _json, select, signal, threading

LINE_MARK = "@@DS0 "  # a structured line for the PC (JSON after it); every other line is shown as it is
EVENT_FMT = "<qqHHi"  # struct input_event on aarch64 (and x86-64): timeval (2 x 8 bytes), u16 type, u16 code, s32 value
EVENT_SIZE = struct.calcsize(EVENT_FMT)
ABSINFO_FMT = "<6i"  # struct input_absinfo: value, minimum, maximum, fuzz, flat, resolution
ABSINFO_SIZE = struct.calcsize(ABSINFO_FMT)
EV_SYN, EV_KEY, EV_REL, EV_ABS, EV_MSC, EV_SW = 0, 1, 2, 3, 4, 5
MISC_DIR = "/sys/class/anbernic_misc"
TPCTRL = MISC_DIR + "/tpctrl"
MISC_READ = ("lcdswap", "lcdoff", "tpctrl", "brightness", "hallkey", "runapp")

class Stop(Exception):
    pass

class Gone(Exception):
    pass

class Refused(Exception):
    pass

_SIG = {"deadline": 0, "poll": False, "got": None}

def _quiet():
    # After the first Stop no signal raises again: a second TERM, or the deadline, can't cut a step's finally short
    # (hands touch puts tpctrl back there) or lose its result.
    signal.alarm(0)
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGALRM):
        signal.signal(s, signal.SIG_IGN)

def _stop(sig, frame):
    name = signal.Signals(sig).name
    if _SIG["poll"]:
        # hands touch: a signal only sets the flag, and Ctl.wait raises Stop at the loop's next turn, so no signal
        # can ever land in the finally that puts tpctrl back.
        if _SIG["got"] is None:
            _SIG["got"] = name
        return
    _quiet()
    raise Stop(name)

def check_stop():
    if _SIG["got"] is not None:
        name, _SIG["got"] = _SIG["got"], None
        _quiet()
        raise Stop(name)

def on_signals(deadline, hup=True, poll=False, go_wait=None):
    # A signal or the deadline ends the step through its finally. The deadline counts from the owner's go (wait_go
    # sets it again then); before that, the step waits up to GO_WAIT for it. go_wait=0: a program with no go.
    _SIG.update(deadline=deadline, poll=poll, got=None)
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGALRM) + ((signal.SIGHUP,) if hup else ()):
        signal.signal(s, _stop)
    signal.alarm(deadline + (GO_WAIT if go_wait is None else go_wait))

def out(kind, **kw):
    kw["k"] = kind
    try:
        sys.stdout.write(LINE_MARK + _json.dumps(scrub_obj(kw), sort_keys=True) + "\n")
        sys.stdout.flush()
    except (BrokenPipeError, OSError):
        raise Gone()

class Ctl:
    # What the PC says, a line at a time on stdin (go, stop, quit, or a step's own word). Its end is quit.
    def __init__(self):
        self.buf, self.eof, self.lines = b"", False, []

    def wait(self, fds=(), timeout=1.0):
        # Waits up to timeout for a line from the PC or for one of fds; returns the fds that are ready. A signal
        # that only set the flag (hands touch) becomes Stop here.
        check_stop()
        watch = list(fds) + ([] if self.eof else [0])
        if not watch:
            return []
        r = select.select(watch, [], [], max(0, timeout))[0]
        check_stop()
        if 0 in r:
            try:
                b = os.read(0, 4096)
            except OSError:
                b = b""
            if not b:
                self.eof = True
            self.buf += b
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                self.lines.append(line.decode("utf-8", "replace").strip())
        return [f for f in r if f != 0]

    def words(self):
        got, self.lines = self.lines, []
        return got + (["quit"] if self.eof else [])

def wait_go(ctl, timeout=None):
    # Nothing is opened or written before the PC says go: the owner has read what happens and pressed Enter. The
    # words after go stay for the step (go and its first word often come in one read). From go, the step's own
    # deadline runs.
    end = time.monotonic() + (GO_WAIT if timeout is None else timeout)
    while time.monotonic() < end:
        if "go" in ctl.lines:
            i = ctl.lines.index("go")
            before, ctl.lines = ctl.lines[:i], ctl.lines[i + 1:]
            if "quit" in before:
                return False
            if _SIG["deadline"]:
                signal.alarm(_SIG["deadline"])
            return True
        if "quit" in ctl.lines or ctl.eof:
            return False
        ctl.wait((), 1.0)
    return False

def decode_events(buf):
    n = len(buf) // EVENT_SIZE
    return [struct.unpack_from(EVENT_FMT, buf, i * EVENT_SIZE) for i in range(n)], buf[n * EVENT_SIZE:]

def ioc(direction, typ, nr, size):
    # asm-generic/ioctl.h, which aarch64 uses: dir 2 bits, size 14, type 8, nr 8.
    return (direction << 30) | (size << 16) | (ord(typ) << 8) | nr

def EVIOCGABS(code):
    return ioc(2, "E", 0x40 + code, ABSINFO_SIZE)

def read_only_ioctl(req):
    # The one ioctl a step makes is EVIOCGABS (an axis's range, read): never EVIOCGRAB or anything that writes.
    return (req >> 30 == 2 and (req >> 8) & 0xff == ord("E") and 0x40 <= (req & 0xff) <= 0x7f and
            (req >> 16) & 0x3fff == ABSINFO_SIZE)

def absinfo(fd, event, code):
    if FAKE:
        t = text("/.fake-run/absinfo/%s-%d" % (event, code), 256)
        if t is None:
            return None
        v = [int(x) for x in t.split()]
    else:
        req = EVIOCGABS(code)
        if not read_only_ioctl(req):
            raise ValueError("refused ioctl 0x%x" % req)
        buf = bytearray(ABSINFO_SIZE)
        fcntl.ioctl(fd, req, buf, True)
        v = struct.unpack(ABSINFO_FMT, bytes(buf))
    return dict(zip(("value", "min", "max", "fuzz", "flat", "res"), v))

EVENT_RX = re.compile(r"^/dev/input/event\d+$")

def open_event(dev):
    # Read-only and non-blocking, with no grab: the menu and Weston go on seeing every event.
    if not EVENT_RX.match(dev) or not EVENT_RX.match(realpath(dev)):
        raise Refused("not an input event device: %s" % dev)
    return os.open(P(dev), os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))

def input_devices():
    devs = []
    for e in glob("/sys/class/input/event*"):
        ev = os.path.basename(e)
        if not re.match(r"event\d+$", ev):
            continue
        d = e + "/device"
        devs.append({"event": ev, "name": text(d + "/name", 256) or "?", "phys": text(d + "/phys", 256),
                     "props": bits(text(d + "/properties", 256)),
                     "caps": {k: bits(text(d + "/capabilities/" + k, 4096)) for k in ("ev", "key", "abs", "sw")}})
    devs.sort(key=lambda x: int(x["event"][5:]))
    return devs

def is_touch(d):
    n = d["name"].lower()
    return "gt9" in n or "goodix" in n  # I11: gt9xx-0 on stock, goodix-ts in the youngelf SDK

def is_headset(d):
    return "headset" in d["name"].lower()

def probe_hold():
    # The probe's log of its hold, after "@@ end" in its output: "start <epoch> pid <pid> limit <s>", a line per
    # signal, and "stop <epoch> <why>" (none if it was killed). Its output is written afresh each time it starts.
    # shell: its shell line ("not bash: run by sh, ..." or "sourced by bash ...": then it can't hold, L3). ignored:
    # the signals its self section's SigIgn line names (one ignored when it started can't be trapped, C16).
    t, why = text_file(PROBE_OUT, 1 << 20)
    p = parse_probe(t) if t else None
    marked = bool(p and p.get("marked"))
    lines = (p["sections"].get("hold") or []) if marked else []
    ign = next((x.split("(", 1)[1].rstrip(")").split() for x in (p["sections"].get("self") or [] if marked else [])
                if x.startswith("SigIgn") and "(" in x), [])
    d = {"start": None, "limit": None, "stop": None, "lines": lines[-6:], "ignored": ign,
         "shell": ((p["sections"].get("shell") or [""])[0].strip() or None) if marked else None}
    for line in lines:
        f = line.split()
        if f[:1] == ["start"] and len(f) > 1 and f[1].isdigit():
            d["start"] = int(f[1])
            if "limit" in f and f.index("limit") + 1 < len(f) and f[f.index("limit") + 1].isdigit():
                d["limit"] = int(f[f.index("limit") + 1])
        elif f[:1] == ["stop"]:
            d["stop"] = " ".join(f[2:]) or "stopped"
    return d

def probe_state():
    # Read only as plain files (text_file): a FIFO at either name would block a plain read until the step's deadline.
    pid, why = text_file(PROBE_PID, 64)
    pid = (pid or "").strip() or None
    alive = False
    if pid and pid.isdigit():
        alive = b"meshflash-probe" in (read("/proc/%s/cmdline" % pid, 4096) or b"")
    sig, why = text_file(PROBE_SIGNALS, 1 << 20)
    h = probe_hold()
    d = {"pid": pid, "alive": alive, "hold": exists(HOLD), "installed": isfile(PROBE_SCRIPT),
         "signals": None if sig is None else sig.splitlines()[-40:], "stop": h["stop"], "hold_lines": h["lines"],
         "limit": h["limit"], "shell": h["shell"], "ignored": h["ignored"]}
    if alive and h["start"] is not None:
        # By the wall clock, as the probe's start line is; it counts its limit in seconds slept, so this errs short.
        d["held"] = max(0, int(time.time()) - h["start"])
        if h["limit"] is not None:
            d["left"] = h["limit"] - d["held"]
    return d

def running(names):
    return [{"pid": p["pid"], "comm": p["comm"]} for p in processes() if p["comm"] in names]

def misc():
    return {n: text(MISC_DIR + "/" + n, 64) for n in MISC_READ}

def backlights():
    return {os.path.basename(b): {k: text(b + "/" + k, 64) for k in
                                  ("brightness", "actual_brightness", "max_brightness", "bl_power")}
            for b in glob("/sys/class/backlight/*")}

def supplies():
    out = {}
    for d in glob("/sys/class/power_supply/*"):
        out[os.path.basename(d)] = {k: text(d + "/" + k, 64) for k in
                                    ("type", "capacity", "status", "voltage_now", "current_now", "online")}
    return out

TTY_RX = re.compile(r"^tty(ACM|USB)\d+$")

def by_id():
    # /dev/serial/by-id names end in the board's USB serial number: masked here (and by finish's scrub).
    out = {}
    for n in listdir("/dev/serial/by-id") or []:
        t = readlink("/dev/serial/by-id/" + n)
        out[scrub(n)] = os.path.basename(t) if t else None
    return out

def serial_ttys():
    return [n for n in listdir("/dev") or [] if TTY_RX.match(n)]  # names only: a tty is never opened

def tty_usb():
    # Each serial port's USB device and its number on the bus (devnum): a board that re-enumerates (it lost power, or
    # reset) comes back with a new devnum, though its tty and by-id names may be the same. The tty's own sysfs path
    # can't show that: it follows the port the board is in. Never a serial attribute.
    out = {}
    for t in serial_ttys():
        dev = "/sys/class/tty/%s/device" % t
        d = realpath(dev) if exists(dev) else None
        for _ in range(4):  # the interface (cdc_acm), or the usb-serial port under it, then the device itself
            if not d or exists(d + "/devnum"):
                break
            d = os.path.dirname(d)
        if d and exists(d + "/devnum"):
            out[t] = {"usb": os.path.basename(d), "devnum": text(d + "/devnum", 16),
                      "busnum": text(d + "/busnum", 16),
                      "id": "%s:%s" % (text(d + "/idVendor", 16), text(d + "/idProduct", 16))}
        else:
            out[t] = None
    return out

def tty_holders(ttys):
    want = set("/dev/" + t for t in ttys)
    found = {}
    if not want:
        return found
    for p in processes():
        for t in sorted(set(fd_targets(p["pid"]) or [])):
            if t in want:
                found.setdefault(os.path.basename(t), []).append(
                    {"pid": p["pid"], "comm": p["comm"], "cmdline": cmdline(p, 120)})
    return found

def usb_snapshot():
    # USB devices from sysfs (never a device's serial attribute), the serial ports and what they hang on.
    devs = {}
    for d in glob("/sys/bus/usb/devices/*"):
        n = os.path.basename(d)
        if ":" in n:
            continue  # an interface: its driver is listed under its device
        drivers = sorted(set(os.path.basename(readlink(i + "/driver") or "") for i in glob(d + "/" + n + ":*")) -
                         {""})
        devs[n] = {"id": "%s:%s" % (text(d + "/idVendor", 16), text(d + "/idProduct", 16)),
                   "speed": text(d + "/speed", 16), "product": text(d + "/product", 128),
                   "maker": text(d + "/manufacturer", 128), "path": realpath(d), "drivers": drivers}
    ttys = {}
    for t in serial_ttys():
        dev = "/sys/class/tty/" + t + "/device"
        ttys[t] = {"device": realpath(dev) if exists(dev) else None,
                   "driver": os.path.basename(readlink(dev + "/driver") or "") or None}
    return {"usb": devs, "ttys": ttys, "by_id": by_id(),
            "role": {os.path.basename(r): text(r + "/role", 64) for r in glob("/sys/class/usb_role/*")}}

def dt_dr_modes():
    out = {}
    for pat in ("/proc/device-tree/*/dr_mode", "/proc/device-tree/*/*/dr_mode", "/proc/device-tree/*/*/*/dr_mode"):
        for f in glob(pat):
            out[f[len("/proc/device-tree"):-len("/dr_mode")]] = text0(f, 64)
    return out

# Wi-Fi chatter in the kernel log can name the network: those lines are dropped, not kept.
WIFI_RX = re.compile(r"(?i)ssid|wlan|wpa|802\.11|rtw|8821|wifi|cfg80211|nl80211|ieee80211|p2p0")

def dmesg_lines():
    # Plain dmesg: it reads the kernel log and clears nothing (never -c).
    code, t = run(["dmesg"], 10, limit=1 << 20, tail=True)
    return t.splitlines() if code == 0 else []

def dmesg_new(before, after):
    # The lines after before's last one; if it has rotated out of the ring, every line before didn't have.
    if not before:
        return list(after)
    last = before[-1]
    for i in range(len(after) - 1, -1, -1):
        if after[i] == last:
            return after[i + 1:]
    old = set(before)
    return [l for l in after if l not in old]

def dmesg_safe(lines, limit=400):
    return [scrub(l)[:300] for l in lines if not WIFI_RX.search(l)][-limit:]

def clocks():
    # BOOTTIME counts a suspend and MONOTONIC doesn't: their gap over a step is how long the DS+ slept.
    return {"boot": time.clock_gettime(time.CLOCK_BOOTTIME), "mono": time.monotonic(), "wall": time.time()}

def wakeup_count():
    # Its read blocks while a wakeup event is in progress (U20), so it is read in a thread given 2 s.
    got = []
    th = threading.Thread(target=lambda: got.append(text("/sys/power/wakeup_count", 64)), daemon=True)
    th.start()
    th.join(2)
    return got[0] if got else "no answer in 2 s"

def suspend_stats():
    return {k: text("/sys/power/suspend_stats/" + k, 64) for k in ("success", "fail", "last_failed_dev")}

def work_dir():
    st = lstat(WORK)
    if "error" in st:
        os.mkdir(P(WORK), 0o755)
    elif st["type"] != "dir":
        raise Refused("%s is there and isn't a folder (a %s): nothing written" % (WORK, st["type"]))

def work_write(name, data):
    # A hands step's own files, under /tmp/meshflash-ds0 and nowhere else (hands touch also writes tpctrl).
    if not re.match(r"^[\w][\w.-]*$", name):
        raise ValueError("not a file name: %r" % name)
    work_dir()
    path = WORK + "/" + name
    if os.path.islink(P(path)):
        raise Refused("%s is a link: nothing written" % path)
    # Never through a link, and never into a FIFO or a device (an open would block, or write somewhere else): it is
    # opened without blocking and checked before anything is written.
    try:
        fd = os.open(P(path), os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o644)
    except OSError as e:
        if e.errno == _errno.ENXIO:  # a FIFO with nothing reading it
            raise Refused("%s is there and isn't a plain file: nothing written" % path)
        raise Refused("%s can't be written (%s): nothing written" % (path, e.strerror))
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise Refused("%s is there and isn't a plain file: nothing written" % path)
    os.ftruncate(fd, 0)
    with os.fdopen(fd, "w" if isinstance(data, str) else "wb") as f:
        f.write(data)
    return path

def write_tpctrl(value):
    # The one sysfs file DS-0 ever writes, and only hands touch: the touch panel's switch (0 turns it on, I14).
    if not re.match(r"^\d{1,3}$", value or ""):
        raise ValueError("not a tpctrl value: %r" % value)
    with open(P(TPCTRL), "w") as f:
        f.write(value + "\n")
'''


def _constants():
    names = ("APPS", "PROBE_SCRIPT", "PROBE_OUT", "PROBE_MARK", "WORK", "HOLD", "PROBE_PID", "PROBE_SIGNALS",
             "GO_WAIT", "MENU_BINS")
    return "".join("%s = %r\n" % (n, globals()[n]) for n in names)


def device_source(body):
    """The whole program for the device: devicelib's emit, the constants above, DEVICE_LIB, then body (which calls
    start() first)."""
    return dl.DEVICE_HELPERS + _constants() + DEVICE_LIB + body


def hands_source(body):
    """A hands step's program: device_source with HANDS_LIB before body."""
    return device_source(HANDS_LIB + body)


# The same helpers on this side, for scrubbing what ssh says and for the tests. Running DEVICE_LIB here only defines
# functions: nothing is read until a function is called.
LIB = {}
exec(dl.DEVICE_HELPERS + _constants() + DEVICE_LIB, LIB)
scrub = LIB["scrub"]
scrub_obj = LIB["scrub_obj"]
# And HANDS_LIB's, for the tests (the evdev decoder, the ioctl numbers, the by-id masking).
HLIB = {}
exec(dl.DEVICE_HELPERS + _constants() + DEVICE_LIB + HANDS_LIB, HLIB)
LINE_MARK = HLIB["LINE_MARK"]

# A hands step's program reaches the DS+ as `python3 -c BOOT`, which reads "<length>\n<program>" from stdin and runs
# it; stdin then stays open as the PC's line channel (go, stop, quit...), which `python3 -` can't give: it reads its
# program to the end of stdin. os.read, not sys.stdin: a buffered read could swallow the first control line.
BOOT = r'''import os, sys
def _take(n):
    b = b""
    while len(b) < n:
        c = os.read(0, n - len(b))
        if not c:
            sys.exit(3)
        b += c
    return b
_h = b""
while not _h.endswith(b"\n"):
    _h += _take(1)
exec(compile(_take(int(_h)), "meshflash-ds0", "exec"))
'''


class Session:
    """One hands program running on the DS+ (or, local=True, on this machine for the tests), kept open both ways:
    what it prints arrives on q as ("dev", the dict after LINE_MARK), ("result", the RESULT_MARK JSON), ("text",
    any other line) and finally ("eof", exit code); send() writes a line to its stdin. ssh is started in its own
    session, so the owner's Ctrl+C reaches this script alone, which then tells the program to stop (hands touch puts
    tpctrl back) rather than cutting the link."""

    def __init__(self, host, source, args, q, local=False, env=None):
        self.host, self.q = host, q
        if local:
            cmd = [sys.executable, "-I"] + PY_FLAGS + ["-c", BOOT] + list(args)
        else:
            cmd = ["ssh"] + dl.SSH_OPTS + [host, "python3 %s -c %s %s" % (
                " ".join(PY_FLAGS), shlex.quote(BOOT), " ".join(shlex.quote(a) for a in args))]
        try:
            self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      start_new_session=True, env=env)
        except FileNotFoundError:
            raise dl.Failed(why_ssh_failed(host, 255, "ssh: this PC has no ssh command"))
        self.err, self.result = [], None
        self._err = threading.Thread(target=lambda: self.err.append(self.p.stderr.read()), daemon=True)
        self._err.start()
        self._out = threading.Thread(target=self._read, daemon=True)
        self._out.start()
        data = source.encode()
        self._write(b"%d\n" % len(data) + data)

    def _write(self, b):
        try:
            self.p.stdin.write(b)
            self.p.stdin.flush()
            return True
        except (OSError, ValueError):
            return False

    def send(self, line):
        return self._write((line + "\n").encode())

    def _read(self):
        for raw in self.p.stdout:
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if line.startswith(dl.RESULT_MARK):
                try:
                    self.result = dl.find_result(line)
                except Exception:
                    self.result = None
                self.q.put(("result", self.result))
            elif line.startswith(LINE_MARK):
                try:
                    self.q.put(("dev", json.loads(line[len(LINE_MARK):])))
                except ValueError:
                    self.q.put(("text", line))
            else:
                self.q.put(("text", line))
        self.p.wait()
        self._err.join(5)
        self.q.put(("eof", self.p.returncode))

    def close(self, timeout=20):
        try:
            self.p.stdin.close()
        except OSError:
            pass
        try:
            self.p.wait(timeout)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        self._pipes()
        return self.p.returncode

    def kill(self):
        if self.p.poll() is None:
            self.p.kill()
            self.p.wait()
        self._pipes()

    def _pipes(self):
        # Once ssh has ended its readers see the end; the pipes are then closed here.
        for t in (self._out, self._err):
            t.join(5)
        for f in (self.p.stdin, self.p.stdout, self.p.stderr):
            try:
                f.close()
            except OSError:
                pass

    def failure(self):
        """Why it ended without a result, in plain words (show(): the DS+'s address as given)."""
        code = self.p.returncode
        err = dl.quiet(b"".join(self.err).decode("utf-8", "replace"))
        words = why_ssh_failed(self.host, code, err) if self.host is not None else ""
        if not words and ("python3: not found" in err or "python3: command not found" in err):
            words = NO_PYTHON
        if not words:
            words = "the DS+ program ended without a result (exit %s): %s" % (code, err[-1500:] or "no message")
        return show(words, self.host)


def out_dir(out=None):
    path = out or OUT
    os.makedirs(path, exist_ok=True)
    return path


HOST_HELP = ("give it as --host root@<address> (with make, RGDS=root@<address> after the target, e.g. "
             "make device-check-rgds RGDS=root@<address>). The address is in your router's list of devices or the "
             "DS+'s Wi-Fi settings; root@anbernic.local may also work if the DS+ runs Avahi (L21).")

# How to wake a sleeping DS+, in whole sentences after "To wake it: " (I19: the lid resumes it in about 3 s). A
# gamepad button may not: its keys are polled. A short Power press is the last resort, for a DS+ still asleep after
# the lid; while it is awake Power is never pressed: it sleeps it, and the steps measure what a sleep does (the
# owner's answer, 30 Nov 2026). An awake DS+ off the Wi-Fi doesn't answer either, and the holding probe may leave
# its screens dark, so the Wi-Fi comes before the last resort.
WAKE = ("Open the lid; if it is open already, close it for a moment and open it again (it resumes in about 3 s; a "
        "gamepad button may not wake it). Give its Wi-Fi a minute to come back, and check the DS+ is on your Wi-Fi. "
        "Only if it still doesn't answer this PC after that, and its screens stay dark, press Power once, briefly: "
        "the last resort. While the DS+ is awake, never press Power: it puts it to sleep.")


def fill(text, host):
    """text with each root@<address> filled in with the DS+ as the owner gave it (an ssh alias stands for the whole),
    and a bare <address> with the name after the @, so the commands the words give can be pasted (the owner's answer:
    the address may be printed, SPEC 11). HOST_HELP, which says how to give it, keeps its placeholder; with no host
    (the tests' fake DS+, --local) nothing changes."""
    if not host or not isinstance(text, str):
        return text
    bare = host.rsplit("@", 1)[-1] if "@" in host else None
    parts = text.split(HOST_HELP)
    for i, p in enumerate(parts):
        p = p.replace("root@<address>", host)
        parts[i] = p.replace("<address>", bare) if bare else p
    return HOST_HELP.join(parts)


def show(text, host):
    """What the owner reads, and what this PC saves: scrub()bed, but with the DS+'s own address as the owner gave it
    left as it is (ssh's words name it: "connect to host <it> port 22"), whole or as the bare name after the @, and the
    commands filled in (fill). Only whole names are kept, so a short alias can't shield part of another word."""
    if not isinstance(text, str):
        return text
    if not host:
        return scrub(text)
    names = sorted({host, host.rsplit("@", 1)[-1]} - {""}, key=len, reverse=True)
    # ssh writes a host name in lower case, so the name is found in any case; what is kept is the text's own.
    rx = re.compile(r"(?<![\w.-])(%s)(?![\w-])" % "|".join(re.escape(n) for n in names), re.I)
    pieces = rx.split(text)  # odd places: the address itself
    return fill("".join(p if i % 2 else scrub(p) for i, p in enumerate(pieces)), host)


class Report(dl.Report):
    """devicelib's Report, each line going through show(): scrubbed, with the DS+'s address as given."""

    def __init__(self, log_path, host=None):
        super().__init__(log_path)
        self.host = host

    def say(self, line=""):
        super().say(show(line, self.host))

    def log(self, line=""):
        super().log(show(line, self.host))


def need_host(host):
    """Refuses, with how to set it, when no address was given (an empty RGDS in make), or an address without root@
    (ssh would log in as this PC's user, and the DS+'s refusal would send the owner to ssh-copy-id for nothing). A
    name with no dot or colon may be an ssh alias with User root, so it goes through."""
    h = (host or "").strip()
    if not h:
        dl.die("No DS+ address: " + HOST_HELP, 2)
    if "@" not in h and ("." in h or ":" in h):
        dl.die("Give the DS+ as root@<address>, not the address alone: it is reached as root, and without root@ ssh "
               "would log in as this PC's own user. " + HOST_HELP[0].upper() + HOST_HELP[1:], 2)
    return h


KEY_LOGIN = ("These scripts use BatchMode=yes, which never asks for a password, so they need your ssh key on the "
             "DS+: run `ssh-copy-id root@<address>` once (it asks for the DS+'s root password, root: yours to "
             "type). Then, recommended, set a new root password on the DS+ with `passwd` (yours to run): until "
             "then anyone on the same Wi-Fi can log in to it as root.")


def why_ssh_failed(host, code, stderr):
    """ssh's failure in plain words for the DS+, with what to do, or "" when ssh itself worked: what ssh said, and the
    commands, through show() (the DS+'s address as the owner gave it, every other one masked)."""
    if code != 255:
        return ""
    return show(_why_ssh_failed(dl.quiet(stderr), host), host)


def _why_ssh_failed(stderr, host):
    e = show(stderr, host)
    low = e.lower()
    said = " ssh said: %s" % e if e else ""
    if e == "ssh: this PC has no ssh command":  # devicelib.ssh's own words
        return "This PC has no ssh command: install the OpenSSH client (on Debian or Ubuntu, openssh-client)."
    if e.startswith("ssh: no answer within"):  # devicelib.ssh's own time limit, not ssh's
        return ("The DS+ stopped answering before the check ended (%s): the link dropped, or the DS+ slept (a "
                "closed lid sleeps it). To wake it: %s Then try again." % (e[len("ssh: "):], WAKE))
    if "permission denied" in low:
        return ("The DS+ refused a key login. " + KEY_LOGIN + " (If you gave an ssh alias, its ~/.ssh/config entry "
                "needs User root.)" + said)
    if "could not resolve hostname" in low or "name or service not known" in low:
        return "This PC can't find that host name: " + HOST_HELP + said
    if "timed out" in low or "no route to host" in low or "network is unreachable" in low:
        # The address first: waking an awake DS+ by the lid sleeps it for nothing.
        return ("The DS+ didn't answer within 8 s: asleep (the lid closed), switched off, off this Wi-Fi, or at "
                "another address. First look in your router's list of devices: if the DS+ is there at another "
                "address, run again with that one. If not, it may be asleep. To wake it: %s Then try again.%s" % (
                    WAKE, said))
    if "connection refused" in low:
        return ("The DS+ answered, but no ssh server listens there: its sshd may be off (stock starts it from "
                "/etc/init.d/S50sshd, L21), or the address is another device's." + said)
    if "identification has changed" in low:
        return ("The DS+'s host key changed (a reflashed card makes a new one; otherwise something else answers "
                "at that address). If you know why, remove the old key with `ssh-keygen -R <address>` (your call), "
                "then `ssh-copy-id root@<address>` asks you to trust the new key (only at home, on your own Wi-Fi, "
                "as in the runbook's step 0)." + said)
    if "host key verification failed" in low:
        return ("This PC doesn't know the DS+'s host key yet. `ssh-copy-id root@<address>` (yours to run) shows "
                "its fingerprint and asks before trusting it (the stock DS+ has nowhere to read it for comparison: "
                "say yes only at home, on your own Wi-Fi), and also sets up the key login. " + KEY_LOGIN + said)
    if not e:
        return ("ssh to the DS+ failed (exit 255) without a word: most often the link dropped (ssh gives up after "
                "about 40 s with no answer): the DS+ slept or left the Wi-Fi. To wake it: %s Then try again." % WAKE)
    return "ssh to the DS+ failed (exit 255):" + said


def run_device(host, source, args=(), timeout=200):
    """Runs a device program on the DS+ over one ssh and returns its result, or raises devicelib.Failed in plain
    words (show(): scrubbed, the DS+'s address as given)."""
    try:
        return dl.run_device_python(host, source, args, timeout, why=why_ssh_failed, no_python=NO_PYTHON,
                                    flags=PY_FLAGS)
    except dl.Failed as e:
        raise dl.Failed(show(str(e), host))


def run_local(source, args=(), timeout=200, env=None):
    """Runs a device program on this machine (check --local, and the tests with --root and --fake), in isolated
    mode (-I: no user site folder, no PYTHON* variables, the working folder not on sys.path)."""
    try:
        p = subprocess.run([sys.executable, "-I"] + PY_FLAGS + ["-"] + list(args), input=source.encode(),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        raise dl.Failed("the program didn't end within %d s" % timeout)
    result = dl.find_result(p.stdout.decode("utf-8", "replace"))
    if result is None:
        tail = p.stderr.decode("utf-8", "replace").strip()
        raise dl.Failed("the program ended without a result (exit %d): %s" % (p.returncode,
                                                                              scrub(tail[-2000:]) or "no message"))
    return result


def gate_words(g):
    """Why the gate refused, in plain words."""
    why = []
    if not g.get("anbernic_misc"):
        why.append("it has no /sys/class/anbernic_misc (the Anbernic kernel's own class)")
    compat = g.get("compatible") or []
    if "rockchip,rk3568" not in compat:
        why.append("its device tree doesn't list rockchip,rk3568 (it lists %s)" % (" ".join(compat) or "nothing"))
    model = g.get("model")
    words = ("REFUSED: this is not an RG DS Plus: %s; its model is %s. Nothing more was read on it." %
             ("; ".join(why) or "the gate said no", repr(model) if model else "not readable"))
    if model and "Raspberry Pi Compute Module 0" in model:
        return words + (" It looks like the CardputerZero: its own check is make device-check. Check the address "
                        "you gave (RGDS=root@<the DS+'s address>).")
    return words + (" Check the address you gave (RGDS=root@<the DS+'s address>). If it is your DS+, its device tree "
                    "differs from what the research expects (U23): tell the session the strings above; changing the "
                    "gate is your call.")
