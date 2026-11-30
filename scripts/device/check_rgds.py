"""The RG DS Plus device check (DS-0): what meshflash's port needs to know, read from the DS+ itself.

    python3 scripts/device/check_rgds.py check --host root@<address>     read-only, one ssh (make device-check-rgds)
    python3 scripts/device/check_rgds.py check --local                   the same program here (a smoke test, offline)
    python3 scripts/device/check_rgds.py probe install|remove|hold|release --host root@<address>   (writes; your go)
    python3 scripts/device/check_rgds.py hands <step> --host root@<address>                        (you there)

`check` runs one ssh (BatchMode: a key login, never a password), sending a Python program to the DS+ that reads and
changes nothing there (run with python3 -B, as every DS+ program is: no __pycache__ is written beside the standard
modules it imports). Its first act is the identity gate (rgdslib.py): it reads those two and the device tree's model
(for the refusal's words), and unless /sys/class/anbernic_misc exists and /proc/device-tree/compatible lists
rockchip,rk3568, it refuses and reads nothing more. Then it reads, for the checks
docs/rgdsplus-research.md section 7 marks read-only (C1, C2, C4-C8, C9 only as whether weston-info or wayland-info
exists, C10, C11, C13, C14, C17, C18, C21, C22, C25-C29, C30 without the cold boot, C34-C36, C37 only if debugfs is
already mounted), and for what DS-1 needs beside them (an RG DS told from a DS+, HOME, /root/.config, free space):

- files under /proc and /sys: the device tree's model, compatible, key codes (big-endian linux,code), backlight
  phandles and touch size; /proc/config.gz (through gzip); modules; DRM connectors and their modes; framebuffers;
  backlights; /sys/class/anbernic_misc's switches (read, never written); input devices and their capability bitmaps;
  power supplies; /sys/power (never wakeup_count, whose read can block); the RTC; mounts; the lstat of the menu's
  attribute file (/mnt/data/dmenu/dmenu_attr.ini), of dmenu_ln's menu switches (/mnt/vendor/res2.ini, res3.ini,
  /mnt/mmc/dmenu.bin) and of a community mod's folders (/mnt/mod, /mnt/mmc/anbernic/mod, Apps' mod_set);
  processes, their command lines and where their open files lead (readlink of /proc/<pid>/fd: no device is ever
  opened), and Weston's environment (allowlisted names with values, the rest by name);
- text files: version.ini and board.ini (the model, as cbepx-me's toolkit reads it: C3), the Weston, profile,
  launcher and sshd files section 7 names, Weston's log, the gamecontroller files, the CA bundles and the two
  certificate folders as Go reads them (PEM certificates counted, never kept), the probe's output beside the probe
  (folded into the summary) and
  its files under /tmp/meshflash-ds0; the vendor scripts under /mnt/vendor and /etc/init.d searched for what
  sleeps the device (text files under 1 MB, 20 s at most), then its programs and libraries for the same words as
  bytes (as `grep -rl` would; each under 64 MB, 20 s at most; only the names of those that match are kept); every
  module file under /lib/modules and /usr/lib/modules and their modules.builtin, and whether
  /lib/modules/<release>/ has modules.alias and modules.dep (exists only); the PNG headers of the Apps icons;
- listings and free space of /, /userdata, /mnt/mmc (and /mnt/sdcard, /tmp); whether /root/.config exists;
- three programs, each time-limited: `weston --version` (only if /usr/bin/weston is an ELF program: it prints and
  exits, never connects), `busybox` (its version line) and, if the DS+ has curl, a HEAD request to each site meshflash
  reads (as check.py asks: nothing changes there; `curl -q`, so no ~/.curlrc there is read). --no-net, which
  --local implies, skips the HEAD requests (the other two still run);
- the regulators (C37) only if debugfs is already mounted: nothing is ever mounted.

It never opens a tty, an input device, a DRM node or the framebuffer, never connects to Weston, never runs
weston-info, wayland-info or bright.dge (C9 only looks for the first two), never reads /etc/shadow, /root/.ssh or a
key, never prints an IP or MAC address it read on the DS+, a Wi-Fi network name, a USB serial number, the DS+'s host
name (avahi's title names it: masked) or the environment beyond the allowlist. The address the owner gives (--host)
is printed as given, in the commands the words give (rl.show; the owner's answer). The summary (under 60 lines,
grouped like section 7, each line naming the facts it settles) is printed; the summary, the whole result and the raw
texts go to dist/rgds-ds0/check-<stamp>.log and .json.

`probe` (writes; the owner's go) is one ssh, the gate first, and writes exactly this and nothing else:
- install: the probe, scripts/device/rgds/meshflash-probe.sh, as /mnt/mmc/Roms/APPS/meshflash-probe.sh, written in
  place (no temporary name: the owner's list has none), synced, read back and its sha256 compared. If the write
  fails (the card full or read-only), what it wrote is removed again and the words say why. Refused, with nothing
  written, if /mnt/mmc isn't mounted or is read-only, if the DS+ has no /bin/bash, if the probe is running, or if
  the script or its output (meshflash-probe.txt) is there without the probe's mark line (the words then give that
  file's first line, and the owner's own commands to look at it and delete it).
- remove: deletes those two, each only if it carries the mark (otherwise nothing is removed), and never while the
  probe runs. /tmp/meshflash-ds0 is left; the words say whether /tmp is memory there (gone at the next restart) or
  not (then what is in it, and the owner's command to delete it), and whether the hold flag is still on.
- hold: creates /tmp/meshflash-ds0 if missing, and the flag /tmp/meshflash-ds0/hold.
- release: deletes /tmp/meshflash-ds0/hold, then watches for up to 5 s whether the probe ends.
What the probe itself reads and writes is in its own header. Each action's words go to dist/rgds-ds0/probe-*.txt.

`hands <step>` (the owner at the DS+, in their own terminal: it refuses when its input isn't a terminal) keeps one
ssh open for the step: a program sent with `python3 -c` (rgdslib.BOOT), so stdin stays a line channel from this
side. The gate runs first; the program then sends its state and opens, reads or writes nothing more until the owner
has read what happens and pressed Enter. Each step says before it starts what it reads, writes and asks; STEPS
below has the words. It never opens a tty, never grabs an input device (they are opened read-only, and the one ioctl
is EVIOCGABS, an axis's range), never kills, stops or signals a process, never mounts, never clears the kernel log,
and writes only:
- touch: /sys/class/anbernic_misc/tpctrl (saved, 0 written, the saved value put back in a finally, then read back:
  its signal handlers only set a flag that the loop turns into a stop, so no signal can land in that finally; if
  the DS+ doesn't confirm the put-back, the exact command to put it back is printed), and
  /tmp/meshflash-ds0/touch-tpctrl.txt (the saved value, in case the link drops; removed again once the put-back
  reads back right, and while it holds a value tpctrl doesn't, the step refuses, writing nothing, and says how to
  put it back);
- lid: /tmp/meshflash-ds0/lid-capture.py, lid.out, lid.json (and lid.json.new, renamed): a capture that runs by
  itself on the DS+ (its own session, SIGHUP ignored, 60 s at most), so it finishes if the DS+ sleeps and the link
  drops; this side then reconnects for up to 90 s to fetch lid.json;
- every other step (buttons, signals, board, charger, settings, battery, weston): nothing.
Only `hands weston` connects to Weston: it runs wayland-info or weston-info, if present, which list the globals and
draw nothing. The steps that need the probe holding (buttons, touch, signals, lid) refuse to start when it has too
little of its 15 minutes left, and say how much it has; buttons asks the DS+ before each prompt whether it still
holds, and the others report its own stop line ("the time limit passed", "the hold flag was removed") after.
Each step's summary goes to dist/rgds-ds0/hands-<step>-<stamp>.txt (for the T14 session to read) and everything it
saw, every event included, to the .log beside it.
"""

import argparse
import collections
import hashlib
import json
import math
import os
import queue
import re
import sys
import threading
import time

sys.dont_write_bytecode = True  # no __pycache__ in the repository
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devicelib as dl  # noqa: E402
import rgdslib as rl  # noqa: E402
from check import SITES  # noqa: E402  the sites meshflash reads, as the Cardputer's check asks them

PROBE_ACTIONS = ("install", "remove", "hold", "release")
# The steps with the owner at the DS+ (section 7's "owner present"), in the runbook's order; STEPS has the details.
HANDS = collections.OrderedDict([
    ("buttons", "C18 C19: each button and the stick, read-only; needs the probe holding"),
    ("touch", "C24: touch ranges, corners and ghosts; writes tpctrl and puts it back; needs the probe holding"),
    ("signals", "C16: Menu, Return, Menu+Start against the probe; needs the probe holding"),
    ("lid", "C20 C38: the lid shut 5 s, a capture on the DS+; needs the probe holding"),
    ("board", "C31-C34: a board on each port, never opened"),
    ("charger", "C39: the charger plugged and unplugged with a board on OTG"),
    ("settings", "C12: the vendor switches and backlights after each Settings change, at the menu"),
    ("battery", "C35: both gauges against the menu's percentage"),
    ("weston", "C9: wayland-info or weston-info, if present (draws nothing)"),
])

# The device program after rgdslib's DEVICE_LIB: start() (the gate) first, then each check in turn.
CHECK = r'''
import signal

class TimeUp(Exception):
    pass

def _alarm(sig, frame):
    raise TimeUp()

def _args(ap):
    ap.add_argument("--site", action="append", default=[])
    ap.add_argument("--no-net", action="store_true")
    ap.add_argument("--deadline", type=int, default=150)

A, G = start(_args)
signal.signal(signal.SIGALRM, _alarm)
signal.alarm(A.deadline)
r = {"gate": G, "local": LOCAL, "fake": FAKE, "root": ROOT, "started": time.time(), "errors": {}}
RAW = {}
PROCS = []

def keep(name, s, limit=65536):
    if s:
        RAW[name] = s if len(s) <= limit else s[:limit] + "\n[cut at %d bytes]" % limit

def step(key, fn):
    try:
        r[key] = fn()
    except TimeUp:
        raise
    except Exception as e:
        r["errors"][key] = "%s: %s" % (type(e).__name__, e)

def first(v):
    return v[0] if v else None

def procs_like(rx):
    c = re.compile(rx)
    return [p for p in PROCS if c.search(p["comm"]) or (p["args"] and c.search(os.path.basename(p["args"][0])))]

def plist(ps):
    return [{"pid": p["pid"], "comm": p["comm"], "cmdline": cmdline(p), "uid": p["uid"]} for p in ps]

def machine():
    return run(["uname", "-m"])[1] if FAKE else os.uname().machine

def dt_path(real):
    for pre in ("/sys/firmware/devicetree/base", "/proc/device-tree"):
        if real == pre:
            return "/"
        if real and real.startswith(pre + "/"):
            return real[len(pre):]
    return None

def kind(b):
    if b is None:
        return None
    if b[:4] == b"\x7fELF" and len(b) >= 20:
        m = struct.unpack("<H", b[18:20])[0]
        return "ELF %s %s" % ({1: "32-bit", 2: "64-bit"}.get(b[4], "?"),
                              {0xb7: "aarch64", 0x28: "arm", 0x3e: "x86-64"}.get(m, "machine %d" % m))
    if b[:2] == b"#!":
        return "script, " + b[2:].split(b"\n")[0].decode("utf-8", "replace").strip()
    return "data"

def walk_names(top, cap=3000, depth=None):
    base = P(top)
    if not os.path.isdir(base):
        return None
    out = []
    for dirpath, dirs, files in os.walk(base):
        dirs.sort()
        rel = os.path.relpath(dirpath, base)
        if depth is not None and rel != "." and rel.count(os.sep) + 1 >= depth:
            dirs[:] = []
        for f in sorted(files):
            out.append(f if rel == "." else rel + "/" + f)
            if len(out) >= cap:
                return out
    return out

def c1():
    osr = text("/etc/os-release") or ""
    pretty = next((l.split("=", 1)[1].strip().strip('"') for l in osr.splitlines() if l.startswith("PRETTY_NAME=")),
                  None)
    v, why = text_file("/mnt/vendor/oem/version.ini", 65536)
    keep("/mnt/vendor/oem/version.ini", v)
    mem = {}
    for line in (text("/proc/meminfo") or "").splitlines():
        k, _, rest = line.partition(":")
        if k in ("MemTotal", "MemAvailable", "SwapTotal", "CmaTotal"):
            mem[k] = rest.strip()
    # How cbepx-me's toolkit tells the two models apart (DS-0's desk check, C3; its release 1.1.1, Ports/mod/main.py
    # and dmenu_attr.py): board.ini's first line, "RGds" or "RGdsplus", and the size of the menu's attribute file
    # (184 bytes on the DS+, 176 on the RG DS).
    b, bwhy = text_file("/mnt/vendor/oem/board.ini", 4096)
    keep("/mnt/vendor/oem/board.ini", b)
    uid = os.getuid()
    pw = passwd_entry(uid)
    return {"model": G["model"], "compatible": G["compatible"], "anbernic_misc": listdir("/sys/class/anbernic_misc"),
            "board_ini": b, "board_ini_why": bwhy, "dmenu_attr": lstat("/mnt/data/dmenu/dmenu_attr.ini"),
            # What dmenu_ln picks as the menu (rgdslib.MENU_BINS), and a community mod's folders, by name only:
            # where this DS+ differs from the stock image.
            "menu_files": {p: lstat(p) for p in ("/mnt/vendor/res2.ini", "/mnt/vendor/res3.ini", "/mnt/mmc/dmenu.bin")},
            "mod_dirs": {p: lstat(p) for p in ("/mnt/mod", "/mnt/mmc/anbernic/mod", "/mnt/mmc/Roms/APPS/mod_set")},
            "version_ini": v, "version_ini_why": why, "osrelease": text("/proc/sys/kernel/osrelease"),
            "kversion": text("/proc/sys/kernel/version"), "machine": machine(), "os": pretty,
            "cmdline": text("/proc/cmdline"), "memory": mem, "python": sys.version.split()[0], "uid": uid,
            "user": pw["name"] if pw else str(uid), "groups": [group_name(g) for g in os.getgroups()]}

def c2():
    names = listdir("/dev") or []
    return {"boot_device": text("/sys/class/anbernic_misc/boot_device", 64),
            "disks": [n for n in names if re.match(r"mmcblk\d+$", n)]}

CONFIG_WANT = ("USB_ACM", "USB_SERIAL", "USB_SERIAL_GENERIC", "USB_SERIAL_CP210X", "USB_SERIAL_CH341",
               "USB_SERIAL_FTDI_SIO", "USB_SERIAL_PL2303", "FB", "DRM_FBDEV_EMULATION", "FRAMEBUFFER_CONSOLE",
               "DRM_IGNORE_IOTCL_PERMIT", "PM_WAKELOCKS", "PM_AUTOSLEEP", "SUSPEND", "MODULES", "DEVTMPFS",
               "USB_EHCI_HCD", "USB_OHCI_HCD", "DEBUG_FS", "INPUT_EVDEV", "VT")

def c4():
    b = read("/proc/config.gz", 4 << 20)
    if b is None:
        return {"present": False}
    try:
        cfg = gzip.decompress(b).decode("utf-8", "replace")
    except (OSError, EOFError, ValueError) as e:
        return {"present": True, "count": 0, "error": "%s: %s" % (type(e).__name__, e), "options": {}}
    opts = {}
    for line in cfg.splitlines():
        m = re.match(r"CONFIG_(\w+)=(.*)$", line)
        if m:
            opts[m.group(1)] = m.group(2)
            continue
        m = re.match(r"# CONFIG_(\w+) is not set$", line)
        if m:
            opts[m.group(1)] = "n"
    want = {k: opts.get(k) for k in CONFIG_WANT}
    keep("/proc/config.gz (the options asked)", "\n".join(
        ("CONFIG_%s=%s" % (k, v)) if v not in (None, "n") else
        ("# CONFIG_%s is not set" % k) if v == "n" else "(no CONFIG_%s line)" % k for k, v in sorted(want.items())))
    return {"present": True, "count": len(opts), "options": want,
            "usb_serial": {k: v for k, v in sorted(opts.items()) if k.startswith("USB_SERIAL_") and v in ("y", "m")}}

KO_RX = re.compile(r"\.ko(\.(gz|xz|zst))?$")
# The serial drivers' module names (cdc-acm.ko's file name has a hyphen, its module name an underscore).
SERIAL_MODS = ("cdc-acm", "cdc_acm", "usbserial", "ch341", "cp210x", "ftdi_sio", "pl2303")

def ko_stem(name):
    return KO_RX.sub("", os.path.basename(name))

def ko_files(top, cap=8000, budget=8.0):
    # Every module file under top, at any depth (kernel/drivers/usb/class/cdc-acm.ko is five down); links are not
    # followed (<release>/build may lead to a source tree).
    base = P(top)
    if not os.path.isdir(base):
        return None
    end, names, done = time.monotonic() + budget, [], True
    for dirpath, dirs, files in os.walk(base):
        dirs.sort()
        rel = os.path.relpath(dirpath, base)
        names += [f if rel == "." else rel + "/" + f for f in sorted(files) if KO_RX.search(f)]
        if len(names) >= cap or time.monotonic() > end:
            done = False
            break
    builtin = []
    for rel in listdir(top) or []:
        t, why = text_file(top + "/" + rel + "/modules.builtin", 1 << 20)
        builtin += [rel + ": " + l.strip() for l in (t or "").splitlines() if ko_stem(l.strip()) in SERIAL_MODS]
    return {"count": len(names), "complete": done, "first": names[:8],
            "serial": [n for n in names if ko_stem(n) in SERIAL_MODS][:40], "builtin": builtin[:40]}

def c5():
    dirs, seen = {}, {}
    for top in ("/lib/modules", "/usr/lib/modules"):
        real = realpath(top)
        if real in seen:
            dirs[top] = "same as " + seen[real]
            continue
        seen[real] = top
        dirs[top] = ko_files(top)
    # A module loads by itself on plug-in only through modprobe, which looks in /lib/modules/<release>/ (modules.dep,
    # modules.alias): a .ko loose in a flat /lib/modules needs an insmod.
    rel = text("/proc/sys/kernel/osrelease", 256) or ""
    found = {n: isfile("/lib/modules/%s/%s" % (rel, n)) if rel else None for n in ("modules.alias", "modules.dep")}
    return {"release": rel, "modprobe_files": found, "usb_drivers": listdir("/sys/bus/usb/drivers"),
            "usb_serial_drivers": listdir("/sys/bus/usb-serial/drivers"),
            "dirs": dirs,
            "loaded": [l.split()[0] for l in (text("/proc/modules", 262144) or "").splitlines() if l.strip()]}

def c6():
    return {"dri": listdir("/dev/dri"), "fb_nodes": [n for n in listdir("/dev") or [] if re.match(r"fb\d+$", n)],
            "graphics": listdir("/sys/class/graphics"),
            "fb0": {k: text("/sys/class/graphics/fb0/" + k, 256)
                    for k in ("name", "virtual_size", "bits_per_pixel", "stride")}}

def c7():
    out = []
    for c in glob("/sys/class/drm/card*-*"):
        out.append({"name": os.path.basename(c), "status": text(c + "/status", 64), "enabled": text(c + "/enabled", 64),
                    "dpms": text(c + "/dpms", 64), "modes": (text(c + "/modes", 8192) or "").split(),
                    "entries": listdir(c)})
    return out

WESTON_FILES = ("/etc/init.d/S49weston", "/etc/xdg/weston/weston.ini", "/tmp/.weston_drm.conf")
LOG_RX = re.compile(r"output|associat|head|dsi|writeback|mode|transform|flow|version|libinput|touch|calibrat|gt9|"
                    r"goodix", re.I)

def c8():
    files, texts = {}, {}
    for f in list(WESTON_FILES) + glob("/etc/profile.d/*.sh"):
        if f in files:
            continue
        t, why = text_file(f, 262144)
        files[f] = len(t) if t is not None else why
        if t is not None:
            texts[f] = t
            keep(f, t)
    flows = []
    for f, t in texts.items():
        # Only lines that set it: the DS+'s weston.sh carries "# export WESTON_OUTPUT_FLOW=vertical" too.
        for m in re.finditer(r"(?m)^[ \t]*(?:export[ \t]+)?WESTON_OUTPUT_FLOW\s*=\s*[\"']?([\w-]+)", t):
            flows.append([f, m.group(1)])
    sockets = {}
    found = glob("/var/run/wayland-*") + glob("/run/wayland-*") + glob("/var/run/0-runtime-dir/wayland-*")
    for p in sorted(set(found)):
        sockets[p] = lstat(p)
    procs, logs = [], []
    for p in procs_like(r"^weston$"):
        env = environ(p["pid"])
        fds = fd_targets(p["pid"]) or []
        procs.append({"pid": p["pid"], "cmdline": cmdline(p, 300), "uid": p["uid"],
                      "env": None if env is None else env_safe(env),
                      "dri": sorted(set(t for t in fds if t.startswith("/dev/dri/"))),
                      "input": sorted(set(t for t in fds if t.startswith("/dev/input/")))})
        for i, a in enumerate(p["args"]):
            if a.startswith("--log="):
                logs.append(a[6:])
            elif a in ("--log", "-l") and i + 1 < len(p["args"]):
                logs.append(p["args"][i + 1])
    for t in texts.values():
        logs += [m.group(1).strip("\"'") for m in re.finditer(r"--log[= ](\S+)", t)]
    logs += glob("/var/log/*weston*") + glob("/tmp/*weston*")
    log = {}
    for l in [x for x in dict.fromkeys(logs) if x.startswith("/") and isfile(x)][:4]:
        t = tail(l) or ""
        lines = [x for x in t.splitlines() if LOG_RX.search(x)][:120]
        keep("weston log %s (its lines about outputs and input)" % l, "\n".join(lines))
        log[l] = {"lines": len(t.splitlines()),
                  "assoc": re.findall(r"associating input device (\S+) with output (\S+)", t)[:20],
                  "outputs": [x.strip() for x in lines if "Output" in x][:20]}
    w = which("weston")
    wkind = kind(read(w, 64)) if w else None
    # Only the real program is asked: a wrapper script might ignore --version and start something.
    ask = w and (wkind or "").startswith("ELF")
    return {"files": files, "flows": flows, "xdg_weston": listdir("/etc/xdg/weston"),
            "runtime_0": listdir("/var/run/0-runtime-dir"), "sockets": sockets, "procs": procs, "binary": w,
            "binary_kind": wkind, "version": run([w, "--version"], 5) if ask else None,
            "libweston": [os.path.basename(x) for x in glob("/usr/lib/libweston-*")], "logs": log,
            "drm_conf": texts.get("/tmp/.weston_drm.conf")}

def c9():
    return {n: which(n) for n in ("weston-info", "wayland-info")}

def c10():
    dsi = {}
    for n in glob("/proc/device-tree/dsi@*"):
        for sub in [n] + [n + "/" + c for c in listdir(n) or [] if isdir(n + "/" + c)]:
            ph = u32s(sub + "/backlight")
            if ph:
                dsi[ph[0]] = os.path.basename(n)
    out = []
    for b in glob("/sys/class/backlight/*"):
        node = realpath(b + "/device/of_node") if exists(b + "/device/of_node") else None
        ph = (u32s(node + "/phandle") or u32s(node + "/linux,phandle")) if node else None
        out.append({"name": os.path.basename(b), "brightness": text(b + "/brightness", 64),
                    "max_brightness": text(b + "/max_brightness", 64),
                    "actual_brightness": text(b + "/actual_brightness", 64), "bl_power": text(b + "/bl_power", 64),
                    "type": text(b + "/type", 64), "of_node": dt_path(node), "phandle": first(ph),
                    "dsi": dsi.get(first(ph))})
    return {"backlights": out, "dsi_backlight": {str(k): v for k, v in dsi.items()}}

MISC = "/sys/class/anbernic_misc"
MISC_NAMES = ("lcdswap", "lcdoff", "tpctrl", "brightness", "hallkey", "runapp", "boot_device", "openbor_volume")

def c11():
    names = listdir(MISC) or []
    return {"values": {n: (text(MISC + "/" + n, 256) if n in names else None) for n in MISC_NAMES},
            "others": [n for n in names if n not in MISC_NAMES and n not in ("power", "subsystem", "uevent")],
            "bright_dge": kind(read("/mnt/vendor/bin/bright.dge", 64))}

LAUNCH_FILES = ("/etc/init.d/S60launch", "/mnt/vendor/ctrl/loadapp.sh", "/mnt/vendor/ctrl/dmenu_ln",
                "/mnt/vendor/subscreen/launch.sh")
LAUNCH_WORDS = ("tpctrl", "runapp", "lcdoff", "lcdswap", "subscreen.dge", "stopAPP", "/tmp/.next", "portsCtrl",
                "dmenu.bin", "weston", "HOME", "XDG_RUNTIME_DIR", "bright.dge")

def c13():
    files = {}
    for f in LAUNCH_FILES:
        t, why = text_file(f, 262144)
        if t is None:
            files[f] = {"why": why}
            continue
        keep(f, t)
        files[f] = {"bytes": len(t), "mentions": [w for w in LAUNCH_WORDS if w in t]}
    return {"files": files, "vendor_bin": listdir("/mnt/vendor/bin"), "vendor_ctrl": listdir("/mnt/vendor/ctrl")}

def c14():
    d = {}
    for top in ("/usr/share/consolefonts", "/usr/share/kbd/consolefonts", "/usr/lib/kbd/consolefonts",
                "/usr/share/fonts"):
        names = walk_names(top)
        if names is None:
            d[top] = None
            continue
        dirs = {}
        for n in names:
            k = n.split("/")[0] if "/" in n else "."
            dirs[k] = dirs.get(k, 0) + 1
        d[top] = {"count": len(names), "dirs": dirs, "psf": [n for n in names if ".psf" in n.lower()][:50],
                  "terminus": [n for n in names if re.search(r"ter-|terminus", n, re.I)][:20]}
    return d

def parse_input_devices(t):
    devs, cur = [], {}
    for line in (t or "").splitlines() + [""]:
        if not line.strip():
            if cur:
                devs.append(cur)
            cur = {}
            continue
        k, _, rest = line.partition(": ")
        if k == "I":
            cur["id"] = rest
        elif k == "N":
            cur["name"] = rest[5:].strip('"') if rest.startswith("Name=") else rest
        elif k == "P":
            cur["phys"] = rest[5:] if rest.startswith("Phys=") else rest
        elif k == "S":
            cur["sysfs"] = rest[6:] if rest.startswith("Sysfs=") else rest
        elif k == "H":
            cur["handlers"] = rest[9:].strip() if rest.startswith("Handlers=") else rest
        elif k == "B":
            n, _, v = rest.partition("=")
            cur.setdefault("bits", {})[n.lower()] = v
        # U: (Uniq) is never kept: on a USB device it is the serial number.
    return devs

TOUCH_PROPS = ("max-x", "max-y", "tp-size", "touchscreen-size-x", "touchscreen-size-y", "x-max", "y-max")

def c17():
    events = []
    for e in glob("/sys/class/input/event*"):
        dev = e + "/device"
        caps = {}
        for k in ("ev", "key", "abs", "sw", "ff", "rel", "msc"):
            v = text(dev + "/capabilities/" + k, 4096)
            if v is not None:
                caps[k] = bits(v)
        events.append({"event": os.path.basename(e), "name": text(dev + "/name", 256), "phys": text(dev + "/phys", 256),
                       "properties": bits(text(dev + "/properties", 256)), "caps": caps,
                       "id": {k: text(dev + "/id/" + k, 32) for k in ("bustype", "vendor", "product")}})
    touch = []
    nodes = glob("/proc/device-tree/*/*gt9*") + glob("/proc/device-tree/*/*goodix*") + glob("/proc/device-tree/*gt9*")
    for n in sorted(set(nodes))[:4]:
        props = {}
        for k in TOUCH_PROPS:
            v = u32s(n + "/" + k)
            if v is not None:
                props[k] = v[0] if len(v) == 1 else v
        touch.append({"node": dt_path(realpath(n)) or n, "props": props, "names": listdir(n)})
    events.sort(key=lambda x: int(re.sub(r"\D", "", x["event"]) or 0))
    return {"devices": parse_input_devices(text("/proc/bus/input/devices", 262144)), "events": events,
            "touch_dt": touch}

def c18():
    out = []
    for t in [n for n in listdir("/proc/device-tree") or [] if re.search(r"key|joy|hall", n, re.I)][:20]:
        base = "/proc/device-tree/" + t
        node = {"node": t, "compatible": strings(base + "/compatible"), "code": first(u32s(base + "/linux,code")),
                "type": first(u32s(base + "/linux,input-type")), "keys": []}
        for c in listdir(base) or []:
            cp = base + "/" + c
            code = u32s(cp + "/linux,code") if isdir(cp) else None
            if code is None:
                continue
            node["keys"].append({"name": c, "label": text0(cp + "/label", 256), "code": code[0],
                                 "type": first(u32s(cp + "/linux,input-type")),
                                 "microvolt": first(u32s(cp + "/press-threshold-microvolt"))})
            if len(node["keys"]) >= 40:
                break
        out.append(node)
    return out

def c21():
    readers, dri, unreadable = {}, {}, 0
    for p in PROCS:
        t = fd_targets(p["pid"])
        if t is None:
            unreadable += 1
            continue
        for x in sorted(set(t)):
            if x.startswith("/dev/input/") or x.startswith("/dev/dri/"):
                (readers if x.startswith("/dev/input/") else dri).setdefault(x, []).append(
                    {"pid": p["pid"], "comm": p["comm"], "cmdline": cmdline(p, 120)})
    return {"input": readers, "dri": dri, "unreadable": unreadable}

def c22():
    out = {}
    for f in ("/mnt/vendor/sbin/gamecontrollerdb.txt", "/mnt/vendor/deep/nnddss/assets/gamecontrollerdb.txt"):
        t, why = text_file(f, 1 << 20)
        out[f] = {"why": why} if t is None else {"lines": [l for l in t.splitlines() if "1900b655" in l][:5]}
    return out

MOUNT_RX = re.compile(r"^(/|/mnt(/.*)?|/userdata|/oem|/tmp|/var/run|/run|/media(/.*)?|/sys/kernel/debug|/boot)$")

def c25():
    mounts = []
    for line in (text("/proc/mounts", 1 << 20) or "").splitlines():
        f = line.split()
        if len(f) < 4:
            continue
        on = f[1].replace("\\040", " ")
        if MOUNT_RX.match(on) or f[2] in ("vfat", "exfat", "debugfs"):
            mounts.append({"dev": f[0], "on": on, "type": f[2], "opts": f[3].split(",")})
    mounted = set(m["on"] for m in mounts)
    free = {}
    for p in ("/", "/userdata", "/mnt/mmc", "/mnt/sdcard", "/tmp"):
        if isdir(p):
            free[p] = dict(statvfs(p) or {}, mounted=p in mounted)
    labels = {n: os.path.basename(readlink("/dev/disk/by-partlabel/" + n) or "")
              for n in listdir("/dev/disk/by-partlabel") or []}
    keep("/proc/partitions", text("/proc/partitions"))
    return {"mounts": mounts, "free": free, "partlabels": labels}

# A keyword, then whitespace or "=" (sshd_config(5)), then its value. The stock file's prose comment "#
# PasswordAuthentication.  Depending on your PAM configuration," names a keyword with no value: not a setting.
SSHD_RX = re.compile(r"\s*(#\s*)?(PermitRootLogin|PasswordAuthentication|PubkeyAuthentication|"
                     r"KbdInteractiveAuthentication|PermitEmptyPasswords|Port)(?:\s*=\s*|\s+)(\S+)")

def c26():
    uid = os.getuid()
    t, why = text_file("/etc/ssh/sshd_config", 262144)
    sshd = []
    for line in (t or "").splitlines():
        m = SSHD_RX.match(line)
        if m:
            sshd.append({"commented": bool(m.group(1)), "name": m.group(2), "value": m.group(3)})
    return {"home_env": os.environ.get("HOME"), "passwd": passwd_entry(uid), "uid": uid,
            "stat": {p: lstat(p) for p in ("/root", "/root/.ssh", "/root/.config", "/root/.cache", "/userdata")},
            "sshd_config": sshd, "sshd_config_why": why, "init_d": listdir("/etc/init.d"),
            "sshd": plist(procs_like(r"^sshd")),
            # avahi-daemon's title, "avahi-daemon: running [<name>.local]", names the DS+: the name is masked.
            "avahi": [dict(p, cmdline=re.sub(r"\[[^\]]*\]", "[<hostname>]", p["cmdline"]))
                      for p in plist(procs_like(r"avahi"))],
            "env": env_safe(os.environ.items())}

TOOLS = ("sh", "bash", "ls", "stdbuf", "timeout", "evtest", "curl", "wget", "lsusb", "i2cget", "rtcwake", "nmcli",
         "hwclock", "python3", "zcat", "file", "fuser", "strace")

def c27():
    d = {}
    for n in TOOLS:
        p = which(n)
        lt = readlink(p) if p else None
        d[n] = None if p is None else {"path": p, "link": lt, "real": os.path.basename(realpath(p)) if lt else None}
    bb = which("busybox")
    out = run([bb], 5)[1] if bb else ""
    d["busybox"] = bb
    d["busybox_version"] = next((l.strip() for l in out.splitlines() if l.startswith("BusyBox v")), None)
    return d

def png_size(path):
    b = read(path, 32)
    if not b or b[:8] != b"\x89PNG\r\n\x1a\n" or len(b) < 26:
        return None
    w, h = struct.unpack(">II", b[16:24])
    return [w, h, b[25]]

def c28():
    d = {}
    for card in ("/mnt/mmc", "/mnt/sdcard"):
        names = listdir(card + "/Roms/APPS")
        if names is None:
            d[card] = None
            continue
        d[card] = {"scripts": [n for n in names if n.endswith(".sh")],
                   "icons": {os.path.basename(f): png_size(f) for f in glob(card + "/Roms/APPS/Imgs/*.png")[:80]}}
    return d

CA_FILES = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/ca-bundle.pem",
            "/etc/pki/tls/cacert.pem", "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem", "/etc/ssl/cert.pem")

CA_DIRS = ("/etc/ssl/certs", "/etc/pki/tls/certs")
CERT_RX = re.compile(r"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----", re.S)

def cert_bodies(t):
    # Each PEM certificate's body without its whitespace: Go's pool keeps a certificate once, and on Buildroot the
    # folder's .pem links repeat the bundle. Counted only: no certificate is kept or sent.
    return set(re.sub(r"\s+", "", m.group(1)) for m in CERT_RX.finditer(t or ""))

def ca_dir(d, roots, cap=1000):
    # What Go adds from a certificate folder (crypto/x509/root_unix.go): every entry, read through its links, except
    # a link to a name in the same folder (the hash links beside the .pem files). Plain files only (text_file).
    names = listdir(d)
    if names is None:
        return None
    before, files, certs = len(roots), 0, 0
    for n in names[:cap]:
        t = readlink(d + "/" + n)
        if t is not None and "/" not in t:
            continue
        txt, why = text_file(d + "/" + n, 1 << 20)
        got = cert_bodies(txt)
        if got:
            files += 1
            certs += len(got)
            roots.update(got)
    return {"entries": len(names), "cert_files": files, "certs": certs, "new": len(roots) - before}

def c29():
    files, roots = [], set()
    for f in CA_FILES:  # Go's own order (L24): its bundle is the first it can read (through a link)
        st = lstat(f)
        if "error" in st:
            files.append({"path": f, "exists": False})
            continue
        # text_file: a plain file only (a FIFO would block), read through a link; a dangling one doesn't read.
        t, why = text_file(f, 4 << 20)
        files.append({"path": f, "exists": True, "read": t is not None, "why": why, "link": st.get("target"),
                      "bytes": len(t or ""), "certs": (t or "").count("-----BEGIN CERTIFICATE-----")})
        if t is not None and not any(x.get("read") for x in files[:-1]):
            roots.update(cert_bodies(t))
    bundle = len(roots)
    dirs = {d: ca_dir(d, roots) for d in CA_DIRS}  # then Go reads both folders, whatever the bundle held
    net = []
    curl = which("curl")
    if A.no_net:
        net = "skipped (--no-net)"
    elif not curl:
        net = "no curl on the device: not asked"
    else:
        for url in A.site:
            # -q first: a ~/.curlrc there (a cookie jar, an HSTS cache, an output file) is never read.
            code, out = run([curl, "-q", "-sS", "-o", "/dev/null", "-w", "%{http_code}", "-I", "--max-time", "8",
                             url], 15)
            net.append({"url": url, "exit": code, "out": out})
    return {"files": files, "dirs": dirs, "go_reads": next((f["path"] for f in files if f.get("read")), None),
            "bundle_roots": bundle, "go_roots": len(roots), "net": net,
            "env_names": [n for n in ("SSL_CERT_FILE", "SSL_CERT_DIR", "CURL_CA_BUNDLE") if n in os.environ]}

def adjtimex():
    # meshflash's clockSynced (internal/app/deps.go): state != TIME_ERROR and no STA_UNSYNC. modes 0 reads only.
    if FAKE:
        return None
    try:
        import ctypes
        buf = ctypes.create_string_buffer(512)
        state = ctypes.CDLL(None, use_errno=True).adjtimex(buf)
        status = struct.unpack_from("i", buf.raw, 40 if LONG_BITS == 64 else 20)[0]
        return {"state": state, "status": status, "synced": state != 5 and not status & 0x40}
    except Exception as e:
        return {"error": "%s: %s" % (type(e).__name__, e)}

def c30():
    return {"device_time": r["started"], "rtcs": listdir("/sys/class/rtc"), "adjtimex": adjtimex(),
            "rtc": {k: text("/sys/class/rtc/rtc0/" + k, 64)
                    for k in ("name", "date", "time", "since_epoch", "hctosys")},
            "sync": plist(procs_like(r"ntp|chrony|timesync|ntpdate|sntp|htpdate"))}

def c34():
    names = listdir("/dev") or []
    return {"procs": plist(procs_like(r"(?i)modem|brltty|getty")),
            "managers": plist(procs_like(r"udevd|^mdev$|eudev")), "modemmanager": which("ModemManager"),
            "hotplug": text("/proc/sys/kernel/hotplug", 256),
            "ttys": [n for n in names if re.match(r"tty(ACM|USB|GS)\d+$", n)], "by_id": listdir("/dev/serial/by-id")}

PS_ATTRS = ("type", "status", "capacity", "capacity_level", "present", "online", "voltage_now", "current_now",
            "health", "model_name")

def c35():
    out = []
    for d in glob("/sys/class/power_supply/*"):
        e = {"name": os.path.basename(d)}
        e.update({k: text(d + "/" + k, 128) for k in PS_ATTRS})
        out.append(e)
    return out

SLEEP_PATTERNS = ("/sys/power/state", "echo mem", "/sys/power/wake_lock", "/sys/power/autosleep", "rtcwake")
# Never searched: pictures, fonts, sound, archives, disk images, ROMs and the kernel's own modules.
MEDIA_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".ttf", ".otf", ".ttc", ".ko", ".a", ".o", ".zip", ".gz",
             ".7z", ".img", ".mp3", ".ogg", ".wav", ".mp4", ".db", ".nds", ".dat")
# Programs and libraries: searched as bytes in a second pass (portsCtrl.dge or dmenu.bin may sleep the DS+, I15,
# I19), after every text file, the vendor's bin and sbin first.
PROGRAM_EXT = (".bin", ".dge", ".so")
PROGRAM_FIRST = ("/mnt/vendor/bin/", "/mnt/vendor/sbin/", "/mnt/vendor/ctrl/", "/mnt/vendor/subscreen/")
PROGRAM_MAX = 64 << 20  # bytes: a bigger file isn't searched

def grep_scripts(tops, budget=20.0, limit=1 << 20, max_files=6000):
    # Text files only (no NUL in the first 8 kB), under 1 MB, and 20 s at most: /mnt/vendor is a 1 GB partition.
    # Returns the programs it passed over too, for grep_programs.
    end = time.monotonic() + budget
    hits, n, skipped, seen, progs = [], 0, 0, set(), []
    for top in tops:
        base = P(top)
        if not os.path.isdir(base):
            continue
        for dirpath, dirs, files in os.walk(base):
            dirs.sort()
            for f in sorted(files):
                if time.monotonic() > end or n >= max_files:
                    return hits, n, skipped, False, progs
                dev = unP(os.path.join(dirpath, f))
                low = f.lower()
                if dev in seen or low.endswith(MEDIA_EXT):
                    continue
                seen.add(dev)
                try:
                    st = os.lstat(P(dev))
                except OSError:
                    continue
                if not stat.S_ISREG(st.st_mode):
                    skipped += 1
                    continue
                if low.endswith(PROGRAM_EXT) or st.st_size > limit:
                    progs.append((dev, st.st_size))
                    continue
                b = read(dev, limit)
                if b is None:
                    skipped += 1
                    continue
                if b"\0" in b[:8192]:
                    progs.append((dev, st.st_size))
                    continue
                n += 1
                t = b.decode("utf-8", "replace")
                pats = [pat for pat in SLEEP_PATTERNS if pat in t]
                if pats:
                    hits.append({"file": dev, "patterns": pats,
                                 "lines": [l.strip()[:160] for l in t.splitlines() if any(x in l for x in pats)][:3]})
    return hits, n, skipped, True, progs

def grep_programs(progs, budget=20.0):
    # The same patterns as bytes in programs and libraries (as `grep -rl` would list them), read in 1 MB pieces,
    # read-only; only the file names and which patterns are kept. Each file at most PROGRAM_MAX, 20 s in all.
    pats = [x.encode() for x in SLEEP_PATTERNS]
    keep_ = max(len(x) for x in pats) - 1
    order = sorted(progs, key=lambda x: (not x[0].startswith(PROGRAM_FIRST), x[1]))
    end = time.monotonic() + budget
    hits, n, big = [], 0, 0
    for dev, size in order:
        if time.monotonic() > end:
            return {"hits": hits, "read": n, "too_big": big, "complete": False, "candidates": len(order)}
        if size > PROGRAM_MAX:
            big += 1
            continue
        if _forbidden(dev):
            continue
        found, tail_ = set(), b""
        try:
            with open(P(dev), "rb") as f:
                while True:
                    b = f.read(1 << 20)
                    if not b:
                        break
                    chunk = tail_ + b
                    found.update(x.decode() for x in pats if x in chunk)
                    tail_ = chunk[-keep_:]
                    if time.monotonic() > end:
                        break
        except OSError:
            continue
        n += 1
        if found:
            hits.append({"file": dev, "patterns": sorted(found)})
    return {"hits": hits[:30], "read": n, "too_big": big, "complete": True, "candidates": len(order)}

def c36():
    names = listdir("/sys/power")
    hits, n, skipped, done, progs = grep_scripts(("/etc/init.d", "/mnt/vendor/ctrl", "/mnt/vendor/subscreen",
                                                  "/mnt/vendor"))
    # Never /sys/power/wakeup_count: its read blocks while a wakeup event is being handled.
    return {"power": {k: text("/sys/power/" + k, 256) for k in ("state", "mem_sleep", "autosleep")},
            "names": names, "wake_lock": "wake_lock" in (names or []),
            "grep": {"hits": hits[:30], "files_read": n, "skipped": skipped, "complete": done},
            "programs": grep_programs(progs)}

def c37():
    where = None
    for line in (text("/proc/mounts", 1 << 20) or "").splitlines():
        f = line.split()
        if len(f) >= 3 and f[2] == "debugfs":
            where = f[1]
            break
    if not where:
        return {"mounted": False}
    s = text(where + "/regulator/regulator_summary", 262144)
    keep("regulator_summary", s)
    return {"mounted": True, "at": where, "lines": len((s or "").splitlines()),
            "usb": [l.strip()[:120] for l in (s or "").splitlines() if re.search(r"usb|vbus|otg|host", l, re.I)][:6]}

def probe():
    d = {"script": lstat(PROBE_SCRIPT), "script_marked": None, "out": None}
    if "error" not in d["script"]:
        t, why = text_file(PROBE_SCRIPT, 262144)
        d["script_marked"] = t is not None and PROBE_MARK in [l.strip() for l in t.splitlines()]
    t, why = text_file(PROBE_OUT, 1 << 20)
    d["out_why"] = why
    if t is not None:
        p = parse_probe(t)
        d["out"] = p
        if not p["marked"]:
            d["out_first"] = (t.splitlines() or [""])[0][:120]
            d["out_bytes"] = len(t)
        try:
            d["out_mtime"] = os.stat(P(PROBE_OUT)).st_mtime
        except OSError:
            pass
        if p["marked"]:
            keep(PROBE_OUT + " (env and wifi only in the JSON, filtered)", "\n".join(
                "@@ %s\n%s" % (k, "\n".join(v)) for k, v in p["sections"].items()))
    # Plain files only (text_file): a FIFO at either name would block a plain read until the deadline.
    pid, why = text_file(PROBE_PID, 64)
    pid = (pid or "").strip() or None
    alive = None
    if pid and pid.isdigit():
        pp = next((x for x in PROCS if x["pid"] == int(pid)), None)
        alive = pp is not None and any("meshflash-probe" in a for a in pp["args"])
    sig, why = text_file(PROBE_SIGNALS, 1 << 20)
    d.update({"work": listdir(WORK), "hold": exists(HOLD), "pid": pid, "alive": alive,
              "signals": sig.splitlines()[-50:] if sig is not None else None})
    return d

try:
    PROCS = processes()
    for key, fn in (("C1", c1), ("C2", c2), ("C4", c4), ("C5", c5), ("C6", c6), ("C7", c7), ("C8", c8), ("C9", c9),
                    ("C10", c10), ("C11", c11), ("C13", c13), ("C14", c14), ("C17", c17), ("C18", c18),
                    ("C21", c21), ("C22", c22), ("C25", c25), ("C26", c26), ("C27", c27), ("C28", c28),
                    ("C30", c30), ("C34", c34), ("C35", c35), ("C37", c37), ("probe", probe), ("C36", c36),
                    ("C29", c29)):
        step(key, fn)
except TimeUp:
    r["errors"]["deadline"] = "the check ran out of its %d s and stopped there" % A.deadline
signal.alarm(0)
r["raw"] = RAW
r["ended"] = time.time()
finish(r)
'''

SOURCE = rl.device_source(CHECK)

# Names for the summary. Codes by the printed letter (I2), Menu (I3), the lid (I6), Return (I7).
KEY_NAMES = {110: "Insert", 111: "Delete", 114: "VolDown", 115: "VolUp", 116: "Power", 139: "Menu", 158: "Back",
             304: "A", 305: "B", 306: "Y", 307: "X", 308: "L1", 309: "R1", 310: "Select", 311: "Start", 312: "Menu",
             313: "313", 314: "L2", 315: "R2", 316: "Mode", 317: "L3", 318: "R3", 330: "BTN_TOUCH"}
ABS_NAMES = {0: "X", 1: "Y", 2: "Z", 3: "RX", 4: "RY", 5: "RZ", 16: "HAT0X", 17: "HAT0Y", 24: "PRESSURE",
             47: "MT_SLOT", 48: "MT_TMAJOR", 50: "MT_WMAJOR", 53: "MT_X", 54: "MT_Y", 57: "MT_TRACKING_ID",
             58: "MT_PRESSURE"}
EV_REP, EV_FF, FF_RUMBLE, SW_LID, PROP_DIRECT = 20, 21, 80, 0, 1
I2_CODES = (304, 305, 306, 307, 308, 309, 310, 311, 314, 315)
# D23: backlight1 and dsi@fe070000 are the top screen.
DSI_PANEL = {"dsi@fe070000": "top, by D23", "dsi@fe060000": "so the bottom, by D23"}
LINE_MAX = 200  # a summary line is pasted whole; past this it is cut, and the log has it all


def clip(s, n=LINE_MAX):
    return s if len(s) <= n else s[:n - 3] + "..."


def ranges(nums):
    """[110, 111, 116, 304, 305] -> '110-111 116 304-305'."""
    out, nums = [], sorted(set(nums))
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(str(nums[i]) if i == j else "%d-%d" % (nums[i], nums[j]))
        i = j + 1
    return " ".join(out)


def opt(o, k):
    v = o.get(k)
    if v in ("y", "m"):
        return "%s=%s" % (k, v)
    if v == "n":
        return "%s not set" % k
    return "%s=%s" % (k, v) if v else "%s absent" % k


def missing(why):
    """A file's why-not in short words: "missing" for ENOENT."""
    return "missing" if why == "No such file or directory" else why


def gb(n):
    return "%.1f GB" % (n / 1e9)


def q(v):
    """A sysfs value quoted, or "-" for a file that isn't there."""
    return "-" if v is None else repr(v)


def yn(v):
    return "yes" if v else "no"


def who(entries):
    return ", ".join("%s(%d)" % (e["comm"], e["pid"]) for e in entries)


def model_verdict(r):
    """Whether the connectors say DS+ (two DSI connectors, each first mode 1024x768) or RG DS (640x480), U24."""
    dsi = [c for c in (r.get("C7") or []) if "-DSI-" in c.get("name", "")]
    firsts = [(c["modes"] or ["none"])[0] for c in dsi]
    desc = " ".join("%s %s" % (c["name"].split("-", 1)[-1], f) for c, f in zip(dsi, firsts)) or "none"
    if len(dsi) == 2 and all(f == "1024x768" for f in firsts):
        return "ds_plus", "an RG DS Plus, not an RG DS: two DSI connectors, each first mode 1024x768 (%s)" % desc
    if dsi and all(f == "640x480" for f in firsts):
        return "rg_ds", ("LOOKS LIKE AN RG DS, not a DS+: DSI modes %s (the DS+ has 1024x768): meshflash's DS+ facts "
                         "don't hold for it" % desc)
    return "unknown", "can't tell a DS+ from an RG DS: DSI connectors %s (a DS+ has two, each 1024x768)" % desc


class Lines:
    """The summary: each line starts with the check and fact ids it settles. A part that fails to summarize says so
    in one line rather than lose the rest."""

    def __init__(self):
        self.lines = []

    def add(self, ids, text):
        self.lines.append(clip("%s %s" % (ids, text) if ids else text))

    def part(self, name, fn, *args):
        try:
            fn(self, *args)
        except Exception as e:  # a missing or odd result must not lose the rest of the summary
            self.add("", "(%s: couldn't summarize: %s: %s; the JSON has it)" % (name, type(e).__name__, e))


def s_identity(L, r):
    c1 = r.get("C1") or {}
    g = r.get("gate") or {}
    model = c1.get("model") or g.get("model")
    L.add("C1 U23", "model %s; compatible %s" % (repr(model) if model else "none (no /proc/device-tree/model)",
                                                 " ".join(c1.get("compatible") or g.get("compatible") or []) or "none"))
    ver = c1.get("version_ini")
    ver = ", ".join(l.strip() for l in ver.splitlines() if l.strip() and not l.strip().startswith(("[", "#"))) \
        if ver else "no version.ini (%s)" % missing(c1.get("version_ini_why"))
    mem = (c1.get("memory") or {}).get("MemTotal", "?")
    if mem.endswith(" kB") and mem[:-3].strip().isdigit():
        mem = "%d MB" % (int(mem[:-3]) // 1024)
    bb = ((r.get("C27") or {}).get("busybox_version") or "?").replace("BusyBox ", "").split(" (")[0]
    L.add("C1 L26 H12 H1", "firmware %s; %s, kernel %s %s; Python %s; busybox %s; RAM %s" % (
        clip(ver, 40), c1.get("os") or "?", c1.get("osrelease") or "?", c1.get("machine") or "?",
        c1.get("python") or "?", bb, mem))
    if r.get("local"):
        L.add("C1 U24", "gate OFF (--local): anbernic_misc %s, rockchip,rk3568 %s: this machine is not a DS+" % (
            yn(g.get("anbernic_misc")), yn("rockchip,rk3568" in (g.get("compatible") or []))))
    else:
        L.add("C1 U24", "gate passed: /sys/class/anbernic_misc and rockchip,rk3568, checked before anything else")
    L.add("D3 U24 H15", model_verdict(r)[1])
    b = c1.get("board_ini")
    attr = c1.get("dmenu_attr") or {}
    mf = c1.get("menu_files") or {}
    has = lambda d, p: "error" not in (d.get(p) or {"error": 1})
    menu = ("muos2.bin" if has(mf, "/mnt/vendor/res2.ini") else "muos3.bin" if has(mf, "/mnt/vendor/res3.ini") else
            "/mnt/mmc/dmenu.bin" if has(mf, "/mnt/mmc/dmenu.bin") else "dmenu.bin")
    md = c1.get("mod_dirs") or {}
    L.add("C1 C3 L9 U24", "board.ini %s; the menu's dmenu_attr.ini %s; res2.ini %s, res3.ini %s, /mnt/mmc/dmenu.bin "
          "%s, so dmenu_ln runs %s; mod folders: %s" % (
              repr(b.strip().splitlines()[0]) if b and b.strip() else "none (%s)" % (c1.get("board_ini_why") or "empty"),
              "%d bytes" % attr["size"] if "size" in attr else "none (%s)" % attr.get("error", "?"),
              yn(has(mf, "/mnt/vendor/res2.ini")), yn(has(mf, "/mnt/vendor/res3.ini")),
              yn(has(mf, "/mnt/mmc/dmenu.bin")), menu,
              ", ".join(p for p in sorted(md) if has(md, p)) or "none"))
    c2 = r.get("C2") or {}
    disks = c2.get("disks") or []
    bd = c2.get("boot_device")
    L.add("C2 H4", "boot_device %s%s; disks: %s%s" % (
        bd or "-", " (the SD card)" if bd == "1" else "", " ".join(disks) or "none",
        ": no mmcblk0, so no eMMC" if disks and "mmcblk0" not in disks else ""))


# The usb-serial options U12 asks about: (module name, the name it is listed by in /sys/bus/usb-serial/drivers,
# the boards that would get no port without it).
SERIAL_OPTS = collections.OrderedDict([
    ("USB_SERIAL_CH341", ("ch341", "ch341-uart", "a CH340/CH340K board")),
    ("USB_SERIAL_CP210X", ("cp210x", "cp210x", "a CP210x board")),
    ("USB_SERIAL_FTDI_SIO", ("ftdi_sio", "ftdi_sio", "an FTDI board")),
    ("USB_SERIAL_PL2303", ("pl2303", "pl2303", "a PL2303 board"))])


def ko_name(path):
    return re.sub(r"\.ko(\.(gz|xz|zst))?$", "", os.path.basename(path))


def serial_words(k, v, mods, c5):
    """One usb-serial option: "CP210X=y", or for =m whether its module file is there and loaded (U10: Anbernic's
    flat /lib/modules may hold only the Wi-Fi and Bluetooth modules)."""
    name = "%s=%s" % (k[len("USB_SERIAL_"):], v)
    if v != "m":
        return name
    mod, drv, boards = SERIAL_OPTS[k]
    f = [n for n in mods if ko_name(n) == mod]
    if mod in (c5.get("loaded") or []) or drv in (c5.get("usb_serial_drivers") or []):
        return name + " (loaded)"
    if f:
        return name + " (file %s, not loaded now)" % os.path.basename(f[0])
    return name + " but NO module file: %s would get no port" % boards


def s_kernel(L, r):
    c4 = r.get("C4") or {}
    c5 = r.get("C5") or {}
    drivers = c5.get("usb_drivers") or []
    if not c4.get("present"):
        L.add("C4 U11", "cdc_acm: can't tell: no /proc/config.gz; /sys/bus/usb/drivers/cdc_acm %s" %
              ("present" if "cdc_acm" in drivers else "absent"))
        return
    if c4.get("error") or c4.get("count", 0) < 100:
        # A real config has thousands of lines: a handful means it wasn't read, not that cdc_acm is missing.
        L.add("C4 U11", "cdc_acm: can't tell: /proc/config.gz couldn't be read (%s); /sys/bus/usb/drivers/cdc_acm "
              "%s" % (c4.get("error") or "%d options in it" % c4.get("count", 0),
                      "present" if "cdc_acm" in drivers else "absent"))
        return
    o = c4.get("options") or {}
    acm = o.get("USB_ACM")
    dirs = c5.get("dirs") or {}
    mods = [n for v in dirs.values() if isinstance(v, dict) for n in v.get("serial") or []]
    builtin = [n for v in dirs.values() if isinstance(v, dict) for n in v.get("builtin") or []]
    if acm == "y":
        words = "CONFIG_USB_ACM=y, built in"
    elif acm == "m":
        f = [n for n in mods if "cdc-acm" in n or "cdc_acm" in n]
        b = [n for n in builtin if "cdc-acm" in n or "cdc_acm" in n]
        words = "CONFIG_USB_ACM=m, a module: %s, %s" % (
            "file %s" % f[0] if f else "modules.builtin lists it (%s)" % b[0] if b else "NO module file found",
            "loaded" if "cdc_acm" in (c5.get("loaded") or []) else "not loaded now")
    elif acm == "n":
        words = "CONFIG_USB_ACM not set: NO cdc_acm, so none of your boards would show a port"
    else:
        words = "CONFIG_USB_ACM absent from the config: NO cdc_acm"
    L.add("C4 U11", "cdc_acm: " + words)
    ser = c4.get("usb_serial") or {}
    names = [serial_words(k, v, mods, c5) for k, v in ser.items() if k in SERIAL_OPTS]
    ch = o.get("USB_SERIAL_CH341")
    others = [k[len("USB_SERIAL_"):] for k in ser if k not in SERIAL_OPTS]
    # A CH9102 (1a86:55d4) isn't in ch341's table: it binds cdc_acm, as a ttyACM (docs/meshcore-flashing.md 6.2).
    L.add("C4 U12 [8.5.2]", "usb-serial: %s; %s%s%s" % (
        opt(o, "USB_SERIAL"), " ".join(names) or "no CP210X, FTDI_SIO or PL2303",
        "" if ch in ("y", "m") else "; CH341 %s: a CH340/CH340K board (1a86:7523, 7522) would get no port; a "
        "CH9102 (1a86:55d4) uses cdc_acm" % ("not set" if ch == "n" else "absent"),
        "; also %s" % " ".join(others) if others else ""))
    mod = [k.replace("USB_SERIAL_", "") for k in ("USB_ACM",) + tuple(SERIAL_OPTS) if o.get(k) == "m"]
    if mod:
        pf = c5.get("modprobe_files") or {}
        rel = c5.get("release") or "?"
        L.add("C5 U10 U11 U12", "the =m drivers (%s) on plug-in: %s" % (" ".join(mod), (
            "/lib/modules/%s/modules.alias is there, so modprobe can load them when a board is plugged in" % rel)
            if pf.get("modules.alias") else
            "no /lib/modules/%s/modules.alias (modules.dep %s), so nothing loads them when a board is plugged "
            "in: an insmod would (DS-1)" % (rel, "there" if pf.get("modules.dep") else "missing too")))
    md = "; ".join("%s: %s" % (k, v if isinstance(v, str) else "none" if v is None else
                               "%d .ko%s (%s)" % (v["count"], "" if v.get("complete") else "+, not all listed",
                                                  " ".join(os.path.basename(x) for x in v["first"][:4])))
                   for k, v in dirs.items())
    L.add("C5 U10", "%s; %s; loaded: %s; usb drivers: %s; usb-serial: %s" % (
        opt(o, "MODULES"), md, " ".join(c5.get("loaded") or []) or "none", " ".join(drivers) or "none",
        " ".join(c5.get("usb_serial_drivers") or []) or "none"))


def s_display(L, r):
    c6 = r.get("C6") or {}
    o = (r.get("C4") or {}).get("options") or {}
    fb = c6.get("fb0") or {}
    cfg = "%s, %s, %s" % (opt(o, "FB"), opt(o, "DRM_FBDEV_EMULATION"), opt(o, "DRM_IGNORE_IOTCL_PERMIT"))
    if fb.get("virtual_size") or c6.get("fb_nodes"):
        L.add("C6 D11 D12 D14", "fb0: %s, %s, %s bpp, stride %s (D11: one picture on both panels); /dev: %s; %s" % (
            fb.get("name"), fb.get("virtual_size"), fb.get("bits_per_pixel"), fb.get("stride"),
            " ".join(c6.get("fb_nodes") or []) or "no fb node", cfg))
    else:
        L.add("C6 D11 D12 D14", "fb0: none (no /dev/fb*, /sys/class/graphics %s); /dev/dri: %s; %s" % (
            "empty" if not c6.get("graphics") else " ".join(c6["graphics"]), " ".join(c6.get("dri") or []) or "none",
            cfg))
    cons = r.get("C7") or []
    L.add("C7 D3", "connectors: " + (" | ".join("%s %s/%s/%s %s" % (
        c["name"].split("-", 1)[-1], c.get("status"), c.get("enabled"), c.get("dpms"),
        ((c.get("modes") or ["-"])[0] + (" (+%d)" % (len(c["modes"]) - 1) if len(c.get("modes") or []) > 1 else "")))
        for c in cons) or "none in /sys/class/drm"))
    c8 = r.get("C8") or {}
    procs = c8.get("procs") or []
    v = c8.get("version")
    if v and v[0] == 0 and v[1]:
        ver = v[1].splitlines()[0]
    elif v:
        ver = "can't tell (%s)" % v[1]
    elif c8.get("binary"):
        ver = "not asked (%s is %s, not a program)" % (c8["binary"], c8.get("binary_kind") or "unreadable")
    else:
        ver = "can't tell (no weston)"
    lib = " ".join(c8.get("libweston") or [])
    dri = (r.get("C21") or {}).get("dri") or {}
    if procs:
        p = procs[0]
        L.add("C8 D1 D2", "weston: %s%s; pid %d (uid %s): %s; DRM held by %s" % (
            ver, " (%s)" % lib if lib else "", p["pid"], p["uid"], p["cmdline"],
            "; ".join("%s %s" % (os.path.basename(k), who(e)) for k, e in sorted(dri.items())) or
            ("nobody" if "C21" in r else "? (C21 not read)")))
    else:
        L.add("C8 D1", "weston: NOT running; binary %s, %s%s" % (c8.get("binary") or "none", ver,
                                                                 " (%s)" % lib if lib else ""))
    socks = ["%s (%s)" % (k, s.get("type", s.get("error"))) for k, s in sorted((c8.get("sockets") or {}).items())]
    env = (procs[0].get("env") or {}) if procs else {}
    vals = env.get("values") or {}
    L.add("C8 D4 D5", "socket: %s; /var/run/0-runtime-dir: %s; weston's XDG_RUNTIME_DIR=%s, WAYLAND_DISPLAY=%s" % (
        ", ".join(socks) or "none", " ".join(c8.get("runtime_0")) if c8.get("runtime_0") is not None else "none",
        vals.get("XDG_RUNTIME_DIR", "unset"), vals.get("WAYLAND_DISPLAY", "unset")))
    flows = ", ".join("%s in %s" % (val, f) for f, val in c8.get("flows") or []) or "not set in any file read"
    wenv = ["WESTON_OUTPUT_FLOW=%s" % vals["WESTON_OUTPUT_FLOW"]] if "WESTON_OUTPUT_FLOW" in vals else []
    others = [n for n in env.get("names_only") or [] if n.startswith("WESTON")]
    wenv += [" ".join(others) + " (by name only)"] if others else []
    ini = (c8.get("files") or {}).get("/etc/xdg/weston/weston.ini")
    L.add("C8 D8", "output flow: WESTON_OUTPUT_FLOW %s; weston's environment has %s; weston.ini: %s" % (
        flows, ", ".join(wenv) if wenv else "no WESTON_* variable",
        "%d bytes (in the log)" % ini if isinstance(ini, int) else "none"))
    logs = c8.get("logs") or {}
    if logs:
        path, lg = sorted(logs.items())[0]
        outs = "; ".join(o_[o_.find("Output"):][:50] for o_ in lg.get("outputs", [])[:2]) or "no Output lines"
        assoc = ", ".join("%s->%s" % tuple(a) for a in lg.get("assoc", [])[:4]) or "no input association lines"
        L.add("C8 D6 D18", "log %s: %s; %s; .weston_drm.conf: %s" % (
            path, outs, assoc, "none" if not c8.get("drm_conf") else "present (in the log)"))
    else:
        L.add("C8 D6 D18", "no weston log found (its --log, /var/log, /tmp); .weston_drm.conf: %s" % (
            "none" if not c8.get("drm_conf") else "present (in the log)"))
    c9 = r.get("C9") or {}
    have = [p for p in c9.values() if p]
    L.add("C9", "weston-info: %s; wayland-info: %s: %s" % (
        c9.get("weston-info") or "no", c9.get("wayland-info") or "no",
        "hands weston runs it with you there (never run here)" if have else
        "nothing lists the globals, so DS-1's --wayland-info will (with you there)"))
    for b in (r.get("C10") or {}).get("backlights") or []:
        dsi = b.get("dsi")
        L.add("C10 D23 D24 D25", "%s: %s/%s (actual %s), bl_power %s, DT %s, %s" % (
            b["name"], b.get("brightness"), b.get("max_brightness"), b.get("actual_brightness"), b.get("bl_power"),
            b.get("of_node") or "?", "the panel of %s (%s)" % (dsi, DSI_PANEL.get(dsi, "D23 names fe070000 top"))
            if dsi else "no DSI panel names it"))
    if not (r.get("C10") or {}).get("backlights"):
        L.add("C10 D23", "backlights: none in /sys/class/backlight")
    c11 = r.get("C11") or {}
    vals = c11.get("values") or {}
    L.add("C11 D19 D20 D24", "anbernic_misc: %s%s; bright.dge: %s (never run)" % (
        " ".join("%s=%s" % (k, "-" if v is None else v) for k, v in vals.items()),
        "; also " + " ".join(c11["others"]) if c11.get("others") else "", c11.get("bright_dge") or "none"))
    c13 = r.get("C13") or {}
    parts = []
    for f, d in (c13.get("files") or {}).items():
        n = os.path.basename(f)
        parts.append("%s: %s" % (n, ("mentions " + " ".join(d["mentions"])) if d.get("mentions") else
                                 "mentions none" if "bytes" in d else missing(d.get("why"))))
    L.add("C13 L4 D21", "; ".join(parts) + "; /mnt/vendor/bin: %d files" % len(c13.get("vendor_bin") or []))
    c14 = r.get("C14") or {}
    psf = [n for v in c14.values() if v for n in v.get("psf", [])]
    ft = c14.get("/usr/share/fonts")
    L.add("C14 D26 D27", "console PSF fonts: %s; /usr/share/fonts: %s" % (
        "%d (%s)" % (len(psf), " ".join(psf[:3])) if psf else "none",
        "%d files: %s" % (ft["count"], " ".join("%s %d" % kv for kv in sorted(ft["dirs"].items())[:6]))
        if ft else "none"))


MENU_PROCS = ("dmenu.bin", "loadapp", "subscreen", "portsCtrl", "weston")


def menu_procs_words(lines):
    """The probe's "ps" lines ("<name> <pid> <command line>", or "<name> -") as "dmenu.bin no, weston 412"."""
    seen = collections.OrderedDict((n, []) for n in MENU_PROCS)
    for line in lines:
        f = line.split()
        if len(f) >= 2 and f[1].isdigit():
            seen.setdefault(f[0], []).append(f[1])
    return ", ".join("%s %s" % (n, ",".join(p) if p else "no") for n, p in seen.items())


def holders_words(lines):
    """The probe's "holders" lines ("<pid> <comm> <devices> <command line>") as "weston(412) dri/card0,..."."""
    out = []
    for line in lines:
        f = line.split()
        if len(f) >= 3 and f[0].isdigit():
            out.append("%s(%s) %s" % (f[1], f[0], f[2]))
    return "; ".join(out) or "none"


def s_probe(L, r):
    p = r.get("probe") or {}
    out = p.get("out")
    sc = p.get("script") or {}
    installed = "error" not in sc
    if not out:
        L.add("C15 L5 L6 L8", "the Apps probe: %s; no output yet%s" % (
            ("installed" + ("" if p.get("script_marked") else ", but WITHOUT the probe's mark")) if installed
            else "not installed", "" if installed else " (probe install, then run it from Apps)"))
        if installed and p.get("script_marked"):
            # It writes nothing when started from anywhere but TF1's Apps folder: a run that wrote nothing answers L3.
            L.add("C15 L3", "next, the owner runs it from Apps. If that was done, it refused to write: the menu "
                  "ran a copy, or fed it to a shell (by . or stdin) from outside %s: that is L3's answer" % rl.APPS)
    elif not out.get("marked"):
        L.add("C15", "%s is there without the probe's mark line, so it wasn't read (%d bytes; first line %r)" % (
            rl.PROBE_OUT, p.get("out_bytes", 0), p.get("out_first", "")))
        # Two lines, so neither command is cut at LINE_MAX.
        L.add("C15", "  see it: ssh root@<address> cat %s" % rl.PROBE_OUT)
        L.add("C15", "  if it is the probe's own (an error, or empty), delete it yourself (your call): "
              "ssh root@<address> rm %s" % rl.PROBE_OUT)
    else:
        s = out.get("sections") or {}

        def one(name, default="?"):
            v = [x.strip() for x in s.get(name, []) if x.strip()]
            return v[0] if v else default

        shell = one("shell", "")
        if shell.startswith(NOT_A_RUN):
            # It wrote its shell line alone: the lines the other sections would give would only be empty defaults.
            L.add("C15 L3", "the probe didn't run under bash: %s" % shell)
            L.add("C15 L3", "so: %s" % l3_rule(shell, r))
            L.add("C15 L3", "and the probe can't hold, so 3a can't run: stop before 3a and ask the owner (a probe that "
                  "holds without bash would be a change to it)")
            L.add("C15 L4 L5 L6 L7 L8 D4 D21 I15 L22", "not recorded: the probe wrote only its shell line (C15 L3)")
        else:
            when = one("date")
            L.add("C15 L5 L6 L3", "probe output (%s, %s%s): %s; %s; pwd %s; umask %s" % (
                when, "complete" if out.get("complete") else "CUT SHORT", ", " + shell if shell else "", one("id"),
                one("home"), one("pwd"), one("umask")))
            fd = out.get("fd") or {}
            vals = (out.get("env") or {}).get("values") or {}
            names = (out.get("env") or {}).get("names_only") or []
            L.add("C15 L8 D4 L7", "stdout -> %s, stderr -> %s; parent: %s; %s; %d not allowlisted (names in the "
                  "JSON)" % (fd.get("1", "?"), fd.get("2", "?"), one("parent"),
                             " ".join("%s=%s" % (k, vals[k]) for k in ("XDG_RUNTIME_DIR", "WAYLAND_DISPLAY",
                                                                       "XDG_CONFIG_HOME", "WESTON_OUTPUT_FLOW")
                                      if k in vals) or
                             "no XDG_RUNTIME_DIR or WAYLAND_DISPLAY", len(names)))
            misc = out.get("misc") or {}
            L.add("C15 L4 D21", "beside it: %s; %s; .next: %s" % (
                menu_procs_words(s.get("ps", [])), " ".join("%s=%s" % kv for kv in misc.items()) or "no switches",
                " | ".join(x.strip() for x in s.get("next", []) if x.strip())[:60] or "none"))
            L.add("C15 I15 L22", "input/DRM holders: %s; Wi-Fi: %s" % (
                holders_words(s.get("holders", [])), " ".join(out.get("wifi") or []) or "not said"))
    sig = p.get("signals")
    s = (out or {}).get("sections") or {}
    # QUIT is left out: bash ignores it by itself, so it says nothing about how the probe was started.
    ign = " ".join(n for n in sig_ignored(s.get("self", [])) if n != "QUIT")
    held = [x.strip() for x in s.get("hold", []) if x.strip()]
    L.add("C16 I17 I21", "hold flag: %s; probe pid %s: %s; signals: %s%s%s" % (
        "on" if p.get("hold") else "off", p.get("pid") or "-",
        "running" if p.get("alive") else "not running", ", ".join(sig[-4:]) if sig else "none recorded",
        "; ignored when started (its trap can't catch those): %s" % ign if ign else "",
        "; its last hold: %s" % held[-1] if held else ""))


def sig_ignored(lines):
    """The signal names in the probe's "SigIgn <hex> (INT QUIT)" line (its self section)."""
    return next((x.split("(", 1)[1].rstrip(")").split() for x in lines if x.startswith("SigIgn") and "(" in x), [])


# The probe's shell lines that mean it wrote that line alone and ended (run by sh, sourced, or read by bash on stdin
# or from -c): no other section, and no hold.
NOT_A_RUN = ("not bash", "sourced", "not a file")


def l3_rule(shell, r):
    """What the probe's shell line means for DS-1's launch script (L3)."""
    if shell.startswith("not a file"):
        return ("the menu fed the script to bash (on stdin or with -c), not as a file: the launch script may use bash "
                "but can't find its own folder from $0 or BASH_SOURCE (the binary's path must be fixed)")
    if shell.startswith("sourced"):
        return ("the menu sources app scripts into its own bash: the launch script may use bash but must not exit or "
                "exec, nor leave a cd, traps or redirects behind (its body in a subshell)")
    argv0 = (shell.split(" argv ", 1)[1:] or [""])[0].split(" ")[0]
    if ((r.get("C27") or {}).get("bash") or {}).get("real") == "busybox" or argv0.endswith("/bash"):
        return ("/bin/bash is busybox here (C27, or its argv), so its #! line may itself have run ash, not the menu: "
                "the launch script must be plain sh")
    return "the menu ran it with sh: the launch script must be plain sh (or re-exec itself under bash)"


def s_input(L, r):
    c17 = r.get("C17") or {}
    c21 = r.get("C21") or {}
    readers = c21.get("input") or {}
    touch_dt = c17.get("touch_dt") or []
    for e in c17.get("events") or []:
        name = e.get("name") or "?"
        caps = e.get("caps") or {}
        keys, absb, ev = caps.get("key") or [], caps.get("abs") or [], caps.get("ev") or []
        notes, ids = [], "C17 I1"
        low = name.lower()
        if "rk3568-keys" in low:
            ids = "C17 I1 I2 I3 I5 I8"
            miss = [c for c in I2_CODES if c not in keys]
            notes.append("I2's ten: %s" % ("all" if not miss else "MISSING " + ranges(miss)))
            notes.append("Menu 312: %s" % yn(312 in keys))
        elif "pwrkey" in low:
            ids = "C17 I1 I6 I19"
            notes.append("the lid as 110/111 (I6): %s" % ("yes" if 110 in keys and 111 in keys else "NO"))
            if SW_LID in (caps.get("sw") or []):
                notes.append("SW_LID too")
        elif "gt9" in low or "goodix" in low:
            ids = "C17 I1 I11 I12"
            notes.append("MT slots (protocol B)" if 47 in absb else "no MT slots (protocol A, or single touch)")
            if PROP_DIRECT in (e.get("properties") or []):
                notes.append("direct")
            for t in touch_dt:
                pr = t.get("props") or {}
                if pr:
                    notes.append("DT %s" % " ".join("%s %s" % kv for kv in sorted(pr.items())))
        elif "adc-keys" in low:
            ids = "C17 I1 I7"
        elif "dierct" in low or "direct" in low:
            ids = "C17 I1 I4"
        parts = ["keys %s" % ranges(keys) if keys else "no keys"]
        if caps.get("sw"):
            parts.append("sw " + ranges(caps["sw"]))
        if absb:
            parts.append("abs " + " ".join(ABS_NAMES.get(a, str(a)) for a in absb))
        if EV_FF in ev:
            parts.append("FF%s" % (" rumble" if FF_RUMBLE in (caps.get("ff") or []) else ""))
        if "rk3568-keys" in low:  # I20: only the gamepad's repeats matter (the hat D-pad never repeats)
            parts.append("EV_REP" if EV_REP in ev else "no EV_REP")
        rd = readers.get("/dev/input/" + e["event"]) or []
        L.add(ids, "%s %r (%s): %s%s" % (e["event"], name, "read by %s" % (who(rd) or "nobody") if "C21" in r else
                                         "readers not read", ", ".join(parts), "".join("; " + n for n in notes)))
    if not c17.get("events"):
        L.add("C17 I1", "input: no /sys/class/input/event*")
    if "C21" not in r:  # a deadline or an error before C21: "nobody" above would be a wrong answer
        L.add("C21 I15 I19", "who has the input and DRM devices open: not read (see errors)")
    else:
        num = lambda k: int(re.sub(r"\D", "", k) or 0)  # noqa: E731
        L.add("C21 I15 I19", "who has them open now (from this ssh; C15 says inside an app): %s; DRM %s%s" % (
            "; ".join("%s %s" % (os.path.basename(k), who(v)) for k, v in sorted(readers.items(),
                                                                               key=lambda kv: num(kv[0])))
            or "nobody", "; ".join("%s %s" % (os.path.basename(k), who(v))
                                   for k, v in sorted((c21.get("dri") or {}).items())) or "nobody",
            "; %d processes' open files couldn't be read (not root?), so this may be short" % c21["unreadable"]
            if c21.get("unreadable") else ""))
    nodes = []
    for n in r.get("C18") or []:
        ks = n.get("keys") or []
        if ks:
            ks = sorted(ks, key=lambda k: k["code"])[:14]
            nodes.append("%s %s" % (n["node"], " ".join("%s%s" % (k["code"], "(%s)" % k["label"] if k.get("label")
                                                                   else "") for k in ks)))
        else:
            nodes.append("%s%s" % (n["node"], " code %s" % n["code"] if n.get("code") is not None else ""))
    c22 = r.get("C22") or {}
    gc = ", ".join("%s %s" % (f.split("/")[3] if f.count("/") > 3 else f, "%d lines" % len(d["lines"])
                              if "lines" in d else missing(d.get("why"))) for f, d in c22.items())
    L.add("C18 I2 I3 I4 I7", "DT keys: %s" % ("; ".join(nodes) or "no key, joy or hall node"))
    L.add("C22 I9", "the gamepad's SDL entry (1900b655), for the record: %s (in the JSON)" % (gc or "?"))


def ca_words(c29):
    """C29's CA line: how many roots Go would load (its first bundle file that reads, then both folders: L24), and
    8.7.2 only when that is none; and the bundle files before Go's that are there but don't read."""
    files = c29.get("files") or []
    dirs = c29.get("dirs") or {}
    go = next((f for f in files if f.get("read")), None)
    unread = [f["path"] for f in files[:files.index(go) if go else len(files)] if f.get("exists")]
    parts = ["%d from %s (%d kB)" % (c29.get("bundle_roots", 0), go["path"], go["bytes"] // 1024) if go else
             "no bundle file reads"]
    for d in ("/etc/ssl/certs", "/etc/pki/tls/certs"):
        v = dirs.get(d)
        n = v.get("entries", 0) if isinstance(v, dict) else 0
        parts.append("no %s" % d if not isinstance(v, dict) else
                     "%d more from %s (%d entr%s)" % (v.get("new", 0), d, n, "y" if n == 1 else "ies"))
    n = c29.get("go_roots") or 0
    head = "Go would have %d root%s" % (n, "" if n == 1 else "s") if n else \
        "Go would have NO roots (8.7.2 decides what meshflash does)"
    return "CA: %s: %s" % (head, ", ".join(parts)), unread


def s_files(L, r, pc):
    c25 = r.get("C25") or {}
    ms = []
    for m in c25.get("mounts") or []:
        if m["type"] in ("tmpfs", "proc", "sysfs", "devtmpfs") and m["on"] not in ("/tmp",):
            continue
        flags = [f for f in m["opts"] if f in ("ro", "rw")]
        if "noexec" in m["opts"]:
            flags.append("NOEXEC")
        ms.append("%s %s %s" % (m["on"], m["type"], " ".join(flags)))
    L.add("C25 L13 L16 L17", "mounts: " + (" | ".join(ms) or "none read"))
    fr = []
    for p, f in (c25.get("free") or {}).items():
        if not f.get("mounted") and p != "/":
            fr.append("%s: nothing mounted there" % p)
        elif "total" in f:
            fr.append("%s %s free of %s" % (p, gb(f["free"]), gb(f["total"])))
    L.add("C25 L13", "free: " + (" | ".join(fr) or "?"))
    c26 = r.get("C26") or {}
    pw = c26.get("passwd") or {}
    st = c26.get("stat") or {}

    def there(p):
        s = st.get(p) or {}
        return "no" if "error" in s else "%s %s" % (s.get("mode"), s.get("owner"))

    L.add("C26 L6 L7", "ssh login uid %s (%s): HOME=%s (/etc/passwd says %s); /root/.config: %s; /root/.cache: %s; "
          "/root/.ssh: %s" % (c26.get("uid"), pw.get("name", "?"), c26.get("home_env"), pw.get("home", "?"),
                              there("/root/.config"), there("/root/.cache"), there("/root/.ssh")))
    sshd = ["%s %s%s" % (s["name"], s["value"], " (commented)" if s["commented"] else "")
            for s in c26.get("sshd_config") or []]
    L.add("C26 L21", "sshd_config: %s; sshd %s; avahi %s" % (
        "; ".join(sshd) or "no PermitRootLogin/PasswordAuthentication/PubkeyAuthentication line (%s)" %
        (missing(c26.get("sshd_config_why")) or "defaults"), who(c26.get("sshd") or []) or "not running",
        who(c26.get("avahi") or []) or "not running"))
    c29 = r.get("C29") or {}
    ca, unread = ca_words(c29)
    L.add("C29 L23 L24 [8.7.2]", ca)
    if unread:  # lines of their own, so none is cut at LINE_MAX
        L.add("C29 L24", "Go skips %s: there, but it doesn't read (a dangling link?)" % " ".join(unread))
    if c29.get("env_names"):
        L.add("C29 L24", "set in this ssh login's environment: %s (Go reads SSL_CERT_FILE and SSL_CERT_DIR in "
              "place of its own lists)" %
              " ".join(c29["env_names"]))
    net = c29.get("net")
    if isinstance(net, list):
        parts = []
        for n in net:
            out = (n.get("out") or "").strip()
            code = out.split()[-1] if out else ""
            ok = n.get("exit") == 0 and code.isdigit() and code != "000"
            err = " ".join(l for l in out.splitlines() if l.startswith("curl:"))[:70]
            parts.append("%s %s" % (n["url"].split("/")[2], "HTTP " + code if ok else "NO (%s)" % (err or out[:60])))
        L.add("C29 L23", "HEAD: " + " | ".join(parts))
    else:
        L.add("C29 L23", "HEAD: %s" % (net or "not asked"))
    c30 = r.get("C30") or {}
    dev_t = c30.get("device_time")
    adj = c30.get("adjtimex")
    adj = ("synced" if adj.get("synced") else "NOT synced") if adj and "synced" in adj else \
        ("can't tell (%s)" % adj.get("error") if adj else "not asked")
    rtc = c30.get("rtc") or {}
    if dev_t and pc.get("t0"):
        lo, hi = dev_t - pc["t1"], dev_t - pc["t0"]
        mid, half = (lo + hi) / 2, (hi - lo) / 2
        rel = ("matches this PC's to within %.0f s" % max(half, 1)) if abs(mid) <= max(half, 1) else \
            "%.0f s %s this PC's (give or take %.0f s)" % (abs(mid), "ahead of" if mid > 0 else "behind", half)
        clock = "the %s said %s UTC: %s" % ("machine" if r.get("local") else "DS+",
                                             time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(dev_t)), rel)
    else:
        clock = "the DS+'s time unknown"
    L.add("C30 L22 L25", "clock: %s; adjtimex %s; RTC %s; time sync: %s" % (
        clock, adj, " ".join(x for x in (rtc.get("name"), rtc.get("date"), rtc.get("time")) if x) or "none",
        who(c30.get("sync") or []) or "no ntp/chrony process"))
    c27 = r.get("C27") or {}
    tl = []
    for n in ("sh", "bash", "timeout", "stdbuf", "evtest", "curl", "lsusb", "i2cget", "rtcwake", "nmcli", "hwclock"):
        t = c27.get(n)
        tl.append("%s %s" % (n, "no" if not t else "-> " + t["real"] if t.get("real") else "yes"))
    c28 = r.get("C28") or {}
    tf1 = c28.get("/mnt/mmc") or {}
    sizes = {}
    for v in (tf1.get("icons") or {}).values():
        if v:
            sizes["%dx%d" % (v[0], v[1])] = sizes.get("%dx%d" % (v[0], v[1]), 0) + 1
    L.add("C27 C28 L20 L11", "tools: %s; TF1 Apps: %d scripts, icons %s" % (
        ", ".join(tl), len(tf1.get("scripts") or []),
        " ".join("%s x%d" % kv for kv in sorted(sizes.items())) or "none"))


def s_usb(L, r):
    c34 = r.get("C34") or {}
    L.add("C34 U14 U15", "serial ports now: %s%s; modem/brltty/getty: %s; ModemManager: %s; udevd/mdev daemon: %s; "
          "hotplug: %s" % (
              " ".join(c34.get("ttys") or []) or "none", " (by-id %s)" % " ".join(c34["by_id"]) if c34.get("by_id")
              else "", who(c34.get("procs") or []) or "none", c34.get("modemmanager") or "no",
              who(c34.get("managers") or []) or "none", c34.get("hotplug") or "none"))


def s_power(L, r):
    ps = sorted(r.get("C35") or [], key=lambda p: (p.get("type") != "Battery", p["name"]))  # batteries first
    L.add("C35 U16 U17 U18 [8.5.4]", "power: %s; the menu's percentage: hands battery" % (" | ".join(
        "%s (%s) %s" % (p["name"], p.get("type"), "%s%% %s" % (p.get("capacity"), p.get("status")) if p.get(
            "capacity") is not None else ("online" if p.get("online") == "1" else "offline" if p.get("online") == "0"
                                          else p.get("status") or "-")) for p in ps) or "no power supplies"))
    c36 = r.get("C36") or {}
    pw = c36.get("power") or {}
    o = (r.get("C4") or {}).get("options") or {}
    L.add("C36 U20 I19", "sleep: state %s; mem_sleep %s; autosleep %s; wake_lock file: %s (%s, %s)" % (
        q(pw.get("state")), q(pw.get("mem_sleep")), q(pw.get("autosleep")), yn(c36.get("wake_lock")),
        opt(o, "PM_WAKELOCKS"), opt(o, "PM_AUTOSLEEP")))
    g = c36.get("grep") or {}
    hits = g.get("hits") or []
    L.add("C36 I19", "scripts that sleep it: %s; %d text files read%s" % (
        "; ".join("%s: %s" % (h["file"], (h.get("lines") or h["patterns"])[0][:60]) for h in hits[:3]) or
        "none found",
        g.get("files_read", 0), "" if g.get("complete", True) else " (STOPPED at the time limit: not all read)"))
    pg = c36.get("programs") or {}
    ph = pg.get("hits") or []
    L.add("C36 I15 I19", "programs that name it (by bytes, file names only): %s; %d of %d read%s%s" % (
        "; ".join("%s (%s)" % (h["file"], ", ".join(h["patterns"])) for h in ph[:4]) or "none found",
        pg.get("read", 0), pg.get("candidates", 0), "; %d over 64 MB not read" % pg["too_big"] if pg.get("too_big")
        else "", "" if pg.get("complete", True) else " (STOPPED at the time limit: not all read)"))
    c37 = r.get("C37") or {}
    if c37.get("mounted"):
        L.add("C37 U5", "debugfs at %s: regulator_summary %d lines (in the log); USB lines: %s" % (
            c37.get("at"), c37.get("lines", 0), "; ".join(c37.get("usb") or []) or "none"))
    else:
        L.add("C37 U5", "debugfs not mounted, and this check mounts nothing: the host port's regulator stays unknown")


def summarize(r, pc):
    """The summary's lines (without the closing line naming the files)."""
    L = Lines()
    if r.get("local"):
        L.add("", "LOCAL SMOKE TEST: this machine is NOT an RG DS Plus. The check's device program ran here,")
        L.add("", "  read-only with the gate off; nothing below describes the DS+.")
    L.add("", "meshflash DS-0 check, %s: read-only, nothing written on the %s" % (
        time.strftime("%Y-%m-%d %H:%M", time.localtime(pc["t0"])), "machine" if r.get("local") else "DS+"))
    L.part("7.1", s_identity, r)
    L.add("", "-- 7.2 kernel --")
    L.part("7.2", s_kernel, r)
    L.add("", "-- 7.3 display --")
    L.part("7.3", s_display, r)
    L.add("", "-- 7.4 inside an Apps program --")
    L.part("7.4", s_probe, r)
    L.add("", "-- 7.5 input --")
    L.part("7.5", s_input, r)
    L.add("", "-- 7.6 files, ssh, network --")
    L.part("7.6", s_files, r, pc)
    L.add("", "-- 7.7 usb, 7.8 power --")
    L.part("7.7", s_usb, r)
    L.part("7.8", s_power, r)
    if r.get("errors"):
        L.add("", "errors: " + "; ".join("%s %s" % kv for kv in sorted(r["errors"].items())))
    return L.lines


def shown(path):
    try:
        rel = os.path.relpath(path, dl.REPO)
    except ValueError:
        return path
    return path if rel.startswith("..") else rel


def save(lines, result, pc, out=None, local=False, quiet=False, host=None):
    """Prints the summary and writes the .log (summary, result, raw texts) and .json; returns their paths. The
    printed lines and the .log go through rl.show (the DS+'s address as given, filled into the commands); the .json
    is the data, scrubbed, with its placeholders."""
    folder = rl.out_dir(out)
    base = os.path.join(folder, "check-%s%s" % ("local-" if local else "", pc["stamp"]))
    log_path, json_path = base + ".log", base + ".json"
    lines = lines + ["(all of it: %s and .json)" % shown(log_path)]
    raw = result.get("raw") or {}
    rest = {k: v for k, v in result.items() if k != "raw"}
    body = (lines + ["", "== the whole result (the raw texts follow) ==",
                     json.dumps({"pc": pc, "device": rest}, indent=1, sort_keys=True), "", "== raw texts =="] +
            ["--- %s ---\n%s" % (k, raw[k]) for k in sorted(raw)])
    # Scrubbed again on this side: a second net under the device's, for anything that slipped through.
    with open(log_path, "w") as f:
        f.write(rl.show("\n".join(body), host) + "\n")
    with open(json_path, "w") as f:
        json.dump(rl.scrub_obj({"pc": pc, "device": result}), f, indent=1, sort_keys=True)
        f.write("\n")
    if not quiet:
        for line in lines:
            print(rl.show(line, host), flush=True)
    return log_path, json_path


def device_args(a, root=None, fake=False):
    args = []
    for s in SITES:
        args += ["--site", s]
    if a.no_net or a.local:  # --local is a smoke test of this machine: no HEAD request leaves it
        args.append("--no-net")
    if a.local:
        args.append("--local")
    if root:
        args += ["--root", root]
    if fake:
        args.append("--fake")
    return args


def report(r, pc, out=None, quiet=False, host=None):
    """Prints and saves what the device program sent back; returns the exit code (1 when the gate refused)."""
    if r.get("refused"):
        save([rl.gate_words(r.get("gate") or {})], r, pc, out, quiet=quiet, host=host)
        return 1
    save(summarize(r, pc), r, pc, out, local=bool(r.get("local")), quiet=quiet, host=host)
    return 0


def do_check(a, out=None):
    pc = {"stamp": dl.stamp(), "python": sys.version.split()[0], "local": bool(a.local), "t0": time.time()}
    host = None if a.local else rl.need_host(a.host)
    try:
        if a.local:
            r = rl.run_local(SOURCE, device_args(a))
        else:
            r = rl.run_device(host, SOURCE, device_args(a))
    except dl.Failed as e:
        rep = rl.Report(os.path.join(rl.out_dir(out), "check-%s.log" % pc["stamp"]), host)
        rep.say("FAILED: %s" % e)
        rep.save()
        return 1
    pc["t1"] = time.time()
    return report(r, pc, out, host=host)


# ---- probe install | remove | hold | release ----

PROBE_FILE = os.path.join(dl.HERE, "rgds", "meshflash-probe.sh")

# The device program for `probe`. It writes, exactly: install, PROBE_SCRIPT (written in place: no temporary name,
# which the owner's list doesn't have; a write that fails is removed, being this run's own); remove, it deletes
# PROBE_SCRIPT and PROBE_OUT; hold, HOLD (and WORK if missing); release, it deletes HOLD. A file there that doesn't
# carry PROBE_MARK (the script's 2nd line, the output's 1st) is never overwritten or removed: the whole action is
# refused, nothing changes, and its first line is sent back so the owner can tell what it is.
PROBE_BODY = r'''
import errno, hashlib

def _args(ap):
    ap.add_argument("--action", required=True, choices=("install", "remove", "hold", "release"))

A, G = start(_args)
r = {"action": A.action}

def refuse(why, **kw):
    r.update(ok=False, why=why, **kw)
    finish(r)
    sys.exit(0)

def state(path, line_no):
    # "absent", "ours" (a regular file whose line line_no is PROBE_MARK) or "foreign": anything else isn't ours.
    st = lstat(path)
    if "error" in st:
        return "absent"
    if st["type"] != "file":
        return "foreign"
    t, why = text_file(path, 1 << 20)
    lines = (t or "").splitlines()
    return "ours" if len(lines) > line_no and lines[line_no].rstrip("\r") == PROBE_MARK else "foreign"

def first_line(path):
    st = lstat(path)
    if st.get("type") != "file":
        return {"type": st.get("type") or st.get("error"), "bytes": st.get("size")}
    b = read(path, 4096) or b""
    return {"type": "file", "bytes": st["size"],
            "first": b.split(b"\n")[0][:120].decode("utf-8", "replace") if b"\0" not in b[:512] else "(binary)"}

def alive():
    pid, why = text_file(PROBE_PID, 64)  # a plain file only: a FIFO there would block a plain read
    pid = (pid or "").strip()
    if not pid or not pid.isdigit():
        return None
    return int(pid) if b"meshflash-probe" in (read("/proc/%s/cmdline" % pid, 4096) or b"") else None

def mount_of(path):
    # The mount a path is on (the longest mount point that holds it): (point, type, options).
    best = None
    for line in (text("/proc/mounts", 1 << 20) or "").splitlines():
        f = line.split()
        if len(f) < 4:
            continue
        on = f[1].replace("\\040", " ")
        if path == on or path.startswith(on.rstrip("/") + "/"):
            if best is None or len(on) > len(best[0]):
                best = (on, f[2], f[3].split(","))
    return best

def tmp_words():
    # Whether DS-0's /tmp files go at the next restart: only if /tmp is memory (stock's fstab is Anbernic's, L5).
    m = mount_of(WORK)
    return {"on": m[0] if m else None, "type": m[1] if m else None,
            "memory": bool(m and m[1] in ("tmpfs", "ramfs")), "work": listdir(WORK)}

CARD_WORDS = {errno.ENOSPC: "the card is full", errno.EROFS: "the card is mounted read-only",
              errno.EIO: "the card gave a read/write error (it may be failing, or was pulled)",
              errno.EDQUOT: "the card is full"}

if A.action in ("install", "remove"):
    m = mount_of(APPS)
    if not m or m[0] != "/mnt/mmc":
        refuse("/mnt/mmc (TF1's ROMS partition) isn't mounted, so %s would be on the system partition" % APPS)
    if not isdir(APPS):
        refuse("%s (TF1's Apps folder) isn't there" % APPS)
    if "ro" in m[2]:
        refuse("TF1 (/mnt/mmc) is mounted read-only")
    files = {PROBE_SCRIPT: 1, PROBE_OUT: 0}
    states = {p: state(p, n) for p, n in files.items()}
    r.update(fs=m[1], states=states)
    bad = [p for p, s in states.items() if s == "foreign"]
    if bad:
        refuse("%s %s there and doesn't carry the probe's mark line, so it isn't the probe's" % (
            " and ".join(bad), "is" if len(bad) == 1 else "are"), foreign={p: first_line(p) for p in bad})
    pid = alive()
    if pid:  # the PC's words say what to do next, by whether the hold flag is still on
        refuse("the probe is running now (pid %d, holding the menu away)" % pid, running=pid, hold=exists(HOLD))

if A.action == "install":
    bash = realpath("/bin/bash")
    if not (isfile(bash) and os.access(P(bash), os.X_OK)):
        refuse("the probe is a bash script and this DS+ has no /bin/bash (the menu couldn't run it)")
    made = False
    try:
        # O_NOFOLLOW: state() saw no link, and none may have appeared since. Truncated in place: if anything below
        # fails, the file is this run's own and is removed again.
        fd = os.open(P(PROBE_SCRIPT), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o755)
        made = True
        with os.fdopen(fd, "wb") as f:
            f.write(PROBE_DATA)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.chmod(P(PROBE_SCRIPT), 0o755)
        except OSError:
            pass  # a vfat card keeps the mount's own modes (L17): the menu runs it anyway
        os.sync()  # the card may be pulled or the DS+ switched off next
    except OSError as e:
        gone = False
        if made:
            try:
                os.remove(P(PROBE_SCRIPT))
                gone = True
            except OSError:
                pass
        refuse("%s couldn't be written: %s (%s)%s" % (
            PROBE_SCRIPT, CARD_WORDS.get(e.errno, e.strerror), e.strerror,
            "; the part written was removed again" if gone else
            "; what was written may still be there, without the probe's mark: see it, and delete it yourself" if made
            else ""), wrote=made, removed=gone)
    b = read(PROBE_SCRIPT, 1 << 20) or b""
    r.update(ok=True, sha256=hashlib.sha256(b).hexdigest(), bytes=len(b), replaced=states[PROBE_SCRIPT] == "ours",
             out=states[PROBE_OUT], hold=exists(HOLD))
elif A.action == "remove":
    gone = []
    for p, s in sorted(states.items()):
        if s == "ours":
            os.remove(P(p))
            gone.append(p)
    os.sync()
    r.update(ok=True, removed=gone, hold=exists(HOLD), tmp=tmp_words())
elif A.action == "hold":
    st = lstat(WORK)
    if "error" not in st and st["type"] != "dir":
        refuse("%s is there and isn't a folder" % WORK)
    hs = lstat(HOLD)
    if "error" in hs:
        if "error" in st:
            os.mkdir(P(WORK), 0o755)
        with open(P(HOLD), "w") as f:
            f.write("meshflash DS-0: the probe holds while this file exists\n")
        r["already"] = False
    elif hs["type"] != "file":
        refuse("%s is there and isn't a plain file" % HOLD)
    else:
        r["already"] = True
    r.update(ok=True, alive=alive(), installed=state(PROBE_SCRIPT, 1), tmp=tmp_words())
else:
    hs = lstat(HOLD)
    if "error" in hs:
        r["was"] = False
    elif hs["type"] != "file":
        refuse("%s is there and isn't a plain file" % HOLD)
    else:
        os.remove(P(HOLD))
        r["was"] = True
    pid = alive()
    r["pid"] = pid
    if pid and not FAKE:
        end = time.monotonic() + 5  # it looks for the flag every second
        while time.monotonic() < end and alive():
            time.sleep(0.25)
    r.update(ok=True, still=alive(), tmp=tmp_words())
finish(r)
'''


def probe_data():
    """The probe as it is in the repository, checked for its mark before anything is sent."""
    with open(PROBE_FILE, "rb") as f:
        data = f.read()
    lines = data.decode("utf-8", "replace").splitlines()
    if len(lines) < 2 or lines[0] != "#!/bin/bash" or lines[1] != rl.PROBE_MARK:
        dl.die("%s lacks its #!/bin/bash and mark lines: not sent" % shown(PROBE_FILE))
    return data


APPS_PATH = "Applications -> Apps -> meshflash-probe"
MAKE_PROBE = "make device-probe-rgds ACTION=%s RGDS=root@<address>"


def tmp_line(t, command=True):
    """Whether what DS-0 left in /tmp/meshflash-ds0 goes at the next restart: only if /tmp is memory there. The
    command to delete it comes only with remove (command=True): at hold or release the folder holds the flag 3a
    needs, and the touch step's saved tpctrl."""
    if not t:
        return None
    if t.get("memory"):
        return "%s is left as it is (memory only: %s is a %s, so it goes at the next restart)." % (
            rl.WORK, t.get("on"), t.get("type"))
    if t.get("work") is None:
        return "%s isn't there." % rl.WORK
    work = t["work"]
    head = "%s is NOT memory here (it is on %s, which is %s), so what DS-0 left there stays after a restart: %s." % (
        "/tmp", t.get("on") or "?", t.get("type") or "?", " ".join(work) or "nothing")
    if not command:
        return head + " Step 4 (%s) gives the command to delete it, once 3a is done." % (MAKE_PROBE % "remove")
    keep = [(w, n) for w, n in (("touch-tpctrl.txt", "a tpctrl value the touch step couldn't confirm it put back"),
                                ("lid.json", "the lid step's capture, if its summary doesn't have it")) if w in work]
    return head + " To delete it (your call): ssh root@<address> rm -r %s%s" % (
        rl.WORK, " (look first: %s)" % "; ".join("%s holds %s" % kv for kv in keep) if keep else "")


def probe_words(r, data):
    """What `probe <action>` did, and what the owner does next, as lines."""
    a = r["action"]
    if a == "install":
        sha = hashlib.sha256(data).hexdigest()
        same = r.get("sha256") == sha and r.get("bytes") == len(data)
        lines = ["%s %s (%d bytes, sha256 %s%s)." % (
            "Replaced" if r.get("replaced") else "Installed", rl.PROBE_SCRIPT, r.get("bytes", 0),
            (r.get("sha256") or "?")[:16], ", the same as %s" % shown(PROBE_FILE) if same else
            ", NOT the same as %s: run it again" % shown(PROBE_FILE))]
        if r.get("out") == "ours":
            lines.append("An older %s is there: the probe writes it again when it runs." % rl.PROBE_OUT)
        if r.get("hold"):
            lines.append("Next, on the DS+: %s. The hold flag is on, so it writes %s beside itself and then keeps "
                         "running, so the menu stays away, until %s or 15 minutes." % (
                             APPS_PATH, os.path.basename(rl.PROBE_OUT), MAKE_PROBE % "release"))
            return same, lines
        lines += ["Next, on the DS+: %s. It writes %s beside itself and ends within a few seconds, and the "
                  "menu comes back. Then the check (make device-check-rgds) folds what it wrote into its summary."
                  % (APPS_PATH, os.path.basename(rl.PROBE_OUT)),
                  "For the hands-on steps it must keep running: %s first, then start it from Apps; ACTION=release "
                  "lets it end." % (MAKE_PROBE % "hold")]
        return same, lines
    if a == "remove":
        gone = r.get("removed") or []
        lines = ["Removed %s (each carried the probe's mark)." % " and ".join(gone) if gone else
                 "Nothing to remove: the probe and its output aren't there."]
        if r.get("hold"):
            lines.append("The hold flag %s is still on: %s removes it." % (rl.HOLD, MAKE_PROBE % "release"))
        lines.append(tmp_line(r.get("tmp")) or "")
        return True, [l for l in lines if l]
    if a == "hold":
        lines = ["Hold flag %s: %s." % ("already on" if r.get("already") else "on", rl.HOLD)]
        t = r.get("tmp") or {}
        if t and not t.get("memory"):
            lines.append(tmp_line(t, command=False))
        if r.get("installed") == "foreign":
            lines.append("A file that isn't the probe's is at %s: %s refuses and shows it, with your own commands to "
                         "look at it and delete it." % (rl.PROBE_SCRIPT, MAKE_PROBE % "install"))
        elif r.get("installed") != "ours":  # first the install: Apps has no meshflash-probe to start yet
            lines.append("The probe isn't installed yet: %s first, then start it from Apps (%s; the hold flag stays "
                         "on)." % (MAKE_PROBE % "install", APPS_PATH))
        elif r.get("alive"):
            lines.append("The probe is already running (pid %d) and holding." % r["alive"])
        else:
            lines.append("Now on the DS+: %s. It writes its output, then keeps running, so the menu stays away, "
                         "until %s or 15 minutes. The screens may stay as they are, or dark: that is the probe "
                         "holding, not a crash." % (APPS_PATH, MAKE_PROBE % "release"))
        return True, lines
    lines = ["Hold flag %s: %s." % ("removed" if r.get("was") else "wasn't on", rl.HOLD)]
    if r.get("still"):
        lines.append("The probe (pid %d) was still running 5 s later. It looks for the flag every second, so it "
                     "should end at once; if the menu doesn't come back, it ends by itself 15 minutes after it "
                     "started." % r["still"])
    elif r.get("pid"):
        lines.append("The probe (pid %d) ended: the menu should be back on the DS+." % r["pid"])
    else:
        lines.append("The probe wasn't running.")
    t = r.get("tmp") or {}
    if t and not t.get("memory"):
        lines.append(tmp_line(t, command=False))
    lines.append("If you set Auto Lock for step 4's idle round and that round is done, set it back in Settings once "
                 "the menu is back.")
    return True, lines


def refused_words(r):
    """A refusal, and for a file that isn't the probe's, what it holds and the owner's own way to look and delete."""
    if r.get("wrote"):  # the write itself failed: what the card had there is gone, so "nothing changed" is wrong
        lines = ["FAILED: %s. Run it again once that is put right." % r.get("why")]
    else:
        lines = ["REFUSED, nothing changed on the DS+: %s." % r.get("why")]
    if r.get("running") and r.get("hold"):
        lines.append("Release it first: %s, wait for the menu, then run this again." % (MAKE_PROBE % "release"))
    elif r.get("running"):
        lines.append("The hold flag is already off, so the probe should have ended: wait for the menu, then run this "
                     "again. If the menu doesn't come back, the probe ends by itself 15 minutes after it started "
                     "(counted in seconds slept: not while it is stopped).")
    for path, f in sorted((r.get("foreign") or {}).items()):
        what = ("%d bytes, first line %r" % (f.get("bytes") or 0, f.get("first", "")) if f.get("type") == "file"
                else "a %s, not a file" % f.get("type"))
        lines.append("%s: %s. See it: ssh root@<address> cat %s. If it is the probe's own (an error from a run, or "
                     "empty), delete it yourself (your call): ssh root@<address> rm %s. Then run this again." % (
                         path, what, path, path))
    if r.get("wrote") and not r.get("removed"):
        lines.append("See it: ssh root@<address> cat %s; delete it yourself (your call): ssh root@<address> rm %s." %
                     (rl.PROBE_SCRIPT, rl.PROBE_SCRIPT))
    return lines


def do_probe(a, out=None):
    host = rl.need_host(a.host)
    data = probe_data()
    rep = rl.Report(os.path.join(rl.out_dir(out), "probe-%s-%s.txt" % (a.action, dl.stamp())), host)
    src = rl.device_source("PROBE_DATA = %r\n" % data + PROBE_BODY)
    try:
        r = rl.run_device(host, src, ["--action", a.action], timeout=60)
    except dl.Failed as e:
        rep.say("FAILED: %s" % e)
        rep.save()
        return 1
    if r.get("refused"):
        rep.say(rl.gate_words(r.get("gate") or {}))
        rep.save()
        return 1
    if not r.get("ok"):
        for line in refused_words(r):
            rep.say(line)
        rep.log("result: %s" % json.dumps(r, sort_keys=True))
        rep.save()
        return 1
    ok, lines = probe_words(r, data)
    for line in lines:
        rep.say(line)
    rep.log("result: %s" % json.dumps(r, sort_keys=True))
    rep.save()
    return 0 if ok else 1


# ---- hands <step>: the device programs (after HANDS_LIB; each runs start(), the gate, first) ----
#
# Each sends its state ("S") and then opens, reads or writes nothing more until the PC says go, which it does once
# the owner has read what happens and pressed Enter. Each is time-limited (--deadline: a signal or the deadline ends
# it through its finally) and ends on quit or when the PC goes away.

BUTTONS = r'''
A, G = start(lambda ap: ap.add_argument("--deadline", type=int, default=900))
on_signals(A.deadline)
ctl = Ctl()
alld = input_devices()
devs = [d for d in alld if not is_touch(d) and not is_headset(d)]
out("S", probe=probe_state(), menu=running(MENU_BINS), devices=[[d["event"], d["name"]] for d in devs],
    skipped=[[d["event"], d["name"]] for d in alld if d not in devs])
r = {"ok": False, "events": 0}
fds = {}

def worth(info, code, val):
    # A stick sends a stream: an axis is passed on once it has moved a sixteenth of its range, or hit an end.
    a = info["axes"].get(str(code))
    last = info["last"].get(code, a["value"] if a else None)
    if val == last:
        return False
    step = max(1, (a["max"] - a["min"]) // 16) if a else 1
    if last is not None and abs(val - last) < step and not (a and val in (a["min"], a["max"])):
        return False
    info["last"][code] = val
    return True

try:
    if not wait_go(ctl):
        r["why"] = "not started"
    else:
        for d in devs:
            dev = "/dev/input/" + d["event"]
            try:
                fd = open_event(dev)
            except (OSError, Refused) as e:
                out("N", text="%s (%s) can't be read: %s" % (dev, d["name"], e))
                continue
            axes = {}
            for c in d["caps"]["abs"]:
                try:
                    a = absinfo(fd, d["event"], c)
                except OSError:
                    a = None
                if a:
                    axes[str(c)] = a
            fds[fd] = {"event": d["event"], "axes": axes, "buf": b"", "last": {}}
            out("D", event=d["event"], name=d["name"], keys=d["caps"]["key"], sw=d["caps"]["sw"], axes=axes)
        out("R")
        while True:
            ready = ctl.wait(list(fds), 1.0)
            w = ctl.words()
            if "quit" in w or "stop" in w:
                break
            if "check" in w:  # between prompts: is the probe still holding, so the menu isn't reading the presses?
                out("C", probe=probe_state(), menu=running(MENU_BINS))
            for fd in ready:
                info = fds[fd]
                try:
                    b = os.read(fd, EVENT_SIZE * 64)
                except BlockingIOError:
                    continue
                except OSError:
                    b = None
                if not b:
                    out("N", text="%s: no more events" % info["event"], eof=info["event"])
                    os.close(fd)
                    del fds[fd]
                    continue
                evs, info["buf"] = decode_events(info["buf"] + b)
                for sec, usec, typ, code, val in evs:
                    if typ in (EV_SYN, EV_MSC) or (typ == EV_ABS and not worth(info, code, val)):
                        continue
                    out("E", e=info["event"], t=round(sec + usec / 1e6, 3), y=typ, c=code, v=val)
                    r["events"] += 1
        r["ok"] = True
except Stop as e:
    r["stopped"] = str(e)
except Gone:
    r["stopped"] = "the PC went away"
finally:
    for fd in list(fds):
        os.close(fd)
r["probe"] = probe_state()
try:
    finish(r)
except OSError:
    pass
'''

TOUCH = r'''
def _args(ap):
    ap.add_argument("--secs", type=float, default=15)
    ap.add_argument("--deadline", type=int, default=600)

A, G = start(_args)
on_signals(A.deadline, poll=True)  # a signal only sets a flag: nothing can interrupt the put-back below
ctl = Ctl()
TPCTRL_SAVED = WORK + "/touch-tpctrl.txt"
touch = [d for d in input_devices() if is_touch(d)]
out("S", probe=probe_state(), menu=running(MENU_BINS), touch=[[d["event"], d["name"]] for d in touch],
    misc=misc(), subscreen=running(("subscreen.dge", "subscreen")))
r = {"ok": False}
fd, saved = None, None
try:
    if not wait_go(ctl):
        r["why"] = "not started"
    elif not touch:
        r["why"] = "no touch device"
    else:
        d = touch[0]
        fd = open_event("/dev/input/" + d["event"])
        axes = {}
        for c in d["caps"]["abs"]:
            try:
                a = absinfo(fd, d["event"], c)
            except OSError:
                a = None
            if a:
                axes[str(c)] = a
        r["axes"] = axes
        out("D", event=d["event"], name=d["name"], keys=d["caps"]["key"], axes=axes, props=d["props"])
        was = text(TPCTRL, 64)
        # An earlier run's saved value, left because its put-back wasn't confirmed (a good run removes it): saving
        # over it would lose the value to put back, so a run that finds one tpctrl doesn't match writes nothing.
        left, why = text_file(TPCTRL_SAVED, 64)
        left = (left or "").strip() or None
        if was is None or not re.match(r"^\d{1,3}$", was):
            r["why"] = "tpctrl can't be read (%r), so it isn't written" % was
        elif left is not None and left != was:
            r["leftover"] = {"saved": left, "now": was}
            r["why"] = ("an earlier touch step left tpctrl at %s; the value it saved before it is %s, in %s. Put it "
                        "back first: ssh root@<address> 'cat %s > %s', then run the step again. Nothing was written" %
                        (was, left, TPCTRL_SAVED, TPCTRL_SAVED, TPCTRL))
        else:
            work_write("touch-tpctrl.txt", was + "\n")  # the value to put back, should this program die
            saved = was
            r["saved"] = saved
            out("T", saved=saved)
            write_tpctrl("0")
            out("T", wrote="0", reads=text(TPCTRL, 64))
            out("R", secs=A.secs)
            end = time.monotonic() + A.secs
            buf, n = b"", 0
            while time.monotonic() < end:
                ready = ctl.wait([fd] if fd is not None else [], min(0.5, max(0, end - time.monotonic())))
                w = ctl.words()
                if "stop" in w or "quit" in w:
                    break
                if not ready:
                    continue
                try:
                    b = os.read(fd, EVENT_SIZE * 64)
                except BlockingIOError:
                    continue
                if not b:
                    out("N", text="no more events", eof=d["event"])
                    os.close(fd)
                    fd = None
                    continue
                evs, buf = decode_events(buf + b)
                for sec, usec, typ, code, val in evs:
                    if typ != EV_MSC:
                        out("E", e=d["event"], t=round(sec + usec / 1e6, 4), y=typ, c=code, v=val)
                        n += 1
            r.update(ok=True, events=n)
except Stop as e:
    r["stopped"] = str(e)
except Gone:
    r["stopped"] = "the PC went away"
except (OSError, Refused) as e:
    r["why"] = "%s: %s" % (type(e).__name__, e)
finally:
    # Nothing may stop the put-back. The handlers only set a flag (poll mode), and from here signals are ignored and
    # the deadline is off as well.
    signal.alarm(0)
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGALRM):
        signal.signal(s, signal.SIG_IGN)
    if fd is not None:
        os.close(fd)
    if saved is not None:
        try:
            write_tpctrl(saved)
            back = text(TPCTRL, 64)
            r.update(restored=back == saved, reads=back)
            if back == saved:  # confirmed: the copy kept in case the link dropped is no longer needed
                try:
                    os.remove(P(TPCTRL_SAVED))
                except OSError:
                    pass
        except Exception as e:
            r.update(restored=False, restore_error="%s: %s" % (type(e).__name__, e))
        try:
            out("T", restored=saved, reads=r.get("reads"), ok=r.get("restored"))
        except Exception:
            pass
r["probe"] = probe_state()  # did a tap reach the bottom screen's helper and end the probe?
try:
    finish(r)
except OSError:
    pass
'''

# The lid capture runs on its own (a new session, SIGHUP ignored, stdin /dev/null, output to lid.out), so a DS+
# that sleeps and drops the link still finishes it and leaves lid.json for the PC to fetch.
LID_CAPTURE = r'''
def _args(ap):
    ap.add_argument("--secs", type=float, default=60)
    ap.add_argument("--after-open", type=float, default=8)

A, G = start(_args)
signal.signal(signal.SIGHUP, signal.SIG_IGN)
on_signals(int(A.secs) + 60, hup=False, go_wait=0)
r = {"done": False, "pid": os.getpid(), "secs": A.secs, "events": [], "started": time.time()}

def save():
    work_write("lid.json.new", _json.dumps(scrub_obj(r)))
    os.replace(P(WORK + "/lid.json.new"), P(WORK + "/lid.json"))

def snap():
    # boards: each serial port's USB device and devnum, so a board that re-enumerated in the sleep shows (U22).
    return {"clocks": clocks(), "wakeup_count": wakeup_count(), "suspend_stats": suspend_stats(), "by_id": by_id(),
            "ttys": serial_ttys(), "boards": tty_usb(), "probe": probe_state()}

fds = {}
try:
    before = dmesg_lines()
    r["before"] = snap()
    save()
    for d in input_devices():
        if "pwrkey" in d["name"].lower():
            try:
                fds[open_event("/dev/input/" + d["event"])] = [d["event"], d["name"], b""]
            except (OSError, Refused) as e:
                r.setdefault("errors", []).append(str(e))
    r["devices"] = [v[:2] for v in fds.values()]
    t0 = r["before"]["clocks"]["boot"]
    opened = None
    while True:
        if fds:
            ready = select.select(list(fds), [], [], 0.5)[0]
        elif FAKE:
            break
        else:
            time.sleep(0.5)
            ready = []
        for fd in ready:
            v = fds[fd]
            try:
                b = os.read(fd, EVENT_SIZE * 64)
            except BlockingIOError:
                continue
            if not b:
                os.close(fd)
                del fds[fd]
                continue
            evs, v[2] = decode_events(v[2] + b)
            now = clocks()["boot"]
            for sec, usec, typ, code, val in evs:
                if typ in (EV_KEY, EV_SW):
                    r["events"].append({"e": v[0], "t": round(sec + usec / 1e6, 3), "at": round(now - t0, 2),
                                        "y": typ, "c": code, "v": val})
                    if typ == EV_KEY and code == 111 and val == 1 and opened is None:
                        opened = now  # KEY_DELETE: the lid opened (I6)
        now = clocks()["boot"]
        if now >= t0 + A.secs or (opened is not None and now >= opened + A.after_open):
            break
    r["after"] = snap()
    new = dmesg_new(before, dmesg_lines())
    r.update(dmesg_new=dmesg_safe(new), dmesg_count=len(new),
             suspend_entry=any("PM: suspend entry" in l for l in new),
             suspend_exit=any("PM: suspend exit" in l for l in new))
    cb, ca = r["before"]["clocks"], r["after"]["clocks"]
    r["slept_s"] = round((ca["boot"] - cb["boot"]) - (ca["mono"] - cb["mono"]), 2)
except Stop as e:
    r["stopped"] = str(e)
finally:
    for fd in fds:
        os.close(fd)
    r.update(done=True, ended=time.time())
    save()
try:
    finish(r)
except OSError:
    pass
'''

LID_START = r'''
def _args(ap):
    ap.add_argument("--beat", type=float, default=90)
    ap.add_argument("--deadline", type=int, default=420)

A, G = start(_args)
on_signals(A.deadline)
ctl = Ctl()
prev = None
t, why = text_file(WORK + "/lid.json", 4 << 20)
if t:
    try:
        prev = _json.loads(t)
    except ValueError:
        prev = None

def alive_pid(pid):
    # The capture is a real process even in --fake (the tests start it on this machine): its own /proc then.
    return str(pid or "").isdigit() and (os.path.exists("/proc/%s" % pid) if FAKE else exists("/proc/%s" % pid))

busy = bool(prev and not prev.get("done") and alive_pid(prev.get("pid")))
out("S", probe=probe_state(), menu=running(MENU_BINS), busy=busy, by_id=by_id(), ttys=serial_ttys(),
    pwrkey=[[d["event"], d["name"]] for d in input_devices() if "pwrkey" in d["name"].lower()])
r = {"ok": False}
try:
    if busy:
        r["why"] = "a capture is already running (pid %s)" % prev.get("pid")
    elif not wait_go(ctl):
        r["why"] = "not started"
    else:
        path = work_write("lid-capture.py", CAPTURE_SOURCE)
        if lstat(WORK + "/lid.json").get("type") == "file":
            os.remove(P(WORK + "/lid.json"))  # the last capture's: this one writes its own
        work_write("lid.out", "")
        # -B: no __pycache__ beside the standard modules it imports (rgdslib.PY_FLAGS).
        cmd = [sys.executable, "-B", P(path)] + (["--root", ROOT] if ROOT != "/" else []) + (["--fake"] if FAKE else [])
        with open(P(WORK + "/lid.out"), "w") as log:
            p = subprocess.Popen(cmd + (["--local"] if LOCAL else []), stdin=subprocess.DEVNULL, stdout=log,
                                 stderr=subprocess.STDOUT, start_new_session=True, cwd="/")
        r["pid"] = p.pid
        out("L", pid=p.pid)
        end, n = time.monotonic() + A.beat, 0
        while time.monotonic() < end:
            c = clocks()
            out("B", n=n, boot=round(c["boot"], 2), mono=round(c["mono"], 2))
            n += 1
            ctl.wait((), 1.0)
            w = ctl.words()
            if "quit" in w or "stop" in w:
                break
        r["ok"] = True
except Stop as e:
    r["stopped"] = str(e)
except Gone:
    r["stopped"] = "the PC went away"
except (OSError, Refused) as e:
    r["why"] = "%s: %s" % (type(e).__name__, e)
try:
    finish(r)
except OSError:
    pass
'''

LID_FETCH = r'''
A, G = start()
t, why = text_file(WORK + "/lid.json", 4 << 20)
cap = None
if t:
    try:
        cap = _json.loads(t)
    except ValueError:
        cap = {"unreadable": True}
pid = str((cap or {}).get("pid", ""))
going = bool(cap and not cap.get("done") and pid.isdigit() and
             (os.path.exists("/proc/" + pid) if FAKE else exists("/proc/" + pid)))
finish({"capture": cap, "why": why, "running": going, "probe": probe_state(), "lid_out": tail(WORK + "/lid.out", 3000)})
'''

BOARD = r'''
A, G = start(lambda ap: ap.add_argument("--deadline", type=int, default=1200))
on_signals(A.deadline)
ctl = Ctl()
SETTLE, SCAN = (0, 0) if FAKE else (3.0, 5.0)  # s: the bus settles; then 5 s of looking for whoever opens the port
out("S", snap=usb_snapshot(), dr_mode=dt_dr_modes())
r = {"ok": False, "rounds": []}

def same(a, b):
    return sorted(a["usb"]) == sorted(b["usb"]) and sorted(a["ttys"]) == sorted(b["ttys"]) and a["by_id"] == b["by_id"]

def watch(label, secs):
    base = usb_snapshot()
    end = time.monotonic() + secs
    why = "nothing came or went in %d s" % secs
    while time.monotonic() < end:
        ctl.wait((), 0.5)
        w = ctl.words()
        if "quit" in w:
            raise Stop("quit")
        if "stop" in w:
            why = "you stopped the wait"
            break
        now = usb_snapshot()
        if same(base, now):
            continue
        quiet, limit = time.monotonic(), time.monotonic() + 10
        while time.monotonic() - quiet < SETTLE and time.monotonic() < limit:
            ctl.wait((), 0.5)
            cur = usb_snapshot()
            if not same(now, cur):
                now, quiet = cur, time.monotonic()
        new = [t for t in now["ttys"] if t not in base["ttys"]]
        holders, until = {}, time.monotonic() + SCAN
        while True:
            for k, v in tty_holders(new).items():
                got = holders.setdefault(k, {})
                for p in v:
                    got[str(p["pid"])] = p
            if time.monotonic() >= until:
                break
            ctl.wait((), 0.5)
        return {"label": label, "changed": True, "before": base, "after": now, "dr_mode": dt_dr_modes(),
                "holders": {k: list(v.values()) for k, v in holders.items()}}
    return {"label": label, "changed": False, "why": why, "before": base, "after": usb_snapshot(),
            "dr_mode": dt_dr_modes()}

try:
    if wait_go(ctl):
        done = False
        while not done:
            ctl.wait((), 1.0)
            for word in ctl.words():
                if word == "quit":
                    done = True
                elif word.startswith("watch "):
                    f = word.split()
                    res = watch(f[1], float(f[2]) if len(f) > 2 else 60)
                    out("U", **res)
                    r["rounds"].append(res["label"])
        r["ok"] = True
except Stop as e:
    r["stopped"] = str(e)
except Gone:
    r["stopped"] = "the PC went away"
try:
    finish(r)
except OSError:
    pass
'''

CHARGER = r'''
def _args(ap):
    ap.add_argument("--secs", type=float, default=90)
    ap.add_argument("--deadline", type=int, default=600)

A, G = start(_args)
on_signals(A.deadline)
ctl = Ctl()

def light():
    return {"ttys": serial_ttys(), "by_id": by_id(),
            "online": {k: v.get("online") for k, v in sorted(supplies().items()) if v.get("type") in ("Mains", "USB")}}

out("S", now=light(), supplies=supplies())
r = {"ok": False, "changes": [], "dmesg": [], "dmesg_count": 0}
try:
    if wait_go(ctl):
        seen = dmesg_lines()
        last = light()
        t0 = time.monotonic()
        n = 0
        while time.monotonic() < t0 + A.secs:
            ctl.wait((), 1.0)
            w = ctl.words()
            now = light()
            if now != last:
                ch = {"t": round(time.monotonic() - t0, 1), "before": last, "after": now}
                out("P", **ch)
                r["changes"].append(ch)
                last = now
            n += 1
            if n % 2 == 0 or "stop" in w or "quit" in w:
                cur = dmesg_lines()
                new = dmesg_new(seen, cur)
                seen = cur
                if new:
                    safe = dmesg_safe(new, 80)
                    r["dmesg_count"] += len(new)
                    r["dmesg"] += safe
                    if safe:
                        out("M", t=round(time.monotonic() - t0, 1), lines=safe)
            if "stop" in w or "quit" in w:
                break
        r["ok"] = True
except Stop as e:
    r["stopped"] = str(e)
except Gone:
    r["stopped"] = "the PC went away"
try:
    finish(r)
except OSError:
    pass
'''

SIGNALS = r'''
A, G = start(lambda ap: ap.add_argument("--deadline", type=int, default=1500))
on_signals(A.deadline)
ctl = Ctl()

def hold_lines():
    t, why = text_file(PROBE_OUT, 1 << 20)
    p = parse_probe(t) if t else None
    return p["sections"].get("hold") if p and p.get("marked") else None

out("S", probe=probe_state(), menu=running(MENU_BINS))
r = {"ok": False, "checks": []}
try:
    if wait_go(ctl):
        done = False
        while not done:
            ctl.wait((), 1.0)
            for word in ctl.words():
                if word == "quit":
                    done = True
                elif word.startswith("check "):
                    c = {"label": word[6:], "probe": probe_state(), "menu": running(MENU_BINS),
                         "hold": hold_lines()}
                    out("C", **c)
                    r["checks"].append(c)
        r["ok"] = True
except Stop as e:
    r["stopped"] = str(e)
except Gone:
    r["stopped"] = "the PC went away"
try:
    finish(r)
except OSError:
    pass
'''

# settings (C12) and battery (C35): readings on the PC's word, nothing else.
READINGS = r'''
def _args(ap):
    ap.add_argument("--what", choices=("settings", "battery"), required=True)
    ap.add_argument("--deadline", type=int, default=1800)

A, G = start(_args)
on_signals(A.deadline)
ctl = Ctl()

def reading():
    if A.what == "settings":
        return {"misc": misc(), "backlights": backlights()}
    return {"supplies": supplies()}

out("S", probe=probe_state(), menu=running(MENU_BINS), now=reading())
r = {"ok": False, "readings": 0}
try:
    if wait_go(ctl):
        done = False
        while not done:
            ctl.wait((), 1.0)
            for word in ctl.words():
                if word == "quit":
                    done = True
                elif word.startswith("read "):
                    out("V", label=word[5:], **reading())
                    r["readings"] += 1
        r["ok"] = True
except Stop as e:
    r["stopped"] = str(e)
except Gone:
    r["stopped"] = "the PC went away"
try:
    finish(r)
except OSError:
    pass
'''

# The one step that connects to Weston: wayland-info or weston-info list its globals and outputs and draw nothing.
WESTON = r'''
A, G = start(lambda ap: ap.add_argument("--deadline", type=int, default=300))
on_signals(A.deadline)
ctl = Ctl()
tools = {n: which(n) for n in ("wayland-info", "weston-info")}
rd = "/var/run/0-runtime-dir" if lstat("/var/run/0-runtime-dir/wayland-0").get("type") == "socket" else "/var/run"
sock = lstat(rd + "/wayland-0")
out("S", tools=tools, runtime_dir=rd, socket=sock, weston=running(("weston",)))
r = {"ok": False}
try:
    tool = tools.get("wayland-info") or tools.get("weston-info")
    if not wait_go(ctl):
        r["why"] = "not started"
    elif not tool:
        r["why"] = "the DS+ has neither wayland-info nor weston-info"
    elif sock.get("type") != "socket":
        r["why"] = "no Wayland socket at %s/wayland-0" % rd
    else:
        env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": "/root", "XDG_RUNTIME_DIR": rd,
               "WAYLAND_DISPLAY": "wayland-0"}
        code, txt = run([tool], 10, env=env, limit=1 << 18)
        r.update(ok=code == 0, tool=tool, exit=code, text=txt, runtime_dir=rd)
except Stop as e:
    r["stopped"] = str(e)
except Gone:
    r["stopped"] = "the PC went away"
try:
    finish(r)
except OSError:
    pass
'''


# ---- hands <step>: names for what the DS+ sends ----

EV_TYPE_NAMES = {0: "SYN", 1: "KEY", 2: "REL", 3: "ABS", 4: "MSC", 5: "SW", 17: "LED", 18: "SND", 20: "REP", 21: "FF"}
KEY_CODE_NAMES = {
    1: "KEY_ESC", 14: "KEY_BACKSPACE", 15: "KEY_TAB", 28: "KEY_ENTER", 57: "KEY_SPACE", 102: "KEY_HOME",
    103: "KEY_UP", 104: "KEY_PAGEUP", 105: "KEY_LEFT", 106: "KEY_RIGHT", 107: "KEY_END", 108: "KEY_DOWN",
    109: "KEY_PAGEDOWN", 110: "KEY_INSERT", 111: "KEY_DELETE", 113: "KEY_MUTE", 114: "KEY_VOLUMEDOWN",
    115: "KEY_VOLUMEUP", 116: "KEY_POWER", 119: "KEY_PAUSE", 127: "KEY_COMPOSE", 139: "KEY_MENU", 142: "KEY_SLEEP",
    143: "KEY_WAKEUP", 158: "KEY_BACK", 163: "KEY_NEXTSONG", 164: "KEY_PLAYPAUSE", 165: "KEY_PREVIOUSSONG",
    172: "KEY_HOMEPAGE", 174: "KEY_EXIT", 224: "KEY_BRIGHTNESSDOWN", 225: "KEY_BRIGHTNESSUP", 226: "KEY_MEDIA",
    248: "KEY_MICMUTE", 272: "BTN_LEFT", 273: "BTN_RIGHT", 274: "BTN_MIDDLE", 275: "BTN_SIDE", 276: "BTN_EXTRA",
    288: "BTN_TRIGGER", 289: "BTN_THUMB", 290: "BTN_THUMB2", 291: "BTN_TOP", 292: "BTN_TOP2", 293: "BTN_PINKIE",
    294: "BTN_BASE", 295: "BTN_BASE2", 296: "BTN_BASE3", 297: "BTN_BASE4", 298: "BTN_BASE5", 299: "BTN_BASE6",
    303: "BTN_DEAD", 304: "BTN_SOUTH", 305: "BTN_EAST", 306: "BTN_C", 307: "BTN_NORTH", 308: "BTN_WEST",
    309: "BTN_Z", 310: "BTN_TL", 311: "BTN_TR", 312: "BTN_TL2", 313: "BTN_TR2", 314: "BTN_SELECT", 315: "BTN_START",
    316: "BTN_MODE", 317: "BTN_THUMBL", 318: "BTN_THUMBR", 320: "BTN_TOOL_PEN", 325: "BTN_TOOL_FINGER",
    330: "BTN_TOUCH", 331: "BTN_STYLUS", 332: "BTN_STYLUS2", 333: "BTN_TOOL_DOUBLETAP", 352: "KEY_OK",
    353: "KEY_SELECT", 544: "BTN_DPAD_UP", 545: "BTN_DPAD_DOWN", 546: "BTN_DPAD_LEFT", 547: "BTN_DPAD_RIGHT",
    582: "KEY_VOICECOMMAND"}
ABS_CODE_NAMES = {
    0: "ABS_X", 1: "ABS_Y", 2: "ABS_Z", 3: "ABS_RX", 4: "ABS_RY", 5: "ABS_RZ", 6: "ABS_THROTTLE", 7: "ABS_RUDDER",
    8: "ABS_WHEEL", 9: "ABS_GAS", 10: "ABS_BRAKE", 16: "ABS_HAT0X", 17: "ABS_HAT0Y", 18: "ABS_HAT1X", 19: "ABS_HAT1Y",
    24: "ABS_PRESSURE", 25: "ABS_DISTANCE", 26: "ABS_TILT_X", 27: "ABS_TILT_Y", 28: "ABS_TOOL_WIDTH",
    32: "ABS_VOLUME", 40: "ABS_MISC", 47: "ABS_MT_SLOT", 48: "ABS_MT_TOUCH_MAJOR", 49: "ABS_MT_TOUCH_MINOR",
    50: "ABS_MT_WIDTH_MAJOR", 51: "ABS_MT_WIDTH_MINOR", 52: "ABS_MT_ORIENTATION", 53: "ABS_MT_POSITION_X",
    54: "ABS_MT_POSITION_Y", 55: "ABS_MT_TOOL_TYPE", 56: "ABS_MT_BLOB_ID", 57: "ABS_MT_TRACKING_ID",
    58: "ABS_MT_PRESSURE", 59: "ABS_MT_DISTANCE", 60: "ABS_MT_TOOL_X", 61: "ABS_MT_TOOL_Y"}
SW_CODE_NAMES = {0: "SW_LID", 1: "SW_TABLET_MODE", 2: "SW_HEADPHONE_INSERT", 3: "SW_RFKILL_ALL",
                 4: "SW_MICROPHONE_INSERT", 5: "SW_DOCK", 6: "SW_LINEOUT_INSERT", 7: "SW_JACK_PHYSICAL_INSERT"}


def key_name(code):
    if code in KEY_CODE_NAMES:
        return KEY_CODE_NAMES[code]
    if 256 <= code <= 265:
        return "BTN_%d" % (code - 256)
    if 704 <= code <= 743:
        return "BTN_TRIGGER_HAPPY%d" % (code - 703)
    return "code %d" % code


def abs_name(code):
    return ABS_CODE_NAMES.get(code, "ABS %d" % code)


def code_name(typ, code):
    return {1: key_name, 3: abs_name}.get(typ, lambda c: SW_CODE_NAMES.get(c, "%d" % c) if typ == 5 else "%d" % c)(
        code)


def decode_event_bytes(buf):
    """The device's decoder, on this side (the tests give it recorded bytes)."""
    return rl.HLIB["decode_events"](buf)


# ---- hands <step>: the PC side ----

class Abort(Exception):
    """The step ends here, saying why (with its exit code)."""

    def __init__(self, msg, code=1):
        super().__init__(msg)
        self.code = code


class Hands:
    """One hands step on the PC: what the owner reads and types (a thread reads the terminal, so the DS+'s lines go
    on printing while a prompt waits), the device program's session, and the summary saved for the T14 session."""

    def __init__(self, step, host, out=None, keys=True):
        self.step, self.host = step, host
        folder = rl.out_dir(out)
        base = os.path.join(folder, "hands-%s-%s" % (step, dl.stamp()))
        self.txt, self.logp = base + ".txt", base + ".log"
        self.summary, self.full = [], []
        self.q = queue.Queue()
        self.pending = collections.deque()
        self.sess = None
        self.extra = []  # the tests' --root and --fake
        self.local = False
        self.tp = {}  # hands touch: what the DS+ said about tpctrl
        self.went = False  # the owner's go was sent: from then on the DS+ program may have written something
        self.last_result = None  # the device program's result, once it came
        self.after = None
        self.done = False  # finish() has ended the program: its end is no failure
        self.clock = time.monotonic  # the Auto Lock round's idle, by this PC's clock (the tests' runs in virtual time)
        self.wall = time.time  # the time of day its prompt names (the tests' a fixed one)
        if keys:
            threading.Thread(target=self._keys, daemon=True).start()

    def _keys(self):
        try:
            for line in sys.stdin:
                self.q.put(("key", line.rstrip("\r\n")))
        except (OSError, ValueError):
            pass
        self.q.put(("key", None))  # the terminal closed (Ctrl+D): the step stops

    def say(self, line=""):
        """A summary line: printed, saved in the .txt and the .log (rl.show: the DS+'s address as given)."""
        line = rl.show(line, self.host)
        print(line, flush=True)
        self.summary.append(line)
        self.full.append(line)

    def tell(self, line=""):
        """Words for the owner, as they go: printed (the commands filled in) and in the .log."""
        print(rl.fill(line, self.host), flush=True)
        self.full.append(rl.show(line, self.host))

    def log(self, line):
        self.full.append(rl.show(line, self.host))

    def start(self, body, args=()):
        self.sess = rl.Session(self.host, rl.hands_source(body), list(args) + self.extra, self.q, local=self.local)
        self.done = False
        return self.sess

    def next(self, timeout):
        """The next thing that happens: ("key", text or None), ("dev", dict), ("result", dict), ("eof", code) or
        ("timeout", None). The DS+'s plain lines are shown and logged here, not returned."""
        end = time.monotonic() + timeout
        while True:
            if self.pending:
                kind, v = self.pending.popleft()
            else:
                try:
                    kind, v = self.q.get(timeout=max(0.01, end - time.monotonic()))
                except queue.Empty:
                    return "timeout", None
            if kind == "text":
                self.tell("  (DS+) " + rl.scrub(v))
            elif kind == "dev":
                self.log("dev " + json.dumps(v, sort_keys=True))
                if v.get("k") == "T":
                    self.tp.update(v)
                elif v.get("k") == "N" and v.get("text"):
                    self.tell("  (DS+) " + v["text"])
                return kind, v
            else:
                if kind == "result":
                    self.log("result " + json.dumps(v, sort_keys=True))
                    self.last_result = v
                    if v and "restored" in v:
                        self.tp["ok"] = v.get("restored")
                return kind, v
            if time.monotonic() >= end and not self.pending:
                return "timeout", None

    def drain_keys(self):
        """Forgets what was typed ahead, so a stray Enter doesn't skip the next prompt."""
        items = list(self.pending)
        while True:
            try:
                items.append(self.q.get_nowait())
            except queue.Empty:
                break
        self.pending = collections.deque(i for i in items if i[0] != "key" or i[1] is None)

    def key(self, prompt, timeout=3600):
        """Shows prompt and waits for a line typed by the owner; returns it ('' for Enter alone). The DS+'s other
        items wait in order for the caller."""
        self.drain_keys()
        self.tell(prompt)
        stash = []
        end = time.monotonic() + timeout
        try:
            while True:
                kind, v = self.next(max(0.01, end - time.monotonic()))
                if kind == "key":
                    if v is None:
                        raise KeyboardInterrupt
                    self.log("typed: %r" % v)
                    return v
                if kind == "timeout":
                    raise Abort("no answer in %d s: stopped" % timeout)
                if kind == "eof" and self.done:
                    continue
                stash.append((kind, v))
                if kind == "eof":
                    raise Abort("FAILED: " + self.ended())
        finally:
            self.pending.extendleft(reversed(stash))

    def ended(self):
        """Why the device program ended before its time, in plain words."""
        s = self.sess
        if s is None:
            return "no program ran on the DS+"
        if s.result:
            why = s.result.get("stopped") or s.result.get("why") or "it finished"
            return "the DS+ program ended: %s" % STOP_WORDS.get(why, why)
        return s.failure()

    def state(self):
        """The device program's first word (its state), or an Abort saying why it never came."""
        while True:
            kind, v = self.next(60)
            if kind == "dev" and v.get("k") == "S":
                return v
            if kind == "result" and v and v.get("refused"):
                raise Abort(rl.gate_words(v.get("gate") or {}))
            if kind == "eof":
                raise Abort("FAILED: " + self.ended())
            if kind == "timeout":
                raise Abort("FAILED: the DS+ said nothing for 60 s: the link dropped, or the DS+ is asleep. To wake "
                            "it: %s Then run the step again." % rl.WAKE)

    def go(self, prompt):
        # The DS+ program waits rl.GO_WAIT for go; this prompt gives up a minute sooner, so it is this side that
        # says so, in plain words.
        self.key(prompt, timeout=rl.GO_WAIT - 60)
        self.went = True
        self.sess.send("go")

    def ready(self, devs=None, timeout=30):
        """Waits for the device program's "R" (it has opened what it reads); "D" lines go into devs."""
        while True:
            kind, v = self.next(timeout)
            if kind == "dev" and v.get("k") == "D" and devs is not None:
                devs[v["event"]] = v
            elif kind == "dev" and v.get("k") == "R":
                return v
            elif kind == "dev" and v.get("k") == "T":
                continue
            elif kind == "result":
                raise Abort("The DS+ program stopped: %s" % ((v or {}).get("why") or (v or {}).get("stopped")))
            elif kind == "eof":
                raise Abort("FAILED: " + self.ended())
            elif kind == "timeout":
                raise Abort("FAILED: the DS+ wasn't ready in %d s" % timeout)

    def finish(self, timeout=30):
        """Tells the device program to end and returns its result (None if none came)."""
        if self.sess is None:
            return None
        self.sess.send("quit")
        self.done = True
        end = time.monotonic() + timeout
        res = self.sess.result
        while res is None:
            kind, v = self.next(max(0.01, end - time.monotonic()))
            if kind == "result":
                res = v
            elif kind in ("eof", "timeout"):
                break
        self.sess.close(10)
        return res

    def interrupted(self):
        """After Ctrl+C: the device program is told to end (hands touch puts tpctrl back) and given 15 s."""
        if self.sess is None or self.sess.p.poll() is not None:
            return
        self.tell("Telling the DS+ program to end (Ctrl+C again cuts the link)...")
        try:
            self.finish(15)
        except KeyboardInterrupt:
            pass
        self.sess.kill()

    def save(self):
        with open(self.txt, "w") as f:
            f.write("\n".join(self.summary) + "\n")
        with open(self.logp, "w") as f:
            f.write("\n".join(self.full) + "\n")


# The words for why a hands program stopped (its result's "stopped" or "why"), for the owner.
STOP_WORDS = {
    "SIGALRM": "its time limit on the DS+ passed (the step went on too long): run the step again",
    "not started": "nobody pressed Enter here within %d minutes, so the DS+ side gave up: run the step again" %
                   (rl.GO_WAIT // 60),
    "SIGTERM": "something on the DS+ ended it (SIGTERM): run the step again",
    "SIGHUP": "its link to this PC closed (SIGHUP): run the step again",
    "SIGINT": "it was interrupted (SIGINT): run the step again",
    "the PC went away": "its link to this PC went away: run the step again",
}


def mins(sec):
    return "under a minute" if sec < 60 else "about %d minute%s" % (sec // 60, "" if sec // 60 == 1 else "s")


def probe_now(p):
    """The probe's state in words: holding (and for how long yet), or why it ended, from its own stop line."""
    if p.get("alive"):
        left, limit = p.get("left"), p.get("limit")
        if left is None or not limit:
            return "still holding"
        return "still holding (%s left of its %d minutes)" % (mins(max(0, left)), limit // 60)
    if p.get("stop"):
        return "ENDED: %s" % p["stop"]
    if p.get("hold_lines"):
        return "ENDED, with no stop line of its own (killed, or the DS+ restarted)"
    return "not running"


# How long each step that needs the probe holding may take, so it isn't started with the probe about to end.
PROBE_NEED = {"buttons": 6 * 60, "touch": 2 * 60, "signals": 4 * 60, "lid": 3 * 60}


def need_probe(h, st, need=None):
    """The steps that read the buttons, the lid or the touch panel need the menu away: the probe holding, with time
    enough left for the step (it ends by itself at its limit, and the menu comes back)."""
    p = st.get("probe") or {}
    if p.get("alive"):
        left = p.get("left")
        if need and left is not None and left < need:
            raise Abort("Not started: the probe has %s left before it ends by itself (and the menu comes back), and "
                        "this step takes up to %d minutes. Start it afresh first: %s, wait for the menu, then %s, "
                        "and on the DS+ %s. Then run this again. Nothing was read." % (
                            mins(max(0, left)), need // 60, MAKE_PROBE % "release", MAKE_PROBE % "hold", APPS_PATH),
                        2)
        h.tell("The probe is holding (pid %s%s), so the menu is away." % (
            p.get("pid"), "" if left is None else ", %s left" % mins(max(0, left))))
        return
    shell = p.get("shell") or ""
    if shell.startswith(NOT_A_RUN):  # starting it from Apps again would only do the same
        raise Abort("Not started: the probe's last run wasn't under bash (C15 L3: %s), so it wrote that line alone "
                    "and can't hold, and the steps of 3a can't run with it. Stop here and tell Claude (a probe that "
                    "holds without bash would be a change to it). Nothing was read." % shell, 2)
    if not p.get("installed"):
        how = "%s, then %s, then on the DS+ %s" % (MAKE_PROBE % "install", MAKE_PROBE % "hold", APPS_PATH)
    elif not p.get("hold"):
        how = "%s, then on the DS+ %s" % (MAKE_PROBE % "hold", APPS_PATH)
    else:
        how = "the hold flag is on: on the DS+, %s" % APPS_PATH
    raise Abort("Not started: this step needs the probe holding (so the menu isn't reading the buttons and the lid "
                "too), and it isn't (%s). To start it: %s. Then run this again. Nothing was read." % (
                    probe_now(p), how), 2)


def menu_words(st):
    m = st.get("menu") or []
    return "the menu running: %s" % (", ".join("%s pid %d" % (p["comm"], p["pid"]) for p in m) or
                                     "no (none of %s)" % ", ".join(rl.MENU_BINS))


def dev_label(devs, ev):
    d = devs.get(ev) or {}
    return "%s (%s)" % (d.get("name") or "?", ev)


def axis_of(devs, e):
    return ((devs.get(e["e"]) or {}).get("axes") or {}).get(str(e["c"]))


def off_center(v, a):
    """How far an axis is from where it rested when it was opened, as a share of half its range."""
    if not a:
        return 1.0 if v else 0.0
    half = (a["max"] - a["min"]) / 2.0 or 1.0
    return abs(v - a["value"]) / half


def is_answer(e, devs):
    if e["y"] == 1:
        return e["v"] == 1
    if e["y"] == 5:
        return True
    if e["y"] == 3:
        return off_center(e["v"], axis_of(devs, e)) > 0.5
    return False


def settled(evs, devs):
    keys, axes = {}, {}
    for e in evs:
        if e["y"] == 1 and e["v"] in (0, 1):
            keys[(e["e"], e["c"])] = e["v"]
        elif e["y"] == 3:
            axes[(e["e"], e["c"])] = e
    return all(v == 0 for v in keys.values()) and all(off_center(e["v"], axis_of(devs, e)) < 0.25
                                                       for e in axes.values())


BUTTON_SECS = 15
SETTLE_MIN, SETTLE_MAX = 0.3, 2.5  # s after the press: its release, and the stick's other axes, come in this time
# (label, what the owner reads, the check and facts it settles). Never Power while the DS+ is awake: it sleeps it.
# It is pressed briefly only to wake a DS+ still asleep after the lid, as the last resort (rl.WAKE). Menu and Return
# come last: they may end an Apps program (I17, which hands signals measures), and with the menu back the presses
# after them would move it.
BUTTON_PROMPTS = (
    ("A", "A", "I2"), ("B", "B", "I2"), ("X", "X", "I2"), ("Y", "Y", "I2"), ("L1", "L1", "I2"), ("R1", "R1", "I2"),
    ("L2", "L2", "I2"), ("R2", "R2", "I2"), ("Select", "Select", "I2"), ("Start", "Start", "I2"), ("L3", "L3", "I4"),
    ("D-pad up", "the D-pad up", "I2"), ("D-pad down", "the D-pad down", "I2"),
    ("D-pad left", "the D-pad left", "I2"), ("D-pad right", "the D-pad right", "I2"),
    ("stick up", "the stick up (push it all the way, then let go)", "I8"),
    ("stick down", "the stick down (all the way, then let go)", "I8"),
    ("stick left", "the stick left (all the way, then let go)", "I8"),
    ("stick right", "the stick right (all the way, then let go)", "I8"),
    ("volume up", "volume up", "I5"), ("volume down", "volume down", "I5"),
    # C19's "second ADC key" (I7): a key nobody has named yet, if the DS+ has one. Menu and Return are named here,
    # though asked next: they may end the probe.
    ("another button", "any other button you can find, but not Menu (the RG button) or Return (they come next), and "
                       "not Power (it puts the DS+ to sleep)", "I7"),
    ("Menu", "Menu (the RG button)", "I3"), ("Return", "Return", "I7"))
# What the research says each sends: (type, code[, sign]). I2 by the printed letter; I3, I7 likely; I5 confirmed.
BUTTON_EXPECT = {
    "A": (1, 304), "B": (1, 305), "Y": (1, 306), "X": (1, 307), "L1": (1, 308), "R1": (1, 309), "L2": (1, 314),
    "R2": (1, 315), "Select": (1, 310), "Start": (1, 311), "Menu": (1, 312), "Return": (1, 158),
    "volume up": (1, 115), "volume down": (1, 114), "D-pad up": (3, 17, -1), "D-pad down": (3, 17, 1),
    "D-pad left": (3, 16, -1), "D-pad right": (3, 16, 1)}
_FACT = {p[0]: p[2] for p in BUTTON_PROMPTS}
# A key code by the research's name for it first: the kernel's BTN_* names belong to other buttons on this pad
# (314 is BTN_SELECT but L2 by I2), so they come second, in brackets.
RESEARCH_KEYS = {e[1]: "%s: %s" % (_FACT[l], l) for l, e in BUTTON_EXPECT.items() if e[0] == 1}
RESEARCH_KEYS.update({317: "I4: L3", 110: "I6: the lid closing", 111: "I6: the lid opening", 116: "Power"})


def key_label(code):
    if code in RESEARCH_KEYS:
        return "KEY %d (%s; kernel name %s)" % (code, RESEARCH_KEYS[code], key_name(code))
    return "KEY %d %s" % (code, key_name(code))


def collect_press(h, devs, limit=BUTTON_SECS):
    """The events of one prompt: until the press has come and settled, Enter, or limit seconds of nothing."""
    evs, t0, answered = [], time.monotonic(), None
    while True:
        now = time.monotonic()
        if answered is None:
            left = limit - (now - t0)
            if left <= 0:
                return evs, "timeout"
        else:
            since = now - answered
            if since >= SETTLE_MAX or (since >= SETTLE_MIN and settled(evs, devs)):
                return evs, "pressed"
            left = (SETTLE_MIN - since) if since < SETTLE_MIN else (SETTLE_MAX - since)
        kind, v = h.next(max(0.02, left))
        if kind == "key":
            if v is None:
                raise KeyboardInterrupt
            return evs, "skipped" if answered is None else "pressed"
        if kind == "eof":
            raise Abort("FAILED: " + h.ended())
        if kind == "dev" and v.get("k") == "E":
            evs.append(v)
            if answered is None and is_answer(v, devs):
                answered = time.monotonic()


def held_longest(evs, devs):
    """A stick prompt's answer: on the axis that stayed past half its range longest, the event that first took it
    there. The first axis past half its range can be the wrong one: DS-0, on the owner's DS+, pushed up, ABS_RX held
    -4096 for 1.4 s while ABS_Z, the stick's other axis, flicked between 0 and full and crossed half first."""
    held, since, first = {}, {}, {}
    for e in evs:
        if e["y"] != 3:
            continue
        k = (e["e"], e["c"])
        out = off_center(e["v"], axis_of(devs, e)) > 0.5
        if out and k not in since:
            since[k] = e["t"]
            first.setdefault(k, e)
        elif not out and k in since:
            held[k] = held.get(k, 0) + e["t"] - since.pop(k)
    end = evs[-1]["t"] if evs else 0
    for k, t in since.items():
        held[k] = held.get(k, 0) + end - t
    if not held:
        return None
    return first[max(held, key=lambda k: (held[k], -first[k]["t"]))]


def button_answer(label, evs, devs, how, secs=BUTTON_SECS):
    """One prompt's line, and its record: which device sent which type, code and values."""
    first = next((e for e in evs if is_answer(e, devs)), None)
    if first and label.startswith("stick "):
        first = held_longest(evs, devs) or first
    rec = {"label": label, "how": how, "first": [first["e"], first["y"], first["c"], first["v"]] if first else None,
           "events": evs}
    if not evs or not first:
        what = "skipped (Enter)" if how == "skipped" else "nothing in %d s" % secs
        return "%s: %s%s" % (label, what, " (only small moves: %d events)" % len(evs) if evs else ""), rec
    keys, axes, other = collections.OrderedDict(), collections.OrderedDict(), []
    for e in evs:
        k = (e["e"], e["c"])
        if e["y"] == 1:
            keys.setdefault(k, []).append(e["v"])
        elif e["y"] == 3:
            far = axes.get(k)
            a = axis_of(devs, e)
            if far is None or off_center(e["v"], a) > off_center(far, a):
                axes[k] = e["v"]
        else:
            other.append(e)
    parts = []
    for (ev, code), vals in keys.items():
        reps = vals.count(2)
        parts.append("%s on %s (%s)%s" % (key_label(code), dev_label(devs, ev),
                                                 " ".join(str(v) for v in vals if v != 2),
                                                 ", +%d repeats" % reps if reps else ""))
    # The answer's axis first (for a stick prompt, the one held longest), then the others it moved.
    for (ev, code), far in sorted(axes.items(), key=lambda kv: kv[0] != (first["e"], first["c"])):
        a = axis_of(devs, {"e": ev, "c": code})
        if off_center(far, a) < 0.25:
            continue  # the stick's jitter while something else was pressed
        rest = a["value"] if a else 0
        parts.append("%s %d -> %d%s on %s" % (abs_name(code), rest, far, " (of %d..%d)" % (a["min"], a["max"]) if a
                                               else "", dev_label(devs, ev)))
    for e in other:
        parts.append("%s %s %d on %s" % (EV_TYPE_NAMES.get(e["y"], e["y"]), code_name(e["y"], e["c"]), e["v"],
                                         dev_label(devs, e["e"])))
    known = label == "another button" and first["y"] == 1 and first["c"] in RESEARCH_KEYS
    return "%s: %s%s%s" % (label, "; ".join(parts), expect_words(label, rec["first"]),
                           " (a button named elsewhere, not a new one)" if known else ""), rec


def expect_words(label, first):
    exp = BUTTON_EXPECT.get(label)
    if not exp or not first:
        return ""
    fact = next(p[2] for p in BUTTON_PROMPTS if p[0] == label)
    typ, code = exp[0], exp[1]
    sign = exp[2] if len(exp) > 2 else None
    ok = first[1] == typ and first[2] == code and (sign is None or (first[3] < 0) == (sign < 0))
    if ok:
        return ": as %s says" % fact
    return ": DIFFERS from %s (%s %d, kernel name %s%s)" % (
        fact, EV_TYPE_NAMES[typ], code, code_name(typ, code), "" if sign is None else ", negative" if sign < 0 else
        ", positive")


def button_verdicts(recs):
    same = [r["label"] for r in recs if r["first"] and r["label"] in BUTTON_EXPECT and
            expect_words(r["label"], r["first"]).startswith(": as")]
    differ = [r["label"] for r in recs if r["first"] and r["label"] in BUTTON_EXPECT and r["label"] not in same]
    missing = [r["label"] for r in recs if not r["first"] and r["label"] != "another button"]
    lines = ["C19 I2 I3 I5 I7 against the research: %d as it says%s%s" % (
        len(same), "; DIFFER: " + ", ".join(differ) if differ else "",
        "; none seen for: " + ", ".join(missing) if missing else "")]
    stick = []
    for r in recs:
        if r["label"].startswith("stick ") and r["first"] and r["first"][1] == 3:
            stick.append("%s %s%s" % (r["label"][6:], abs_name(r["first"][2]), "-" if r["first"][3] < 0 else "+"))
    lines.append("C19 I8 the stick: %s" % (", ".join(stick) or "no axis moved past half its range"))
    return lines


def ask_probe(h):
    """Between prompts: whether the probe still holds, from the DS+. Presses that come meanwhile are logged and
    dropped (they belong to no prompt)."""
    h.sess.send("check")
    while True:
        kind, v = h.next(20)
        if kind == "dev" and v.get("k") == "C":
            return v.get("probe") or {}
        if kind == "key" and v is None:
            raise KeyboardInterrupt
        if kind == "eof":
            raise Abort("FAILED: " + h.ended())
        if kind == "timeout":
            raise Abort("FAILED: the DS+ didn't answer in 20 s")


def drop_events(h):
    """Forgets the presses that came while the owner was at the menu, starting the probe again (each is logged)."""
    items = list(h.pending)
    while True:
        try:
            items.append(h.q.get_nowait())
        except queue.Empty:
            break
    keep = []
    for kind, v in items:
        if kind == "dev" and v.get("k") == "E":
            h.log("dropped (at the menu, between prompts): " + json.dumps(v, sort_keys=True))
        else:
            keep.append((kind, v))
    h.pending = collections.deque(keep)


def hands_buttons(h):
    h.start(BUTTONS)
    st = h.state()
    need_probe(h, st, PROBE_NEED["buttons"])
    h.say("C19 devices read: %s; not read: %s; %s" % (
        ", ".join("%s %s" % (e, n) for e, n in st.get("devices") or []) or "none",
        ", ".join("%s %s" % (e, n) for e, n in st.get("skipped") or []) or "none", menu_words(st)))
    if st.get("menu"):
        if h.key("The menu (%s) is running, so each press would also move it. Type y and Enter to go on "
                 "anyway, or Enter to stop here." % ", ".join(p["comm"] for p in st["menu"])).strip().lower() != "y":
            raise Abort("Stopped: the menu was running.", 2)
    h.go("Press Enter here to start. Then press each button I name on the DS+, once. Never Power while the DS+ is "
         "awake: it puts it to sleep.")
    devs = {}
    h.ready(devs)
    for ev, d in sorted(devs.items()):
        if d.get("axes"):
            h.log("%s axes: %s" % (dev_label(devs, ev), ", ".join("%s %d..%d rest %d" % (
                abs_name(int(c)), a["min"], a["max"], a["value"]) for c, a in sorted(d["axes"].items(),
                                                                                     key=lambda x: int(x[0])))))
    recs, stopped = [], None
    for i, (label, words, fact) in enumerate(BUTTON_PROMPTS, 1):
        # Before each prompt: if the probe has ended (its time limit, or a key that ends apps), the menu is back and
        # would act on every press from here, so the owner starts it again first, or stops.
        p = ask_probe(h)
        if not p.get("alive"):
            h.say("C19 C16 before '%s': the probe %s, so the menu is back and would act on the presses" % (
                label, probe_now(p).replace("ENDED", "ended", 1)))
            t = h.key("Start it again: on the DS+, %s. Then press Enter here to go on, or type s and Enter to stop "
                      "here." % APPS_PATH)
            p = ask_probe(h) if t.strip().lower() != "s" else {}
            drop_events(h)
            if not p.get("alive"):
                h.say("C19 stopped before '%s': %s" % (label, "you stopped it" if t.strip().lower() == "s" else
                                                        "the probe isn't holding again"))
                stopped = i
                break
            h.tell("The probe holds again (pid %s)." % p.get("pid"))
        h.drain_keys()
        h.tell("[%d/%d] Press %s. (%d s; Enter if there is no such button)" % (i, len(BUTTON_PROMPTS), words,
                                                                               BUTTON_SECS))
        evs, how = collect_press(h, devs)
        line, rec = button_answer(label, evs, devs, how)
        h.say("C19 %s %s" % (fact, line))
        recs.append(rec)
    res = h.finish() or {}
    for line in button_verdicts(recs):
        h.say(line)
    if stopped:
        h.say("C19 not asked: %s" % ", ".join(p[0] for p in BUTTON_PROMPTS[stopped - 1:]))
    p = res.get("probe") or {}
    # Only the keys pressed are named: a skipped or never-asked one says nothing about I17.
    pressed = [x["label"] for x in recs if x["label"] in ("Menu", "Return") and x["first"]]
    state = "not known (no answer at the end)" if not res else probe_now(p) + (
        # no stop line of its own: something ended it, likely one of those keys
        " (hands signals tells which key does that)" if pressed and not p.get("alive") and not p.get("stop") else "")
    if pressed:
        h.say("C19 C16 the probe after %s: %s" % (" and ".join(pressed), state))
    else:
        h.say("C19 C16 the probe at the end: %s (Menu and Return not pressed: nothing about I17)" % state)


# s: under protocol B or single touch a contact down for less is one of I13's ghosts (two frames at 100 Hz, as A's
# rule of two frames).
TOUCH_MIN_S = 0.02


class Touches:
    """Contacts from a touch panel's events, taken a frame (up to SYN_REPORT) at a time:

    - protocol B (slots): ABS_MT_SLOT picks a slot; ABS_MT_TRACKING_ID starts a contact there, or ends it (-1); a
      slot's values persist, so a new contact keeps the slot's last position until it moves;
    - protocol A (SYN_MT_REPORT, no slots): every frame lists every contact down, each ended by SYN_MT_REPORT, and
      a frame listing none (BTN_TOUCH 0, or an empty report) lifts them all. The kernel doesn't drop repeated MT
      values without slots, so ABS_MT_TRACKING_ID comes again in each frame (as Rockchip's gt9xx sends with
      GTP_ICS_SLOT_REPORT 0; which protocol the stock driver uses is what C24 finds out, I12): a contact is
      matched to the last frame's by that id, or by order;
    - single touch (ABS_X/Y and BTN_TOUCH alone).

    Which one is decided per frame, after its SYN_REPORT, so a BTN_TOUCH seen before the frame's MT values can't
    start a contact of the wrong kind.

    A short contact (I13's ghosts) is judged by frames under A, where every frame arrives, and by time under B and
    single touch: there the input core drops a value that didn't change and a frame left with nothing but its
    SYN_REPORT, so a stylus held still sends one frame between down and up (real())."""

    def __init__(self):
        self.mode = None  # "A", "B" or "single", from the first frame that shows it
        self.frame = []
        self.slot = 0
        self.slots, self.pos = {}, {}
        self.a = []  # protocol A: the contacts of the last frame, in its order
        self.single = None
        self.xy = [None, None]
        self.contacts = []
        self.seen = set()
        self.last_t = None  # the last event's time: the end of a contact still down at close()

    @staticmethod
    def _new(t, cid=None):
        return {"start": t, "frames": 0, "first": None, "last": None, "end": None, "id": cid}

    def _end(self, c, t):
        c["end"] = t
        self.contacts.append(c)
        return c

    def feed(self, e):
        """One event (the dict the DS+ sent); returns the contacts its frame ended (at SYN_REPORT)."""
        y, c, v, t = e["y"], e["c"], e["v"], e["t"]
        self.last_t = t
        if y == 0 and c == 0:
            return self._frame(t)
        self.seen.add({(3, 47): "slot", (3, 57): "tracking", (3, 53): "mt_xy", (3, 54): "mt_xy", (3, 0): "xy",
                       (3, 1): "xy", (1, 330): "btn_touch", (0, 2): "mt_report"}.get((y, c), "other"))
        self.frame.append((y, c, v))
        return []

    def _frame(self, t):
        evs, self.frame = self.frame, []
        if self.mode is None:
            if any(y == 0 and c == 2 for y, c, v in evs):
                self.mode = "A"
            elif any(y == 3 and c in (47, 57) for y, c, v in evs):
                self.mode = "B"
            elif any((y == 3 and c in (0, 1)) or (y == 1 and c == 330) for y, c, v in evs):
                self.mode = "single"
        return {"A": self._frame_a, "B": self._frame_b, "single": self._frame_single}.get(
            self.mode, lambda evs, t: [])(evs, t)

    def _frame_a(self, evs, t):
        groups, cur, lifted = [], {}, False
        for y, c, v in evs:
            if y == 0 and c == 2:
                if cur:  # an empty report is no contact
                    groups.append(cur)
                cur = {}
            elif y == 3 and c in (53, 54, 57):
                cur[c] = v
            elif y == 1 and c == 330 and v == 0:
                lifted = True
        if lifted or not groups:
            groups = []
        before, prev, now, ended = list(self.a), list(self.a), [], []  # prev: the last frame's, not matched yet
        ids = all(57 in g for g in groups) and all(x["id"] is not None for x in before)
        for i, g in enumerate(groups):
            if ids:
                old = next((x for x in prev if x["id"] == g[57]), None)
            else:
                old = before[i] if i < len(before) else None
            if old is not None:
                prev.remove(old)
            x = old or self._new(t, g.get(57))
            last = x["last"] or (None, None)
            self._step(x, [g.get(53, last[0]), g.get(54, last[1])])
            now.append(x)
        for x in prev:
            ended.append(self._end(x, t))
        self.a = now
        return ended

    def _frame_b(self, evs, t):
        ended = []
        for y, c, v in evs:
            if y == 3 and c == 47:
                self.slot = v
            elif y == 3 and c == 57:
                cur = self.slots.get(self.slot)
                if v < 0:
                    if cur:
                        ended.append(self._end(cur, t))
                    self.slots[self.slot] = None
                elif not cur or cur["id"] != v:  # the same id again is the same contact
                    if cur:
                        ended.append(self._end(cur, t))
                    self.slots[self.slot] = self._new(t, v)
            elif y == 3 and c in (53, 54):
                self.pos.setdefault(self.slot, [None, None])[c - 53] = v
        for sl, cur in self.slots.items():
            if cur:
                self._step(cur, self.pos.get(sl))
        return ended

    def _frame_single(self, evs, t):
        ended = []
        for y, c, v in evs:
            if y == 3 and c in (0, 1):
                self.xy[c] = v
            elif y == 1 and c == 330:
                if v == 1 and not self.single:
                    self.single = self._new(t)
                elif v == 0 and self.single:  # the lift's frame isn't one of the contact's, as in A and B
                    ended.append(self._end(self.single, t))
                    self.single = None
        if self.single:
            self._step(self.single, self.xy)
        return ended

    @staticmethod
    def _step(cur, pos):
        cur["frames"] += 1
        if pos and None not in pos:
            cur["last"] = tuple(pos)
            if cur["first"] is None:
                cur["first"] = tuple(pos)

    def close(self):
        """Contacts still down at the end are counted too (a frame cut short is dropped)."""
        for s, cur in list(self.slots.items()):
            if cur:
                self._end(cur, None)
                self.slots[s] = None
        for x in self.a:
            self._end(x, None)
        self.a = []
        if self.single:
            self._end(self.single, None)
            self.single = None
        return self.contacts

    def duration(self, c):
        """How long a contact was down, by the DS+'s event times (s): from its first frame to the frame that lifted
        it, or to the last event for one still down at the end."""
        end = c["end"] if c["end"] is not None else self.last_t
        return max(0.0, end - c["start"]) if end is not None and c["start"] is not None else 0.0

    def real(self, c):
        """A real contact, not one of I13's ghosts: two frames down under A, TOUCH_MIN_S under B and single touch."""
        if self.mode == "A":
            return c["frames"] >= 2
        return self.duration(c) >= TOUCH_MIN_S

    def rule(self):
        return "two frames" if self.mode == "A" else "%d ms" % round(TOUCH_MIN_S * 1000)

    def protocol(self, axes):
        caps = "ABS_MT_SLOT in its capabilities" if "47" in axes else "no ABS_MT_SLOT in its capabilities"
        if self.mode == "B":
            return "B (slots and tracking IDs; %s)" % caps
        if self.mode == "A":
            return "A (SYN_MT_REPORT frames%s; %s)" % (", tracking IDs in each" if "tracking" in self.seen else "",
                                                       caps)
        if self.mode == "single":
            return "single touch (ABS_X/Y and BTN_TOUCH; %s)" % caps
        return "not seen (no contact came; %s)" % caps


# The order the owner taps the bottom panel's corners (C24, I12; the owner's answer, 30 Nov 2026): along the top
# edge, then down the right one. Each move then runs along one of the screen's axes: the first shows which raw axis
# runs along the screen's x and which way, the second the same for y. That settles all eight ways the panel can lie
# (MAPPINGS), which two taps on one diagonal couldn't: a swap leaves both where they were, and a flip and a quarter
# turn put them at the same pair of corners.
CORNERS = ("top-left", "top-right", "bottom-right")
# Shares of an axis's range: a move along an edge changes one raw axis by MOVE_MIN or more and the other by
# MOVE_CROSS at most; a tap lands within NEAR_CORNER of its corner. A tap within SAME_PLACE of the corner before it,
# on both axes, is that corner tapped again, as when a tap seemed not to register: as wide as NEAR_CORNER, as two
# taps both at one corner by that test are one corner, and the next corner is MOVE_MIN away on one axis at least.
# For SAME_PLACE alone each range counts as PANEL_SPAN (I12's 1024) at most, so ranges far larger than what the
# panel reports (mainline goodix falls back to 4096) don't make the next corner the same place again.
MOVE_MIN, MOVE_CROSS, NEAR_CORNER, SAME_PLACE, PANEL_SPAN = 0.5, 0.25, 0.25, 0.25, 1024
# A move under MOVE_MIN still runs along an edge when one raw axis moved LEAD times the other or more: the taps
# then cover only part of the ranges, which may be larger than what the panel reports (said with the reading).
LEAD = 3
# (the raw axis along the screen's x, 0 for raw x or 1 for raw y; its sign; the raw axis along y; its sign) -> its
# name. A sign of -1 is a flipped axis: the screen's coordinate grows as the raw one shrinks, so it counts down from
# that raw axis's max (max - raw, not raw - min), scaled from the axis's own range (min..max) to the screen's 1024 or
# 768 (research C24). The quarter turns name how the panel's own axes lie against the screen's (x to the right, y
# down), as you look at it.
MAPPINGS = {
    (0, 1, 1, 1): "unrotated, as expected",
    (0, -1, 1, 1): "X flipped (mirrored left to right)",
    (0, 1, 1, -1): "Y flipped (mirrored top to bottom)",
    (0, -1, 1, -1): "turned 180 degrees (X and Y both flipped)",
    (1, 1, 0, 1): "X and Y swapped (mirrored across the top-left to bottom-right diagonal)",
    (1, -1, 0, -1): "X and Y swapped and both flipped (mirrored across the other diagonal)",
    (1, 1, 0, -1): "a quarter turn (the panel's axes turned anticlockwise from the screen's)",
    (1, -1, 0, 1): "a quarter turn (the panel's axes turned clockwise from the screen's)",
}
RAW = ("raw x", "raw y")


def touch_ranges(axes):
    """The raw ranges, x then y, each (min, max): ABS_MT_POSITION_X/Y, else ABS_X/Y, else I12's 1024x768."""
    xr, yr = axes.get("53") or axes.get("0"), axes.get("54") or axes.get("1")
    return ((xr["min"], xr["max"]) if xr else (0, 1024)), ((yr["min"], yr["max"]) if yr else (0, 768))


def ranges_read(axes):
    """Whether EVIOCGABS gave both ranges (else touch_ranges falls back to I12's 1024x768)."""
    return bool((axes.get("53") or axes.get("0")) and (axes.get("54") or axes.get("1")))


def ranges_words(axes):
    """The ranges as the corner lines name them: 1024x768 from 0, else min..max on each axis; I12's when none came."""
    if not ranges_read(axes):
        return "I12's 1024x768, none read"
    (x0, x1), (y0, y1) = touch_ranges(axes)
    return "%dx%d" % (x1, y1) if x0 == y0 == 0 else "%d..%d x %d..%d" % (x0, x1, y0, y1)


def _share(p, rng):
    """A raw position as shares of its ranges (0 at min, 1 at max; outside them below 0 or above 1)."""
    return tuple((v - lo) / float(hi - lo or 1) for v, (lo, hi) in zip(p, rng))


def _same_place(p, q, rng):
    """Whether raw p is within SAME_PLACE of raw q on both axes, each range taken as PANEL_SPAN at most."""
    return all(abs(a - b) <= SAME_PLACE * min(hi - lo or 1, PANEL_SPAN) for a, b, (lo, hi) in zip(p, q, rng))


def tap_roles(contacts, axes, real=None):
    """What each contact counts as, in the order they ended: the index in CORNERS of the corner it is, "again" (the
    corner before it tapped again: within SAME_PLACE of it, as wide as NEAR_CORNER), "ghost" (one of I13's short
    contacts, by real(); by default under two frames), "nowhere" (no position came), or "extra" (after the three
    corners)."""
    rng = touch_ranges(axes)
    roles, last = [], None
    for c in contacts:
        if not (real(c) if real else c["frames"] >= 2):
            roles.append("ghost")
        elif not c["first"]:
            roles.append("nowhere")
        elif last is not None and _same_place(c["first"], last, rng):
            roles.append("again")
        elif sum(isinstance(r, int) for r in roles) >= len(CORNERS):
            roles.append("extra")
        else:
            roles.append(sum(isinstance(r, int) for r in roles))
            last = c["first"]
    return roles


def role_words(roles, i, rule):
    """The live words for contact i, as it ends (hands touch's contact lines). They name each tap by its place in
    the order, so a tap at another corner shows here: the reading can't tell (corner_words)."""
    r = roles[i]
    if r == "ghost":
        return "under %s: one of I13's short contacts, not a tap" % rule
    if r == "nowhere":
        return "no position came: not counted"
    if r == "extra":
        return "after the three corners: not used"
    if r == "again":
        n = [x for x in roles[:i] if isinstance(x, int)][-1]
        return "the same place again: still the %s tap" % CORNERS[n]
    if r + 1 < len(CORNERS):
        return "the %s tap; next, %s" % (CORNERS[r], CORNERS[r + 1].upper())
    return "the %s tap: that's all three (Enter here ends it sooner)" % CORNERS[r]


def _along(a, b):
    """The raw axis a move from a to b (in shares) runs along and its sign, (0 or 1, 1 or -1), and whether it was
    short (under MOVE_MIN, one axis leading LEAD to 1); or None, with how far each axis moved."""
    d = (b[0] - a[0], b[1] - a[1])
    i = 0 if abs(d[0]) >= abs(d[1]) else 1
    lead, cross = abs(d[i]), abs(d[1 - i])
    way = (i, 1 if d[i] > 0 else -1)
    if lead >= MOVE_MIN and cross <= MOVE_CROSS:
        return way, False, ""
    if lead < MOVE_MIN and lead >= LEAD * cross:
        return way, True, ""
    return None, False, "raw x moved %d%% of its range and raw y %d%%" % (round(abs(d[0]) * 100),
                                                                          round(abs(d[1]) * 100))


def corner_words(contacts, axes, real=None, rule="two frames"):
    """The corners line and the panel line of C24 I12: (the three corner taps, the way the panel lies that they
    settle), the second None when fewer than three were tapped. The taps are tap_roles' corners: top-left,
    top-right, bottom-right, in that order. The panel is one of MAPPINGS: which raw axis runs along the screen's x
    and which along its y, and whether each is flipped. Also says when the taps weren't near their corners, cover
    only part of the ranges, fall outside them, or when the ranges' shape doesn't fit (the panel is 1024x768
    landscape, D3, so portrait ranges come with a swap).

    Its limit: taps in another order that still runs along two edges read as another of the eight, as a mirrored
    order on one panel is the right order on a mirrored panel. The four that go down or up an edge first read as a
    swap or a quarter turn, which landscape ranges flag; the three that go along the top or bottom edge from another
    corner (top-right first, or along the bottom) read as a flip or turned 180 degrees, and nothing here can flag
    them. The live lines (role_words) are the owner's check: each names a tap by its place in the order."""
    rng = touch_ranges(axes)
    (x0, x1), (y0, y1) = rng
    read, size = ranges_read(axes), ranges_words(axes)
    roles = tap_roles(contacts, axes, real)
    pts = [c["first"] for c, r in zip(contacts, roles) if isinstance(r, int)]
    extra = [c["first"] for c, r in zip(contacts, roles) if r == "extra"]
    need = "three are needed: %s, in that order" % ", ".join(CORNERS)
    if not pts:
        return "no tap with a position that lasted %s: the corners weren't measured (%s)" % (rule, need), None
    if len(pts) < len(CORNERS):
        return ("only %d place%s tapped (taps that lasted %s; the same place again counts once), at %s: the corners "
                "weren't measured (%s)" % (len(pts), "" if len(pts) == 1 else "s", rule,
                                           " ".join("(%d,%d)" % p for p in pts), need)), None
    taps = "%s of %s" % (", ".join("%s (%d,%d)" % (n, p[0], p[1]) for n, p in zip(CORNERS, pts)), size)
    if any(not (lo <= v <= hi) for p in pts for v, (lo, hi) in zip(p, rng)):
        taps += ("; some taps fall outside the ranges EVIOCGABS gave: those ranges may not be this panel's" if read
                 else "; some taps fall outside I12's 1024x768 (no ranges were read)")
    if extra:
        taps += "; %d more tap%s after them not used, %s (%d,%d)" % (
            len(extra), "" if len(extra) == 1 else "s", "at" if len(extra) == 1 else "the first at", extra[0][0],
            extra[0][1])
    sh = [_share(p, rng) for p in pts]
    sx, short_x, why_x = _along(sh[0], sh[1])
    sy, short_y, why_y = _along(sh[1], sh[2])
    portrait = (x1 - x0) < (y1 - y0)
    if sx is None or sy is None or sx[0] == sy[0]:
        if sx is None:
            panel = ("unclear: from the top-left tap to the top-right one, %s (along an edge, only one of them "
                     "should move)" % why_x)
        elif sy is None:
            panel = ("unclear: from the top-right tap to the bottom-right one, %s (along an edge, only one of them "
                     "should move)" % why_y)
        else:
            panel = "unclear: both moves ran along %s (the two edges must differ)" % RAW[sx[0]]
        panel += ": were they tapped %s, in that order? Look at the numbers" % ", ".join(CORNERS)
        if portrait:
            panel += "; the controller's ranges are portrait (%s): X and Y are likely swapped" % size
        return taps, panel
    panel = "%s: screen x from %s%s, screen y from %s%s" % (
        MAPPINGS[sx + sy], RAW[sx[0]], " flipped" if sx[1] < 0 else "", RAW[sy[0]], " flipped" if sy[1] < 0 else "")
    if short_x or short_y:  # the axes a short move ran along: each spans under MOVE_MIN of its range
        spans = ["%d%% of %s's range" % (round(abs(sh[b][m[0]] - sh[a][m[0]]) * 100), RAW[m[0]])
                 for (a, b), m, short in (((0, 1), sx, short_x), ((1, 2), sy, short_y)) if short]
        panel += ("; but the moves along the edges cover only %s: %s may be larger than what the panel reports, or "
                  "the taps weren't near the corners (look at the numbers)" % (
                      " and ".join(spans), "the ranges EVIOCGABS gave" if read else
                      "I12's 1024x768 (no ranges were read)"))
    else:
        def on_screen(s, m):
            return s[m[0]] if m[1] > 0 else 1 - s[m[0]]

        if any(abs(on_screen(s, sx) - e[0]) > NEAR_CORNER or abs(on_screen(s, sy) - e[1]) > NEAR_CORNER
               for s, e in zip(sh, ((0, 0), (1, 0), (1, 1)))):
            panel += "; but the taps weren't all near those corners: look at the numbers"
    swapped = sx[0] == 1
    if portrait and swapped:
        panel += "; its ranges are portrait (%s), as a swap makes them" % size
    elif portrait:
        panel += "; yet its ranges are portrait (%s): look at the numbers" % size
    elif swapped and (x1 - x0) > (y1 - y0):
        panel += ("; yet its ranges are landscape (%s): look at the numbers (taps that went down or up an edge "
                  "first, such as top-left, bottom-left, bottom-right, read as a swap or a quarter turn)" % size)
    return taps, panel


TPCTRL_PATH = "/sys/class/anbernic_misc/tpctrl"
TPCTRL_SAVED = rl.WORK + "/touch-tpctrl.txt"


def restore_command(saved):
    return "ssh root@<address> 'echo %s > %s'" % (saved, TPCTRL_PATH)


def touch_after(h):
    """Whatever happened, the owner learns whether tpctrl is back, and how to put it back if not: once go was sent,
    the DS+ may have written 0 even if its word on that never crossed the link."""
    saved = h.tp.get("saved")
    res = h.last_result
    if saved is None:
        if not h.went or (res is not None and "saved" not in res):
            return  # never started, or the DS+'s result says it wrote nothing
        before = h.tp.get("before")
        h.say("C24 I14 tpctrl: the DS+ never said whether it wrote it (the link, or its program, ended first). Look: "
              "ssh root@<address> cat %s. If it reads 0, put it back: ssh root@<address> 'cat %s > %s' (the value "
              "saved before the step%s); if that file isn't there, the step never wrote tpctrl, or put it back "
              "itself." % (
                  TPCTRL_PATH, TPCTRL_SAVED, TPCTRL_PATH, ", %s" % before if before else ""))
        return
    if h.tp.get("ok") is True or (h.tp.get("restored") == saved and h.tp.get("reads") == saved):
        h.say("C24 I14 tpctrl: was %s, 0 for the step, put back to %s and reads %s: ok" % (saved, saved, saved))
        return
    h.say("C24 I14 tpctrl was %s and may NOT be back (the DS+ didn't confirm it). To put it back: %s (it is also "
          "in %s there). The menu sets it itself when it next starts an app, and a restart resets it." % (
              saved, restore_command(saved), TPCTRL_SAVED))


TOUCH_SECS = 15


def hands_touch(h):
    h.start(TOUCH, ["--secs", str(TOUCH_SECS)])
    st = h.state()
    need_probe(h, st, PROBE_NEED["touch"])
    if not st.get("touch"):
        raise Abort("C24 no touch device (a name with gt9 or goodix) in /sys/class/input: nothing written")
    m = st.get("misc") or {}
    h.tp["before"] = m.get("tpctrl")
    sub = st.get("subscreen") or []
    h.say("C24 touch device %s %s; now tpctrl %s, lcdswap %s, lcdoff %s; %s; the menu's lower-screen helper "
          "(subscreen.dge) running: %s" % (
              st["touch"][0][0], st["touch"][0][1], q(m.get("tpctrl")), q(m.get("lcdswap")), q(m.get("lcdoff")),
              menu_words(st), ", ".join("pid %d" % x["pid"] for x in sub) or "no"))
    h.after = touch_after
    if sub:
        h.tell("The bottom screen shows the menu's helper (subscreen.dge), and with touch on a tap may reach what it "
               "draws in those corners too: if a tap opens or changes anything, say so at the end.")
    h.go("Have the stylus ready. Press Enter here to start: tpctrl goes to 0 (touch on) for %d s, then back." %
         TOUCH_SECS)
    tc, dev, res = Touches(), {}, None
    while True:
        kind, v = h.next(TOUCH_SECS + 60)
        if kind == "dev":
            k = v.get("k")
            if k == "D":
                dev = v
            elif k == "R":
                h.tell("Now, with the stylus, tap the bottom panel's three corners, once each, in this order: "
                       "TOP-LEFT, then TOP-RIGHT, then BOTTOM-RIGHT (along the top edge, then down the right one). "
                       "Each tap shows here as it comes, with the corner it counts as: if one names a corner you "
                       "didn't tap, press Enter and run the step again. (%d s; Enter ends it sooner)" % TOUCH_SECS)
            elif k == "E":
                ended = tc.feed(v)
                roles = tap_roles(tc.contacts, dev.get("axes") or {}, tc.real) if ended else []
                for c in ended:
                    i = next(j for j, x in enumerate(tc.contacts) if x is c)
                    h.tell("  contact %d: down at %s, %d frame%s, %d ms: %s" % (
                        i + 1, "(%d,%d)" % c["first"] if c["first"] else "?", c["frames"],
                        "" if c["frames"] == 1 else "s", round(tc.duration(c) * 1000),
                        role_words(roles, i, tc.rule())))
        elif kind == "key":
            if v is None:
                raise KeyboardInterrupt
            h.sess.send("stop")
        elif kind == "result":
            res = v or {}
            break
        elif kind in ("eof", "timeout"):
            break
    h.sess.close(10)
    h.done = True  # its end is no failure now: the questions below still wait for the owner
    if res is not None and res.get("leftover"):  # an earlier run's saved tpctrl: nothing was written or measured
        raise Abort("C24 not started: %s." % res["why"], 2)
    if res is None:
        h.say("C24 FAILED: %s" % h.ended())
    elif not res.get("ok") and res.get("why"):
        h.say("C24 the DS+ program stopped: %s" % res["why"])
    axes = dev.get("axes") or (res or {}).get("axes") or {}
    h.say("C24 I12 ranges (EVIOCGABS): %s" % (", ".join(
        "%s %d..%d" % (abs_name(int(c)), a["min"], a["max"]) for c, a in sorted(axes.items(), key=lambda x: int(x[0])))
        or "none read"))
    contacts = tc.close()
    h.say("C24 I12 protocol: %s; %d contact%s" % (tc.protocol(axes), len(contacts), "" if len(contacts) == 1 else
                                                  "s"))
    taps, panel = corner_words(contacts, axes, tc.real, tc.rule())
    h.say("C24 I12 corners: %s" % taps)
    if panel:  # its own line, so the reading DS-1 needs starts one
        h.say("C24 I12 the panel: %s" % panel)
    ghosts = [c for c in contacts if not tc.real(c)]
    h.say("C24 I13 short contacts (down for under %s%s): %s" % (
        tc.rule(), "" if tc.mode == "A" else "; not A, so judged by time: the kernel passes on only frames that "
        "change, and a stylus held still sends one", "none" if not ghosts else "%d, at %s" % (len(ghosts), " ".join(
            "%s %d ms" % ("(%d,%d)" % c["first"] if c["first"] else "(no position)", round(tc.duration(c) * 1000))
            for c in ghosts))))
    if res is not None and "probe" in res:
        h.say("C24 C16 the probe after the taps: %s" % probe_now(res.get("probe") or {}))
    seen = h.key("Did a tap open or change anything on either screen? Type what, or just Enter for nothing.").strip()
    h.say("C24 L4 I14 you saw: %s" % seen if seen else "C24 L4 I14 you saw nothing open or change on the screens")


def hold_note(c):
    lines = [l for l in c.get("hold") or [] if not l.startswith(("start ",))]
    return "; its log: %s" % " | ".join(lines[-3:]) if lines else ""


# Never Power while the DS+ is awake: it sleeps it, and the lid step measures what a sleep does to an app (C16's power
# press, I19). It is pressed briefly only to wake a DS+ still asleep after the lid, as the last resort (rl.WAKE; the
# owner's answer, 30 Nov 2026).
SIGNAL_ACTIONS = (("Menu", "Menu (the RG button) once"), ("Return", "Return once"),
                  ("Menu+Start", "Menu and Start together, once"))
# C16's last part, optional: Auto Lock, which is set at the menu, so before the probe started. Skipping is the
# default (Enter alone, as at the prompts before it): only a time, then y, measures it. The step asks the time Auto
# Lock is set to, and an idle shorter than that is not measured (the owner's answer, 30 Nov 2026). The menu's
# choices aren't known (H13 only names the setting), so the owner types it: a number and a unit (AUTOLOCK_RX). The
# idle prompt gives no wake words: waking the DS+ then (the lid is itself a sleep, Power sleeps an awake one) would
# be measured as Auto Lock's doing. The step asks the DS+ after y, and only a DS+ that doesn't answer gets them.
AUTOLOCK_HOW = "a number and a unit, s for seconds or m for minutes (such as 30s, 1m or 2 min)"
AUTOLOCK_ASK = ("Optional, C16's last part: Auto Lock, only if you set it in Settings before the probe started. What "
                "is it set to? Type the time, %s, and Enter. Just Enter skips it (if Auto Lock wasn't set, or is "
                "off)." % AUTOLOCK_HOW)
AUTOLOCK_AGAIN = "I can't read '%%s' as a time. Type %s, and Enter; or just Enter to skip it." % AUTOLOCK_HOW
AUTOLOCK_IDLE = ("Now leave the DS+ untouched for more than %s: until this PC's clock shows %s, or later. It may lock "
                 "or sleep, and its screens may go dark: don't touch it, not even to wake it. Then type y and Enter "
                 "here: I ask the DS+ then, and if it doesn't answer I say how to wake it. Just Enter skips it.")
AUTOLOCK_RX = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(s|secs?|seconds?|m|mins?|minutes?)\.?\s*$", re.I)
AUTOLOCK_MARGIN = 30  # s the probe needs past the idle's end, for the owner's y and the check after it
AUTOLOCK_BACK = ("Set Auto Lock back in Settings once the menu is back (step 3a.6's release, or a fresh start of the "
                 "probe before step 3a.5).")
AUTOLOCK_BACK_IF = "If you set Auto Lock for this round: " + AUTOLOCK_BACK[0].lower() + AUTOLOCK_BACK[1:]


def ignored_note(p):
    """A signal the probe was started with ignored can't be trapped by its shell (QUIT is bash's own), so "none"
    doesn't mean the menu didn't send it; meshflash, a Go program, would get it (signal.Notify)."""
    ign = [n for n in p.get("ignored") or [] if n in ("HUP", "INT", "TERM")]
    if not ign:
        return ""
    return ("; %s can't show here: ignored when the probe started, so its trap can't catch %s (meshflash, a Go "
            "program, would get %s)" % ("/".join(ign), "it" if len(ign) == 1 else "them",
                                        "it" if len(ign) == 1 else "them"))


def hands_signals(h):
    h.start(SIGNALS)
    st = h.state()
    need_probe(h, st, PROBE_NEED["signals"])
    base = len((st.get("probe") or {}).get("signals") or [])
    h.say("C16 before: probe pid %s holding; %d signal line%s so far; %s%s" % (
        st["probe"].get("pid"), base, "" if base == 1 else "s", menu_words(st), ignored_note(st["probe"])))
    h.go("Press Enter here to start.")
    pid = st["probe"].get("pid")
    for label, words in SIGNAL_ACTIONS:
        h.key("On the DS+, press %s. Wait a second or two, then press Enter here." % words)
        c = ask_check(h, label)
        p = c.get("probe") or {}
        sig = p.get("signals") or []
        new = sig[base:]
        base = len(sig)
        h.say("C16 I17 %s: the probe %s; new signals: %s%s; %s%s" % (
            label, "is still running" if p.get("alive") and p.get("pid") == pid else "ENDED",
            ", ".join(new) or "none", ignored_note(p), menu_words(c), hold_note(c)))
        if not (p.get("alive") and p.get("pid") == pid) and label != SIGNAL_ACTIONS[-1][0]:
            t = h.key("For the next one it must be running again: on the DS+, %s, then press Enter here (or type s "
                      "and Enter to stop here)." % APPS_PATH)
            if t.strip().lower() == "s":
                break
            c = ask_check(h, "restart")
            pid = (c.get("probe") or {}).get("pid")
            base = len((c.get("probe") or {}).get("signals") or [])
            if not (c.get("probe") or {}).get("alive"):
                h.say("C16 the probe isn't running again: stopped here")
                break
    else:
        autolock(h)
    h.say("C16 I19 Power: not asked for (it sleeps the DS+; hands lid measures what a sleep does to an app)")
    if h.sess.p.poll() is None:  # after a dropped link there is nothing left to tell
        h.finish()


def autolock_secs(text):
    """Auto Lock's time as the owner typed it (a number and a unit: 30s, 1m, 2 min, 1.5 minutes), in whole seconds,
    rounded up, so a time the idle fell short of never reads as the idle's; None when it isn't one (no unit, no
    number, or under a second)."""
    m = AUTOLOCK_RX.match(text or "")
    if not m:
        return None
    # round() first: 4.1 min is 246 s, not the float's 245.99999999999997
    secs = round(float(m.group(1).replace(",", ".")) * (60 if m.group(2).lower().startswith("m") else 1), 6)
    return int(math.ceil(secs)) if secs >= 1 else None


def span_words(secs):
    """90 -> '1 min 30 s', in whole seconds (an idle is cut down to them, so it never reads as long as a time it
    fell short of)."""
    m, s = divmod(int(secs), 60)
    return ("%d min" % m + (" %d s" % s if s else "")) if m else "%d s" % s


def idle_end(now, secs):
    """When the idle prompt says the owner may type y: past Auto Lock's time, rounded up to a whole minute, as a
    panel clock shows only hours and minutes."""
    return int(math.ceil((now + secs + 1) / 60.0)) * 60


def link_dropped(e):
    """Whether an Abort from Hands.key is the session's end (the link, or the DS+ asleep), not its own time limit."""
    return str(e).startswith("FAILED:")


def autolock_dropped(h, e, when, set_to=None):
    """The round's line when the link dropped, wherever it did, with how to wake the DS+ and look afterwards."""
    h.say("C16 Auto Lock: the link dropped %s (%sthe DS+ may have slept: %s). To wake it: %s Then run make "
          "device-check-rgds RGDS=root@<address>: its C16 line shows whether the probe lived and what it got." % (
              when, "Auto Lock set to %s; " % set_to if set_to else "", str(e).replace("FAILED: ", "")[:120],
              rl.WAKE))
    h.tell(AUTOLOCK_BACK if set_to else AUTOLOCK_BACK_IF)


def autolock(h):
    """The optional idle round: does Auto Lock signal, end or sleep an Apps program? The owner says what Auto Lock is
    set to, then leaves the DS+ untouched for longer, by this PC's clock (h.clock), from the prompt to their y: an
    idle shorter than Auto Lock's time is not measured (the owner's answer, 30 Nov 2026). The link may drop if it
    sleeps the DS+, at a prompt or at the check after y: then the round's line says so, and the check's C16 line
    says, once the DS+ is awake, whether the probe lived."""
    c = ask_check(h, "before idle")
    p = c.get("probe") or {}
    if not p.get("alive"):
        h.say("C16 Auto Lock: not measured (the probe isn't running)")
        return
    pid, base, left = p.get("pid"), len(p.get("signals") or []), p.get("left")
    try:
        answer = h.key(AUTOLOCK_ASK).strip()
        secs = autolock_secs(answer)
        while answer and secs is None:
            answer = h.key(AUTOLOCK_AGAIN % answer).strip()
            secs = autolock_secs(answer)
    except Abort as e:
        if not link_dropped(e):
            raise
        autolock_dropped(h, e, "before the idle started")
        return
    if not answer:
        h.say("C16 Auto Lock: skipped (not measured)")
        return
    set_to = span_words(secs)
    now = h.wall()
    end = idle_end(now, secs)
    if left is not None and end - now + AUTOLOCK_MARGIN > left:  # the probe would end by itself first
        h.say("C16 Auto Lock: not measured (set to %s, and the probe has %s left: it would end by itself before the "
              "idle does)" % (set_to, mins(max(0, left))))
        h.tell(AUTOLOCK_BACK)
        return
    t0 = h.clock()
    try:
        typed = h.key(AUTOLOCK_IDLE % (set_to, time.strftime("%H:%M", time.localtime(end))))
    except Abort as e:
        if not link_dropped(e):
            raise
        autolock_dropped(h, e, "during the idle, %s into it" % span_words(h.clock() - t0), set_to)
        return
    if typed.strip().lower() != "y":
        h.say("C16 Auto Lock: skipped (not measured; set to %s)" % set_to)
        h.tell(AUTOLOCK_BACK)
        return
    idle = h.clock() - t0  # by this PC's clock: how long the DS+ was left untouched
    if idle < secs:
        h.say("C16 Auto Lock: not measured, too short: the DS+ was left untouched %s by this PC's clock, and Auto "
              "Lock is set to %s; to measure it, run the step again (Menu, Return and Menu+Start come first)" % (
                  span_words(idle), set_to))
        h.tell(AUTOLOCK_BACK)
        return
    try:
        c = ask_check(h, "after idle")
    except Abort as e:
        autolock_dropped(h, e, "during the idle of %s" % span_words(idle), set_to)
        return
    p = c.get("probe") or {}
    sig = (p.get("signals") or [])[base:]
    h.say("C16 I17 I21 Auto Lock idle (%s untouched, by this PC's clock; Auto Lock set to %s): the probe %s; new "
          "signals: %s%s; %s%s" % (
              span_words(idle), set_to, "is still running" if p.get("alive") and p.get("pid") == pid else probe_now(p),
              ", ".join(sig) or "none", ignored_note(p), menu_words(c), hold_note(c)))
    h.tell(AUTOLOCK_BACK)


def ask_check(h, label):
    h.sess.send("check " + label)
    while True:
        kind, v = h.next(20)
        if kind == "dev" and v.get("k") == "C":
            return v
        if kind == "eof":
            raise Abort("FAILED: " + h.ended())
        if kind == "timeout":
            raise Abort("FAILED: the DS+ didn't answer in 20 s")


def ask_reading(h, label, timeout=20):
    h.sess.send("read " + label)
    while True:
        kind, v = h.next(timeout)
        if kind == "dev" and v.get("k") == "V":
            return v
        if kind == "eof":
            raise Abort("FAILED: " + h.ended())
        if kind == "timeout":
            raise Abort("FAILED: the DS+ didn't answer in %d s" % timeout)


def flat_settings(v):
    d = dict(("%s" % k, x) for k, x in (v.get("misc") or {}).items())
    for b, vals in sorted((v.get("backlights") or {}).items()):
        d[b] = "%s/%s" % (vals.get("brightness"), vals.get("max_brightness"))
        if vals.get("bl_power") not in (None, "0"):
            d[b] += " bl_power %s" % vals.get("bl_power")
    return d


def changed_words(a, b):
    ch = ["%s %s -> %s" % (k, a.get(k, "-"), b.get(k, "-")) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
    return ", ".join(ch) or "no change"


SETTINGS_CHANGES = (
    ("swap on", "Settings: Swap Screens ON"),
    ("swap off", "Swap Screens OFF again"),
    ("single A", "Single-Screen Display ON (type which screen went dark, if you like)"),
    ("single B", "Single-Screen Display with the OTHER screen dark, if it offers that (type what it did)"),
    ("single off", "Single-Screen Display OFF: both screens on"),
    ("upper low", "Upper Screen Backlight to its lowest (if the screen showing Settings goes dark, press the other "
                  "way on the same slider: the next step does that anyway)"),
    ("upper high", "Upper Screen Backlight to its highest"),
    ("lower low", "Lower Screen Backlight to its lowest (if the screen showing Settings goes dark, press the other "
                  "way on the same slider: the next step does that anyway)"),
    ("lower high", "Lower Screen Backlight to its highest"))


def hands_settings(h):
    h.start(READINGS, ["--what", "settings"])
    st = h.state()
    if (st.get("probe") or {}).get("alive"):
        raise Abort("Not started: the probe is holding the menu away. %s, wait for the menu, then run this again."
                    % (MAKE_PROBE % "release"), 2)
    first = flat_settings(st.get("now") or {})
    h.say("C12 D20 now: %s" % ", ".join("%s %s" % kv for kv in sorted(first.items())))
    h.go("At the DS+'s menu, open Settings. Press Enter here to start.")
    last = first
    for label, words in SETTINGS_CHANGES:
        note = h.key("On the DS+: %s. Then press Enter here (a note first, if you like; s and Enter skips it)." %
                     words).strip()
        if note.lower() == "s":
            h.say("C12 %s: skipped" % label)
            continue
        cur = flat_settings(ask_reading(h, label))
        h.say("C12 D19 D20 D24 %s: %s%s" % (label, changed_words(last, cur), "; you said: %s" % note if note else ""))
        last = cur
    h.finish()
    back = [k for k in sorted(first) if last.get(k) != first.get(k)]
    h.say("C12 now set them back as they were: %s" % (
        "; ".join("%s was %s (now %s)" % (k, first[k], last.get(k)) for k in back) or
        "everything reads as it did at the start (Swap Screens off, both screens on, the backlights as you had them)"))


def hands_battery(h):
    h.start(READINGS, ["--what", "battery"])
    st = h.state()
    if (st.get("probe") or {}).get("alive"):  # the percentage asked for is the menu's own
        raise Abort("Not started: the probe is holding the menu away, and this step asks for the percentage the menu "
                    "shows. %s, wait for the menu, then run this again." % (MAKE_PROBE % "release"), 2)
    h.go("At the DS+'s menu, find where it shows the battery. Press Enter here to start.")
    a = ask_reading(h, "before")
    pct = h.key("Type the battery percentage the DS+'s menu shows now, then Enter (just Enter if it shows none).")
    b = ask_reading(h, "after")
    h.finish()
    pct = pct.strip().rstrip("%").strip()
    h.say("C35 U18 the menu shows: %s" % (pct + "%" if pct else "no percentage"))
    gap = []
    for name in sorted(set(a.get("supplies") or {}) | set(b.get("supplies") or {})):
        x, y = (a.get("supplies") or {}).get(name) or {}, (b.get("supplies") or {}).get(name) or {}
        if (y.get("type") or x.get("type")) != "Battery":
            h.say("C35 U16 %s (%s): online %s" % (name, y.get("type") or x.get("type"), y.get("online")))
            continue
        mv, ma = y.get("voltage_now"), y.get("current_now")
        h.say("C35 U16 U17 %s: %s%% then %s%%, %s, %s, %s" % (
            name, x.get("capacity"), y.get("capacity"), y.get("status"),
            "%.2f V" % (int(mv) / 1e6) if mv and mv.lstrip("-").isdigit() else "voltage -",
            "%.2f A" % (int(ma) / 1e6) if ma and ma.lstrip("-").isdigit() else "current -"))
        if pct.isdigit() and (y.get("capacity") or "").isdigit():
            gap.append((abs(int(y["capacity"]) - int(pct)), name))
    if gap:
        d, name = min(gap)
        h.say("C35 U18 closest to the menu's: %s (%d points off)" % (name, d))


def wayland_words(t):
    """What wayland-info or weston-info printed, in a few lines: the globals and versions, wl_shm's formats, and
    each output's name, position, mode and transform."""
    lines = []
    globs, outs, cur, formats, iface = [], [], None, [], None
    # wl_output before v4 has no name: zxdg_output_manager_v1's xdg_output_v1 lines give it, by the wl_output
    # global's number ("output: 20", "name: 'DSI-1'"), as wayland-info prints them on the DS+ (Weston 14, v3).
    xdg, xo = {}, None
    for line in t.splitlines():
        m = re.search(r"interface: '([\w-]+)',\s*version:\s*(\d+)(?:,\s*name:\s*(\d+))?", line)
        if m:
            globs.append("%s v%s" % m.groups()[:2])
            iface = m.group(1)
            cur = {"global": m.group(3)} if iface == "wl_output" else None
            if cur is not None:
                outs.append(cur)
            continue
        if iface == "zxdg_output_manager_v1":
            mm = re.search(r"^\s*output: (\d+)", line)
            if mm:
                xo = mm.group(1)
            mm = re.search(r"^\s*name: '([^']*)'", line)
            if mm and xo:
                xdg[xo] = mm.group(1)
            continue
        if iface == "wl_shm":  # zwp_linux_dmabuf_v1 lists its formats the same way ("0x... = 'NV12'; ...")
            formats += re.findall(r"= '(\w{3,4})'", line)
        if cur is None:
            continue
        for key, rx in (("name", r"^\s*name: (\S+)"), ("xy", r"x: (-?\d+), y: (-?\d+)"),
                        ("mode", r"width: (\d+) px, height: (\d+) px, refresh: ([\d.]+) Hz"),
                        ("transform", r"transform: (\w+)")):
            mm = re.search(rx, line)
            if mm and key not in cur:
                cur[key] = mm.groups()
    lines.append("C9 globals: %s" % (", ".join(globs) or "none found in its output"))
    if formats:
        lines.append("C9 wl_shm formats: %s" % " ".join(dict.fromkeys(formats)))
    for i, o in enumerate(outs):
        lines.append("C9 D6 D8 D10 output %d: %s at %s, %s, transform %s" % (
            i, o["name"][0] if "name" in o else xdg.get(o["global"], "?"), "%s,%s" % o["xy"] if "xy" in o else "?",
            "%sx%s %s Hz" % o["mode"] if "mode" in o else "mode ?", o.get("transform", ("?",))[0]))
    return lines


def hands_weston(h):
    h.start(WESTON)
    st = h.state()
    tools = st.get("tools") or {}
    tool = tools.get("wayland-info") or tools.get("weston-info")
    sock = st.get("socket") or {}
    h.say("C9 wayland-info: %s; weston-info: %s; socket %s/wayland-0: %s; weston %s" % (
        tools.get("wayland-info") or "no", tools.get("weston-info") or "no", st.get("runtime_dir"),
        sock.get("type") or sock.get("error"), ", ".join(str(p["pid"]) for p in st.get("weston") or []) or
        "not running"))
    if not tool:
        h.finish()
        h.say("C9 neither tool is on the DS+: DS-1's --wayland-info will list the globals (with you watching)")
        return
    h.go("Watch both screens. Press Enter here to run %s (it lists Weston's globals and draws nothing)." % tool)
    res = h.finish(40) or {}
    if not res.get("text"):
        h.say("C9 %s gave nothing: %s" % (tool, res.get("why") or res.get("stopped") or "exit %s" % res.get("exit")))
    else:
        h.log("--- %s's output ---\n%s" % (tool, res["text"]))
        for line in wayland_words(res["text"]):
            h.say(line)
        h.say("C9 exit %s; its whole output is in the .log" % res.get("exit"))
    seen = h.key("Did anything change on either screen while it ran? Type what, or just Enter for nothing.").strip()
    h.say("C9 you saw: %s" % seen if seen else "C9 you saw nothing change on the screens")


SPEED = {"1.5": "low-speed", "12": "full-speed", "480": "high-speed", "5000": "SuperSpeed", "10000": "SuperSpeed+"}


def controller(path, usb):
    """Which controller a USB device hangs on, from its sysfs path (U1: fd840000.usb is the host port's OHCI)."""
    m = re.search(r"/([0-9a-f]+\.(?:usb|dwc3))/(?:[^/]+/)*?(usb\d+)(?:/|$)", path or "")
    if not m:
        return path or "?"
    root = (usb.get(m.group(2)) or {}).get("product")
    return "%s (%s%s)" % (m.group(1), m.group(2), ": " + root if root else "")


def usb_change_words(res):
    if not res.get("changed"):
        return "nothing appeared (%s)" % res.get("why")
    b, a = res["before"], res["after"]
    parts = []
    for k in sorted(set(a["usb"]) - set(b["usb"])):
        d = a["usb"][k]
        sp = d.get("speed") or "?"
        parts.append("new USB %s %s%s, %s (%s Mb/s) under %s, driver %s" % (
            k, d.get("id"), " %r" % d["product"] if d.get("product") else "", SPEED.get(sp, "speed"), sp,
            controller(d.get("path"), a["usb"]), "+".join(d.get("drivers") or []) or "none"))
    for k in sorted(set(b["usb"]) - set(a["usb"])):
        parts.append("USB %s %s went away" % (k, b["usb"][k].get("id")))
    new = sorted(set(a["ttys"]) - set(b["ttys"]))
    for t in new:
        parts.append("port %s (driver %s)" % (t, a["ttys"][t].get("driver") or "?"))
    for t in sorted(set(b["ttys"]) - set(a["ttys"])):
        parts.append("port %s went away" % t)
    ids = sorted(set(a["by_id"]) - set(b["by_id"]))
    if ids:
        parts.append("by-id " + " ".join(ids))
    if new:
        hold = res.get("holders") or {}
        parts.append("opened by: %s" % ("; ".join("%s %s" % (t, ", ".join("%s(%s)" % (p["comm"], p["pid"])
                                                                          for p in ps)) for t, ps in hold.items())
                                        or "nobody, in 5 s"))
    return "; ".join(parts) or "something changed, but no USB device or serial port came or went"


def watch_round(h, label, prompt, secs):
    h.tell("%s (I watch for %d s; Enter stops waiting)" % (prompt, secs))
    h.drain_keys()
    h.sess.send("watch %s %d" % (label, secs))
    while True:
        kind, v = h.next(secs + 60)
        if kind == "dev" and v.get("k") == "U" and v.get("label") == label:
            return v
        if kind == "key":
            if v is None:
                raise KeyboardInterrupt
            h.sess.send("stop")
        elif kind == "eof":
            raise Abort("FAILED: " + h.ended())
        elif kind == "timeout":
            raise Abort("FAILED: the DS+ didn't answer")


CABLES = {"a": "a USB-C to USB-A OTG adapter with the board's own cable", "c": "a USB-C to USB-C cable"}


def ask_cable(h, which):
    t = h.key("How will you connect it%s? Type a and Enter for %s, c for %s, or say what else." % (
        which, CABLES["a"], CABLES["c"])).strip()
    return CABLES.get(t.lower(), t or "not said")


def hands_board(h):
    h.start(BOARD)
    st = h.state()
    s0 = st.get("snap") or {}
    h.say("C31 before: serial ports %s; USB %s; usb_role %s; dr_mode %s" % (
        " ".join(s0.get("ttys") or {}) or "none",
        " ".join("%s %s" % (k, d.get("id")) for k, d in sorted((s0.get("usb") or {}).items())) or "none",
        ", ".join("%s %s" % kv for kv in sorted((s0.get("role") or {}).items())) or "none",
        ", ".join("%s %s" % kv for kv in sorted((st.get("dr_mode") or {}).items())) or "none"))
    if s0.get("ttys"):
        h.tell("A serial port is there already (%s): unplug every board first for a clean answer." %
               " ".join(s0["ttys"]))
    h.go("Have one board and its cable ready, nothing plugged in, and fit its antenna first: the DS+ powers the "
         "board, and MeshCore transmits by itself (a LoRa radio with no antenna can damage itself). Press Enter here "
         "to start.")
    cable = ask_cable(h, "")
    r = watch_round(h, "otg", "Plug the board into the port marked OTG now.", 60)
    h.say("C31 U1 U3 U8 [8.5.3] OTG port, %s: %s" % (cable, usb_change_words(r)))
    watch_round(h, "otg-out", "Unplug it now.", 30)
    r = watch_round(h, "dcusb", "Now plug it into the port marked DC/USB (the charging port).", 60)
    a = r.get("after") or {}
    h.say("C32 U2 U4 [8.5.3] DC/USB port, %s: %s; usb_role %s; dr_mode %s" % (
        cable, usb_change_words(r), ", ".join("%s %s" % kv for kv in sorted((a.get("role") or {}).items())) or "none",
        ", ".join("%s %s" % kv for kv in sorted((r.get("dr_mode") or {}).items())) or "none"))
    watch_round(h, "dcusb-out", "Unplug it now.", 30)
    if h.key("Try the other kind of cable in the OTG port too (C33)? Type y and Enter to, or just Enter to "
             "finish.").strip().lower() == "y":
        other = ask_cable(h, " this time")
        r = watch_round(h, "otg2", "Plug the board into the port marked OTG now.", 60)
        h.say("C33 U3 [8.5.3] OTG port, %s: %s" % (other, usb_change_words(r)))
        watch_round(h, "otg2-out", "Unplug it now.", 30)
    h.finish()


def charger_change_words(ch):
    b, a = ch["before"], ch["after"]
    parts = ["%s online %s -> %s" % (k, b["online"].get(k), v) for k, v in sorted(a["online"].items())
             if b["online"].get(k) != v]
    if b["ttys"] != a["ttys"]:
        parts.append("ports %s -> %s" % (" ".join(b["ttys"]) or "none", " ".join(a["ttys"]) or "none"))
    if b["by_id"] != a["by_id"]:
        parts.append("by-id %s -> %s" % (" ".join(b["by_id"]) or "none", " ".join(a["by_id"]) or "none"))
    return "+%.0f s: %s" % (ch["t"], ", ".join(parts) or "a change")


def hands_charger(h):
    h.start(CHARGER, ["--secs", "90"])
    st = h.state()
    now = st.get("now") or {}
    h.say("C39 before: ports %s; by-id %s; %s" % (
        " ".join(now.get("ttys") or []) or "NONE (no board on the OTG port?)",
        " ".join(now.get("by_id") or {}) or "none",
        ", ".join("%s online %s" % kv for kv in sorted((now.get("online") or {}).items())) or "no charger supplies"))
    if not now.get("ttys"):  # the question is whether the board's port survives the charger: it needs a port
        raise Abort("Not started: no board's serial port is there. Plug a board (its antenna on first) into the port "
                    "marked OTG, then run this again. Nothing was watched.", 2)
    h.go("The board stays on the port marked OTG (never opened; its antenna on, as it powers up and may transmit), "
         "the charger to hand. Press Enter here to start watching (90 s at most).")
    h.tell("Now plug the charger into the port marked DC/USB, wait about 5 s, unplug it, wait about 5 s, then press "
           "Enter here.")
    res = None
    while True:
        kind, v = h.next(150)
        if kind == "dev" and v.get("k") == "P":
            h.tell("  " + charger_change_words(v))
        elif kind == "dev" and v.get("k") == "M":
            for line in v.get("lines", [])[:4]:
                h.tell("  kernel: " + line)
        elif kind == "key":
            if v is None:
                raise KeyboardInterrupt
            h.sess.send("stop")
        elif kind == "result":
            res = v or {}
            break
        elif kind in ("eof", "timeout"):
            break
    h.sess.close(10)
    if res is None:
        raise Abort("FAILED: " + h.ended())
    changes = res.get("changes") or []
    h.say("C39 U6 changes: %s" % (" | ".join(charger_change_words(c) for c in changes) or "none seen"))
    lost = [c for c in changes if set(c["before"]["ttys"]) - set(c["after"]["ttys"])]
    h.say("C39 U6 the board's port: %s" % ("WENT AWAY at %s" % ", ".join("+%.0f s" % c["t"] for c in lost) if lost
                                          else "stayed throughout" if now.get("ttys") else "no port to watch"))
    km = res.get("dmesg") or []
    usb = [l for l in km if re.search(r"(?i)usb|cdc_acm|ttyACM|ttyUSB", l)]
    h.say("C39 U6 kernel: %d new lines; USB disconnect: %s%s" % (
        res.get("dmesg_count", 0), "YES" if any("USB disconnect" in l for l in km) else "no",
        "; " + " | ".join(l[:90] for l in usb[:3]) if usb else ""))


def link_words(beats, dropped_at, t0):
    """What the heartbeat says about ssh while the lid was shut: gaps on this side, a sleep on the DS+'s clocks."""
    gaps = [b2[0] - b1[0] for b1, b2 in zip(beats, beats[1:])]
    slept = [round((b2[1] - b1[1]) - (b2[2] - b1[2]), 1) for b1, b2 in zip(beats, beats[1:])]
    longest = max(gaps) if gaps else 0
    asleep = max(slept) if slept else 0
    if dropped_at is not None:
        head = "the link DROPPED %.0f s into the capture" % (dropped_at - t0)
    elif longest > 3:
        head = "the link stayed up but went quiet for %.0f s" % longest
    else:
        head = "the link stayed up (longest silence %.1f s)" % longest
    return head + ("; the DS+'s clocks show it slept %.0f s" % asleep if asleep > 1 else "")


def fetch_lid(h, started):
    src = rl.hands_source(LID_FETCH)
    deadline = time.monotonic() + 90 + max(0.0, 75 - (time.monotonic() - started))
    while True:
        try:
            if h.local:
                r = rl.run_local(src, list(h.extra), timeout=40)
            else:
                r = rl.run_device(h.host, src, list(h.extra), timeout=40)
            if r.get("refused"):
                raise Abort(rl.gate_words(r.get("gate") or {}))
            cap = r.get("capture")
            if cap is None or cap.get("done") or not r.get("running"):
                return r
            h.tell("  the capture is still running on the DS+: asking again in 5 s")
        except dl.Failed as e:
            h.tell("  the DS+ doesn't answer yet (%s): asking again in 5 s" % str(e)[:100])
        if time.monotonic() > deadline:
            # A Power press made to wake it lands among the lid's keys (the capture reads rk805 pwrkey): only the
            # owner can say it was theirs.
            raise Abort("FAILED: the DS+ didn't answer within 90 s: asleep, or off the Wi-Fi. To wake it: %s If it "
                        "came to a Power press, tell Claude: the capture may show it among the lid's keys. What the "
                        "capture saw stays on the DS+ in /tmp/meshflash-ds0/lid.json until it restarts: once it "
                        "answers, `ssh root@<address> cat /tmp/meshflash-ds0/lid.json` shows it (masked already)." %
                        rl.WAKE)
        time.sleep(5)


def lid_event_words(cap):
    evs = cap.get("events") or []
    if not evs:
        return "no key from rk805 pwrkey in the capture"
    parts = []
    for e in evs:
        parts.append("%s %d %d at +%.1f s" % (code_name(e["y"], e["c"]), e["c"], e["v"], e.get("at", 0)))
    lid = {e["c"] for e in evs if e["y"] == 1}
    verdict = ": as I6 says (INSERT closes, DELETE opens)" if {110, 111} <= lid else ""
    return ", ".join(parts[:8]) + (" (+%d more)" % (len(parts) - 8) if len(parts) > 8 else "") + verdict


USB_LINE_RX = re.compile(r"(?i)usb|cdc_acm|ttyACM|ttyUSB")


def lid_board_lines(b, a, km):
    """What the sleep did to a board on the host port (U21, U22), from the capture's before and after (b, a) and the
    kernel's new lines (km). A board that re-enumerated (it lost power, or reset) comes back with a new devnum on its
    bus, though its tty and its masked by-id name may well be the same; the kernel's USB lines say so too."""
    usb = [l for l in km if USB_LINE_RX.search(l)]
    kern = "USB disconnect %s, new USB device %s" % (
        "YES" if any("USB disconnect" in l for l in usb) else "no",
        "YES" if any(re.search(r"new [\w-]+ USB device", l) for l in usb) else "no")
    bt, at = b.get("ttys") or [], a.get("ttys") or []
    bb, ab = b.get("boards") or {}, a.get("boards") or {}
    if not a:
        verdict = "not compared (the capture has no reading after the lid)"
    elif not bt:
        verdict = "no board to watch (no serial port before the lid)"
    else:
        parts = []
        for t in bt:
            x, y = bb.get(t), ab.get(t)
            if t not in at:
                parts.append("%s WENT AWAY" % t)
            elif not x or not y:
                parts.append("%s: its USB device couldn't be read (the kernel's lines below tell)" % t)
            elif (x.get("usb"), x.get("devnum")) != (y.get("usb"), y.get("devnum")):
                parts.append("%s RE-ENUMERATED in the sleep (USB %s devnum %s -> %s %s: it lost power or reset)" % (
                    t, x.get("usb"), x.get("devnum"), y.get("usb"), y.get("devnum")))
            else:
                parts.append("%s stayed attached (USB %s %s, the same devnum %s)" % (
                    t, x.get("usb"), x.get("id"), x.get("devnum")))
        parts += ["new port %s" % t for t in at if t not in bt]
        verdict = "; ".join(parts)
    return ["C38 U21 U22 the board through the sleep: %s; by-id before %s, after %s" % (
                verdict, " ".join(b.get("by_id") or {}) or "none",
                (" ".join(a.get("by_id") or {}) or "none") if a else "not read"),
            "C38 U22 the kernel's USB lines: %s%s" % (kern, "; " + " | ".join(l[:80] for l in usb[:3]) if usb else "")]


def hands_lid(h):
    h.start(LID_START.replace("CAPTURE_SOURCE", repr(rl.hands_source(LID_CAPTURE))))
    st = h.state()
    if st.get("busy"):
        raise Abort("A lid capture is already running on the DS+ (it ends within a minute): run this again then.")
    need_probe(h, st, PROBE_NEED["lid"])
    if not st.get("pwrkey"):
        h.tell("No rk805 pwrkey input device: the capture keeps the kernel log and the clocks only.")
    h.say("C38 before: serial ports %s; by-id %s; %s" % (
        " ".join(st.get("ttys") or []) or "none (a board on OTG is optional: its antenna on first)",
        " ".join(st.get("by_id") or {}) or "none", menu_words(st)))
    h.go("Press Enter here to start the capture: it runs on the DS+ by itself for up to 60 s.")
    beats, started, dropped, ended = [], None, None, False
    while True:
        kind, v = h.next(5 if started else 30)
        now = time.monotonic()
        if kind == "dev" and v.get("k") == "L":
            started = now
            h.tell("The capture runs on the DS+ (pid %s). Now CLOSE THE LID, keep it shut about 5 s, then OPEN it. "
                   "Press Enter here once it is open (or wait: this ends by itself)." % v.get("pid"))
        elif kind == "dev" and v.get("k") == "B":
            beats.append((now, v["boot"], v["mono"]))
        elif kind == "key":
            if v is None:
                raise KeyboardInterrupt
            break
        elif kind == "eof":
            if not ended:
                dropped = now
            break
        elif kind == "result":
            if not (v or {}).get("ok"):
                raise Abort("The DS+ program stopped: %s" % ((v or {}).get("why") or (v or {}).get("stopped")))
            ended = True  # its 90 s of heartbeat are over: the link was fine
        elif kind == "timeout":
            if started is None:
                raise Abort("FAILED: the capture didn't start in 30 s")
            if now - started > 80:
                break
    if started is None:
        raise Abort("FAILED: " + h.ended())
    link = link_words(beats, dropped, started)
    if dropped is None:
        h.finish(10)
    else:
        h.sess.kill()
    h.tell("Fetching what the capture saw%s..." % (" (the DS+ may need a while to come back)" if dropped else ""))
    r = fetch_lid(h, started)
    cap = r.get("capture") or {}
    if not cap:
        raise Abort("FAILED: no capture on the DS+ (%s); its messages: %s" % (r.get("why"), r.get("lid_out") or "none"))
    h.say("C20 I6 %s" % lid_event_words(cap))
    b, a = cap.get("before") or {}, cap.get("after") or {}
    if not cap.get("done") or not a:
        h.say("C38 the capture didn't finish (%s): what follows is only what it saw before the lid" % (
            cap.get("stopped") or "it ended early, or was still running when fetched"))
    ss = "%s -> %s" % ((b.get("suspend_stats") or {}).get("success"), (a.get("suspend_stats") or {}).get("success"))
    h.say("C38 I19 'PM: suspend entry' in the kernel log: %s; slept %s s by the clocks; wakeup_count %s -> %s; "
          "suspend_stats success %s" % ("YES" if cap.get("suspend_entry") else "no", cap.get("slept_s"),
                                        b.get("wakeup_count"), a.get("wakeup_count"), ss))
    h.say("C38 ssh: %s" % link)
    km = cap.get("dmesg_new") or []
    for line in lid_board_lines(b, a, km):
        h.say(line)
    p = r.get("probe") or {}
    # Its own stop line tells the lid from its time limit: "the time limit (900 s) passed" isn't the lid's doing.
    h.say("C38 C16 the probe after: %s; its signals: %s" % (
        probe_now(p), ", ".join((p.get("signals") or [])[-3:]) or "none"))
    # Sleep's own lines, the USB ones apart (above): a Rockchip suspend opens with PM lines.
    pm = [l for l in km if re.search(r"PM:|suspend|resume|wake", l) and not USB_LINE_RX.search(l)]
    h.say("C38 kernel: %d new lines (Wi-Fi ones dropped); %s" % (cap.get("dmesg_count", 0), " | ".join(
        l[:80] for l in pm[:3]) or "none about sleep"))
    for line in km:
        h.log("kernel: " + line)
    if cap.get("stopped"):
        h.say("C38 the capture stopped early: %s" % cap["stopped"])


# The steps, in the runbook's order. ids: the checks (and facts) it settles; probe: needs it holding.
STEPS = collections.OrderedDict([
    ("buttons", {
        "fn": hands_buttons, "ids": "C18 C19 (I2, I3, I4, I5, I7, I8)", "time": "3 to 6 minutes",
        "reads": "key and stick events from every input device but the touch panel and the headset ones, read-only "
                 "(no grab: the system goes on seeing them), and each axis's range (EVIOCGABS)",
        "writes": "nothing",
        "you": "press each button I name, once (24 prompts, 15 s each; Enter skips one you can't find; if the probe "
               "ends on the way, I say so and you start it again from Apps). Never Power while the DS+ is awake: it "
               "puts it to sleep"}),
    ("touch", {
        "fn": hands_touch, "ids": "C24 (I12, I13, I14)", "time": "about a minute",
        "reads": "the touch panel's ranges (EVIOCGABS) and 15 s of its events, read-only",
        "writes": "/sys/class/anbernic_misc/tpctrl: saved, set to 0 (touch on) for the 15 s, put back whatever "
                  "happens and read back; and the saved value in /tmp/meshflash-ds0/touch-tpctrl.txt, in case the "
                  "link drops (removed once the put-back reads back right; if an earlier run left one that tpctrl "
                  "doesn't match, nothing is written and it says how to put it back)",
        "you": "with the stylus, tap the bottom panel's top-left corner, then its top-right corner, then its "
               "bottom-right corner, in that order (each tap's line names the corner it counts as: if one names a "
               "corner you didn't tap, press Enter and run it again), and say whether a tap opened or changed "
               "anything (the menu's lower-screen helper may be drawn there)"}),
    ("signals", {
        "fn": hands_signals, "ids": "C16 (I17, I21)", "time": "2 to 4 minutes",
        "reads": "whether the probe is still running, /tmp/meshflash-ds0/probe-signals.txt and the probe's own log",
        "writes": "nothing",
        "you": "press Menu, then Return, then Menu+Start, with Enter here after each; if the probe ends, start it "
               "again from Apps. Optionally, if you set Auto Lock before the probe started: type the time it is set "
               "to, leave the DS+ untouched until the time I give (don't wake it, even if its screens go dark), then "
               "type y. Never Power while the DS+ is awake: it puts it to sleep"}),
    ("lid", {
        "fn": hands_lid, "ids": "C20 C38 (I6, I19, U21, U22)", "time": "2 to 3 minutes (90 s more if the Wi-Fi "
                                                                       "must come back after a sleep)",
        "reads": "rk805 pwrkey's events, the kernel log's new lines (dmesg, never cleared; Wi-Fi lines dropped), "
                 "/sys/power/wakeup_count and suspend_stats, the clocks, /dev/serial/by-id (serials masked), the "
                 "serial ports and each one's USB device number (devnum), before and after",
        "writes": "/tmp/meshflash-ds0/lid-capture.py (the capture, which runs by itself on the DS+ for up to 60 s, "
                  "so it finishes even if the link drops), lid.out (its messages) and lid.json (what it saw)",
        "you": "close the lid for about 5 s, then open it. A board on the OTG port is optional (never opened; its "
               "antenna on first): it shows whether the board re-enumerates (by its USB device number and the "
               "kernel's USB lines)"}),
    ("board", {
        "fn": hands_board, "ids": "C31 C32 C33 C34 (U1, U2, U3, U4, U8, U15)", "time": "3 to 5 minutes",
        "reads": "the serial ports' names in /dev (never opened), /sys/bus/usb/devices (VID:PID, speed, driver, the "
                 "controller it hangs on; never a serial number), /dev/serial/by-id (masked), usb_role, the device "
                 "tree's dr_mode, and which processes have a new port open",
        "writes": "nothing",
        "you": "fit the board's antenna, then plug it into the port marked OTG, unplug it, then into the port "
               "marked DC/USB, unplug it; optionally the other kind of cable"}),
    ("charger", {
        "fn": hands_charger, "ids": "C39 (U6)", "time": "1 to 2 minutes",
        "reads": "every second, the serial ports, /dev/serial/by-id (masked) and the chargers' online state; "
                 "every 2 s the kernel log's new lines (Wi-Fi ones dropped)",
        "writes": "nothing",
        "you": "with a board (its antenna on) already on the OTG port, plug the charger into DC/USB for about 5 s "
               "and unplug it"}),
    ("settings", {
        "fn": hands_settings, "ids": "C12 (D19, D20, D24, H14)", "time": "about 5 minutes",
        "reads": "after each change, anbernic_misc's lcdswap, lcdoff, tpctrl, brightness, hallkey and runapp and "
                 "both backlights (read, never written)",
        "writes": "nothing (you change the settings in the menu)",
        "you": "at the menu (the probe not running), change each setting I name in Settings, Enter here after "
               "each, and set them back at the end"}),
    ("battery", {
        "fn": hands_battery, "ids": "C35 (U16, U17, U18)", "time": "a minute",
        "reads": "both gauges' capacity, status, voltage and current, and the chargers' online state",
        "writes": "nothing",
        "you": "at the menu (the probe not running), type the battery percentage it shows"}),
    ("weston", {
        "fn": hands_weston, "ids": "C9 (D3 to D10)", "time": "a minute",
        "reads": "runs wayland-info or weston-info, if the DS+ has one, against Weston's socket: it lists Weston's "
                 "globals and outputs and draws nothing",
        "writes": "nothing",
        "you": "watch both screens and say whether anything changed"}),
])


def do_hands(a, out=None, h=None):
    """Runs one step; h is the tests' own Hands (keys from a queue, the program run here on a fake DS+)."""
    spec = STEPS[a.step]
    h = h or Hands(a.step, a.host, out)
    h.say("meshflash DS-0, hands %s, %s: %s" % (a.step, time.strftime("%Y-%m-%d %H:%M"), spec["ids"]))
    h.tell("It reads on the DS+: %s." % spec["reads"])
    h.tell("It writes there: %s." % spec["writes"])
    h.tell("You: %s." % spec["you"])
    h.tell("It takes %s. Ctrl+C stops it at any time%s." % (spec["time"], ", and tpctrl is still put back"
                                                              if a.step == "touch" else ""))
    h.tell("")
    code = 0
    try:
        spec["fn"](h)
    except Abort as e:
        h.say(str(e))
        code = e.code
    except dl.Failed as e:
        h.say("FAILED: %s" % e)
        code = 1
    except KeyboardInterrupt:
        h.say("STOPPED (Ctrl+C).")
        h.interrupted()
        code = 130
    finally:
        # A step that ended early still lets its program end its own way (hands touch puts tpctrl back there).
        if h.sess is not None and h.sess.p.poll() is None:
            try:
                h.finish(10)
            except (KeyboardInterrupt, Abort):
                pass
        if h.sess is not None:
            h.sess.kill()
        if h.after:
            h.after(h)
        h.save()
    print("(saved: %s; every event in %s)" % (shown(h.txt), os.path.basename(h.logp)), flush=True)
    return code


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", metavar="check|probe|hands")
    sub.required = True
    c = sub.add_parser("check", help="read-only facts from the DS+ (one ssh)")
    c.add_argument("--host", help="root@<the DS+'s address> (required, except with --local)")
    c.add_argument("--local", action="store_true", help="run the check's program on this machine (not a DS+)")
    c.add_argument("--no-net", action="store_true", help="skip C29's HEAD requests")
    p = sub.add_parser("probe", help="install, remove, hold or release the Apps probe (writes: your go)")
    p.add_argument("action", choices=PROBE_ACTIONS)
    p.add_argument("--host", help="root@<the DS+'s address> (required)")
    h = sub.add_parser("hands", help="a step with you at the DS+: " + ", ".join(HANDS))
    h.add_argument("step", nargs="?", default="")
    h.add_argument("--host", help="root@<the DS+'s address> (required)")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        if a.local and a.host:
            dl.die("check takes --host or --local, not both", 2)
        if not a.local:
            a.host = rl.need_host(a.host)
        return do_check(a)
    a.host = rl.need_host(a.host)
    if a.cmd == "probe":
        return do_probe(a)
    if a.step not in HANDS:
        dl.die("%s (with make: STEP=<step>): %s" % (
            "hands has no step %r; the steps are" % a.step if a.step else "hands needs a step",
            "; ".join("%s (%s)" % kv for kv in HANDS.items())), 2)
    if not sys.stdin.isatty():
        dl.die(rl.fill("hands %s needs you at the DS+ and asks you things as it goes, so it runs only in a terminal "
                       "(its input isn't one here): run it yourself, in your own terminal: make device-hands-rgds "
                       "STEP=%s RGDS=root@<address>. Nothing was done." % (a.step, a.step), a.host), 2)
    return do_hands(a)


if __name__ == "__main__":
    sys.exit(main())
