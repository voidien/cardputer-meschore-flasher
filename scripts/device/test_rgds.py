"""Tests for the RG DS Plus check (check_rgds.py, rgdslib.py): python3 scripts/device/test_rgds.py

The check's device program runs here against fake DS+ trees built in a temp folder (--root, --fake: every path is
joined under the tree and no program runs; .fake-run/<name> holds what a program would have said). No network, no
real serial port, no device, no sleep. Where a read would be a mistake (a tty, an input or DRM node, /etc/shadow,
/root/.ssh, /sys/power/wakeup_count, and in the refused trees everything past the gate) the tree holds a FIFO: an
open() of it would block, and the program's time limit fails the test.
"""

import argparse
import contextlib
import gzip
import hashlib
import inspect
import io
import json
import os
import queue
import re
import shlex
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.dont_write_bytecode = True  # no __pycache__ in the repository
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import devicelib as dl  # noqa: E402
import rgdslib as rl  # noqa: E402
import check_rgds as cr  # noqa: E402

LONG = struct.calcsize("l") * 8
TIMEOUT = 30  # s, for one run of the device program: it takes well under one

# Things that must never reach the output, each planted somewhere in the fake DS+.
SECRETS = {
    "s3cr3t-env-value": "a variable of the ssh login's environment (not allowlisted)",
    "pw-in-env-123": "a password variable of the login's environment",
    "hunter2weston": "a variable of weston's environment",
    "leakme-probe": "a variable in the probe's output",
    "192.168.10.20": "an IP address in version.ini",
    "10.0.0.7": "an IP address in weston's log",
    "a4:c1:38:12:34:56": "a MAC address in weston's log",
    "fe80::1c2:3ff:fe45:6789": "an IPv6 address in weston's log",
    "192.168.1.77": "an IP address in the probe's output",
    "MyHomeNetwork": "a Wi-Fi network name in the probe's output",
    "0D5E2F1A3B4C5D6E": "a USB serial number in /dev/serial/by-id",
    "SECRETSERIAL123": "the board's serial number on the kernel command line",
    "UNIQSECRET42": "a Uniq (serial) line in /proc/bus/input/devices",
    "supersecret123": "a token assigned in a profile script",
    "SHADOWSECRET": "/etc/shadow",
    "mydsplus-7f3a": "the DS+'s host name, in avahi-daemon's title",
}


def bitmap(bits):
    """A capabilities file as the kernel writes it: longs in hex, most significant first, no leading zero word."""
    n = sum(1 << b for b in set(bits))
    if not n:
        return "0"
    words = []
    while n:
        words.append(n & ((1 << LONG) - 1))
        n >>= LONG
    return " ".join("%x" % w for w in reversed(words))


class Tree:
    """A fake device tree: paths are device paths, written under root."""

    def __init__(self, root):
        self.root = root

    def p(self, path):
        return self.root + path

    def write(self, path, data, mode=None):
        full = self.p(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode())
        if mode is not None:
            os.chmod(full, mode)

    def mkdir(self, path):
        os.makedirs(self.p(path), exist_ok=True)

    def link(self, path, target):
        """A symlink; an absolute target inside the tree becomes relative, so it resolves within the tree."""
        full = self.p(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        os.symlink(target, full)

    def rlink(self, path, target):
        full = self.p(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        os.symlink(os.path.relpath(self.p(target), os.path.dirname(full)), full)

    def fifo(self, path):
        full = self.p(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        os.mkfifo(full)

    def u32(self, path, *vals):
        self.write(path, struct.pack(">%dI" % len(vals), *vals))

    def strs(self, path, *items):
        self.write(path, b"".join(s.encode() + b"\0" for s in items))

    def socket(self, path):
        full = self.p(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        here = os.getcwd()
        os.chdir(os.path.dirname(full))  # a relative name: a long temp path can't exceed sun_path's 108 bytes
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.bind(os.path.basename(full))
            s.close()
        finally:
            os.chdir(here)

    def proc(self, pid, comm, args, uid=0, environ=(), fds=()):
        base = "/proc/%d" % pid
        self.write(base + "/comm", comm + "\n")
        self.write(base + "/cmdline", b"".join(a.encode() + b"\0" for a in args))
        self.write(base + "/status", "Name:\t%s\nPPid:\t1\nUid:\t%d\t%d\t%d\t%d\n" % (comm, uid, uid, uid, uid))
        self.write(base + "/environ", b"".join(e.encode() + b"\0" for e in environ))
        self.mkdir(base + "/fd")
        for i, t in enumerate(fds):
            os.symlink(t, self.p("%s/fd/%d" % (base, i + 3)))  # absolute and dangling, as /proc shows them

    def event(self, n, name, phys, ev=(), key=(), abs_=(), sw=(), ff=(), props=()):
        base = "/sys/class/input/event%d/device" % n
        self.write(base + "/name", name + "\n")
        self.write(base + "/phys", phys + "\n")
        self.write(base + "/properties", bitmap(props) + "\n")
        for k, v in (("ev", ev), ("key", key), ("abs", abs_), ("sw", sw), ("ff", ff)):
            self.write(base + "/capabilities/" + k, bitmap(v) + "\n")
        self.fifo("/dev/input/event%d" % n)


INPUT_DEVICES = """I: Bus=0019 Vendor=0001 Product=0001 Version=0100
N: Name="rk805 pwrkey"
P: Phys=rk805_pwrkey/input0
S: Sysfs=/devices/platform/rk805-pwrkey/input/input0
U: Uniq=UNIQSECRET42
H: Handlers=kbd event0
B: EV=3

I: Bus=0018 Vendor=dead Product=beef Version=28bb
N: Name="gt9xx-0"
P: Phys=input/ts
H: Handlers=event1
B: EV=b

I: Bus=0019 Vendor=0001 Product=0001 Version=0100
N: Name="ANBERNIC-rk3568-keys"
P: Phys=gpio-keys/input0
H: Handlers=kbd event5 js0
B: EV=20000b
"""

PROBE_OUTPUT = rl.PROBE_MARK + """
@@ date
Sat Nov 29 10:00:00 UTC 2026
1764410400
@@ id
uid=0(root) gid=0(root) groups=0(root)
@@ pwd
/mnt/mmc/Roms/APPS
@@ home
HOME=[/root]
@@ umask
0022
@@ env
HOME=/root
PATH=/usr/bin:/bin
SECRET_PROBE_VAR=leakme-probe
WESTON_OUTPUT_FLOW=horizontal
XDG_RUNTIME_DIR=/var/run
@@ fd
lr-x------ 1 root root 64 Nov 29 10:00 0 -> /dev/null
l-wx------ 1 root root 64 Nov 29 10:00 1 -> /tmp/app.log
l-wx------ 1 root root 64 Nov 29 10:00 2 -> /tmp/app.log
@@ self
pid 4242 ppid 345 pgrp 345 session 1 tty_nr 0
SigBlk 0000000000000000
SigIgn 0000000000000004 (QUIT)
SigCgt 0000000000010000
@@ parent
/bin/sh /mnt/vendor/ctrl/dmenu_ln
@@ next
/mnt/vendor/subscreen/launch.sh apk apps 0 &
/mnt/mmc/Roms/APPS/meshflash-probe.sh
@@ ps
loadapp 345 /bin/sh /mnt/vendor/ctrl/loadapp.sh
subscreen 900 /mnt/vendor/subscreen/subscreen.dge
weston 412 /usr/bin/weston --tty=2
dmenu.bin -
portsCtrl -
@@ misc
lcdswap=0
lcdoff=0
tpctrl=1
runapp=1
@@ holders
412 weston dri/card0,input/event1 /usr/bin/weston --tty=2 (connected via 192.168.1.77)
@@ wifi
connected
enabled
MyHomeNetwork
192.168.1.77/24
@@ end
@@ hold
start 1764410300 pid 4242
1764410000 TERM
"""

CONFIG = """CONFIG_USB_ACM=y
CONFIG_USB_SERIAL=y
CONFIG_USB_SERIAL_CP210X=y
CONFIG_USB_SERIAL_FTDI_SIO=y
CONFIG_USB_SERIAL_PL2303=y
# CONFIG_USB_SERIAL_CH341 is not set
# CONFIG_FB is not set
CONFIG_MODULES=y
CONFIG_DRM_IGNORE_IOTCL_PERMIT=y
# CONFIG_PM_WAKELOCKS is not set
CONFIG_DEVTMPFS=y
""" + "".join("CONFIG_FILLER_%d=y\n" % i for i in range(200))  # a real config has thousands of lines


def build_ds_plus(root, modes=("1024x768", "1024x768"), touch=(1024, 768)):
    """A stock DS+ as research section 7 expects it, with a secret wherever one could leak."""
    t = Tree(root)
    dt = "/sys/firmware/devicetree/base"
    t.rlink("/proc/device-tree", dt)
    t.strs(dt + "/compatible", "rockchip,rk3568-deep-lp3-v10", "rockchip,rk3568")
    t.strs(dt + "/model", "Rockchip RK3568 DEEP LP3 V10 Board")
    t.write(dt + "/serial-number", "NEVERREADSERIAL")
    t.u32(dt + "/backlight/phandle", 0x10)
    t.u32(dt + "/backlight1/phandle", 0x11)
    t.u32(dt + "/dsi@fe060000/panel@0/backlight", 0x10)
    t.u32(dt + "/dsi@fe070000/panel@0/backlight", 0x11)
    for code, name in ((304, "a"), (305, "b"), (306, "y"), (307, "x"), (308, "l1"), (309, "r1"), (310, "select"),
                       (311, "start"), (312, "menu"), (314, "l2"), (315, "r2")):
        t.u32(dt + "/gpio-keys-polled/btn-%s/linux,code" % name, code)
        t.strs(dt + "/gpio-keys-polled/btn-%s/label" % name, name)
    t.u32(dt + "/adc-keys/back/linux,code", 158)
    t.strs(dt + "/adc-keys/back/label", "back")
    t.u32(dt + "/adc-keys/back/press-threshold-microvolt", 18000)
    t.u32(dt + "/dierct-keys-polled/l3/linux,code", 317)
    t.u32(dt + "/i2c@fe5e0000/gt9xx-0@14/max-x", touch[0])
    t.u32(dt + "/i2c@fe5e0000/gt9xx-0@14/max-y", touch[1])

    misc = "/sys/class/anbernic_misc/"
    for k, v in (("lcdswap", "0"), ("lcdoff", "0"), ("tpctrl", "1"), ("brightness", "30"), ("hallkey", "1"),
                 ("runapp", "0"), ("boot_device", "1"), ("motor", "0")):
        t.write(misc + k, v + "\n")

    t.write("/proc/config.gz", gzip.compress(CONFIG.encode()))
    t.write("/proc/version", "Linux version 6.1.141 (builder@buildhost) (gcc 12.3.0) #1 SMP PREEMPT\n")
    t.write("/proc/sys/kernel/osrelease", "6.1.141\n")
    t.write("/proc/sys/kernel/version", "#1 SMP PREEMPT\n")
    t.write("/proc/sys/kernel/hotplug", "/sbin/mdev\n")
    t.write("/proc/cmdline", "storagemedia=sd androidboot.serialno=SECRETSERIAL123 rw rootwait\n")
    t.write("/proc/meminfo", "MemTotal:         976760 kB\nMemAvailable:     500000 kB\nSwapTotal:        0 kB\n")
    t.write("/proc/modules", "8821cs 2097152 0 - Live 0x0000000000000000\n")
    t.write("/proc/partitions", "major minor  #blocks  name\n 179 0 15558144 mmcblk1\n")
    t.write("/proc/mounts", "\n".join([
        "/dev/root / ext4 rw,relatime 0 0",
        "/dev/mmcblk1p7 /mnt/ports ext4 rw,noexec,relatime 0 0",
        "/dev/mmcblk1p8 /mnt/vendor ext4 rw,relatime 0 0",
        "/dev/mmcblk1p10 /userdata ext4 rw,relatime 0 0",
        "/dev/mmcblk1p11 /mnt/mmc vfat rw,relatime,fmask=0022,dmask=0022 0 0",
        "tmpfs /tmp tmpfs rw 0 0", ""]))
    t.write("/proc/bus/input/devices", INPUT_DEVICES)

    t.write("/sys/class/drm/card0/dev", "226:0\n")
    for name, status, enabled, dpms, mode in (("card0-DSI-1", "connected", "enabled", "On", modes[0]),
                                              ("card0-DSI-2", "connected", "enabled", "On", modes[1]),
                                              ("card0-Writeback-1", "unknown", "disabled", "Off", "")):
        base = "/sys/class/drm/" + name
        t.write(base + "/status", status + "\n")
        t.write(base + "/enabled", enabled + "\n")
        t.write(base + "/dpms", dpms + "\n")
        t.write(base + "/modes", (mode + "\n") if mode else "")
    t.fifo("/dev/dri/card0")
    t.fifo("/dev/dri/renderD128")
    for name, node in (("backlight", "backlight"), ("backlight1", "backlight1")):
        base = "/sys/class/backlight/" + name
        t.write(base + "/brightness", "30\n")
        t.write(base + "/actual_brightness", "30\n")
        t.write(base + "/max_brightness", "255\n")
        t.write(base + "/bl_power", "0\n")
        t.write(base + "/type", "raw\n")
        t.rlink(base + "/device/of_node", dt + "/" + node)

    pwr = list(range(1, 1))
    t.event(0, "rk805 pwrkey", "rk805_pwrkey/input0", ev=(0, 1), key=(110, 111, 116) + tuple(pwr))
    t.event(1, "gt9xx-0", "input/ts", ev=(0, 1, 3), key=(330,), abs_=(0, 1, 47, 48, 50, 53, 54, 57), props=(1,))
    t.event(2, "headset-keys", "headset/input0", ev=(0, 1), key=(226,))
    t.event(3, "rockchip-rk817 Headset", "rk817/input0", ev=(0, 5), sw=(2, 4))
    t.event(4, "adc-keys", "adc-keys/input0", ev=(0, 1), key=(158,))
    t.event(5, "ANBERNIC-rk3568-keys", "gpio-keys/input0", ev=(0, 1, 3, 21), key=(114, 115) + tuple(range(304, 316)),
            abs_=(2, 3, 4, 5, 16, 17), ff=(80, 81, 88, 89, 90, 96))
    t.event(6, "dierct-keys-polled", "gpio-keys-polled/input0", ev=(0, 1), key=(317,))

    for name, typ, cap, status, online in (("battery", "Battery", "71", "Discharging", None),
                                           ("cw2015-battery", "Battery", "85", "Discharging", None),
                                           ("ac", "Mains", None, None, "0"), ("usb", "USB", None, None, "0")):
        base = "/sys/class/power_supply/" + name
        t.write(base + "/type", typ + "\n")
        if cap:
            t.write(base + "/capacity", cap + "\n")
            t.write(base + "/status", status + "\n")
        if online:
            t.write(base + "/online", online + "\n")
        t.write(base + "/serial_number", "NEVERREADSERIAL")
    t.write("/sys/power/state", "freeze mem\n")
    t.write("/sys/power/mem_sleep", "s2idle [deep]\n")
    t.write("/sys/power/autosleep", "\n")
    t.fifo("/sys/power/wakeup_count")  # its read can block: never read
    for k, v in (("name", "rk808-rtc"), ("date", "2026-11-29"), ("time", "10:00:00"), ("since_epoch", "1764410400"),
                 ("hctosys", "1")):
        t.write("/sys/class/rtc/rtc0/" + k, v + "\n")
    t.mkdir("/sys/bus/usb/drivers/cdc_acm")
    t.mkdir("/sys/bus/usb/drivers/hub")
    t.mkdir("/sys/bus/usb-serial/drivers/cp210x")
    t.write("/lib/modules/RTL8821CS.ko", b"\0ko")
    t.write("/lib/modules/hci_uart.ko", b"\0ko")
    t.rlink("/usr/lib/modules", "/lib/modules")

    for n in range(0, 12):
        t.write("/dev/mmcblk1p%d" % n if n else "/dev/mmcblk1", b"")
    t.fifo("/dev/ttyACM0")
    t.link("/dev/serial/by-id/usb-RAKwireless_WisCore_RAK4631_Board_0D5E2F1A3B4C5D6E-if00", "../../ttyACM0")
    t.link("/dev/disk/by-partlabel/rootfs", "../../mmcblk1p6")

    t.write("/etc/os-release", 'NAME=Buildroot\nPRETTY_NAME="Buildroot 2024.02"\n')
    uid, gid = os.getuid(), os.getgid()
    passwd = "root:x:0:0:root:/root:/bin/sh\n"
    group = "root:x:0:\n"
    if uid:
        passwd += "tester:x:%d:%d:Tester:/root:/bin/sh\n" % (uid, gid)
    if gid:
        group += "tester:x:%d:\n" % gid
    t.write("/etc/passwd", passwd)
    t.write("/etc/group", group)
    t.fifo("/etc/shadow")  # SHADOWSECRET would be here: never opened
    t.write("/etc/ssh/sshd_config", "PermitRootLogin yes\n#PasswordAuthentication yes\n"
                                     "# PasswordAuthentication.  Depending on your PAM configuration,\n")
    t.write("/etc/init.d/S49weston", "#!/bin/sh\nweston --tty=2 --log=/var/log/weston.log &\n", 0o755)
    t.write("/etc/init.d/S50sshd", "#!/bin/sh\n/usr/sbin/sshd\n", 0o755)
    t.write("/etc/init.d/S60launch", "#!/bin/sh\n/mnt/vendor/ctrl/loadapp.sh &\n", 0o755)
    t.write("/etc/profile.d/myenv.sh", "# export WESTON_OUTPUT_FLOW=vertical\nexport WESTON_OUTPUT_FLOW=horizontal\n"
                                       "export XDG_RUNTIME_DIR=/var/run\n"
                                       "export MY_API_TOKEN=supersecret123\n")
    t.write("/etc/xdg/weston/weston.ini", "[core]\nidle-time=0\n[shell]\npanel-position=none\n")
    t.write("/etc/ssl/certs/ca-certificates.crt", "".join("-----BEGIN CERTIFICATE-----\n%s\n-----END CERTIFICATE-----\n"
                                                          % b for b in ("AA==", "AQ==")))
    t.write("/etc/ssl/certs/abcd1234.0", "x")
    t.mkdir("/root")
    t.fifo("/root/.ssh/authorized_keys")
    t.write("/var/log/weston.log", "\n".join([
        "[10:00:00.000] weston 10.0.1",
        "[10:00:00.100] Output 'DSI-1' enabled with head(s) DSI-1",
        "[10:00:00.101] Output 'DSI-2' enabled with head(s) DSI-2",
        "[10:00:00.200] associating input device event1 with output DSI-1 (none by udev)",
        "[10:00:00.300] output wlan0 a4:c1:38:12:34:56 at 10.0.0.7 and fe80::1c2:3ff:fe45:6789", ""]))
    t.socket("/var/run/wayland-0")

    t.write("/mnt/vendor/oem/version.ini", "[version]\nversion=V1.0\ndate=20260915\nserver=192.168.10.20\n")
    t.write("/mnt/vendor/oem/board.ini", "RGdsplus\n")
    t.write("/mnt/data/dmenu/dmenu_attr.ini", b"\0" * 184)
    t.write("/mnt/vendor/res2.ini", "")
    t.mkdir("/mnt/mod")
    t.write("/mnt/vendor/bin/bright.dge", b"\x7fELF\x02\x01\x01" + b"\0" * 11 + b"\xb7\x00" + b"\0" * 40, 0o755)
    t.write("/mnt/vendor/bin/dmenu.bin", b"\x7fELF\0\0 echo mem > /sys/power/state \0", 0o755)
    t.write("/mnt/vendor/ctrl/loadapp.sh", "#!/bin/sh\nwhile [ ! -f /tmp/stopAPP.ini ]; do /mnt/vendor/ctrl/dmenu_ln; "
                                           "done\n")
    t.write("/mnt/vendor/ctrl/dmenu_ln", "#!/bin/sh\n/mnt/vendor/bin/dmenu.bin\nsh /tmp/.next\n")
    t.write("/mnt/vendor/ctrl/sleep.sh", "#!/bin/sh\necho mem > /sys/power/state\n")
    t.write("/mnt/vendor/subscreen/launch.sh", "#!/bin/sh\necho 1 > /sys/class/anbernic_misc/runapp\n"
                                               "./subscreen.dge &\n")
    t.write("/mnt/vendor/sbin/gamecontrollerdb.txt", "1900b655010000000100000000010000,ANBERNIC,a:b0,\n")
    t.write("/mnt/mmc/Roms/APPS/Terminal.sh", "#!/bin/bash\n")
    t.write("/mnt/mmc/Roms/APPS/Imgs/Terminal.png", b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">II", 240, 180) +
            b"\x08\x06\0\0\0")
    t.write(rl.PROBE_SCRIPT, "#!/bin/bash\n%s\n" % rl.PROBE_MARK, 0o755)
    t.write(rl.PROBE_OUT, PROBE_OUTPUT)
    t.mkdir("/mnt/sdcard")
    t.mkdir("/userdata")
    t.write(rl.HOLD, "")
    t.write(rl.PROBE_PID, "4242\n")
    t.write(rl.PROBE_SIGNALS, "1764410000 TERM\n")

    t.write("/usr/share/fonts/dejavu/DejaVuSans.ttf", b"\0")
    t.write("/usr/share/fonts/dejavu/DejaVuSansMono.ttf", b"\0")
    for prog in ("curl", "evtest", "python3", "busybox", "stdbuf", "timeout", "bash"):
        t.write("/usr/bin/" + prog, "#!/bin/false\n", 0o755)
    t.link("/bin/bash", "../usr/bin/bash")
    t.write("/usr/bin/weston", b"\x7fELF\x02\x01\x01" + b"\0" * 11 + b"\xb7\x00" + b"\0" * 40, 0o755)
    t.link("/bin/sh", "../usr/bin/busybox")
    t.write("/usr/lib/libweston-10.so.0", b"\0")
    t.write("/.fake-run/weston", "weston 10.0.1\n")
    t.write("/.fake-run/busybox", "BusyBox v1.36.1 (2026-09-15 10:00:00 CST) multi-call binary.\n")
    t.write("/.fake-run/curl", "200")
    t.write("/.fake-run/uname", "aarch64\n")

    t.proc(1, "init", ["init"])
    t.proc(250, "sshd", ["/usr/sbin/sshd"])
    t.proc(300, "ntpd", ["/usr/sbin/ntpd", "-g"])
    t.proc(412, "weston", ["/usr/bin/weston", "--tty=2", "--log=/var/log/weston.log"],
           environ=("XDG_RUNTIME_DIR=/var/run", "WESTON_OUTPUT_FLOW=horizontal", "SECRET_TOKEN=hunter2weston",
                    "HOME=/root"), fds=("/dev/dri/card0", "/dev/input/event1", "socket:[123]"))
    t.proc(812, "dmenu.bin", ["/mnt/vendor/bin/dmenu.bin"], fds=("/dev/input/event5", "/dev/input/event0"))
    t.proc(4242, "bash", ["/bin/bash", rl.PROBE_SCRIPT])
    t.proc(520, "avahi-daemon", ["avahi-daemon: running [mydsplus-7f3a.local]"])
    return t


def build_cardputer(root):
    """The CardputerZero as the gate sees it; everything past the gate is a FIFO, so reading on would hang."""
    t = Tree(root)
    t.strs("/proc/device-tree/model", "Raspberry Pi Compute Module 0 Rev 1.0")
    t.strs("/proc/device-tree/compatible", "raspberrypi,model-zero-2-w", "brcm,bcm2837")
    for p in ("/proc/config.gz", "/proc/mounts", "/proc/bus/input/devices", "/etc/passwd", "/proc/meminfo"):
        t.fifo(p)
    return t


def snapshot(root):
    """Every path under root with its type, and a regular file's size, mtime and sha256, a link's target."""
    out = {}
    for dirpath, dirs, files in os.walk(root):
        for n in dirs + files:
            full = os.path.join(dirpath, n)
            st = os.lstat(full)
            rel = os.path.relpath(full, root)
            if stat.S_ISREG(st.st_mode):
                with open(full, "rb") as f:
                    out[rel] = ("file", st.st_size, st.st_mtime_ns, hashlib.sha256(f.read()).hexdigest())
            elif stat.S_ISLNK(st.st_mode):
                out[rel] = ("link", os.readlink(full))
            else:
                out[rel] = (stat.S_IFMT(st.st_mode), st.st_mtime_ns if stat.S_ISDIR(st.st_mode) else 0)
    return out


ENV = {"PATH": "/usr/bin:/bin", "HOME": "/root", "LANG": "C.UTF-8", "SECRET_TOKEN_ENV": "s3cr3t-env-value",
       "MY_PASSWORD": "pw-in-env-123", "SDL_VIDEODRIVER": "wayland"}


def run_device(root, local=False, no_net=False):
    a = argparse.Namespace(no_net=no_net, local=local)
    return rl.run_local(cr.SOURCE, cr.device_args(a, root=root, fake=True), timeout=TIMEOUT, env=dict(ENV))


def report(r, out, host=None):
    pc = {"stamp": "test", "python": "3", "local": bool(r.get("local")), "t0": time.time() - 1, "t1": time.time()}
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cr.report(r, pc, out, host=host)
    return code, buf.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "ds")
        self.out = os.path.join(self.tmp.name, "out")
        os.makedirs(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def outputs(self):
        texts = []
        for n in sorted(os.listdir(self.out)):
            with open(os.path.join(self.out, n)) as f:
                texts.append(f.read())
        return texts


class DSPlus(Base):
    @classmethod
    def setUpClass(cls):
        cls.ctmp = tempfile.TemporaryDirectory()
        cls.croot = os.path.join(cls.ctmp.name, "ds")
        os.makedirs(cls.croot)
        build_ds_plus(cls.croot)
        cls.before = snapshot(cls.croot)
        cls.r = run_device(cls.croot)
        cls.after = snapshot(cls.croot)
        cls.cout = os.path.join(cls.ctmp.name, "out")
        cls.code, cls.printed = report(cls.r, cls.cout)
        cls.lines = cls.printed.splitlines()
        cls.text = cls.printed

    @classmethod
    def tearDownClass(cls):
        cls.ctmp.cleanup()

    def has(self, *parts):
        for p in parts:
            self.assertIn(p, self.text, "summary lacks %r" % p)

    def line(self, start):
        found = [l for l in self.lines if l.startswith(start)]
        self.assertTrue(found, "no summary line starts %r" % start)
        return found

    def test_passes_and_writes_nothing(self):
        self.assertEqual(self.code, 0)
        self.assertNotIn("refused", self.r)
        self.assertEqual(self.r["errors"], {})
        self.assertEqual(self.before, self.after, "the check changed the fake DS+")

    def test_short_summary_naming_its_files(self):
        self.assertLess(len(self.lines), 60, "\n".join(self.lines))
        self.assertTrue(self.lines[-1].startswith("(all of it: "), self.lines[-1])
        self.assertIn("check-test.log and .json", self.lines[-1])
        self.assertEqual(sorted(os.listdir(self.cout)), ["check-test.json", "check-test.log"])

    def test_identity(self):
        self.has("C1 U23 model 'Rockchip RK3568 DEEP LP3 V10 Board'; compatible rockchip,rk3568-deep-lp3-v10 "
                 "rockchip,rk3568")
        self.has("firmware version=V1.0, date=20260915", "kernel 6.1.141 aarch64", "busybox v1.36.1", "RAM 953 MB")
        self.has("C1 U24 gate passed")
        self.has("C1 C3 L9 U24 board.ini 'RGdsplus'; the menu's dmenu_attr.ini 184 bytes; res2.ini yes, res3.ini no, "
                 "/mnt/mmc/dmenu.bin no, so dmenu_ln runs muos2.bin; mod folders: /mnt/mod")
        self.has("D3 U24 H15 an RG DS Plus, not an RG DS")
        self.has("C2 H4 boot_device 1 (the SD card); disks: mmcblk1: no mmcblk0, so no eMMC")
        self.assertEqual(cr.model_verdict(self.r)[0], "ds_plus")

    def test_serial_drivers_first(self):
        self.assertIn("C4 U11 cdc_acm: CONFIG_USB_ACM=y, built in", self.lines)
        first = [i for i, l in enumerate(self.lines) if l.startswith("C4 U11")][0]
        self.assertLess(first, 12, "the serial drivers should lead the facts")
        # A CH9102 isn't in ch341's table: it binds cdc_acm (docs/meshcore-flashing.md 6.2).
        self.has("C4 U12 [8.5.2] usb-serial: USB_SERIAL=y; CP210X=y FTDI_SIO=y PL2303=y",
                 "CH341 not set: a CH340/CH340K board (1a86:7523, 7522) would get no port; a CH9102 (1a86:55d4) "
                 "uses cdc_acm")
        self.assertNotIn("C5 U10 U11 U12", self.text, "no =m driver: no plug-in line")
        self.has("C5 U10 MODULES=y", "/lib/modules: 2 .ko (RTL8821CS.ko hci_uart.ko)",
                 "/usr/lib/modules: same as /lib/modules", "loaded: 8821cs",
                 "usb drivers: cdc_acm hub", "usb-serial: cp210x")
        self.assertEqual(self.r["C4"]["options"]["USB_ACM"], "y")
        self.assertEqual(self.r["C4"]["options"]["FB"], "n")
        self.assertIsNone(self.r["C4"]["options"]["DRM_FBDEV_EMULATION"])

    def test_display(self):
        self.has("fb0: none (no /dev/fb*", "FB not set, DRM_FBDEV_EMULATION absent, DRM_IGNORE_IOTCL_PERMIT=y",
                 "/dev/dri: card0 renderD128")
        self.has("C7 D3 connectors: DSI-1 connected/enabled/On 1024x768 | DSI-2 connected/enabled/On 1024x768 | "
                 "Writeback-1 unknown/disabled/Off -")
        self.has("weston: weston 10.0.1 (libweston-10.so.0); pid 412 (uid 0): /usr/bin/weston --tty=2 "
                 "--log=/var/log/weston.log; DRM held by card0 weston(412)")
        self.has("socket: /var/run/wayland-0 (socket); /var/run/0-runtime-dir: none; weston's "
                 "XDG_RUNTIME_DIR=/var/run, WAYLAND_DISPLAY=unset")
        self.has("WESTON_OUTPUT_FLOW horizontal in /etc/profile.d/myenv.sh",
                 "weston's environment has WESTON_OUTPUT_FLOW=horizontal; weston.ini")
        self.has("log /var/log/weston.log: Output 'DSI-1' enabled with head(s) DSI-1", "event1->DSI-1",
                 ".weston_drm.conf: none")
        self.has("C9 weston-info: no; wayland-info: no")
        b1 = self.line("C10 D23 D24 D25 backlight1:")[0]
        self.assertIn("30/255", b1)
        self.assertIn("DT /backlight1, the panel of dsi@fe070000 (top, by D23)", b1)
        b0 = self.line("C10 D23 D24 D25 backlight:")[0]
        self.assertIn("the panel of dsi@fe060000 (so the bottom, by D23)", b0)
        self.has("anbernic_misc: lcdswap=0 lcdoff=0 tpctrl=1 brightness=30 hallkey=1 runapp=0 boot_device=1 "
                 "openbor_volume=-; also motor; bright.dge: ELF 64-bit aarch64 (never run)")
        self.has("C13 L4 D21", "launch.sh: mentions runapp subscreen.dge", "loadapp.sh: mentions stopAPP")
        self.has("C14 D26 D27 console PSF fonts: none; /usr/share/fonts: 2 files: dejavu 2")

    def test_input(self):
        pad = self.line("C17 I1 I2 I3 I5 I8 event5 'ANBERNIC-rk3568-keys' (read by dmenu.bin(812)): ")[0]
        for p in ("keys 114-115 304-315", "abs Z RX RY RZ HAT0X HAT0Y", "FF rumble", "no EV_REP", "I2's ten: all",
                  "Menu 312: yes"):
            self.assertIn(p, pad)
        pk = self.line("C17 I1 I6 I19 event0 'rk805 pwrkey' (read by dmenu.bin(812)): ")[0]
        self.assertIn("keys 110-111 116", pk)
        self.assertIn("the lid as 110/111 (I6): yes", pk)
        ts = self.line("C17 I1 I11 I12 event1 'gt9xx-0' (read by weston(412)): ")[0]
        for p in ("keys 330", "MT_SLOT", "MT_X MT_Y MT_TRACKING_ID", "MT slots (protocol B)", "direct",
                  "DT max-x 1024 max-y 768"):
            self.assertIn(p, ts)
        self.line("C17 I1 I7 event4 'adc-keys' (read by nobody): keys 158")
        self.line("C17 I1 I4 event6 'dierct-keys-polled' (read by nobody): keys 317")
        self.line("C17 I1 event3 'rockchip-rk817 Headset' (read by nobody): no keys, sw 2 4")
        self.has("C18 I2 I3 I4 I7 DT keys: adc-keys 158(back); dierct-keys-polled 317; gpio-keys-polled 304(a) "
                 "305(b) 306(y) 307(x) 308(l1) 309(r1) 310(select) 311(start) 312(menu) 314(l2) 315(r2)",
                 "C22 I9 the gamepad's SDL entry (1900b655), for the record: sbin 1 lines")
        ev5 = [e for e in self.r["C17"]["events"] if e["event"] == "event5"][0]
        self.assertEqual(ev5["caps"]["key"], [114, 115] + list(range(304, 316)))
        self.assertEqual(ev5["caps"]["ev"], [0, 1, 3, 21])

    def test_files(self):
        self.has("mounts: / ext4 rw | /mnt/ports ext4 rw NOEXEC | /mnt/vendor ext4 rw | /userdata ext4 rw | "
                 "/mnt/mmc vfat rw | /tmp tmpfs rw")
        self.has("/mnt/sdcard: nothing mounted there", "/userdata ", "/mnt/mmc ")
        self.has("HOME=/root (/etc/passwd says /root); /root/.config: no; /root/.cache: no; /root/.ssh: d")
        self.has("sshd_config: PermitRootLogin yes; PasswordAuthentication yes (commented); sshd sshd(250)")
        self.has("CA: Go would have 2 roots: 2 from /etc/ssl/certs/ca-certificates.crt (0 kB), 0 more from "
                 "/etc/ssl/certs (2 entries), no /etc/pki/tls/certs")
        self.assertNotIn("8.7.2 decides", self.text)
        self.has("HEAD: flasher.meshcore.io HTTP 200 | zephcore.meshcore.dev HTTP 200 | github.com HTTP 200")
        self.has("C30 L22 L25 clock: the DS+ said", "adjtimex not asked", "RTC rk808-rtc 2026-11-29 10:00:00",
                 "time sync: ntpd(300)")
        self.has("tools: sh -> busybox, bash yes, timeout yes, stdbuf yes, evtest yes, curl yes",
                 "TF1 Apps: 2 scripts, icons 240x180 x1")

    def test_usb_and_power(self):
        self.has("C34 U14 U15 serial ports now: ttyACM0 (by-id usb-RAKwireless_<serial>-if00)"
                 "; modem/brltty/getty: none; ModemManager: no; udevd/mdev daemon: none; hotplug: /sbin/mdev")
        self.has("C35 U16 U17 U18 [8.5.4] power: battery (Battery) 71% Discharging | cw2015-battery (Battery) 85% "
                 "Discharging | ac (Mains) offline | usb (USB) offline; the menu's percentage: hands battery")
        self.has("sleep: state 'freeze mem'; mem_sleep 's2idle [deep]'; autosleep ''; wake_lock file: no "
                 "(PM_WAKELOCKS not set, PM_AUTOSLEEP absent)")
        sl = self.line("C36 I19 scripts that sleep it:")[0]
        self.assertIn("/mnt/vendor/ctrl/sleep.sh: echo mem > /sys/power/state", sl)
        self.assertNotIn("dmenu.bin", sl, "a program among the text files")
        # The programs, as bytes (grep -rl lists them too): names only, never their bytes.
        pl = self.line("C36 I15 I19 programs that name it (by bytes, file names only): ")[0]
        self.assertIn("/mnt/vendor/bin/dmenu.bin (/sys/power/state, echo mem)", pl)
        self.assertNotIn("bright.dge", pl)
        self.assertEqual(self.r["C36"]["programs"]["hits"], [{"file": "/mnt/vendor/bin/dmenu.bin",
                                                              "patterns": ["/sys/power/state", "echo mem"]}])
        self.has("C37 U5 debugfs not mounted")

    def test_probe_folded_in(self):
        self.has("C15 L5 L6 L3 probe output (Sat Nov 29 10:00:00 UTC 2026, complete): uid=0(root) gid=0(root) "
                 "groups=0(root); HOME=[/root]; pwd /mnt/mmc/Roms/APPS; umask 0022")
        self.has("stdout -> /tmp/app.log, stderr -> /tmp/app.log; parent: /bin/sh /mnt/vendor/ctrl/dmenu_ln; "
                 "XDG_RUNTIME_DIR=/var/run WESTON_OUTPUT_FLOW=horizontal; 1 not allowlisted (names in the JSON)")
        self.has("beside it: dmenu.bin no, loadapp 345, subscreen 900, portsCtrl no, weston 412; lcdswap=0 lcdoff=0 "
                 "tpctrl=1 runapp=1")
        self.has("C15 I15 L22 input/DRM holders: weston(412) dri/card0,input/event1; Wi-Fi: connected enabled")
        # QUIT is bash's own: never named as ignored when it started.
        self.has("C16 I17 I21 hold flag: on; probe pid 4242: running; signals: 1764410000 TERM; its last hold: "
                 "1764410000 TERM")
        env = self.r["probe"]["out"]["env"]
        self.assertEqual(env["names_only"], ["SECRET_PROBE_VAR"])
        self.assertNotIn("SECRET_PROBE_VAR", env["values"])
        self.assertTrue(self.r["probe"]["script_marked"])

    def test_environment_by_allowlist(self):
        env = self.r["C26"]["env"]
        self.assertEqual(env["values"]["HOME"], "/root")
        self.assertEqual(env["values"]["SDL_VIDEODRIVER"], "wayland")
        self.assertIn("SECRET_TOKEN_ENV", env["names_only"])
        self.assertIn("MY_PASSWORD", env["names_only"])
        wenv = self.r["C8"]["procs"][0]["env"]
        # WESTON_OUTPUT_FLOW is on the owner's list with its value (their answer); a secret stays a name.
        self.assertEqual(wenv["values"], {"HOME": "/root", "WESTON_OUTPUT_FLOW": "horizontal",
                                          "XDG_RUNTIME_DIR": "/var/run"})
        self.assertEqual(wenv["names_only"], ["SECRET_TOKEN"])

    def test_privacy(self):
        texts = [self.printed]
        for n in os.listdir(self.cout):
            with open(os.path.join(self.cout, n)) as f:
                texts.append(f.read())
        everything = "\n".join(texts)
        for secret, where in SECRETS.items():
            self.assertNotIn(secret, everything, "leaked: %s (%s)" % (secret, where))
        self.assertNotIn("NEVERREADSERIAL", everything, "a serial_number file or the DT serial was read")
        self.assertIn("<serial>", everything)
        self.assertIn("<ip>", everything)
        self.assertIn("<mac>", everything)
        self.assertIn("MY_API_TOKEN=<masked>", everything)

    def test_json_is_whole(self):
        with open(os.path.join(self.cout, "check-test.json")) as f:
            j = json.load(f)
        dev = j["device"]
        for k in ("C1", "C2", "C4", "C5", "C6", "C7", "C8", "C9", "C10", "C11", "C13", "C14", "C17", "C18", "C21",
                  "C22", "C25", "C26", "C27", "C28", "C29", "C30", "C34", "C35", "C36", "C37", "probe", "raw"):
            self.assertIn(k, dev)
        self.assertEqual([c["name"] for c in dev["C7"]], ["card0-DSI-1", "card0-DSI-2", "card0-Writeback-1"])
        self.assertTrue(dev["gate"]["ok"])
        self.assertIn("/etc/init.d/S60launch", dev["raw"])
        self.assertEqual(j["pc"]["stamp"], "test")

    def test_who_has_the_devices_open(self):
        # C21's own line, from this ssh (C15 has the same inside an app).
        self.has("C21 I15 I19 who has them open now (from this ssh; C15 says inside an app): event0 dmenu.bin(812); "
                 "event1 weston(412); event5 dmenu.bin(812); DRM card0 weston(412)")

    def test_avahi_title_masked(self):
        # avahi-daemon titles itself "avahi-daemon: running [<name>.local]": the name never leaves the DS+.
        self.assertEqual([p["cmdline"] for p in self.r["C26"]["avahi"]], ["avahi-daemon: running [<hostname>]"])
        self.has("avahi avahi-daemon(520)")

    def test_readers_not_read_are_not_nobody(self):
        r = json.loads(json.dumps(self.r))
        r.pop("C21")
        r["errors"]["deadline"] = "the check ran out of its 150 s and stopped there"
        text = "\n".join(cr.summarize(r, {"t0": time.time() - 1, "t1": time.time()}))
        self.assertIn("C21 I15 I19 who has the input and DRM devices open: not read (see errors)", text)
        self.assertIn("event5 'ANBERNIC-rk3568-keys' (readers not read)", text)
        self.assertIn("DRM held by ? (C21 not read)", text)
        self.assertNotIn("nobody", text)


class Gate(Base):
    def test_refuses_without_anbernic_misc(self):
        t = Tree(self.root)
        t.strs("/proc/device-tree/compatible", "rockchip,rk3568-evb", "rockchip,rk3568")
        t.fifo("/proc/config.gz")
        r = run_device(self.root)
        self.assertEqual(sorted(r), ["gate", "refused"])
        self.assertFalse(r["gate"]["anbernic_misc"])
        code, printed = report(r, self.out)
        self.assertEqual(code, 1)
        self.assertIn("REFUSED: this is not an RG DS Plus: it has no /sys/class/anbernic_misc", printed)
        self.assertIn("Nothing more was read on it.", printed)

    def test_refuses_another_soc(self):
        t = Tree(self.root)
        t.mkdir("/sys/class/anbernic_misc")
        t.strs("/proc/device-tree/compatible", "anbernic,rg353", "rockchip,rk3566")
        t.fifo("/proc/config.gz")
        r = run_device(self.root)
        self.assertTrue(r["refused"])
        self.assertIn("doesn't list rockchip,rk3568 (it lists anbernic,rg353 rockchip,rk3566)",
                      rl.gate_words(r["gate"]))

    def test_refuses_the_cardputer(self):
        build_cardputer(self.root)
        before = snapshot(self.root)
        r = run_device(self.root)
        self.assertEqual(sorted(r), ["gate", "refused"])
        self.assertEqual(r["gate"]["model"], "Raspberry Pi Compute Module 0 Rev 1.0")
        self.assertEqual(snapshot(self.root), before)
        code, printed = report(r, self.out)
        self.assertEqual(code, 1)
        self.assertIn("'Raspberry Pi Compute Module 0 Rev 1.0'", printed)
        self.assertIn("It looks like the CardputerZero: its own check is make device-check.", printed)

    def test_local_reads_on_without_the_gate(self):
        build_cardputer(self.root)
        for p in ("/proc/config.gz", "/proc/mounts", "/proc/bus/input/devices", "/etc/passwd", "/proc/meminfo"):
            os.remove(self.root + p)
        r = run_device(self.root, local=True, no_net=True)
        self.assertTrue(r["local"])
        self.assertFalse(r["gate"]["ok"])
        self.assertEqual(r["C29"]["net"], "skipped (--no-net)")
        code, printed = report(r, self.out)
        self.assertEqual(code, 0)
        self.assertTrue(printed.startswith("LOCAL SMOKE TEST: this machine is NOT an RG DS Plus."), printed[:200])
        self.assertIn("gate OFF (--local): anbernic_misc no, rockchip,rk3568 no", printed)
        self.assertIn("clock: the machine said", printed)
        self.assertTrue(os.path.exists(os.path.join(self.out, "check-local-test.log")))


class Models(Base):
    def test_rg_ds_told_apart(self):
        build_ds_plus(self.root, modes=("640x480", "640x480"), touch=(640, 480))
        r = run_device(self.root)
        self.assertEqual(cr.model_verdict(r)[0], "rg_ds")
        code, printed = report(r, self.out)
        self.assertIn("D3 U24 H15 LOOKS LIKE AN RG DS, not a DS+: DSI modes DSI-1 640x480 DSI-2 640x480", printed)
        self.assertIn("DT max-x 640 max-y 480", printed)

    def test_weston_script_is_not_asked(self):
        build_ds_plus(self.root)
        Tree(self.root).write("/usr/bin/weston", "#!/bin/sh\nexec /usr/bin/weston.real \"$@\"\n", 0o755)
        r = run_device(self.root)
        self.assertIsNone(r["C8"]["version"])
        code, printed = report(r, self.out)
        self.assertIn("weston: not asked (/usr/bin/weston is script, /bin/sh, not a program)", printed)

    def test_one_panel_is_unknown(self):
        build_ds_plus(self.root, modes=("1024x768", "640x480"))
        r = run_device(self.root)
        self.assertEqual(cr.model_verdict(r)[0], "unknown")


class Scrub(unittest.TestCase):
    def test_masks(self):
        s = rl.scrub
        self.assertEqual(s("at 192.168.1.5."), "at <ip>.")
        self.assertEqual(s("inet6 fe80::1c2:3ff:fe45:6789/64"), "inet6 <ip>/64")
        self.assertEqual(s("2001:db8:0:0:0:0:0:1"), "<ip>")
        self.assertEqual(s("ether a4:c1:38:12:34:56 brd"), "ether <mac> brd")
        self.assertEqual(s("androidboot.serialno=ABC123 rw"), "androidboot.serialno=<serial> rw")
        # Only the maker stays: udev turns a space in a serial into "_", so it can't be told from the product.
        self.assertEqual(s("usb-Espressif_USB_JTAG_serial_debug_unit_F4:12:FA:00:11:22-if00"),
                         "usb-Espressif_<serial>-if00")
        self.assertEqual(s("usb-Silicon_Labs_CP2102_Bridge_0001-if00-port0"), "usb-Silicon_<serial>-if00-port0")
        self.assertEqual(s("usb-Seeed_XIAO_nRF52840_A1B2_C3D4-if00"), "usb-Seeed_<serial>-if00")
        self.assertEqual(s('psk="hunter2"'), "psk=<masked>")
        self.assertEqual(s("ssid=MyNet"), "ssid=<ssid>")
        self.assertEqual(s("export WIFI_SSID=MyNet"), "export WIFI_SSID=<ssid>")
        self.assertEqual(s('ssid="My Home Net" next'), "ssid=<ssid> next")
        self.assertEqual(s("SSID: My Home Net"), "SSID: <ssid>")
        self.assertEqual(s("bssid=a4:c1:38:12:34:56"), "bssid=<mac>")
        self.assertEqual(s("server=192.168.10.20"), "server=<ip>")
        self.assertEqual(s("connected via 192.168.1.77)"), "connected via <ip>)")
        self.assertEqual(s("export GITHUB_TOKEN=abc"), "export GITHUB_TOKEN=<masked>")

    def test_leaves_the_facts(self):
        s = rl.scrub
        for keep in ("version=V1.0.0.1", "firmware 2.0.1.3 build", "fw_version=1.0.0.1", "x 300.1.2.3",
                     "[10:00:00.123] Output 'DSI-1'", "CONFIG_USB_SERIAL_CP210X=y", "PasswordAuthentication yes",
                     "kernel 6.1.141", "1024x768", "usb 1-1: new full-speed USB device", "303a:1001",
                     "std::string", "BusyBox v1.36.1", "HOME=/root (/etc/passwd says /root)"):
            self.assertEqual(s(keep), keep)


class Probe(unittest.TestCase):
    def test_unmarked_output_is_not_read(self):
        d = rl.LIB["parse_probe"]("@@ id\nuid=0(root)\n")
        self.assertFalse(d["marked"])
        self.assertEqual(d["sections"], {})

    def test_cut_short(self):
        d = rl.LIB["parse_probe"](rl.PROBE_MARK + "\n@@ id\nuid=0(root)\n")
        self.assertTrue(d["marked"])
        self.assertFalse(d["complete"])
        self.assertEqual(d["sections"]["id"], ["uid=0(root)"])


class SSHWords(unittest.TestCase):
    def test_key_login(self):
        # The DS+'s address as the owner gave it, so the command can be pasted (their answer).
        w = rl.why_ssh_failed("root@192.168.1.50", 255, "root@192.168.1.50: Permission denied (publickey,password).")
        self.assertIn("ssh-copy-id root@192.168.1.50`", w)
        self.assertIn("ssh said: root@192.168.1.50: Permission denied", w)
        self.assertIn("root password, root: yours to type", w)
        self.assertIn("`passwd`", w)
        self.assertNotIn("<address>", w)

    def test_others(self):
        w = rl.why_ssh_failed("root@10.1.2.3", 255, "ssh: connect to host 10.1.2.3 port 22: Connection timed out")
        self.assertIn("lid", w)
        self.assertIn("ssh said: ssh: connect to host 10.1.2.3 port 22", w)
        self.assertIn("no ssh server",
                      rl.why_ssh_failed("root@h", 255, "ssh: connect to host h port 22: Connection refused"))
        self.assertIn("ssh-keygen -R h`", rl.why_ssh_failed(
            "root@h", 255, "WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! ... identification has changed"))
        self.assertEqual(rl.why_ssh_failed("root@h", 1, "whatever"), "")

    def test_cardputer_words_unchanged(self):
        w = dl.why_ssh_failed("CardPuter", 255, "void@cardputer: Permission denied (publickey).")
        self.assertIn("`ssh-copy-id CardPuter`", w)
        self.assertIn("void's password", w)
        sig = inspect.signature(dl.run_device_python)
        self.assertIsNone(sig.parameters["why"].default)
        self.assertIsNone(sig.parameters["no_python"].default)


class CLI(unittest.TestCase):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        code = None
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cr.main(argv)
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_empty_host_says_how(self):
        for argv in (["check", "--host", ""], ["check"], ["probe", "install", "--host", " "], ["hands", "touch"]):
            code, out, err = self.run_main(argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("No DS+ address", err)
            self.assertIn("RGDS=root@<address>", err)

    def test_hands_needs_a_terminal(self):
        for step in cr.HANDS:
            with mock.patch.object(sys, "stdin", io.StringIO("")):
                code, out, err = self.run_main(["hands", step, "--host", "root@ds"])
            self.assertEqual(code, 2, step)
            self.assertIn("runs only in a terminal", err)
            self.assertIn("make device-hands-rgds STEP=%s RGDS=root@ds." % step, err)

    def test_steps_named_once(self):
        self.assertEqual(list(cr.HANDS), list(cr.STEPS))

    def test_hands_needs_a_step(self):
        code, out, err = self.run_main(["hands", "", "--host", "root@ds"])
        self.assertEqual(code, 2)
        self.assertIn("STEP=<step>", err)
        self.assertIn("touch (C24", err)

    def test_local_and_host_conflict(self):
        code, out, err = self.run_main(["check", "--local", "--host", "root@ds"])
        self.assertEqual(code, 2)


PROBE_SH = os.path.join(HERE, "rgds", "meshflash-probe.sh")


def code_lines(path):
    """A shell script's lines without its comments."""
    out = []
    with open(path) as f:
        for line in f:
            s = line.strip()
            if s and not s.startswith("#"):
                out.append(s)
    return out


def changed(before, after):
    """The paths a run created, changed or removed: files and links, and folders whose entries changed."""
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k) and
                  not k.startswith(".fake-run"))


def default_signals():
    # The probe's traps can't catch a signal it was started with ignored (a test runner under nohup, say).
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, signal.SIG_DFL)


class ProbeScript(unittest.TestCase):
    """The probe's text: its mark, what it may write, the owner's allowlist."""

    @classmethod
    def setUpClass(cls):
        with open(PROBE_SH) as f:
            cls.text = f.read()
        cls.lines = cls.text.splitlines()
        cls.code = code_lines(PROBE_SH)

    def test_bash_syntax(self):
        p = subprocess.run(["bash", "-n", PROBE_SH], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10)
        self.assertEqual(p.returncode, 0, p.stdout)

    def test_mark_lines(self):
        self.assertEqual(self.lines[0], "#!/bin/bash")
        self.assertEqual(self.lines[1], rl.PROBE_MARK)
        self.assertIn("MARK='%s'" % rl.PROBE_MARK, self.lines)
        self.assertTrue(os.access(PROBE_SH, os.X_OK))
        self.assertTrue(all(len(l) <= 120 for l in self.lines))

    def test_writes_only_its_own_files(self):
        allowed = {'"$out"', '"$SIGS"', '"$PIDF"', "/dev/null", "&1"}
        for line in self.code:
            line = re.sub(r"\(\(.*\)\)", "", line)  # arithmetic: its >> is a shift
            for m in re.finditer(r"(?<![<\w-])(\d?>>?)\s*(\"\$\w+\"|&\d|[^\s;|)&]+)", line):
                self.assertIn(m.group(2), allowed, "a write to %s: %s" % (m.group(2), line))
            if re.search(r"\brm\b", line):
                self.assertIn('rm -f "$PIDF"', line, line)
        joined = "\n".join(self.code)
        for word in ("mv", "cp", "mkdir", "touch", "tee", "dd", "ln", "chmod", "chown", "kill", "pkill", "killall",
                     "mount", "umount", "dmesg", "ip", "ifconfig", "iw", "iwconfig", "wpa_cli", "evtest", "sed",
                     "weston-info", "wayland-info", "bright.dge", "reboot", "poweroff", "sysctl", "printf"):
            self.assertNotRegex(joined, r"(?<![\w./-])%s(?![\w.-])" % re.escape(word), word)
        self.assertNotIn("<<", joined, "a here-document or here-string (a temporary file in older bash)")
        # nmcli runs twice, for its state words alone (never `nmcli device` or anything naming a network).
        self.assertEqual(re.findall(r"\$TO (nmcli[^\n]*?) 2>", joined), ["nmcli -t -f STATE general",
                                                                        "nmcli radio wifi"])
        self.assertEqual(joined.count("nmcli"), joined.count("$TO nmcli") + joined.count("command -v nmcli") +
                         joined.count("(no nmcli)") + joined.count("fake-run/nmcli"))

    def test_allowlist_is_the_owners(self):
        i = next(i for i, l in enumerate(self.code) if l.startswith("HOME|USER"))
        line = self.code[i]
        while line.endswith("|\\"):  # a pattern list wrapped with a backslash
            i += 1
            line = line[:-1] + self.code[i].strip()
        names = set(line.rstrip(")").split("|"))
        want = set(rl.LIB["ENV_NAMES"]) | set(p + "*" for p in rl.LIB["ENV_PREFIXES"])
        self.assertEqual(names, want)


class ProbeRun(Base):
    """The probe run with bash against a fake DS+ (MESHFLASH_PROBE_ROOT), as the menu would start it."""

    def setUp(self):
        super().setUp()
        self.root = os.path.realpath(self.root)
        self.t = build_ds_plus(self.root)
        for p in (rl.PROBE_OUT, rl.PROBE_PID, rl.PROBE_SIGNALS, rl.HOLD):
            os.remove(self.root + p)
        os.remove(self.root + rl.PROBE_SCRIPT)
        shutil.copy(PROBE_SH, self.root + rl.PROBE_SCRIPT)
        self.t.write("/.fake-run/nmcli", "connected\nenabled\nMyHomeNetwork\n192.168.1.4/24\n")
        self.t.write("/tmp/.next", "/mnt/vendor/subscreen/launch.sh apk apps 0 &\n%s\n" % rl.PROBE_SCRIPT)
        self.out_path = self.root + rl.PROBE_OUT

    def run_probe(self):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": "/root", "XDG_RUNTIME_DIR": "/var/run",
               "MESHFLASH_PROBE_ROOT": self.root, "SECRET_TOKEN_X": "leakme-probe-env", "WIFI_PSK": "hunter2psk"}
        return subprocess.run(["bash", self.root + rl.PROBE_SCRIPT], env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=TIMEOUT, preexec_fn=default_signals,
                              cwd=self.root + rl.APPS)

    def output(self):
        with open(self.out_path) as f:
            return f.read()

    def test_writes_its_output_and_nothing_else(self):
        before = snapshot(self.root)
        p = self.run_probe()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout + p.stderr, b"", "it printed outside its file")
        self.assertEqual(changed(before, snapshot(self.root)),
                         sorted([os.path.relpath(self.out_path, self.root), "mnt/mmc/Roms/APPS"]))
        text = self.output()
        for leak in ("leakme-probe-env", "hunter2psk", "MyHomeNetwork", "192.168.1.4"):
            self.assertNotIn(leak, text)
        d = rl.LIB["parse_probe"](text)
        self.assertTrue(d["marked"] and d["complete"], text[:300])
        for sec in ("date", "id", "pwd", "home", "umask", "env", "fd", "self", "parent", "ancestors", "next", "ps",
                    "misc", "holders", "wifi", "end"):
            self.assertIn(sec, d["order"])
        self.assertNotIn("hold", d["order"])
        self.assertEqual(d["env"]["values"]["XDG_RUNTIME_DIR"], "/var/run")
        self.assertIn("SECRET_TOKEN_X", d["env"]["names_only"])
        self.assertIn("WIFI_PSK", d["env"]["names_only"])
        self.assertEqual(d["wifi"], ["connected", "enabled"])
        s = d["sections"]
        self.assertEqual(s["home"], ["HOME=[/root]"])
        self.assertEqual(s["pwd"], [rl.APPS.replace("/mnt", self.root + "/mnt", 1)])
        self.assertIn("weston 412 /usr/bin/weston --tty=2 --log=/var/log/weston.log", s["ps"])
        self.assertIn("dmenu.bin 812 /mnt/vendor/bin/dmenu.bin", s["ps"])
        self.assertIn("loadapp -", s["ps"])
        self.assertIn("412 weston dri/card0,input/event1 /usr/bin/weston --tty=2 --log=/var/log/weston.log",
                      s["holders"])
        self.assertIn("812 dmenu.bin input/event5,input/event0 /mnt/vendor/bin/dmenu.bin", s["holders"])
        self.assertEqual(d["misc"], {"lcdswap": "0", "lcdoff": "0", "tpctrl": "1", "runapp": "0"})
        self.assertEqual(s["next"][1], rl.PROBE_SCRIPT)
        self.assertTrue({"0", "1", "2"} <= set(d["fd"]))
        self.assertTrue(any(l.startswith("SigIgn ") for l in s["self"]))

    def test_check_folds_it_in(self):
        self.assertEqual(self.run_probe().returncode, 0)
        r = run_device(self.root)
        code, printed = report(r, self.out)
        self.assertIn("C15 L4 D21 beside it: dmenu.bin 812, loadapp no, subscreen no, portsCtrl no, weston 412; "
                      "lcdswap=0 lcdoff=0 tpctrl=1 runapp=0", printed)
        self.assertIn("C15 I15 L22 input/DRM holders: weston(412) dri/card0,input/event1; dmenu.bin(812) "
                      "input/event5,input/event0; Wi-Fi: connected enabled", printed)
        self.assertIn("C16 I17 I21 hold flag: off; probe pid -: not running; signals: none recorded", printed)

    def test_never_overwrites_a_file_not_its_own(self):
        self.t.write(rl.PROBE_OUT, "my own notes\n")
        before = snapshot(self.root)
        p = self.run_probe()
        self.assertEqual(p.returncode, 3)
        self.assertEqual(snapshot(self.root), before)

    def test_holds_and_logs_signals(self):
        self.t.write(rl.HOLD, "")
        # The fake tick: TERM, HUP and INT to the probe, one a tick, then the flag removed. No sleep anywhere.
        self.t.write("/.fake-run/tick", "#!/bin/sh\nR=%s\nn=$(cat \"$R/.fake-run/count\" 2>/dev/null || echo 0)\n"
                     "n=$((n + 1))\necho $n > \"$R/.fake-run/count\"\ncase $n in\n"
                     "1) cat \"$R%s\" > \"$R/.fake-run/seen-pid\"; kill -TERM $PPID ;;\n2) kill -HUP $PPID ;;\n"
                     "3) kill -INT $PPID ;;\n*) rm -f \"$R%s\" ;;\nesac\n" % (shlex.quote(self.root), rl.PROBE_PID,
                                                                            rl.HOLD), 0o755)
        self.t.write("/.fake-run/limit", "900\n")
        before = snapshot(self.root)
        p = self.run_probe()
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(self.root + "/.fake-run/seen-pid") as f:
            pid = f.read().strip()
        self.assertTrue(pid.isdigit())
        with open(self.root + rl.PROBE_SIGNALS) as f:
            sigs = f.read().split("\n")
        self.assertEqual([l.split()[1] for l in sigs if l], ["TERM", "HUP", "INT"])
        self.assertFalse(os.path.exists(self.root + rl.PROBE_PID))
        hold = rl.LIB["parse_probe"](self.output())["sections"]["hold"]
        self.assertEqual(hold[0].split()[0::2], ["start", "pid", "limit"])
        self.assertEqual(hold[0].split()[5], "900")
        self.assertEqual(hold[0].split()[3], pid)
        self.assertEqual([l.split()[1] for l in hold[1:4]], ["TERM", "HUP", "INT"])
        self.assertTrue(hold[-1].endswith("the hold flag was removed"), hold)
        rel = lambda p: os.path.relpath(self.root + p, self.root)  # noqa: E731
        self.assertEqual(changed(before, snapshot(self.root)),
                         sorted([rel(rl.PROBE_OUT), rel(rl.PROBE_SIGNALS), rel(rl.HOLD), rel(rl.WORK),
                                 "mnt/mmc/Roms/APPS"]))

    def test_holds_no_longer_than_its_limit(self):
        self.t.write(rl.HOLD, "")
        self.t.write("/.fake-run/limit", "0\n")
        p = self.run_probe()
        self.assertEqual(p.returncode, 0, p.stderr)
        hold = rl.LIB["parse_probe"](self.output())["sections"]["hold"]
        self.assertTrue(hold[-1].endswith("the time limit (0 s) passed"), hold)
        self.assertTrue(os.path.exists(self.root + rl.HOLD))
        self.assertFalse(os.path.exists(self.root + rl.PROBE_PID))
        self.assertFalse(os.path.exists(self.root + rl.PROBE_SIGNALS))


FAKE_SSH = r'''#!%s
# A stand-in for ssh in the tests: it logs its arguments and runs the command here, against the fake DS+ tree.
# FAKE_FSIZE caps the size of any file the program writes (RLIMIT_FSIZE): a card that fills up mid-write.
import os, resource, shlex, subprocess, sys
args = sys.argv[1:]
with open(os.environ["FAKE_SSH_LOG"], "a") as f:
    f.write(repr(args) + "\n")
i = 0
while args[i].startswith("-"):
    i += 2 if args[i] in ("-o", "-p", "-i", "-l") else 1
words = shlex.split(args[i + 1])
assert words[0] == "python3", words

def cap():
    n = os.environ.get("FAKE_FSIZE")
    if n:
        resource.setrlimit(resource.RLIMIT_FSIZE, (int(n), int(n)))

sys.exit(subprocess.call([sys.executable, "-I"] + words[1:] + ["--root", os.environ["FAKE_DS_ROOT"], "--fake"],
                         preexec_fn=cap))
'''


class ProbeActions(Base):
    """probe install, remove, hold and release, through a fake ssh that runs the device program here."""

    def setUp(self):
        super().setUp()
        self.root = os.path.realpath(self.root)
        self.t = build_ds_plus(self.root)
        for p in (rl.PROBE_SCRIPT, rl.PROBE_OUT, rl.PROBE_PID, rl.PROBE_SIGNALS, rl.HOLD):
            os.remove(self.root + p)
        bindir = os.path.join(self.tmp.name, "bin")
        os.makedirs(bindir)
        with open(os.path.join(bindir, "ssh"), "w") as f:
            f.write(FAKE_SSH % sys.executable)
        os.chmod(os.path.join(bindir, "ssh"), 0o755)
        self.sshlog = os.path.join(self.tmp.name, "ssh.log")
        env = {"PATH": bindir + os.pathsep + os.environ.get("PATH", ""), "FAKE_DS_ROOT": self.root,
               "FAKE_SSH_LOG": self.sshlog}
        self.patches = [mock.patch.dict(os.environ, env), mock.patch.object(rl, "OUT", self.out)]
        for m in self.patches:
            m.start()

    def tearDown(self):
        for m in reversed(self.patches):
            m.stop()
        super().tearDown()

    def probe(self, action):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cr.main(["probe", action, "--host", "root@fake-ds"])
            except SystemExit as e:
                code = e.code
        return code, out.getvalue() + err.getvalue()

    def read(self, p):
        with open(self.root + p, "rb") as f:
            return f.read()

    def test_install(self):
        before = snapshot(self.root)
        code, said = self.probe("install")
        self.assertEqual(code, 0, said)
        with open(PROBE_SH, "rb") as f:
            self.assertEqual(self.read(rl.PROBE_SCRIPT), f.read())
        self.assertIn("Installed %s" % rl.PROBE_SCRIPT, said)
        self.assertIn("the same as scripts/device/rgds/meshflash-probe.sh", said)
        self.assertIn("Next, on the DS+: Applications -> Apps -> meshflash-probe.", said)
        self.assertEqual(changed(before, snapshot(self.root)), ["mnt/mmc/Roms/APPS", "mnt/mmc/Roms/APPS/meshflash-"
                                                                                     "probe.sh"])
        with open(self.sshlog) as f:
            log = f.read()
        self.assertIn("'BatchMode=yes'", log)
        self.assertIn("'root@fake-ds'", log)
        # The owner's answer: the DS+'s address is printed as given, so the next command can be pasted.
        self.assertIn("make device-probe-rgds ACTION=hold RGDS=root@fake-ds first", said)
        self.assertNotIn("<address>", said)
        self.assertTrue(any(n.startswith("probe-install-") for n in os.listdir(self.out)))
        code, said = self.probe("install")
        self.assertEqual(code, 0, said)
        self.assertIn("Replaced %s" % rl.PROBE_SCRIPT, said)

    def test_install_refuses_files_not_its_own(self):
        for path, data in ((rl.PROBE_SCRIPT, "#!/bin/bash\necho my own app\n"), (rl.PROBE_OUT, "notes\n"),
                           (rl.PROBE_OUT, "")):
            self.t.write(path, data)
            before = snapshot(self.root)
            code, said = self.probe("install")
            self.assertEqual(code, 1, said)
            self.assertIn("REFUSED, nothing changed on the DS+: %s is there and doesn't carry the probe's mark "
                          "line" % path, said)
            # What it holds, and the owner's own way to look at it and delete it.
            self.assertIn("%s: %d bytes, first line %r. See it: ssh root@fake-ds cat %s." % (
                path, len(data), data.split("\n")[0], path), said)
            self.assertIn("delete it yourself (your call): ssh root@fake-ds rm %s" % path, said)
            self.assertEqual(snapshot(self.root), before)
            os.remove(self.root + path)
        # A file of that name from an older tool is no business of this one: never written, never removed.
        self.t.write(rl.PROBE_SCRIPT + ".new", "half a copy\n")
        self.assertEqual(self.probe("install")[0], 0)
        self.assertEqual(self.probe("remove")[0], 0)
        self.assertEqual(self.read(rl.PROBE_SCRIPT + ".new"), b"half a copy\n")

    def test_install_refuses_while_the_probe_runs(self):
        self.t.write(rl.PROBE_PID, "4242\n")  # the tree's process 4242 runs the probe
        code, said = self.probe("install")
        self.assertEqual(code, 1)
        self.assertIn("the probe is running now (pid 4242", said)

    def test_install_refuses_without_the_card(self):
        with open(self.root + "/proc/mounts") as f:
            mounts = [l for l in f.read().splitlines() if " /mnt/mmc " not in l]
        self.t.write("/proc/mounts", "\n".join(mounts) + "\n")
        before = snapshot(self.root)
        code, said = self.probe("install")
        self.assertEqual(code, 1)
        self.assertIn("/mnt/mmc (TF1's ROMS partition) isn't mounted", said)
        self.assertEqual(snapshot(self.root), before)

    def test_remove_only_what_is_marked(self):
        self.assertEqual(self.probe("install")[0], 0)
        self.t.write(rl.PROBE_OUT, "my notes\n")
        before = snapshot(self.root)
        code, said = self.probe("remove")
        self.assertEqual(code, 1)
        self.assertIn("%s is there and doesn't carry" % rl.PROBE_OUT, said)
        self.assertEqual(snapshot(self.root), before)
        self.t.write(rl.PROBE_OUT, rl.PROBE_MARK + "\n@@ end\n")
        code, said = self.probe("remove")
        self.assertEqual(code, 0, said)
        self.assertFalse(os.path.exists(self.root + rl.PROBE_SCRIPT))
        self.assertFalse(os.path.exists(self.root + rl.PROBE_OUT))
        self.assertIn("Removed %s and %s" % (rl.PROBE_SCRIPT, rl.PROBE_OUT), said)
        self.assertIn("/tmp is a tmpfs, so it goes at the next restart", said)

    def test_hold_and_release(self):
        before = snapshot(self.root)
        code, said = self.probe("hold")
        self.assertEqual(code, 0, said)
        self.assertTrue(os.path.isfile(self.root + rl.HOLD))
        # Not installed: the install first, and no word of starting what Apps doesn't list yet.
        self.assertNotIn("Now on the DS+", said)
        self.assertIn("The probe isn't installed yet: make device-probe-rgds ACTION=install RGDS=root@fake-ds "
                      "first, then start it from Apps", said)
        self.assertEqual(changed(before, snapshot(self.root)), ["tmp/meshflash-ds0", "tmp/meshflash-ds0/hold"])
        code, said = self.probe("release")
        self.assertEqual(code, 0, said)
        self.assertFalse(os.path.exists(self.root + rl.HOLD))
        self.assertIn("Hold flag removed", said)
        self.assertIn("The probe wasn't running.", said)

    def test_the_gate_first(self):
        shutil.rmtree(self.root)
        os.makedirs(self.root)
        build_cardputer(self.root)
        before = snapshot(self.root)
        code, said = self.probe("install")
        self.assertEqual(code, 1)
        self.assertIn("REFUSED: this is not an RG DS Plus", said)
        self.assertEqual(snapshot(self.root), before)


# Four events as an aarch64 kernel writes them (24 bytes each): A pressed, SYN_REPORT, A released, the hat left.
RECORDED = bytes.fromhex(
    "20c42a690000000040e20100000000000100300101000000"
    "20c42a690000000040e20100000000000000000000000000"
    "20c42a690000000078d40300000000000100300100000000"
    "21c42a6900000000050000000000000003001000ffffffff")


class Evdev(unittest.TestCase):
    def test_decoder_on_recorded_bytes(self):
        self.assertEqual(rl.HLIB["EVENT_SIZE"], 24)
        evs, rest = cr.decode_event_bytes(RECORDED + b"\x01\x02\x03")
        self.assertEqual(evs, [(1764410400, 123456, 1, 304, 1), (1764410400, 123456, 0, 0, 0),
                               (1764410400, 251000, 1, 304, 0), (1764410401, 5, 3, 16, -1)])
        self.assertEqual(rest, b"\x01\x02\x03", "a part event waits for the rest")

    def test_eviocgabs_on_aarch64(self):
        G = rl.HLIB["EVIOCGABS"]
        self.assertEqual(rl.HLIB["ABSINFO_SIZE"], 24)
        self.assertEqual(G(0x00), 0x80184540)  # ABS_X
        self.assertEqual(G(0x2f), 0x8018456f)  # ABS_MT_SLOT
        self.assertEqual(G(0x35), 0x80184575)  # ABS_MT_POSITION_X
        ok = rl.HLIB["read_only_ioctl"]
        self.assertTrue(ok(G(0x36)))
        for req in (0x40044590, 0x40044591, 0x801c4540, 0x00004540, 0x80184580):  # EVIOCGRAB, EVIOCREVOKE, ...
            self.assertFalse(ok(req), hex(req))

    def test_names(self):
        self.assertEqual(cr.key_name(304), "BTN_SOUTH")
        self.assertEqual(cr.key_name(308), "BTN_WEST")
        self.assertEqual(cr.key_name(158), "KEY_BACK")
        self.assertEqual(cr.key_name(705), "BTN_TRIGGER_HAPPY2")
        self.assertEqual(cr.abs_name(53), "ABS_MT_POSITION_X")
        self.assertEqual(cr.code_name(5, 0), "SW_LID")


class Masking(unittest.TestCase):
    def test_by_id_names_masked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.realpath(tmp)
            t = Tree(root)
            for n in ("usb-Espressif_USB_JTAG_serial_debug_unit_F4:12:FA:00:11:22-if00",
                      "usb-RAKwireless_WisCore_RAK4631_Board_0D5E2F1A3B4C5D6E-if00",
                      "usb-Silicon_Labs_CP2102N_USB_to_UART_Bridge_Controller_a4c138123456-if00-port0",
                      "usb-1a86_USB_Single_Serial_5434012345-if00"):
                t.link("/dev/serial/by-id/" + n, "../../ttyACM0")
            with mock.patch.dict(rl.HLIB, {"ROOT": root}):
                got = rl.HLIB["by_id"]()
        self.assertEqual(sorted(got), sorted(["usb-Espressif_<serial>-if00", "usb-RAKwireless_<serial>-if00",
                                              "usb-Silicon_<serial>-if00-port0", "usb-1a86_<serial>-if00"]))
        self.assertEqual(set(got.values()), {"ttyACM0"})

    def test_kernel_lines(self):
        H = rl.HLIB
        self.assertEqual(H["dmesg_new"](["a", "b"], ["a", "b", "c", "d"]), ["c", "d"])
        self.assertEqual(H["dmesg_new"](["x", "b"], ["b", "c"]), ["c"])
        self.assertEqual(H["dmesg_new"](["gone"], ["c", "d"]), ["c", "d"])
        safe = H["dmesg_safe"](["usb 2-1: SerialNumber: 0D5E2F1A3B4C", "wlan0: connected to MyHomeNetwork",
                                "RTW: ssid=MyHomeNetwork", "PM: suspend entry (deep)"])
        self.assertEqual(safe, ["usb 2-1: SerialNumber: <serial>", "PM: suspend entry (deep)"])


def touch_event_bytes(events, t0=1764410400.0):
    out = b""
    for i, (y, c, v) in enumerate(events):
        t = t0 + i * 0.01
        out += struct.pack("<qqHHi", int(t), int((t % 1) * 1e6), y, c, v)
    return out


SYN = (0, 0, 0)
# Protocol B, as a Goodix panel sends it: a two-frame tap at the top-left, a one-frame ghost beside it, then
# two-frame taps at the top-right and the bottom-right (the order the owner taps: their answer, 30 Nov 2026).
TOUCH_EVENTS = [
    (3, 47, 0), (3, 57, 5), (3, 53, 12), (3, 54, 9), (1, 330, 1), SYN, (3, 53, 13), SYN, (3, 57, -1), (1, 330, 0), SYN,
    (3, 57, 6), (3, 53, 14), (3, 54, 10), (1, 330, 1), SYN, (3, 57, -1), (1, 330, 0), SYN,
    (3, 57, 7), (3, 53, 1012), (3, 54, 11), (1, 330, 1), SYN, (3, 53, 1013), SYN, (3, 57, -1), (1, 330, 0), SYN,
    (3, 57, 8), (3, 53, 1010), (3, 54, 760), (1, 330, 1), SYN, (3, 54, 761), SYN, (3, 57, -1), (1, 330, 0), SYN]
TOUCH_AXES = {"47": {"value": 0, "min": 0, "max": 9}, "53": {"value": 0, "min": 0, "max": 1024},
              "54": {"value": 0, "min": 0, "max": 768}, "57": {"value": 0, "min": 0, "max": 65535}}


def corners(*a, **k):
    """corner_words' two lines (the taps, the panel) as one, for the tests that look for words in either."""
    taps, panel = cr.corner_words(*a, **k)
    return taps if panel is None else "%s: %s" % (taps, panel)


class TouchAndButtons(unittest.TestCase):
    """What the PC makes of the events: the contacts and corners, each prompt's answer."""

    def test_contacts_and_corners(self):
        tc = cr.Touches()
        for i, (y, c, v) in enumerate(TOUCH_EVENTS):
            tc.feed({"e": "event1", "t": i * 0.01, "y": y, "c": c, "v": v})
        cs = tc.close()
        self.assertEqual([(c["first"], c["frames"]) for c in cs],
                         [((12, 9), 2), ((14, 10), 1), ((1012, 11), 2), ((1010, 760), 2)])
        self.assertTrue(tc.protocol(TOUCH_AXES).startswith("B (slots and tracking IDs"))
        # Three corners settle it: the one-frame ghost between them doesn't count. The taps and the panel's reading
        # are two lines, so the reading starts one.
        self.assertEqual(cr.corner_words(cs, TOUCH_AXES), (
            "top-left (12,9), top-right (1012,11), bottom-right (1010,760) of 1024x768",
            "unrotated, as expected: screen x from raw x, screen y from raw y"))
        # The same taps the other way round read as a swap, which the landscape ranges flag.
        w = corners([cs[3], cs[2], cs[0]], TOUCH_AXES)
        self.assertIn("X and Y swapped and both flipped (mirrored across the other diagonal)", w)
        self.assertIn("yet its ranges are landscape (1024x768): look at the numbers (taps that went down or up an edge "
                      "first, such as top-left, bottom-left, bottom-right, read as a swap or a quarter turn)", w)

    def test_protocol_a(self):
        tc = cr.Touches()
        for i, (y, c, v) in enumerate([(1, 330, 1), (3, 53, 500), (3, 54, 400), (0, 2, 0), SYN, (3, 53, 501),
                                       (0, 2, 0), SYN, (1, 330, 0), (0, 2, 0), SYN]):
            tc.feed({"e": "event1", "t": i, "y": y, "c": c, "v": v})
        cs = tc.close()
        self.assertEqual([(c["first"], c["last"], c["frames"]) for c in cs], [((500, 400), (501, 400), 2)])
        self.assertTrue(tc.protocol({}).startswith("A (SYN_MT_REPORT"))

    def test_button_answers(self):
        devs = {"event5": {"name": "ANBERNIC-rk3568-keys", "axes": {
            "16": {"value": 0, "min": -1, "max": 1}, "4": {"value": 3, "min": -4096, "max": 4096}}},
                "event4": {"name": "adc-keys", "axes": {}}}
        a = [{"e": "event5", "t": 1, "y": 1, "c": 304, "v": 1}, {"e": "event5", "t": 1.1, "y": 1, "c": 304, "v": 0}]
        self.assertTrue(cr.is_answer(a[0], devs) and cr.settled(a, devs))
        line, rec = cr.button_answer("A", a, devs, "pressed")
        # The research's name first: the kernel's BTN_* names belong to other buttons on this pad.
        self.assertEqual(line, "A: KEY 304 (I2: A; kernel name BTN_SOUTH) on ANBERNIC-rk3568-keys (event5) (1 0): "
                               "as I2 says")
        line, rec = cr.button_answer("B", a, devs, "pressed")
        self.assertIn(": DIFFERS from I2 (KEY 305, kernel name BTN_EAST)", line)
        l2 = [{"e": "event5", "t": 1, "y": 1, "c": 314, "v": 1}]
        self.assertIn("KEY 314 (I2: L2; kernel name BTN_SELECT)", cr.button_answer("L2", l2, devs, "pressed")[0])
        hat = [{"e": "event5", "t": 1, "y": 3, "c": 16, "v": -1}, {"e": "event5", "t": 1.2, "y": 3, "c": 16, "v": 0}]
        self.assertIn("ABS_HAT0X 0 -> -1 (of -1..1) on ANBERNIC-rk3568-keys (event5): as I2 says",
                      cr.button_answer("D-pad left", hat, devs, "pressed")[0])
        stick = [{"e": "event5", "t": 1, "y": 3, "c": 4, "v": -1500}, {"e": "event5", "t": 1.1, "y": 3, "c": 4,
                                                                       "v": -4096}]
        self.assertFalse(cr.is_answer(stick[0], devs))
        self.assertTrue(cr.is_answer(stick[1], devs))
        self.assertFalse(cr.settled(stick, devs))
        line, rec = cr.button_answer("stick up", stick, devs, "pressed")
        self.assertEqual(line, "stick up: ABS_RY 3 -> -4096 (of -4096..4096) on ANBERNIC-rk3568-keys (event5)")
        self.assertEqual(cr.button_answer("L3", [], devs, "skipped")[0], "L3: skipped (Enter)")
        self.assertEqual(cr.button_answer("L3", [], devs, "timeout")[0], "L3: nothing in 15 s")
        recs = [cr.button_answer("A", a, devs, "pressed")[1], cr.button_answer("stick up", stick, devs, "pressed")[1],
                cr.button_answer("Return", [], devs, "timeout")[1]]
        self.assertEqual(cr.button_verdicts(recs), ["C19 I2 I3 I5 I7 against the research: 1 as it says; none seen "
                                                    "for: Return", "C19 I8 the stick: up ABS_RY-"])

    def test_usb_words(self):
        before = {"usb": {"usb2": {"id": "1d6b:0001", "product": "Generic Platform OHCI controller"}}, "ttys": {},
                  "by_id": {}}
        after = {"usb": dict(before["usb"], **{"2-1": {
            "id": "303a:1001", "product": "USB JTAG/serial debug unit", "speed": "12", "drivers": ["cdc_acm"],
            "path": "/sys/devices/platform/fd840000.usb/usb2/2-1"}}),
            "ttys": {"ttyACM0": {"driver": "cdc_acm"}}, "by_id": {"usb-Espressif_<serial>-if00": "ttyACM0"}}
        w = cr.usb_change_words({"changed": True, "before": before, "after": after, "holders": {}})
        self.assertEqual(w, "new USB 2-1 303a:1001 'USB JTAG/serial debug unit', full-speed (12 Mb/s) under "
                            "fd840000.usb (usb2: Generic Platform OHCI controller), driver cdc_acm; port ttyACM0 "
                            "(driver cdc_acm); by-id usb-Espressif_<serial>-if00; opened by: nobody, in 5 s")
        self.assertEqual(cr.usb_change_words({"changed": False, "why": "nothing came or went in 60 s"}),
                         "nothing appeared (nothing came or went in 60 s)")

    def test_wayland_words(self):
        t = ("interface: 'wl_compositor', version: 4, name: 1\ninterface: 'wl_shm', version: 1, name: 2\n"
             "\tformats (fourcc):\n\t0x34325241 = 'AR24'\n\t0x34325258 = 'XR24'\n"
             "interface: 'xdg_wm_base', version: 3, name: 9\ninterface: 'wl_output', version: 4, name: 12\n"
             "\tname: DSI-1\n\tx: 0, y: 0, scale: 1,\n\toutput_transform: normal,\n\tmode:\n"
             "\t\twidth: 1024 px, height: 768 px, refresh: 60.191 Hz,\n")
        self.assertEqual(cr.wayland_words(t), [
            "C9 globals: wl_compositor v4, wl_shm v1, xdg_wm_base v3, wl_output v4", "C9 wl_shm formats: AR24 XR24",
            "C9 D6 D8 D10 output 0: DSI-1 at 0,0, 1024x768 60.191 Hz, transform normal"])

    def test_wayland_words_names_from_xdg_output(self):
        # As wayland-info printed it on the owner's DS+ (Weston 14.0.2): wl_output v3, so the names come from
        # xdg_output_v1, by the wl_output global's number, listed before the outputs and in another order.
        t = ("interface: 'zxdg_output_manager_v1',                     version:  2, name:  4\n"
             "\txdg_output_v1\n\t\toutput: 21\n\t\tname: 'DSI-2'\n\t\tlogical_x: 1024, logical_y: 0\n"
             "\txdg_output_v1\n\t\toutput: 20\n\t\tname: 'DSI-1'\n\t\tlogical_x: 0, logical_y: 0\n"
             "interface: 'wl_output',                                  version:  3, name: 20\n"
             "\tx: 0, y: 0, scale: 1,\n\tsubpixel_orientation: unknown, output_transform: normal,\n\tmode:\n"
             "\t\twidth: 1024 px, height: 768 px, refresh: 60.199 Hz,\n"
             "interface: 'wl_output',                                  version:  3, name: 21\n"
             "\tx: 1024, y: 0, scale: 1,\n\tsubpixel_orientation: unknown, output_transform: normal,\n\tmode:\n"
             "\t\twidth: 1024 px, height: 768 px, refresh: 60.199 Hz,\n")
        self.assertEqual(cr.wayland_words(t)[1:], [
            "C9 D6 D8 D10 output 0: DSI-1 at 0,0, 1024x768 60.199 Hz, transform normal",
            "C9 D6 D8 D10 output 1: DSI-2 at 1024,0, 1024x768 60.199 Hz, transform normal"])

    def test_stick_answer_is_the_axis_held_longest(self):
        # The owner's stick up, shortened: ABS_Z (the other axis) crosses half first and flicks, ABS_RX holds.
        devs = {"event5": {"name": "ANBERNIC-rk3568-keys", "axes": {
            "2": {"value": 0, "min": -4096, "max": 4096}, "3": {"value": 0, "min": -4096, "max": 4096}}}}
        evs = [{"e": "event5", "t": t, "y": 3, "c": c, "v": v} for t, c, v in (
            (0.00, 2, -1268), (0.02, 3, -1656), (0.02, 2, -2108), (0.03, 3, -2694), (0.06, 2, 0), (0.08, 3, -4096),
            (0.29, 2, -1411), (0.40, 2, -4096), (0.49, 2, 0), (1.20, 2, -4096), (1.42, 2, 0), (1.49, 3, 0))]
        line, rec = cr.button_answer("stick up", evs, devs, "pressed")
        self.assertEqual(line, "stick up: ABS_RX 0 -> -4096 (of -4096..4096) on ANBERNIC-rk3568-keys (event5); "
                               "ABS_Z 0 -> -4096 (of -4096..4096) on ANBERNIC-rk3568-keys (event5)")
        self.assertEqual(cr.button_verdicts([rec])[-1], "C19 I8 the stick: up ABS_RX-")


class HandsPrograms(Base):
    """The hands device programs run here (a Session with --root and --fake) against a fake DS+."""

    def setUp(self):
        super().setUp()
        self.root = os.path.realpath(self.root)
        self.t = build_ds_plus(self.root)
        self.q = queue.Queue()
        self.s = None

    def tearDown(self):
        if self.s:
            self.s.kill()
        super().tearDown()

    def start(self, body, args=()):
        self.s = rl.Session(None, rl.hands_source(body), list(args) + ["--root", self.root, "--fake"], self.q,
                            local=True)
        return self.s

    def until(self, pred):
        got = []
        while True:
            kind, v = self.q.get(timeout=TIMEOUT)
            got.append((kind, v))
            if pred(kind, v):
                return got
            self.assertNotEqual(kind, "eof", got)

    def dev(self, k):
        return lambda kind, v: kind == "dev" and v.get("k") == k

    def test_touch_puts_tpctrl_back(self):
        os.remove(self.root + "/dev/input/event1")
        self.t.write("/dev/input/event1", touch_event_bytes(TOUCH_EVENTS))
        for code, a in TOUCH_AXES.items():
            self.t.write("/.fake-run/absinfo/event1-%s" % code, "%d %d %d 0 0 0\n" % (a["value"], a["min"], a["max"]))
        self.start(cr.TOUCH, ["--secs", "60"])
        st = self.until(self.dev("S"))[-1][1]
        self.assertEqual(st["touch"], [["event1", "gt9xx-0"]])
        self.assertEqual(st["misc"]["tpctrl"], "1")
        self.s.send("go")
        got = self.until(self.dev("R"))
        with open(self.root + "/sys/class/anbernic_misc/tpctrl") as f:
            self.assertEqual(f.read(), "0\n", "touch on during the step")
        with open(self.root + rl.WORK + "/touch-tpctrl.txt") as f:
            self.assertEqual(f.read(), "1\n")
        d = [v for k, v in got if k == "dev" and v["k"] == "D"][0]
        self.assertEqual(d["axes"]["53"]["max"], 1024)
        got = self.until(lambda kind, v: kind == "dev" and v.get("eof") == "event1")
        tc = cr.Touches()
        for k, v in got:
            if k == "dev" and v["k"] == "E":
                tc.feed(v)
        self.assertEqual(len(tc.close()), 4)
        self.s.send("stop")
        got = self.until(lambda kind, v: kind == "result")
        r = got[-1][1]
        self.assertTrue(r["ok"] and r["restored"], r)
        self.assertEqual(r["saved"], "1")
        self.assertIn({"k": "T", "restored": "1", "reads": "1", "ok": True}, [v for k, v in got if k == "dev"])
        with open(self.root + "/sys/class/anbernic_misc/tpctrl") as f:
            self.assertEqual(f.read(), "1\n")

    def test_touch_puts_tpctrl_back_after_a_signal(self):
        self.t.write("/.fake-run/absinfo/event1-53", "0 0 1024 0 0 0\n")
        self.start(cr.TOUCH, ["--secs", "60"])
        self.until(self.dev("S"))
        self.s.send("go")
        self.until(self.dev("R"))
        self.s.p.send_signal(signal.SIGTERM)
        r = self.until(lambda kind, v: kind == "result")[-1][1]
        self.assertEqual(r["stopped"], "SIGTERM")
        self.assertTrue(r["restored"])
        with open(self.root + "/sys/class/anbernic_misc/tpctrl") as f:
            self.assertEqual(f.read(), "1\n")

    def test_nothing_before_go(self):
        before = snapshot(self.root)
        self.start(cr.TOUCH)
        self.until(self.dev("S"))
        self.s.send("quit")
        r = self.until(lambda kind, v: kind == "result")[-1][1]
        self.assertTrue(r.pop("probe")["alive"])
        self.assertEqual(r, {"ok": False, "why": "not started"})
        self.assertEqual(snapshot(self.root), before)

    def test_words_after_go_are_kept(self):
        self.start(cr.READINGS, ["--what", "battery"])
        self.until(self.dev("S"))
        self.s.send("go\nread before")  # one write: both lines in one read on the other side
        v = self.until(self.dev("V"))[-1][1]
        self.assertEqual(v["label"], "before")
        self.assertEqual(v["supplies"]["cw2015-battery"]["capacity"], "85")
        self.s.send("quit")
        self.assertEqual(self.until(lambda kind, v: kind == "result")[-1][1], {"ok": True, "readings": 1})

    def test_buttons_stream(self):
        os.remove(self.root + "/dev/input/event5")
        self.t.write("/dev/input/event5", RECORDED)
        for code in (2, 3, 4, 5):
            self.t.write("/.fake-run/absinfo/event5-%d" % code, "0 -4096 4096 0 0 0\n")
        for code in (16, 17):
            self.t.write("/.fake-run/absinfo/event5-%d" % code, "0 -1 1 0 0 0\n")
        before = snapshot(self.root)
        self.start(cr.BUTTONS)
        st = self.until(self.dev("S"))[-1][1]
        self.assertEqual([e for e, n in st["skipped"]], ["event1", "event2", "event3"])
        self.s.send("go")
        self.until(self.dev("R"))
        got = self.until(lambda kind, v: kind == "dev" and v.get("eof") == "event5")
        evs = [(v["y"], v["c"], v["v"]) for k, v in got if k == "dev" and v["k"] == "E"]
        self.assertEqual(evs, [(1, 304, 1), (1, 304, 0), (3, 16, -1)], "SYN dropped, the rest as recorded")
        self.s.send("quit")
        self.until(lambda kind, v: kind == "result")
        self.assertEqual(snapshot(self.root), before, "buttons writes nothing")

    def test_lid_capture(self):
        os.remove(self.root + "/dev/input/event0")
        self.t.write("/dev/input/event0", touch_event_bytes([(1, 110, 1), SYN, (1, 110, 0), SYN, (1, 111, 1), SYN,
                                                             (1, 111, 0), SYN]))
        os.remove(self.root + "/sys/power/wakeup_count")
        self.t.write("/sys/power/wakeup_count", "17\n")
        self.t.write("/.fake-run/dmesg", "[  1.0] PM: suspend entry (deep)\n")
        before = snapshot(self.root)
        r = rl.run_local(rl.hands_source(cr.LID_CAPTURE), ["--root", self.root, "--fake", "--secs", "0"],
                         timeout=TIMEOUT)
        self.assertTrue(r["done"])
        self.assertEqual([(e["c"], e["v"]) for e in r["events"]], [(110, 1), (110, 0), (111, 1), (111, 0)])
        self.assertEqual(r["before"]["wakeup_count"], "17")
        self.assertEqual(r["dmesg_new"], [], "the same log before and after")
        self.assertIn("as I6 says", cr.lid_event_words(r))
        with open(self.root + rl.WORK + "/lid.json") as f:
            self.assertTrue(json.load(f)["done"])
        self.assertEqual(changed(before, snapshot(self.root)), ["tmp/meshflash-ds0", "tmp/meshflash-ds0/lid.json"])

    def test_the_gate_first(self):
        shutil.rmtree(self.root)
        os.makedirs(self.root)
        build_cardputer(self.root)
        self.start(cr.TOUCH)
        r = self.until(lambda kind, v: kind == "result")[-1][1]
        self.assertTrue(r["refused"])



# ---- the reviewers' findings ----

REPO = os.path.dirname(os.path.dirname(HERE))


class MakeAndFlags(unittest.TestCase):
    @unittest.skipUnless(shutil.which("make"), "no make here")
    def test_make_doesnt_echo_its_command(self):
        # The script's own words come first (the address itself may be printed: the owner's answer).
        for target, extra in (("device-check-rgds", []), ("device-probe-rgds", ["ACTION=hold"]),
                              ("device-hands-rgds", ["STEP=touch"])):
            p = subprocess.run(["make", "-C", REPO, "--no-print-directory", target, "RGDS=root@192.0.2.10",
                                "PYTHON=true"] + extra, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=30)
            self.assertEqual(p.returncode, 0, p.stdout)
            self.assertNotIn(b"192.0.2.10", p.stdout, target)

    def test_cardputer_command_unchanged(self):
        old = lambda args: "python3 - " + " ".join(shlex.quote(a) for a in args)  # noqa: E731
        for args in ([], ["/dev/fb0"], ["a b", "c"]):
            self.assertEqual(dl.python_command(args), old(args))
        self.assertEqual(inspect.signature(dl.run_device_python).parameters["flags"].default, ())
        self.assertEqual(dl.python_command(["x"], rl.PY_FLAGS), "python3 -B - x")

    def test_local_is_offline(self):
        args = cr.device_args(argparse.Namespace(no_net=False, local=True))
        self.assertIn("--no-net", args)
        self.assertNotIn("--no-net", cr.device_args(argparse.Namespace(no_net=False, local=False)))


class Words(unittest.TestCase):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cr.main(argv)
            except SystemExit as e:
                code = e.code
        return code, out.getvalue() + err.getvalue()

    def test_bare_address_refused(self):
        for host in ("192.168.1.50", "anbernic.local", "fe80::1"):
            code, said = self.run_main(["check", "--host", host])
            self.assertEqual(code, 2, host)
            self.assertIn("Give the DS+ as root@<address>", said)
            if host != "anbernic.local":  # a name the help itself suggests (as root@anbernic.local)
                self.assertNotIn(host, said)
        self.assertEqual(rl.need_host(" rgds "), "rgds", "a name with no dot or colon may be an ssh alias")

    def test_unknown_step(self):
        code, said = self.run_main(["hands", "button", "--host", "root@ds"])
        self.assertEqual(code, 2)
        self.assertIn("hands has no step 'button'; the steps are", said)

    def test_gate_words_for_an_odd_ds_plus(self):
        w = rl.gate_words({"anbernic_misc": True, "compatible": ["anbernic,rg-ds-plus"], "model": "RG DS Plus"})
        self.assertIn("If it is your DS+, its device tree differs from what the research expects (U23)", w)

    def test_stop_words(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        h = cr.Hands("touch", None, tmp.name, keys=False)
        for stopped, words in (("SIGALRM", "its time limit on the DS+ passed"),
                               ("not started", "nobody pressed Enter here within 20 minutes")):
            h.sess = argparse.Namespace(result={"stopped": stopped} if stopped != "not started" else
                                        {"why": stopped})
            self.assertIn(words, h.ended())
            self.assertIn("run the step again", h.ended())

    def test_probe_now(self):
        self.assertEqual(cr.probe_now({"alive": True, "left": 125, "limit": 900}),
                         "still holding (about 2 minutes left of its 15 minutes)")
        self.assertEqual(cr.probe_now({"alive": False, "stop": "the time limit (900 s) passed"}),
                         "ENDED: the time limit (900 s) passed")
        self.assertIn("no stop line", cr.probe_now({"alive": False, "hold_lines": ["start 1 pid 2 limit 900"]}))
        self.assertEqual(cr.probe_now({}), "not running")

    def test_need_probe_refuses_too_little_time(self):
        h = argparse.Namespace(tell=lambda line: None)
        st = {"probe": {"alive": True, "pid": "4242", "left": 100, "limit": 900}}
        with self.assertRaises(cr.Abort) as e:
            cr.need_probe(h, st, cr.PROBE_NEED["buttons"])
        self.assertEqual(e.exception.code, 2)
        self.assertIn("the probe has about 1 minute left", str(e.exception))
        self.assertIn("ACTION=release", str(e.exception))
        cr.need_probe(h, st, cr.PROBE_NEED["touch"] - 30)  # enough left: no refusal

    def test_touch_after_without_the_saved_line(self):
        said = []
        h = argparse.Namespace(tp={"before": "1"}, went=True, last_result=None, say=said.append)
        cr.touch_after(h)
        self.assertIn("ssh root@<address> 'cat /tmp/meshflash-ds0/touch-tpctrl.txt > "
                      "/sys/class/anbernic_misc/tpctrl'", said[0])
        self.assertIn("the value saved before the step, 1", said[0])
        for went, res in ((False, None), (True, {"ok": False, "why": "no touch device"})):
            said[:] = []
            cr.touch_after(argparse.Namespace(tp={}, went=went, last_result=res, say=said.append))
            self.assertEqual(said, [], "nothing was written: nothing to put back")


class ProtocolA(unittest.TestCase):
    """Protocol A as Rockchip's gt9xx sends it with GTP_ICS_SLOT_REPORT 0 (whether the stock driver does is what
    C24 finds out): BTN_TOUCH once, then each frame X Y MAJOR WIDTH TRACKING_ID SYN_MT_REPORT SYN, unfiltered; the
    lift is BTN_TOUCH 0 and SYN."""

    def feed(self, evs):
        tc = cr.Touches()
        for i, (y, c, v) in enumerate(evs):
            tc.feed({"e": "event1", "t": i * 0.01, "y": y, "c": c, "v": v})
        return tc, tc.close()

    def frame(self, x, y, tid=0):
        return [(3, 53, x), (3, 54, y), (3, 48, 5), (3, 50, 5), (3, 57, tid), (0, 2, 0), SYN]

    def test_gt9xx_taps(self):
        evs = [(1, 330, 1)] + self.frame(12, 9) + self.frame(13, 9) + self.frame(13, 10) + self.frame(13, 10)
        evs += [(1, 330, 0), SYN, (1, 330, 1)] + self.frame(1012, 10) + self.frame(1012, 11) + [(1, 330, 0), SYN]
        evs += [(1, 330, 1)] + self.frame(1010, 760) + self.frame(1011, 761) + self.frame(1011, 761) + \
            [(1, 330, 0), SYN]
        tc, cs = self.feed(evs)
        self.assertEqual([(c["first"], c["frames"]) for c in cs], [((12, 9), 4), ((1012, 10), 2), ((1010, 760), 3)])
        self.assertTrue(tc.protocol({}).startswith("A (SYN_MT_REPORT frames, tracking IDs in each"))
        self.assertIn("unrotated, as expected: screen x from raw x, screen y from raw y",
                      corners(cs, TOUCH_AXES, tc.real, tc.rule()))

    def test_gt9xx_ghost(self):
        evs = [(1, 330, 1)] + self.frame(500, 400) + [(1, 330, 0), SYN, (1, 330, 1)] + self.frame(20, 20) + \
            self.frame(21, 20) + [(1, 330, 0), SYN]
        tc, cs = self.feed(evs)
        self.assertEqual([c["frames"] for c in cs], [1, 2])

    def test_two_fingers_without_ids(self):
        evs = [(1, 330, 1), (3, 53, 100), (3, 54, 100), (0, 2, 0), (3, 53, 900), (3, 54, 700), (0, 2, 0), SYN,
               (3, 53, 101), (3, 54, 100), (0, 2, 0), (3, 53, 901), (3, 54, 700), (0, 2, 0), SYN,
               (3, 53, 102), (3, 54, 100), (0, 2, 0), SYN, (1, 330, 0), SYN]
        tc, cs = self.feed(evs)
        self.assertEqual(sorted((c["first"], c["last"], c["frames"]) for c in cs),
                         [((100, 100), (102, 100), 3), ((900, 700), (901, 700), 2)])

    def test_protocol_b_same_id_again(self):
        # Not a stream the kernel sends (with slots it drops a repeated TRACKING_ID): only the parser's own rule.
        evs = [(3, 47, 0), (3, 57, 5), (3, 53, 12), (3, 54, 9), SYN, (3, 57, 5), (3, 53, 13), SYN, (3, 57, -1), SYN]
        tc, cs = self.feed(evs)
        self.assertEqual([(c["first"], c["frames"]) for c in cs], [((12, 9), 2)])


class CheckEdges(Base):
    """The check's device program against fake trees with an odd part."""

    def summary(self):
        r = run_device(self.root)
        code, printed = report(r, self.out)
        self.assertEqual(code, 0)
        return r, printed

    def test_cdc_acm_module_deep_in_the_tree(self):
        t = build_ds_plus(self.root)
        t.write("/proc/config.gz", gzip.compress(CONFIG.replace("CONFIG_USB_ACM=y", "CONFIG_USB_ACM=m").encode()))
        t.write("/lib/modules/6.1.141/kernel/drivers/usb/class/cdc-acm.ko", b"\0ko")
        r, printed = self.summary()
        self.assertIn("C4 U11 cdc_acm: CONFIG_USB_ACM=m, a module: file 6.1.141/kernel/drivers/usb/class/cdc-acm.ko, "
                      "not loaded now", printed)

    def test_cdc_acm_in_modules_builtin(self):
        t = build_ds_plus(self.root)
        t.write("/proc/config.gz", gzip.compress(CONFIG.replace("CONFIG_USB_ACM=y", "CONFIG_USB_ACM=m").encode()))
        t.write("/lib/modules/6.1.141/modules.builtin", "kernel/drivers/usb/class/cdc-acm.ko\n")
        r, printed = self.summary()
        self.assertIn("modules.builtin lists it (6.1.141: kernel/drivers/usb/class/cdc-acm.ko)", printed)

    def test_empty_config_is_not_a_missing_driver(self):
        t = build_ds_plus(self.root)
        t.write("/proc/config.gz", b"")
        r, printed = self.summary()
        self.assertIn("C4 U11 cdc_acm: can't tell: /proc/config.gz couldn't be read", printed)
        self.assertNotIn("NO cdc_acm", printed)

    def test_odd_status_line(self):
        t = build_ds_plus(self.root)
        t.write("/proc/412/status", "Name:\tweston\nPPid:\tabc\nUid:\n")
        r, printed = self.summary()
        self.assertEqual(r["errors"], {})
        self.assertIn("weston: weston 10.0.1", printed)

    def test_unmarked_probe_output(self):
        t = build_ds_plus(self.root)
        err = "/mnt/mmc/Roms/APPS/meshflash-probe.sh: 88: Syntax error: \"(\" unexpected"
        t.write(rl.PROBE_OUT, err + "\n")
        r, printed = self.summary()
        self.assertIn("C15 %s is there without the probe's mark line, so it wasn't read (%d bytes; first line %r)" % (
            rl.PROBE_OUT, len(err) + 1, err), printed)
        self.assertIn("C15   see it: ssh root@<address> cat %s\n" % rl.PROBE_OUT, printed)
        self.assertIn("delete it yourself (your call): ssh root@<address> rm %s\n" % rl.PROBE_OUT, printed)


class Ticks:
    """This PC's clock for a scripted step (Hands.clock), in virtual time: it moves only when an answer says so."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


# The time of day a scripted step's prompts name (Hands.wall): fixed, 20 s past a whole minute, so the Auto Lock
# round's end, rounded up to the minute, is known to the second.
WALL = 1764410400.0 + 20


def scripted(step, root, out, answers):
    """A Hands for the tests: the program runs here on the fake DS+, and each question gets the next answer. An
    answer given as (text, s) is typed s seconds after its prompt, by Hands.clock (Ticks): nothing sleeps. One given
    as a function is called with the Hands and the prompt, and its return is the answer (it may wait for the DS+)."""
    h = cr.Hands(step, None, out, keys=False)
    h.local, h.extra, h.answers = True, ["--root", root, "--fake"], list(answers)
    h.clock, h.wall = Ticks(), lambda: WALL

    def key(prompt, timeout=3600):
        if h.answers and callable(h.answers[0]):
            return h.answers.pop(0)(h, prompt)
        h.drain_keys()
        h.tell(prompt)
        if not h.answers:
            raise cr.Abort("the test has no answer for: %s" % prompt[:80])
        a = h.answers.pop(0)
        if isinstance(a, tuple):
            a, wait = a
            h.clock.now += wait
        return a

    h.key = key
    return h


def hold_out(start, limit=900, stop=None):
    """The probe's output with a hold section: its start (epoch), limit and stop line."""
    head = PROBE_OUTPUT.split("@@ hold\n")[0]
    return head + "@@ hold\nstart %d pid 4242 limit %d\n%s" % (start, limit, "stop %d %s\n" % (start + 5, stop)
                                                                if stop else "")


class HandsFlows(Base):
    """Whole hands steps through do_hands, the program run here on a fake DS+, the owner's answers scripted."""

    def setUp(self):
        super().setUp()
        self.root = os.path.realpath(self.root)
        self.t = build_ds_plus(self.root)

    def run_step(self, step, answers):
        h = scripted(step, self.root, self.out, answers)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cr.do_hands(argparse.Namespace(step=step, host=None), h=h)
        return code, "\n".join(h.summary), buf.getvalue()

    def test_battery_needs_the_menu(self):
        code, summary, printed = self.run_step("battery", [])
        self.assertEqual(code, 2)
        self.assertIn("Not started: the probe is holding the menu away", summary)

    def test_charger_needs_a_board(self):
        os.remove(self.root + "/dev/ttyACM0")
        os.remove(self.root + "/dev/serial/by-id/usb-RAKwireless_WisCore_RAK4631_Board_0D5E2F1A3B4C5D6E-if00")
        code, summary, printed = self.run_step("charger", [])
        self.assertEqual(code, 2)
        self.assertIn("no board's serial port is there", summary)
        self.assertIn("its antenna on first", summary)

    def test_buttons_refused_when_the_probe_is_about_to_end(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 800))
        code, summary, printed = self.run_step("buttons", [])
        self.assertEqual(code, 2)
        self.assertIn("Not started: the probe has about 1 minute left", summary)

    def test_buttons_stop_when_the_probe_ends(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        calls = []

        def press(h, devs, limit=cr.BUTTON_SECS):
            calls.append(1)
            if len(calls) == 1:  # the probe's limit passes during the first prompt
                os.remove(self.root + rl.PROBE_PID)
                self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 900, stop="the time limit (900 s) passed"))
            return [], "skipped"

        with mock.patch.object(cr, "collect_press", press):
            code, summary, printed = self.run_step("buttons", ["y", "", "s"])
        self.assertEqual(code, 0, summary)
        self.assertEqual(len(calls), 1, "no prompt after the probe ended")
        self.assertIn("C19 C16 before 'B': the probe ended: the time limit (900 s) passed, so the menu is back",
                      summary)
        self.assertIn("C19 stopped before 'B': you stopped it", summary)
        self.assertIn("C19 not asked: B, X, Y", summary)
        self.assertIn("C19 C16 the probe at the end: ENDED: the time limit (900 s) passed (Menu and Return not "
                      "pressed: nothing about I17)", summary)
        self.assertNotIn("after Menu", summary)

    def test_signals_with_the_auto_lock_round_skipped(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        code, summary, printed = self.run_step("signals", ["", "", "", "", ""])
        self.assertEqual(code, 0, summary)
        self.assertIn("C16 I17 Menu+Start: the probe is still running", summary)
        self.assertIn("C16 Auto Lock: skipped (not measured)", summary)
        # The step can't know whether Power was pressed (the last resort, to wake a DS+ asleep): only that it never
        # asked for it.
        self.assertIn("C16 I19 Power: not asked for (it sleeps the DS+; hands lid measures what a sleep does to an "
                      "app)", summary)


class SecondSignal(Base):
    """Two signals back to back: the first stops the step, the second can't cut its finally short."""

    def setUp(self):
        super().setUp()
        self.root = os.path.realpath(self.root)
        self.t = build_ds_plus(self.root)
        self.q = queue.Queue()
        self.s = None

    def tearDown(self):
        if self.s:
            self.s.kill()
        super().tearDown()

    def until(self, pred):
        while True:
            kind, v = self.q.get(timeout=TIMEOUT)
            if pred(kind, v):
                return v
            self.assertNotEqual(kind, "eof")

    def started(self, body, args=()):
        self.s = rl.Session(None, rl.hands_source(body), list(args) + ["--root", self.root, "--fake"], self.q,
                            local=True)
        self.until(lambda k, v: k == "dev" and v.get("k") == "S")
        self.s.send("go")
        self.until(lambda k, v: k == "dev" and v.get("k") == "R")

    def two(self):
        self.s.p.send_signal(signal.SIGTERM)
        self.s.p.send_signal(signal.SIGINT)
        return self.until(lambda k, v: k == "result")

    def test_touch(self):
        self.t.write("/.fake-run/absinfo/event1-53", "0 0 1024 0 0 0\n")
        self.started(cr.TOUCH, ["--secs", "60"])
        r = self.two()
        self.assertIn(r["stopped"], ("SIGTERM", "SIGINT"))
        self.assertTrue(r["restored"], r)
        with open(self.root + "/sys/class/anbernic_misc/tpctrl") as f:
            self.assertEqual(f.read(), "1\n")
        self.assertIn("probe", r)

    def test_buttons(self):
        self.started(cr.BUTTONS)
        r = self.two()
        self.assertIn(r["stopped"], ("SIGTERM", "SIGINT"))
        self.assertEqual(self.s.close(10), 0, b"".join(self.s.err))

    def test_buttons_answers_check(self):
        self.started(cr.BUTTONS)
        self.s.send("check")
        c = self.until(lambda k, v: k == "dev" and v.get("k") == "C")
        self.assertTrue(c["probe"]["alive"])
        self.s.send("quit")
        self.until(lambda k, v: k == "result")


class ProbeHold(unittest.TestCase):
    def test_time_left_from_the_hold_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.realpath(tmp)
            t = build_ds_plus(root)
            t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 300))
            with mock.patch.dict(rl.HLIB, {"ROOT": root}):
                p = rl.HLIB["probe_state"]()
        self.assertTrue(p["alive"])
        self.assertEqual(p["limit"], 900)
        self.assertTrue(595 <= p["left"] <= 600, p)
        self.assertIsNone(p["stop"])


class ProbeShells(Base):
    """The probe run as the menu might: with sh, from another folder, sourced."""

    def setUp(self):
        super().setUp()
        self.root = os.path.realpath(self.root)
        self.t = build_ds_plus(self.root)
        for p in (rl.PROBE_OUT, rl.PROBE_PID, rl.PROBE_SIGNALS, rl.HOLD):
            os.remove(self.root + p)
        os.remove(self.root + rl.PROBE_SCRIPT)
        shutil.copy(PROBE_SH, self.root + rl.PROBE_SCRIPT)
        self.env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "MESHFLASH_PROBE_ROOT": self.root}

    def output(self):
        with open(self.root + rl.PROBE_OUT) as f:
            return f.read()

    @unittest.skipUnless(shutil.which("dash"), "no dash here")
    def test_run_by_sh(self):
        p = subprocess.run(["dash", self.root + rl.PROBE_SCRIPT], env=self.env, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=TIMEOUT)
        self.assertEqual(p.returncode, 0, p.stderr)
        d = rl.LIB["parse_probe"](self.output())
        self.assertTrue(d["marked"] and d["complete"], self.output())
        self.assertTrue(d["sections"]["shell"][0].startswith("not bash: run by sh"))
        code, printed = report(run_device(self.root), self.out)
        self.assertIn("C15 L3 the probe didn't run under bash: not bash: run by sh", printed)
        self.assertIn("C15 L3 so: the menu ran it with sh: the launch script must be plain sh", printed)
        self.assertIn("C15 L3 and the probe can't hold, so 3a can't run: stop before 3a", printed)
        self.assertIn(", argv dash %s" % (self.root + rl.PROBE_SCRIPT), d["sections"]["shell"][0])

    def test_never_writes_outside_the_apps_folder(self):
        other = self.root + "/mnt/vendor/ctrl/meshflash-probe.sh"
        shutil.copy(PROBE_SH, other)
        before = snapshot(self.root)
        p = subprocess.run(["bash", other], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=TIMEOUT, cwd=self.root + "/mnt/vendor/ctrl")
        self.assertEqual(p.returncode, 5)
        self.assertEqual(snapshot(self.root), before)

    def test_sourced_returns(self):
        p = subprocess.run(["bash", "-c", '. "$1"; echo "back in the launcher: $?"', "launcher",
                            self.root + rl.PROBE_SCRIPT], env=self.env, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=TIMEOUT)
        self.assertIn(b"back in the launcher: 0", p.stdout)
        self.assertTrue(rl.LIB["parse_probe"](self.output())["sections"]["shell"][0].startswith("sourced by bash"))


class ProbeActionsMore(ProbeActions):
    """install, remove, hold and release in the corners the reviewers found."""

    def test_install_needs_bash(self):
        os.remove(self.root + "/bin/bash")
        before = snapshot(self.root)
        code, said = self.probe("install")
        self.assertEqual(code, 1)
        self.assertIn("the probe is a bash script and this DS+ has no /bin/bash", said)
        self.assertEqual(snapshot(self.root), before)

    def test_install_on_a_full_card(self):
        before = snapshot(self.root)
        with mock.patch.dict(os.environ, {"FAKE_FSIZE": "1000"}):
            code, said = self.probe("install")
        self.assertEqual(code, 1, said)
        self.assertIn("FAILED: %s couldn't be written: File too large" % rl.PROBE_SCRIPT, said)
        self.assertIn("the part written was removed again", said)
        self.assertEqual(changed(before, snapshot(self.root)), ["mnt/mmc/Roms/APPS"])

    def test_install_on_a_read_only_card(self):
        with open(self.root + "/proc/mounts") as f:
            m = f.read().replace("/mnt/mmc vfat rw,", "/mnt/mmc vfat ro,")
        self.t.write("/proc/mounts", m)
        code, said = self.probe("install")
        self.assertEqual(code, 1)
        self.assertIn("TF1 (/mnt/mmc) is mounted read-only", said)

    def test_tmp_not_memory(self):
        with open(self.root + "/proc/mounts") as f:
            m = "".join(l for l in f.read().splitlines(True) if " /tmp " not in l)
        self.t.write("/proc/mounts", m)
        code, said = self.probe("hold")
        self.assertEqual(code, 0, said)
        # At hold the folder holds the flag 3a needs: no command to delete it, only where it comes.
        self.assertIn("/tmp is NOT memory here (it is on /, which is ext4), so what DS-0 left there stays after a "
                      "restart: hold. Step 4 (make device-probe-rgds ACTION=remove RGDS=root@fake-ds) gives the "
                      "command to delete it, once 3a is done.", said)
        self.assertNotIn("rm -r", said)
        self.assertNotIn("rm -r", self.probe("release")[1])
        self.assertEqual(self.probe("hold")[0], 0)
        self.assertEqual(self.probe("install")[0], 0)
        self.t.write(rl.WORK + "/touch-tpctrl.txt", "1\n")
        code, said = self.probe("remove")
        self.assertIn("The hold flag /tmp/meshflash-ds0/hold is still on", said)
        self.assertIn("/tmp is NOT memory here", said)
        self.assertIn("To delete it (your call): ssh root@fake-ds rm -r /tmp/meshflash-ds0 (look first: "
                      "touch-tpctrl.txt holds a tpctrl value the touch step couldn't confirm it put back)", said)

    def test_programs_run_with_dash_b(self):
        self.assertEqual(self.probe("hold")[0], 0)
        with open(self.sshlog) as f:
            self.assertIn("'python3 -B - --action hold'", f.read())

    def test_no_python_words(self):
        bindir = os.path.join(self.tmp.name, "bin")
        with open(os.path.join(bindir, "ssh"), "w") as f:
            f.write("#!/bin/sh\necho 'sh: python3: not found' >&2\nexit 127\n")
        q = queue.Queue()
        s = rl.Session("root@fake-ds", rl.hands_source(cr.TOUCH), [], q)
        while q.get(timeout=TIMEOUT)[0] != "eof":
            pass
        s.close(5)
        self.assertEqual(s.failure(), rl.NO_PYTHON)

    def test_hold_with_someone_elses_file(self):
        self.t.write(rl.PROBE_SCRIPT, "#!/bin/bash\necho my own app\n")
        code, said = self.probe("hold")
        self.assertEqual(code, 0, said)
        self.assertIn("A file that isn't the probe's is at %s: make device-probe-rgds ACTION=install "
                      "RGDS=root@fake-ds refuses and shows it" % rl.PROBE_SCRIPT, said)
        self.assertNotIn("isn't installed yet", said)
        self.assertNotIn("Now on the DS+", said)

    def test_install_with_the_hold_flag_on(self):
        self.assertEqual(self.probe("hold")[0], 0)
        code, said = self.probe("install")
        self.assertEqual(code, 0, said)
        self.assertIn("The hold flag is on, so it writes meshflash-probe.txt beside itself and then keeps running",
                      said)
        self.assertNotIn("ends within a few seconds", said)

    def test_refused_while_running_says_what_next(self):
        self.assertEqual(self.probe("install")[0], 0)
        self.assertEqual(self.probe("hold")[0], 0)
        self.t.write(rl.PROBE_PID, "4242\n")  # the tree's process 4242 runs the probe
        for action in ("install", "remove"):
            code, said = self.probe(action)
            self.assertEqual(code, 1, said)
            self.assertIn("Release it first: make device-probe-rgds ACTION=release RGDS=root@fake-ds, wait for "
                          "the menu, then run this again.", said)
        code, said = self.probe("release")  # --fake: no 5 s wait, and the fake process stays
        self.assertIn("set it back in Settings once the menu is back", said)
        code, said = self.probe("remove")
        self.assertEqual(code, 1, said)
        self.assertIn("The hold flag is already off, so the probe should have ended: wait for the menu", said)
        self.assertNotIn("Release it first", said)

    def test_a_fifo_at_the_pid_file_blocks_nothing(self):
        self.t.fifo(rl.PROBE_PID)
        code, said = self.probe("install")
        self.assertEqual(code, 0, said)



# ---- the second review's findings ----

def probe_tree(test):
    """A fake DS+ with the real probe in Apps and none of its files yet (as ProbeRun builds it)."""
    test.root = os.path.realpath(test.root)
    test.t = build_ds_plus(test.root)
    for p in (rl.PROBE_OUT, rl.PROBE_PID, rl.PROBE_SIGNALS, rl.HOLD):
        os.remove(test.root + p)
    os.remove(test.root + rl.PROBE_SCRIPT)
    shutil.copy(PROBE_SH, test.root + rl.PROBE_SCRIPT)


def plain_shells():
    """The plain shells here the DS+'s menu might use: busybox ash (the DS+'s own /bin/sh) and dash."""
    return [sh for sh, there in ((["busybox", "ash"], shutil.which("busybox")), (["dash"], shutil.which("dash")))
            if there]


def run_flow(test, step, answers):
    """A whole hands step through do_hands, as HandsFlows runs one."""
    h = scripted(step, test.root, test.out, answers)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cr.do_hands(argparse.Namespace(step=step, host=None), h=h)
    return code, "\n".join(h.summary), buf.getvalue()


SIGNAL_TICK = ("#!/bin/sh\nR=%s\nn=$(cat \"$R/.fake-run/count\" 2>/dev/null || echo 0)\nn=$((n + 1))\n"
               "echo $n > \"$R/.fake-run/count\"\ncase $n in\n1) kill -TERM $PPID ;;\n2) kill -HUP $PPID ;;\n"
               "3) kill -INT $PPID ;;\n*) rm -f \"$R%s\" ;;\nesac\n")


class ProbeUnderSh(Base):
    """The probe run or sourced by a plain sh, and what the check and the hands steps make of it."""

    def setUp(self):
        super().setUp()
        probe_tree(self)
        self.env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "MESHFLASH_PROBE_ROOT": self.root}
        self.shells = plain_shells()
        if not self.shells:
            self.skipTest("no busybox or dash here")

    def sh(self, args, cwd):
        return subprocess.run(args, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=TIMEOUT,
                              cwd=cwd)

    def output(self):
        with open(self.root + rl.PROBE_OUT) as f:
            return f.read()

    def test_sourced_by_a_launcher_elsewhere_the_launcher_goes_on(self):
        launcher = "/mnt/vendor/ctrl/launch-test"
        self.t.write(launcher, '. "$1"\necho "launcher goes on: $?"\n', 0o755)
        for sh in self.shells:
            before = snapshot(self.root)
            p = self.sh(sh + [self.root + launcher, self.root + rl.PROBE_SCRIPT], self.root + "/mnt/vendor/ctrl")
            self.assertEqual(p.returncode, 0, (sh, p.stderr))
            self.assertIn(b"launcher goes on: 5", p.stdout, sh)  # not started from Apps: nothing written
            self.assertEqual(snapshot(self.root), before, sh)

    def test_sourced_from_apps_writes_and_the_launcher_goes_on(self):
        for sh in self.shells:
            p = self.sh(sh + ["-c", '. ./meshflash-probe.sh; echo "launcher goes on: $?"'], self.root + rl.APPS)
            self.assertIn(b"launcher goes on: 0", p.stdout, (sh, p.stderr))
            shell = rl.LIB["parse_probe"](self.output())["sections"]["shell"][0]
            self.assertTrue(shell.startswith("not bash: run by sh"), shell)
            self.assertIn("-c . ./meshflash-probe.sh", shell, "its argv shows it was sourced")
            os.remove(self.root + rl.PROBE_OUT)

    def test_run_by_sh_still_ends_its_own_way(self):
        other = self.root + "/mnt/vendor/ctrl/meshflash-probe.sh"
        shutil.copy(PROBE_SH, other)
        for sh in self.shells:
            self.assertEqual(self.sh(sh + [other], self.root + "/mnt/vendor/ctrl").returncode, 5, sh)
            self.t.write(rl.PROBE_OUT, "my notes\n")
            self.assertEqual(self.sh(sh + [self.root + rl.PROBE_SCRIPT], self.root).returncode, 3, sh)
            self.assertEqual(self.output(), "my notes\n")
            os.remove(self.root + rl.PROBE_OUT)
            p = self.sh(sh + [self.root + rl.PROBE_SCRIPT], self.root)
            self.assertEqual(p.returncode, 0, (sh, p.stderr))
            os.remove(self.root + rl.PROBE_OUT)

    def test_the_check_says_only_what_it_recorded(self):
        self.assertEqual(self.sh(self.shells[0] + [self.root + rl.PROBE_SCRIPT], self.root).returncode, 0)
        code, printed = report(run_device(self.root), self.out)
        self.assertIn("C15 L4 L5 L6 L7 L8 D4 D21 I15 L22 not recorded: the probe wrote only its shell line", printed)
        for made_up in ("beside it:", "weston no", "input/DRM holders", "stdout ->"):
            self.assertNotIn(made_up, printed)

    def test_l3_lines_fit_and_say_what_each_case_means(self):
        stock = "not bash: run by sh, $0=%s, argv sh %s" % (rl.PROBE_SCRIPT, rl.PROBE_SCRIPT)
        busy = "not bash: run by sh, $0=%s, argv /bin/bash %s" % (rl.PROBE_SCRIPT, rl.PROBE_SCRIPT)
        for shell, c27, want in (
                (stock, {}, "so: the menu ran it with sh: the launch script must be plain sh"),
                (stock, {"bash": {"real": "busybox"}}, "so: /bin/bash is busybox here"),
                (busy, {}, "so: /bin/bash is busybox here"),
                ("sourced by bash 5.2.21(1)-release, $0=/mnt/vendor/ctrl/dmenu_ln", {},
                 "may use bash but must not exit or exec")):
            L = cr.Lines()
            cr.s_probe(L, {"C27": c27, "probe": {"script": {"type": "file"}, "script_marked": True, "out": {
                "marked": True, "complete": True, "sections": {"shell": [shell], "end": []}}}})
            text = "\n".join(L.lines)
            self.assertIn(want, text)
            self.assertIn("C15 L3 and the probe can't hold, so 3a can't run", text)
            for line in L.lines:
                self.assertFalse(line.endswith("..."), "cut at LINE_MAX: " + line)

    def test_read_by_bash_on_stdin(self):
        # No file of its own: from Apps as the working folder it writes its shell line alone, quietly, and never
        # holds; from anywhere else it writes nothing.
        self.t.write(rl.HOLD, "")
        with open(PROBE_SH, "rb") as f:
            body = f.read()
        for cmd in (["bash"], ["bash", "-s"], ["bash", "-c", body.decode()]):
            p = subprocess.run(cmd, input=body, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               timeout=TIMEOUT, cwd=self.root + rl.APPS)
            self.assertEqual((p.returncode, p.stderr), (0, b""), cmd[:2])
            d = rl.LIB["parse_probe"](self.output())
            self.assertTrue(d["sections"]["shell"][0].startswith("not a file: bash "), d["sections"])
            self.assertEqual(sorted(d["sections"]), ["end", "shell"])
            self.assertLessEqual(len(d["sections"]["shell"][0]), 200)
            self.assertFalse(os.path.exists(self.root + rl.PROBE_PID), "it never holds")
            os.remove(self.root + rl.PROBE_OUT)
            before = snapshot(self.root)
            p = subprocess.run(cmd, input=body, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               timeout=TIMEOUT, cwd=self.root + "/mnt/vendor/ctrl")
            self.assertEqual(p.returncode, 5, cmd[:2])
            self.assertEqual(snapshot(self.root), before, cmd[:2])

    def test_the_check_reads_a_stdin_run(self):
        shell = "not a file: bash 5.2.21(1)-release read it (stdin or -c), $0=bash, argv bash"
        L = cr.Lines()
        cr.s_probe(L, {"probe": {"script": {"type": "file"}, "script_marked": True, "out": {
            "marked": True, "complete": True, "sections": {"shell": [shell], "end": []}}}})
        text = "\n".join(L.lines)
        self.assertIn("C15 L3 the probe didn't run under bash: " + shell, text)
        self.assertIn("can't find its own folder from $0 or BASH_SOURCE", text)
        self.assertIn("C15 L3 and the probe can't hold, so 3a can't run", text)
        self.assertNotIn("stdout ->", text)
        for line in L.lines:
            self.assertFalse(line.endswith("..."), "cut at LINE_MAX: " + line)

    def test_3a_says_it_cannot_run(self):
        self.t.write(rl.HOLD, "")
        self.assertEqual(self.sh(self.shells[0] + [self.root + rl.PROBE_SCRIPT], self.root).returncode, 0)
        for step in ("buttons", "touch", "signals", "lid"):
            code, summary, printed = run_flow(self, step, [])
            self.assertEqual(code, 2, summary)
            self.assertIn("Not started: the probe's last run wasn't under bash (C15 L3: not bash: run by sh", summary)
            self.assertNotIn("Applications -> Apps", summary, "starting it again would only do the same")


class ProbeFiles(Base):
    """probe.pid and probe-signals.txt as something else than a plain file, and a probe started in the background."""

    def setUp(self):
        super().setUp()
        probe_tree(self)
        self.env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "MESHFLASH_PROBE_ROOT": self.root}

    def run_probe(self, cmd=None):
        return subprocess.run(cmd or ["bash", self.root + rl.PROBE_SCRIPT], env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=TIMEOUT, preexec_fn=default_signals,
                              cwd=self.root + rl.APPS)

    def output(self):
        with open(self.root + rl.PROBE_OUT) as f:
            return rl.LIB["parse_probe"](f.read())

    def test_the_probe_doesnt_hold_on_a_fifo(self):
        self.t.write(rl.HOLD, "")
        self.t.write("/.fake-run/limit", "3\n")
        for name in (rl.PROBE_PID, rl.PROBE_SIGNALS):
            self.t.fifo(name)
            p = self.run_probe()  # blocked on the FIFO, it would run out of TIMEOUT
            self.assertEqual(p.returncode, 0, p.stderr)
            d = self.output()
            self.assertTrue(d["complete"])
            self.assertNotIn("hold", d["order"], name)
            os.remove(self.root + name)

    def test_nothing_reads_a_fifo(self):
        self.t.fifo(rl.PROBE_PID)
        self.t.fifo(rl.PROBE_SIGNALS)
        r = run_device(self.root)
        self.assertEqual(r["errors"], {})
        self.assertIsNone(r["probe"]["pid"])
        self.assertIsNone(r["probe"]["signals"])
        st = rl.run_local(rl.hands_source("A, G = start()\nfinish(probe_state())\n"), ["--root", self.root, "--fake"],
                          timeout=TIMEOUT)
        self.assertIsNone(st["pid"])
        self.assertFalse(st["alive"])

    @unittest.skipUnless(shutil.which("dash"), "no dash here")
    def test_int_ignored_when_started_in_the_background(self):
        # A non-interactive sh starts `app &` with INT and QUIT ignored, and a shell can't trap a signal it was
        # started with ignored: INT never reaches the probe's log, and the summaries say why.
        self.t.write(rl.HOLD, "")
        self.t.write("/.fake-run/tick", SIGNAL_TICK % (shlex.quote(self.root), rl.HOLD), 0o755)
        self.t.write("/.fake-run/limit", "900\n")
        p = self.run_probe(["dash", "-c", 'bash "$1" & wait', "sh", self.root + rl.PROBE_SCRIPT])
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(self.root + rl.PROBE_SIGNALS) as f:
            self.assertEqual([l.split()[1] for l in f.read().splitlines() if l], ["TERM", "HUP"])
        d = self.output()
        self.assertIn("INT", cr.sig_ignored(d["sections"]["self"]))
        code, printed = report(run_device(self.root), self.out)
        self.assertIn("ignored when started (its trap can't catch those): INT", printed)
        st = rl.run_local(rl.hands_source("A, G = start()\nfinish(probe_state())\n"), ["--root", self.root, "--fake"],
                          timeout=TIMEOUT)
        self.assertIn("INT", st["ignored"])


# ssh's own words for a DS+ given by name: each names the bare host.
SSH_ERRS = ("ssh: Could not resolve hostname mydsplus-7f3a.local: Name or service not known",
            "ssh: connect to host mydsplus-7f3a.local port 22: Connection refused",
            "ssh: connect to host mydsplus-7f3a.local port 22: No route to host",
            "ssh: connect to host mydsplus-7f3a.local port 22: Connection timed out",
            "No ED25519 host key is known for mydsplus-7f3a.local and you have requested strict checking.\n"
            "Host key verification failed.",
            "@@@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @@@\nOffending ECDSA key in "
            "/home/u/.ssh/known_hosts:3\n  remove with:\n  ssh-keygen -f \"/home/u/.ssh/known_hosts\" -R "
            "\"mydsplus-7f3a.local\"\nHost key for mydsplus-7f3a.local has changed and you have requested strict "
            "checking.")


class HostShown(Base):
    """The DS+'s address as the owner gave it (their answer: "these are all local"): printed and saved on the PC,
    filled into the commands the words give, and never shielding anything else from the scrub."""

    HOST = "root@mydsplus-7f3a.local"
    ERRS = SSH_ERRS

    def test_ssh_words_keep_it(self):
        for err in self.ERRS:
            w = rl.why_ssh_failed(self.HOST, 255, err)
            self.assertIn("mydsplus-7f3a.local", w, err)
            self.assertNotIn("root@<address>", w.replace(rl.HOST_HELP, ""), err)

    def test_fill_and_show(self):
        self.assertEqual(rl.fill("ssh root@<address> cat x; ssh-keygen -R <address>", "root@10.0.0.9"),
                         "ssh root@10.0.0.9 cat x; ssh-keygen -R 10.0.0.9")
        self.assertEqual(rl.fill("RGDS=root@<address>; ssh-keygen -R <address>", "ds"),
                         "RGDS=ds; ssh-keygen -R <address>", "an alias stands for root@ only")
        self.assertEqual(rl.fill(rl.HOST_HELP, "root@10.0.0.9"), rl.HOST_HELP, "the help keeps its placeholder")
        self.assertEqual(rl.fill("x root@<address>", None), "x root@<address>")
        # Its own address stays; any other is still masked, and a short alias shields nothing inside a word.
        self.assertEqual(rl.show("host 10.0.0.9 port 22, not 10.0.0.99 nor 10.0.0.8", "root@10.0.0.9"),
                         "host 10.0.0.9 port 22, not <ip> nor <ip>")
        self.assertEqual(rl.show("ssh: Could not resolve hostname DS: no; words, rgds-ds0 192.168.1.4", "ds"),
                         "ssh: Could not resolve hostname DS: no; words, rgds-ds0 <ip>")
        self.assertEqual(rl.show("token=abc root@<address>", "root@h"), "token=<masked> root@h")
        self.assertEqual(rl.show("10.0.0.9 root@<address>", None), "<ip> root@<address>")

    def test_failures_through_ssh(self):
        bindir = os.path.join(self.tmp.name, "bin")
        os.makedirs(bindir)
        with open(os.path.join(bindir, "ssh"), "w") as f:
            f.write("#!/bin/sh\necho '%s' >&2\nexit 255\n" % self.ERRS[0])
        os.chmod(os.path.join(bindir, "ssh"), 0o755)
        with mock.patch.dict(os.environ, {"PATH": bindir + os.pathsep + os.environ.get("PATH", "")}):
            with self.assertRaises(dl.Failed) as e:
                rl.run_device(self.HOST, "pass\n", timeout=10)
            self.assertIn("ssh said: ssh: Could not resolve hostname mydsplus-7f3a.local", str(e.exception))
            q = queue.Queue()
            s = rl.Session(self.HOST, rl.hands_source(cr.TOUCH), [], q)
            while q.get(timeout=TIMEOUT)[0] != "eof":
                pass
            s.close(5)
            self.assertIn("mydsplus-7f3a.local", s.failure())
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = cr.do_check(argparse.Namespace(local=False, host=self.HOST, no_net=True), out=self.out)
        self.assertEqual(code, 1)
        self.assertIn("This PC can't find that host name", buf.getvalue())
        self.assertIn("mydsplus-7f3a.local", buf.getvalue())
        self.assertIn("mydsplus-7f3a.local", "\n".join(self.outputs()))

    def test_the_check_fills_its_commands(self):
        build_ds_plus(self.root)
        with open(self.root + rl.PROBE_OUT, "w") as f:
            f.write("my notes\n")  # not the probe's: the check gives the commands to look at it
        code, printed = report(run_device(self.root), self.out, host="root@10.0.0.9")
        self.assertIn("see it: ssh root@10.0.0.9 cat %s" % rl.PROBE_OUT, printed)
        self.assertNotIn("root@<address>", printed)
        log = next(os.path.join(self.out, n) for n in os.listdir(self.out) if n.endswith(".log"))
        with open(log) as f:
            self.assertIn("ssh root@10.0.0.9 cat", f.read())
        with open(log[:-4] + ".json") as f:
            self.assertNotIn("10.0.0.9", f.read(), "the .json is the data: placeholders, no address")


class CheckEdgesMore(Base):
    """The check's lines for the kernel's serial modules, the CA roots and the probe not run yet."""

    PEM = "-----BEGIN CERTIFICATE-----\n%s\n-----END CERTIFICATE-----\n"

    def summary(self):
        r = run_device(self.root)
        code, printed = report(r, self.out)
        self.assertEqual(code, 0)
        self.assertEqual(r["errors"], {})
        return r, printed

    def config(self, t, *repl):
        c = CONFIG
        for a, b in repl:
            c = c.replace(a, b)
        t.write("/proc/config.gz", gzip.compress(c.encode()))

    def test_ch341_module_missing(self):
        t = build_ds_plus(self.root)
        self.config(t, ("# CONFIG_USB_SERIAL_CH341 is not set", "CONFIG_USB_SERIAL_CH341=m"))
        r, printed = self.summary()
        self.assertIn("CH341=m but NO module file: a CH340/CH340K board would get no port", printed)
        self.assertIn("C5 U10 U11 U12 the =m drivers (CH341) on plug-in: no /lib/modules/6.1.141/modules.alias "
                      "(modules.dep missing too), so nothing loads them when a board is plugged in", printed)

    def test_modules_in_a_flat_folder(self):
        t = build_ds_plus(self.root)
        self.config(t, ("# CONFIG_USB_SERIAL_CH341 is not set", "CONFIG_USB_SERIAL_CH341=m"),
                    ("CONFIG_USB_ACM=y", "CONFIG_USB_ACM=m"))
        t.write("/lib/modules/ch341.ko", b"\0ko")
        t.write("/lib/modules/cdc-acm.ko", b"\0ko")
        r, printed = self.summary()
        self.assertIn("CH341=m (file ch341.ko, not loaded now)", printed)
        self.assertIn("the =m drivers (USB_ACM CH341) on plug-in: no /lib/modules/6.1.141/modules.alias", printed)
        t.write("/lib/modules/6.1.141/modules.alias", "alias usb:v1A86p7523d*dc*dsc*dp*ic*isc*ip*in* ch341\n")
        r, printed = self.summary()
        self.assertIn("/lib/modules/6.1.141/modules.alias is there, so modprobe can load them", printed)

    def test_roots_from_the_folder_alone(self):
        t = build_ds_plus(self.root)
        os.remove(self.root + "/etc/ssl/certs/ca-certificates.crt")
        for n, b in (("a.pem", "AA=="), ("b.pem", "AQ=="), ("c.pem", "Ag==")):
            t.write("/etc/ssl/certs/" + n, self.PEM % b)
        t.link("/etc/ssl/certs/1234abcd.0", "a.pem")  # a hash link beside it: Go skips it
        r, printed = self.summary()
        self.assertIn("CA: Go would have 3 roots: no bundle file reads, 3 more from /etc/ssl/certs (5 entries)",
                      printed)
        self.assertNotIn("8.7.2 decides", printed)
        self.assertEqual(r["C29"]["dirs"]["/etc/ssl/certs"]["cert_files"], 3)

    def test_a_dangling_bundle_is_skipped(self):
        t = build_ds_plus(self.root)
        os.remove(self.root + "/etc/ssl/certs/ca-certificates.crt")
        t.link("/etc/ssl/certs/ca-certificates.crt", "../gone/ca-certificates.crt")
        t.write("/etc/ssl/cert.pem", self.PEM % "AA==" + self.PEM % "AQ==")
        r, printed = self.summary()
        self.assertEqual(r["C29"]["go_reads"], "/etc/ssl/cert.pem")
        self.assertIn("CA: Go would have 2 roots: 2 from /etc/ssl/cert.pem (0 kB)", printed)
        self.assertIn("C29 L24 Go skips /etc/ssl/certs/ca-certificates.crt: there, but it doesn't read (a dangling "
                      "link?)", printed)

    def test_the_folder_repeats_the_bundle(self):
        t = build_ds_plus(self.root)  # its bundle holds AA== and AQ==
        t.write("/etc/ssl/certs/a.pem", self.PEM % "AA==")
        t.write("/etc/ssl/certs/c.pem", self.PEM % "Ag==")
        r, printed = self.summary()
        self.assertIn("CA: Go would have 3 roots: 2 from /etc/ssl/certs/ca-certificates.crt (0 kB), 1 more from "
                      "/etc/ssl/certs (4 entries)", printed)

    def test_no_roots_at_all(self):
        build_ds_plus(self.root)
        os.remove(self.root + "/etc/ssl/certs/ca-certificates.crt")
        r, printed = self.summary()
        self.assertIn("CA: Go would have NO roots (8.7.2 decides what meshflash does): no bundle file reads, 0 more "
                      "from /etc/ssl/certs (1 entry), no /etc/pki/tls/certs", printed)

    def test_ssl_cert_names_on_a_line_of_their_own(self):
        build_ds_plus(self.root)
        a = argparse.Namespace(no_net=False, local=False)
        r = rl.run_local(cr.SOURCE, cr.device_args(a, root=self.root, fake=True), timeout=TIMEOUT,
                         env=dict(ENV, SSL_CERT_FILE="/x/ca.pem"))
        code, printed = report(r, self.out)
        self.assertIn("C29 L24 set in this ssh login's environment: SSL_CERT_FILE (Go reads SSL_CERT_FILE and "
                      "SSL_CERT_DIR in place of its own lists)", printed)
        self.assertNotIn("/x/ca.pem", printed)
        ca = [l for l in printed.splitlines() if l.startswith("C29 L23 L24")][0]
        self.assertTrue(ca.endswith("no /etc/pki/tls/certs"), ca)

    def test_installed_but_no_output_says_what_next(self):
        build_ds_plus(self.root)
        os.remove(self.root + rl.PROBE_OUT)
        r, printed = self.summary()
        self.assertIn("C15 L5 L6 L8 the Apps probe: installed; no output yet\n", printed)
        self.assertIn("C15 L3 next, the owner runs it from Apps. If that was done, it refused to write: the menu "
                      "ran a copy, or fed it to a shell (by . or stdin) from outside /mnt/mmc/Roms/APPS: that is L3's "
                      "answer\n", printed)
        os.remove(self.root + rl.PROBE_SCRIPT)
        r, printed = self.summary()
        self.assertNotIn("C15 L3 next", printed)


class LidBoard(Base):
    """What a sleep did to a board on the host port: its USB device's number, and the kernel's USB lines (U22)."""

    BOARD = {"usb": "3-1", "devnum": "2", "busnum": "3", "id": "239a:8029"}

    def test_the_capture_records_each_ports_usb_device(self):
        root = os.path.realpath(self.root)
        t = build_ds_plus(root)
        usb = "/sys/devices/platform/fd840000.usb/usb3/3-1"
        for k, v in (("devnum", "2"), ("busnum", "3"), ("idVendor", "239a"), ("idProduct", "8029")):
            t.write(usb + "/" + k, v + "\n")
        t.mkdir(usb + "/3-1:1.0")
        t.rlink("/sys/class/tty/ttyACM0/device", usb + "/3-1:1.0")
        os.remove(root + "/dev/input/event0")
        t.write("/dev/input/event0", touch_event_bytes([(1, 110, 1), SYN, (1, 111, 1), SYN]))
        os.remove(root + "/sys/power/wakeup_count")
        t.write("/sys/power/wakeup_count", "17\n")
        r = rl.run_local(rl.hands_source(cr.LID_CAPTURE), ["--root", root, "--fake", "--secs", "0"], timeout=TIMEOUT)
        self.assertEqual(r["before"]["boards"], {"ttyACM0": self.BOARD})
        board, kern = cr.lid_board_lines(r["before"], r["after"], r["dmesg_new"])
        self.assertIn("ttyACM0 stayed attached (USB 3-1 239a:8029, the same devnum 2)", board)

    def test_a_board_that_re_enumerated(self):
        # The same tty and the same masked by-id name: only the devnum and the kernel's lines tell.
        b = {"ttys": ["ttyACM0"], "boards": {"ttyACM0": dict(self.BOARD)},
             "by_id": {"usb-RAKwireless_<serial>-if00": "ttyACM0"}}
        a = {"ttys": ["ttyACM0"], "boards": {"ttyACM0": dict(self.BOARD, devnum="3")}, "by_id": dict(b["by_id"])}
        km = ["[ 100.0] PM: suspend entry (deep)", "[ 100.1] PM: suspend devices", "[ 100.2] PM: resume devices",
              "[ 101.0] usb 3-1: USB disconnect, device number 2",
              "[ 101.5] usb 3-1: new full-speed USB device number 3 using ohci-platform",
              "[ 101.6] cdc_acm 3-1:1.0: ttyACM0: USB ACM device", "[ 102.0] PM: suspend exit"]
        board, kern = cr.lid_board_lines(b, a, km)
        self.assertIn("ttyACM0 RE-ENUMERATED in the sleep (USB 3-1 devnum 2 -> 3-1 3: it lost power or reset)", board)
        self.assertIn("by-id before usb-RAKwireless_<serial>-if00, after usb-RAKwireless_<serial>-if00", board)
        self.assertIn("USB disconnect YES, new USB device YES; [ 101.0] usb 3-1: USB disconnect", kern)

    def test_no_by_id_still_watches_the_port(self):
        b = {"ttys": ["ttyACM0"], "boards": {"ttyACM0": dict(self.BOARD)}, "by_id": {}}
        board, kern = cr.lid_board_lines(b, dict(b), [])
        self.assertIn("ttyACM0 stayed attached", board)
        self.assertIn("by-id before none, after none", board)
        self.assertIn("USB disconnect no, new USB device no", kern)

    def test_no_board_and_a_port_gone(self):
        board, kern = cr.lid_board_lines({"ttys": [], "by_id": {}}, {"ttys": [], "by_id": {}}, [])
        self.assertIn("no board to watch", board)
        board, kern = cr.lid_board_lines({"ttys": ["ttyACM0"]}, {"ttys": []},
                                         ["usb 3-1: USB disconnect, device number 2"])
        self.assertIn("ttyACM0 WENT AWAY", board)
        self.assertIn("USB disconnect YES", kern)


def timed(tc, frames):
    """Feeds Touches frames at the given times, [(t, [(type, code, value), ...])], each ended by SYN_REPORT."""
    for t, evs in frames:
        for y, c, v in list(evs) + [SYN]:
            tc.feed({"e": "event1", "t": t, "y": y, "c": c, "v": v})
    return tc.close()


class StillTaps(unittest.TestCase):
    """Taps as the input core passes them on under protocol B and single touch: a value that didn't change is
    dropped, and a frame with nothing but its SYN_REPORT too, so a stylus held still sends one frame."""

    @staticmethod
    def b_tap(t, x, y, tid, up):
        return [(t, [(3, 57, tid), (3, 53, x), (3, 54, y), (3, 48, 5), (1, 330, 1), (3, 0, x), (3, 1, y)]),
                (up, [(3, 57, -1), (1, 330, 0)])]

    def test_protocol_b(self):
        tc = cr.Touches()
        cs = timed(tc, self.b_tap(1.0, 12, 9, 5, 1.15) + self.b_tap(2.0, 1012, 11, 6, 2.15) +
                   self.b_tap(3.0, 1010, 760, 7, 3.15) + self.b_tap(5.0, 500, 400, 8, 5.01))
        self.assertEqual([c["frames"] for c in cs], [1, 1, 1, 1])
        self.assertEqual([tc.real(c) for c in cs], [True, True, True, False], "by time: 150, 150, 150 and 10 ms")
        self.assertEqual(tc.rule(), "20 ms")
        w = corners(cs, TOUCH_AXES, tc.real, tc.rule())
        self.assertIn("unrotated, as expected", w)
        self.assertNotIn("not used", w, "the 10 ms ghost is no tap")

    def test_single_touch(self):
        tc = cr.Touches()
        cs = timed(tc, [(1.0, [(1, 330, 1), (3, 0, 12), (3, 1, 9)]), (1.15, [(1, 330, 0)]),
                        (2.0, [(1, 330, 1), (3, 0, 1012), (3, 1, 11)]), (2.15, [(1, 330, 0)]),
                        (3.0, [(1, 330, 1), (3, 0, 1010), (3, 1, 760)]), (3.15, [(1, 330, 0)])])
        self.assertEqual([(c["first"], c["frames"]) for c in cs], [((12, 9), 1), ((1012, 11), 1), ((1010, 760), 1)])
        self.assertTrue(all(tc.real(c) for c in cs))
        self.assertTrue(corners(cs, TOUCH_AXES, tc.real, tc.rule()).startswith(
            "top-left (12,9), top-right (1012,11), bottom-right (1010,760) of 1024x768: unrotated"))

    def test_protocol_a_still_by_frames(self):
        tc = cr.Touches()
        cs = timed(tc, [(1.0, [(1, 330, 1), (3, 53, 500), (3, 54, 400), (3, 57, 0), (0, 2, 0)]),
                        (1.05, [(1, 330, 0)])])
        self.assertEqual(cs[0]["frames"], 1)
        self.assertFalse(tc.real(cs[0]), "under A every frame arrives: one frame is a ghost, however long")
        self.assertEqual(tc.rule(), "two frames")


LANDSCAPE = {"53": {"value": 0, "min": 0, "max": 1024}, "54": {"value": 0, "min": 0, "max": 768}}
PORTRAIT = {"53": {"value": 0, "min": 0, "max": 768}, "54": {"value": 0, "min": 0, "max": 1024}}
# Where the owner's stylus lands near each corner, as shares of the screen (x, y): a little inside each, unevenly.
EXACT = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0))
NOISY = ((0.04, 0.07), (0.93, 0.02), (0.97, 0.91))


def corner_taps(mapping, axes, where=EXACT, frames=3):
    """The three corner taps (top-left, top-right, bottom-right) as a panel lying as mapping says (cr.MAPPINGS' key)
    reports them: each screen share put back on the raw axis it comes from, flipped where the sign is -1."""
    rng = cr.touch_ranges(axes)
    taps = []
    for sx, sy in where:
        share = [0.0, 0.0]
        share[mapping[0]] = sx if mapping[1] > 0 else 1 - sx
        share[mapping[2]] = sy if mapping[3] > 0 else 1 - sy
        taps.append({"first": tuple(int(round(lo + v * (hi - lo))) for v, (lo, hi) in zip(share, rng)),
                     "frames": frames})
    return taps


def ghost(x, y):
    return {"first": (x, y), "frames": 1}


class ThreeCorners(unittest.TestCase):
    """C24's corner reading (I12): three taps, top-left, top-right, bottom-right (the owner's answer, 30 Nov 2026),
    settle every one of the eight ways the panel can lie."""

    WORDS = {
        (0, 1, 1, 1): "unrotated, as expected: screen x from raw x, screen y from raw y",
        (0, -1, 1, 1): "X flipped (mirrored left to right): screen x from raw x flipped, screen y from raw y",
        (0, 1, 1, -1): "Y flipped (mirrored top to bottom): screen x from raw x, screen y from raw y flipped",
        (0, -1, 1, -1): "turned 180 degrees (X and Y both flipped): screen x from raw x flipped, screen y from raw y "
                        "flipped",
        (1, 1, 0, 1): "X and Y swapped (mirrored across the top-left to bottom-right diagonal): screen x from raw y, "
                      "screen y from raw x",
        (1, -1, 0, -1): "X and Y swapped and both flipped (mirrored across the other diagonal): screen x from raw y "
                        "flipped, screen y from raw x flipped",
        (1, 1, 0, -1): "a quarter turn (the panel's axes turned anticlockwise from the screen's): screen x from raw "
                       "y, screen y from raw x flipped",
        (1, -1, 0, 1): "a quarter turn (the panel's axes turned clockwise from the screen's): screen x from raw y "
                       "flipped, screen y from raw x",
    }

    def test_all_eight_mappings(self):
        self.assertEqual(sorted(self.WORDS), sorted(cr.MAPPINGS))
        for m, want in self.WORDS.items():
            swapped = m[0] == 1
            # A swapped panel's controller most likely gives portrait ranges; landscape ones are flagged.
            for axes in (PORTRAIT, LANDSCAPE):
                for where in (EXACT, NOISY):
                    w = corners(corner_taps(m, axes, where), axes)
                    self.assertIn(": " + want, w, (m, where))
                    self.assertNotIn("unclear", w)
                    self.assertNotIn("weren't all near", w, (m, where))
                    self.assertNotIn("outside the ranges", w)
                    portrait = axes is PORTRAIT
                    self.assertEqual("as a swap makes them" in w, portrait and swapped, w)
                    self.assertEqual("yet its ranges are" in w, portrait != swapped, w)

    def test_where_each_tap_was(self):
        w = corners(corner_taps((1, 1, 0, -1), PORTRAIT, NOISY), PORTRAIT)
        self.assertTrue(w.startswith("top-left (714,41), top-right (753,952), bottom-right (69,993) of 768x1024: a "
                                     "quarter turn"), w)

    def test_ghosts_and_a_tap_again_are_left_out(self):
        for m in cr.MAPPINGS:
            axes = PORTRAIT if m[0] == 1 else LANDSCAPE
            a, b, c = corner_taps(m, axes, NOISY)
            # A ghost at the last place before each tap (I13), and the top-right tapped twice.
            taps = [ghost(500, 400), a, ghost(*a["first"]), b, dict(b, first=(b["first"][0] + 5, b["first"][1] - 4)),
                    ghost(*b["first"]), c]
            w = corners(taps, axes)
            self.assertIn(": " + self.WORDS[m], w, m)
            self.assertNotIn("not used", w)
        roles = cr.tap_roles(taps, axes)
        self.assertEqual(roles, ["ghost", 0, "ghost", 1, "again", "ghost", 2])

    def test_by_the_panels_own_rule(self):
        # Under protocol B a ghost is told by time (Touches.real), not by frames.
        taps = corner_taps((0, 1, 1, 1), LANDSCAPE, NOISY, frames=1)
        taps.insert(1, {"first": (300, 300), "frames": 1})
        real = lambda c: c["first"] != (300, 300)  # noqa: E731  the 10 ms one
        self.assertIn("unrotated, as expected", corners(taps, LANDSCAPE, real, "20 ms"))
        self.assertTrue(corners(taps, LANDSCAPE).startswith("no tap with a position that lasted two frames"))

    def test_fewer_than_three(self):
        a, b, c = corner_taps((0, 1, 1, 1), LANDSCAPE, NOISY)
        self.assertEqual(corners([a, ghost(500, 400), b], LANDSCAPE, rule="20 ms"),
                         "only 2 places tapped (taps that lasted 20 ms; the same place again counts once), at (41,54) "
                         "(952,15): the corners weren't measured (three are needed: top-left, top-right, "
                         "bottom-right, in that order)")
        self.assertTrue(corners([a, a, a], LANDSCAPE).startswith("only 1 place tapped"))
        # A contact that lasted three frames but had no position is no tap with a position.
        self.assertEqual(cr.corner_words([ghost(1, 1), {"first": None, "frames": 3}], LANDSCAPE),
                         ("no tap with a position that lasted two frames: the corners weren't measured (three are "
                          "needed: top-left, top-right, bottom-right, in that order)", None))
        self.assertEqual(corners([], {}), corners([], LANDSCAPE), "no ranges: I12's 1024x768")

    def test_out_of_order(self):
        a, b, c = corner_taps((0, 1, 1, 1), LANDSCAPE, NOISY)
        # The old order (top-left, bottom-right) with the top-right last: the first move runs across the diagonal.
        w = corners([a, c, b], LANDSCAPE)
        self.assertIn("unclear: from the top-left tap to the top-right one, raw x moved 93% of its range and raw y "
                      "84% (along an edge, only one of them should move): were they tapped top-left, top-right, "
                      "bottom-right, in that order? Look at the numbers", w)
        self.assertIn("unclear: from the top-right tap to the bottom-right one",
                      corners([b, a, c], LANDSCAPE))
        self.assertIn("unclear: both moves ran along raw x", corners([a, b, a], LANDSCAPE))
        w = corners([c, a, b], PORTRAIT)
        self.assertIn("the controller's ranges are portrait (768x1024): X and Y are likely swapped", w)
        # The reverse order can't be told from a swap by the taps alone: only the ranges' shape gives it away.
        w = corners([c, b, a], LANDSCAPE)
        self.assertIn("X and Y swapped and both flipped", w)
        self.assertIn("yet its ranges are landscape (1024x768): look at the numbers (taps that went down or up an edge "
                      "first, such as top-left, bottom-left, bottom-right, read as a swap or a quarter turn)", w)

    # The eight orders that run along two edges, as (screen x, y) shares, and what each reads as on an unrotated
    # panel with landscape ranges.
    ORDERS = {
        "TL TR BR": ((0, 0), (1, 0), (1, 1)), "TR TL BL": ((1, 0), (0, 0), (0, 1)),
        "BL BR TR": ((0, 1), (1, 1), (1, 0)), "BR BL TL": ((1, 1), (0, 1), (0, 0)),
        "TL BL BR": ((0, 0), (0, 1), (1, 1)), "BL TL TR": ((0, 1), (0, 0), (1, 0)),
        "TR BR BL": ((1, 0), (1, 1), (0, 1)), "BR TR TL": ((1, 1), (1, 0), (0, 0))}

    def test_other_orders_along_two_edges(self):
        """The known limit: a mirrored order on one panel is the right order on a mirrored panel, so the taps alone
        can't tell them. Three wrong orders read as a flip or turned 180 degrees with no flag (only the live lines,
        which name each tap by its place in the order, show them); the four that go down or up an edge first read as
        a swap or a quarter turn, which landscape ranges flag."""
        silent = {"TR TL BL": "X flipped", "BL BR TR": "Y flipped", "BR BL TL": "turned 180 degrees"}
        for order, where in self.ORDERS.items():
            w = corners(corner_taps((0, 1, 1, 1), LANDSCAPE, where), LANDSCAPE)
            for flag in ("unclear", "weren't all near", "outside the ranges", "cover only"):
                self.assertNotIn(flag, w, order)
            if order == "TL TR BR":
                self.assertIn("unrotated, as expected", w)
                self.assertNotIn("yet", w)
            elif order in silent:
                self.assertIn(": " + silent[order], w, order)
                self.assertNotIn("yet", w, "%s: a known limit, nothing can flag it" % order)
            else:
                self.assertTrue("swapped" in w or "a quarter turn" in w, (order, w))
                self.assertIn("yet its ranges are landscape (1024x768): look at the numbers (taps that went down or "
                              "up an edge first", w, order)

    def test_square_ranges_flag_no_shape(self):
        # Neither landscape nor portrait: a swap is read, and the ranges' shape says nothing for or against it.
        square = {"53": {"value": 0, "min": 0, "max": 4096}, "54": {"value": 0, "min": 0, "max": 4096}}
        for m in ((1, 1, 0, 1), (0, 1, 1, 1)):
            w = corners(corner_taps(m, square, NOISY), square)
            self.assertIn(": " + self.WORDS[m], w)
            self.assertNotIn("yet its ranges are", w)
            self.assertNotIn("as a swap makes them", w)
        w = corners(corner_taps((0, 1, 1, 1), LANDSCAPE, self.ORDERS["TL BL BR"]), square)
        self.assertIn("X and Y swapped", w)
        self.assertNotIn("yet", w, "down the left edge first: square ranges can't show it")

    def test_ranges_from_a_nonzero_min(self):
        # Each share counts from its axis's min: 1000..2024 x 1000..1768, the taps in its corners.
        offset = {"53": {"value": 0, "min": 1000, "max": 2024}, "54": {"value": 0, "min": 1000, "max": 1768}}
        taps = [{"first": p, "frames": 3} for p in ((1010, 1010), (2014, 1010), (2014, 1758))]
        self.assertEqual(cr.corner_words(taps, offset), (
            "top-left (1010,1010), top-right (2014,1010), bottom-right (2014,1758) of 1000..2024 x 1000..1768",
            "unrotated, as expected: screen x from raw x, screen y from raw y"))
        taps[0] = {"first": (960, 1010), "frames": 3}  # below raw x's min
        self.assertIn("; some taps fall outside the ranges EVIOCGABS gave: those ranges may not be this panel's",
                      cr.corner_words(taps, offset)[0])

    def test_a_tap_again_a_little_further_in(self):
        # The top-left tapped again up to a quarter of the panel further in (as after a tap too short to count) is
        # still the top-left: the next corner is half the panel away at least.
        tl, tr, br = (41, 54), (952, 15), (993, 699)
        for again in ((163, 61), (130, 61), (80, 60), (41, 140), (250, 100), (290, 230)):
            taps = [{"first": p, "frames": 3} for p in (tl, again, tr, br)]
            self.assertEqual(cr.tap_roles(taps, LANDSCAPE), [0, "again", 1, 2], again)
            self.assertIn("unrotated, as expected", corners(taps, LANDSCAPE), again)
        # One in the middle of the panel is not the same place: it breaks the set, and the words say so.
        taps = [{"first": p, "frames": 3} for p in (tl, (470, 330), tr, br)]
        self.assertEqual(cr.tap_roles(taps, LANDSCAPE), [0, 1, 2, "extra"])
        self.assertIn("unclear", corners(taps, LANDSCAPE))

    def test_ranges_larger_than_the_taps(self):
        # Ranges of 0..4095 while the panel reports 0..1024 (mainline goodix's fallback): the corners still count
        # as three (the same place is a quarter of I12's 1024 at most), the reading stands, and the words say the
        # taps cover only part of the ranges, not that the order was wrong.
        big = {"53": {"value": 0, "min": 0, "max": 4095}, "54": {"value": 0, "min": 0, "max": 4095}}
        taps = [{"first": p, "frames": 3} for p in ((41, 54), (163, 61), (952, 15), (993, 699))]
        self.assertEqual(cr.tap_roles(taps, big), [0, "again", 1, 2])
        taps_words, panel = cr.corner_words(taps, big)
        self.assertEqual(taps_words, "top-left (41,54), top-right (952,15), bottom-right (993,699) of 4095x4095")
        self.assertEqual(panel, "unrotated, as expected: screen x from raw x, screen y from raw y; but the moves along "
                                "the edges cover only 22% of raw x's range and 17% of raw y's range: the ranges "
                                "EVIOCGABS gave may be larger than what the panel reports, or the taps weren't near "
                                "the corners (look at the numbers)")
        # Only raw x's range too large: the words name that one alone.
        wide = {"53": {"value": 0, "min": 0, "max": 4095}, "54": {"value": 0, "min": 0, "max": 768}}
        self.assertIn("unrotated, as expected: screen x from raw x, screen y from raw y; but the moves along the edges "
                      "cover only 22% of raw x's range: the ranges EVIOCGABS gave", corners(taps, wide))
        # A move that leads on neither axis is still unclear, however short.
        w = corners([{"first": p, "frames": 3} for p in ((41, 54), (600, 500), (993, 699))], big)
        self.assertIn("unclear: from the top-left tap to the top-right one", w)

    def test_no_ranges_read(self):
        # No EVIOCGABS ranges: I12's 1024x768 stands in, and the words say so rather than name EVIOCGABS.
        taps_words, panel = cr.corner_words(corner_taps((0, 1, 1, 1), LANDSCAPE, NOISY), {})
        self.assertEqual(taps_words, "top-left (41,54), top-right (952,15), bottom-right (993,699) of I12's 1024x768, "
                                     "none read")
        self.assertTrue(panel.startswith("unrotated, as expected"), panel)
        taps = corner_taps((0, 1, 1, 1), LANDSCAPE, NOISY)
        taps[2] = {"first": (1100, 800), "frames": 3}
        taps_words = cr.corner_words(taps, {})[0]
        self.assertIn("; some taps fall outside I12's 1024x768 (no ranges were read)", taps_words)
        self.assertNotIn("EVIOCGABS", taps_words)

    def test_far_from_the_corners_or_outside_the_ranges(self):
        w = corners(corner_taps((0, 1, 1, 1), LANDSCAPE, ((0.3, 0.3), (0.95, 0.3), (0.95, 0.95))), LANDSCAPE)
        self.assertIn("unrotated, as expected", w)
        self.assertIn("; but the taps weren't all near those corners: look at the numbers", w)
        # The RG DS tree's 640x480 (I12) against a panel that says 1024x768.
        small = {"53": {"value": 0, "min": 0, "max": 640}, "54": {"value": 0, "min": 0, "max": 480}}
        taps_words, panel = cr.corner_words(corner_taps((0, 1, 1, 1), LANDSCAPE, NOISY), small)
        self.assertEqual(taps_words, "top-left (41,54), top-right (952,15), bottom-right (993,699) of 640x480; some "
                                     "taps fall outside the ranges EVIOCGABS gave: those ranges may not be this "
                                     "panel's")
        self.assertTrue(panel.startswith("unrotated, as expected"), panel)

    def test_taps_after_the_three(self):
        taps = corner_taps((0, -1, 1, 1), LANDSCAPE, NOISY) + [{"first": (500, 400), "frames": 3}, ghost(9, 9),
                                                               {"first": (20, 300), "frames": 4}]
        taps_words, panel = cr.corner_words(taps, LANDSCAPE)
        self.assertTrue(taps_words.endswith("of 1024x768; 2 more taps after them not used, the first at (500,400)"),
                        taps_words)
        self.assertEqual(panel, "X flipped (mirrored left to right): screen x from raw x flipped, screen y from raw y")
        # However many more come, the line names only the first.
        many = taps + [{"first": (300 + i, 300), "frames": 3} for i in range(20)]
        self.assertTrue(cr.corner_words(many, LANDSCAPE)[0].endswith("22 more taps after them not used, the first "
                                                                     "at (500,400)"))

    def test_live_words(self):
        taps = [ghost(500, 400)] + corner_taps((0, 1, 1, 1), LANDSCAPE, NOISY)
        taps.insert(2, dict(taps[1]))
        taps += [{"first": None, "frames": 3}, {"first": (500, 400), "frames": 3}]
        roles = cr.tap_roles(taps, LANDSCAPE)
        self.assertEqual([cr.role_words(roles, i, "two frames") for i in range(len(taps))], [
            "under two frames: one of I13's short contacts, not a tap",
            "the top-left tap; next, TOP-RIGHT",
            "the same place again: still the top-left tap",
            "the top-right tap; next, BOTTOM-RIGHT",
            "the bottom-right tap: that's all three (Enter here ends it sooner)",
            "no position came: not counted",
            "after the three corners: not used"])


class WordsMore(unittest.TestCase):
    def test_wayland_shm_formats_only(self):
        t = ("interface: 'wl_shm', version: 1, name: 2\n\tformats (fourcc):\n\t0x34325241 = 'AR24'\n"
             "\t0x34325258 = 'XR24'\ninterface: 'zwp_linux_dmabuf_v1', version: 3, name: 3\n"
             "\tformats (fourcc) and modifiers (names):\n\t0x3231564e = 'NV12'; 0x0000000000000000 = LINEAR\n"
             "\t0x34324258 = 'XB24'; 0x00ffffffffffffff = INVALID\n")
        self.assertIn("C9 wl_shm formats: AR24 XR24", cr.wayland_words(t))

    def test_another_button_named_elsewhere(self):
        devs = {"event5": {"name": "ANBERNIC-rk3568-keys", "axes": {}}, "event4": {"name": "adc-keys", "axes": {}}}
        line, rec = cr.button_answer("another button", [{"e": "event5", "t": 1, "y": 1, "c": 312, "v": 1}], devs,
                                     "pressed")
        self.assertTrue(line.endswith("(a button named elsewhere, not a new one)"), line)
        line, rec = cr.button_answer("another button", [{"e": "event4", "t": 1, "y": 1, "c": 159, "v": 1}], devs,
                                     "pressed")
        self.assertNotIn("named elsewhere", line)
        words = dict((p[0], p[1]) for p in cr.BUTTON_PROMPTS)["another button"]
        self.assertIn("not Menu (the RG button) or Return (they come next)", words)

    def test_wake_words(self):
        for err in ("ssh: connect to host 10.1.2.3 port 22: Connection timed out", "",
                    "ssh: no answer within 200 s (timed out)"):
            w = rl.why_ssh_failed("root@10.1.2.3", 255, err)
            self.assertIn("To wake it: Open the lid; if it is open already, close it for a moment and open it again", w)
            self.assertIn("To wake it: %s Then " % rl.WAKE, w)
        # The lid first; then the Wi-Fi, as an awake DS+ off it doesn't answer either and the holding probe may leave
        # its screens dark; a short Power press only after both, and never while it is awake (the owner's answer, 30
        # Nov 2026).
        self.assertLess(rl.WAKE.index("lid"), rl.WAKE.index("Wi-Fi"))
        self.assertLess(rl.WAKE.index("Wi-Fi"), rl.WAKE.index("Power"))
        self.assertIn("Give its Wi-Fi a minute to come back, and check the DS+ is on your Wi-Fi. Only if it still "
                      "doesn't answer this PC after that, and its screens stay dark, press Power once, briefly: the "
                      "last resort.", rl.WAKE)
        self.assertTrue(rl.WAKE.endswith("While the DS+ is awake, never press Power: it puts it to sleep."))
        # Where another address may be why, the router's list comes before any wake (the lid sleeps an awake DS+).
        w = rl.why_ssh_failed("root@10.1.2.3", 255, "ssh: connect to host 10.1.2.3 port 22: Connection timed out")
        self.assertIn("or at another address. First look in your router's list of devices: if the DS+ is there at "
                      "another address, run again with that one. If not, it may be asleep. To wake it: %s Then try "
                      "again." % rl.WAKE, w)
        self.assertNotIn("Then check it is on your Wi-Fi", w, "WAKE says it, before the last resort")
        self.assertLess(w.index("router's list"), w.index("Power"))
        # The idle prompt gives no wake words: waking it then would be measured as Auto Lock's doing.
        idle = cr.AUTOLOCK_IDLE % ("1 min", "12:00")
        self.assertIn("It may lock or sleep, and its screens may go dark: don't touch it, not even to wake it. Then "
                      "type y and Enter here: I ask the DS+ then, and if it doesn't answer I say how to wake it. Just "
                      "Enter skips it.", idle)
        self.assertNotIn("Power", idle)
        self.assertNotIn("lid", idle)
        self.assertIn("Just Enter skips it", cr.AUTOLOCK_ASK)

    def test_a_silent_program_gives_the_wake_words(self):
        with tempfile.TemporaryDirectory() as out:
            h = cr.Hands("signals", None, out, keys=False)
            h.next = lambda timeout: ("timeout", None)
            with self.assertRaises(cr.Abort) as e:
                h.state()
        self.assertEqual(str(e.exception), "FAILED: the DS+ said nothing for 60 s: the link dropped, or the DS+ is "
                                           "asleep. To wake it: %s Then run the step again." % rl.WAKE)

    def test_lid_fetch_gives_up_with_the_wake_words(self):
        clock = Ticks()
        fake_time = argparse.Namespace(monotonic=clock, sleep=lambda s: setattr(clock, "now", clock.now + s))
        h = argparse.Namespace(local=True, extra=[], host=None, tell=lambda line: None)

        def no_answer(*a, **k):
            raise dl.Failed("ssh to the DS+ failed (exit 255) without a word")

        with mock.patch.object(cr, "time", fake_time), mock.patch.object(rl, "run_local", no_answer):
            with self.assertRaises(cr.Abort) as e:
                cr.fetch_lid(h, clock.now)
        # A Power press to wake it may land among the lid's keys: only the owner can say it was theirs.
        self.assertIn("didn't answer within 90 s: asleep, or off the Wi-Fi. To wake it: %s If it came to a Power "
                      "press, tell Claude: the capture may show it among the lid's keys. What the capture saw" %
                      rl.WAKE, str(e.exception))

    # A never-Power, in any of the ways the words put it: never (press) Power, Power is/stays never, Power: never, not
    # Power, do not / don't press Power. (?<!/) keeps /sys/power out.
    NEVER_POWER = re.compile(r"(?i)\bnever\W+(?:press\W+)?power\b|\bpower\W+(?:is|stays)\W+never\b|\bnot\W+power\b|"
                             r"(?<!/)\bpower\W+never\b|\b(?:do\W+not|don't)\W+press\W+power\b")

    def never_power_without_awake(self, text):
        text = re.sub(r"\s+", " ", text)
        found = list(self.NEVER_POWER.finditer(text))
        bad = [text[max(0, m.start() - 40):m.end() + 60] for m in found]
        return found, [n for n in bad if not ("awake" in n or "puts the DS+ to sleep" in n)]

    def test_power_is_never_pressed_while_awake(self):
        """Every never-Power, in the tools' words, the runbook and the research, says while awake, so none
        contradicts the wake advice's last resort (the owner's answer, 30 Nov 2026)."""
        for name in ("check_rgds.py", "rgdslib.py", os.path.join("..", "..", "docs", "rgds-ds0.md"),
                     os.path.join("..", "..", "docs", "rgdsplus-research.md")):
            with open(os.path.join(HERE, name)) as f:
                text = f.read()
            found, bad = self.never_power_without_awake(text)
            self.assertTrue(found, name)
            self.assertEqual(bad, [], name)
        with open(os.path.join(HERE, "..", "..", "docs", "rgds-ds0.md")) as f:
            runbook = f.read()
        self.assertIn("(Power: never while awake;", runbook, "the table's row")
        # The scan sees the other ways of putting it, so a never-Power without "awake" can't come back unseen.
        for weak in ("(Power: never; a sleep: 3a, lid)", "**Do not press Power**: it sleeps it",
                     "Don't press Power.", "Power stays never pressed."):
            self.assertEqual(len(self.never_power_without_awake(weak)[1]), 1, weak)
        self.assertEqual(self.never_power_without_awake("the counters (/sys/power (never wakeup_count")[0], [])

    def test_auto_lock_times(self):
        for text, secs in (("30s", 30), ("30 s", 30), ("45 seconds", 45), ("90 sec", 90), ("1m", 60),
                           ("1 min", 60), ("2 minutes", 120), ("1.5 min", 90), ("1,5m", 90), (" 1 MIN. ", 60),
                           ("10 mins", 600)):
            self.assertEqual(cr.autolock_secs(text), secs, text)
        for text in ("", "30", "soon", "0s", "0.5 s", "0 min", "1h", "y", "m", "1m30s", "-1m", "never"):
            self.assertIsNone(cr.autolock_secs(text), text)
        # Whole seconds, rounded up, so a time the idle fell short of never reads as the idle's (span_words cuts
        # down); 4.1 min is 246 s, not the float's 245.99999999999997.
        for text, secs in (("90.5s", 91), ("4.1 min", 246), ("1.5 s", 2), ("2.25 min", 135)):
            self.assertEqual(cr.autolock_secs(text), secs, text)
            self.assertIsInstance(cr.autolock_secs(text), int)
        # The idle's end, rounded up to a whole minute: a panel clock shows only hours and minutes.
        self.assertEqual([cr.idle_end(1200, x) for x in (30, 58, 59, 60, 119)], [1260, 1260, 1260, 1320, 1320])
        self.assertEqual(cr.idle_end(1230, 60) - 1230, 90)
        self.assertEqual([cr.span_words(x) for x in (30, 60, 90, 600, 59.9, 75.2)],
                         ["30 s", "1 min", "1 min 30 s", "10 min", "59 s", "1 min 15 s"])

    def test_signals_step_needs_the_probe(self):
        self.assertTrue(cr.HANDS["signals"].endswith("needs the probe holding"))


class FlowsMore(Base):
    """Whole hands steps (as HandsFlows): the Auto Lock round, the signals a probe can't see, the buttons' end."""

    def setUp(self):
        super().setUp()
        self.root = os.path.realpath(self.root)
        self.t = build_ds_plus(self.root)

    # The signals step's answers before the Auto Lock round: Enter to start, then Enter after each of the three keys.
    BEFORE = ["", "", "", ""]

    def test_auto_lock_enter_skips(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        code, summary, printed = run_flow(self, "signals", self.BEFORE + [""])
        self.assertEqual(code, 0, summary)
        self.assertIn(cr.AUTOLOCK_ASK, printed)
        self.assertIn("C16 Auto Lock: skipped (not measured)", summary)
        self.assertNotIn("Auto Lock idle", summary)
        self.assertNotIn("Now leave the DS+ untouched", printed, "no time, no idle")
        self.assertNotIn(cr.AUTOLOCK_BACK, printed, "Auto Lock wasn't set: nothing to set back")

    def test_auto_lock_y_measures_and_says_both_times(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        code, summary, printed = run_flow(self, "signals", self.BEFORE + ["1m", ("y", 75)])
        self.assertEqual(code, 0, summary)
        # The end: Auto Lock's time and a second past the prompt, rounded up to a whole minute (20 s past one, plus
        # 61 s, is 1 min 40 s later), as a panel clock shows it.
        until = time.strftime("%H:%M", time.localtime(WALL + 100))
        self.assertEqual(cr.idle_end(WALL, 60), WALL + 100)
        self.assertIn("Now leave the DS+ untouched for more than 1 min: until this PC's clock shows %s, or later. It "
                      "may lock or sleep, and its screens may go dark: don't touch it, not even to wake it." % until,
                      printed)
        self.assertNotIn("To wake it", printed, "no wake words while the DS+ answers")
        self.assertIn("C16 I17 I21 Auto Lock idle (1 min 15 s untouched, by this PC's clock; Auto Lock set to 1 "
                      "min): the probe is still running; new signals: none", summary)
        self.assertIn(cr.AUTOLOCK_BACK, printed)

    def test_auto_lock_too_short_is_not_measured(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        code, summary, printed = run_flow(self, "signals", self.BEFORE + ["2 min", ("y", 100)])
        self.assertEqual(code, 0, summary)
        self.assertIn("C16 Auto Lock: not measured, too short: the DS+ was left untouched 1 min 40 s by this PC's "
                      "clock, and Auto Lock is set to 2 min; to measure it, run the step again (Menu, Return and "
                      "Menu+Start come first)", summary)
        self.assertNotIn("Auto Lock idle", summary)
        self.assertIn(cr.AUTOLOCK_BACK, printed)

    def test_auto_lock_just_long_enough(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        code, summary, printed = run_flow(self, "signals", self.BEFORE + ["1.5 minutes", ("y", 90)])
        self.assertIn("C16 I17 I21 Auto Lock idle (1 min 30 s untouched, by this PC's clock; Auto Lock set to 1 min "
                      "30 s)", summary)
        # Just short of it is too short, however it rounds.
        code, summary, printed = run_flow(self, "signals", self.BEFORE + ["1m", ("y", 59.9)])
        self.assertIn("C16 Auto Lock: not measured, too short: the DS+ was left untouched 59 s by this PC's clock, "
                      "and Auto Lock is set to 1 min", summary)
        # A fraction of a second is rounded up, so the two times the line names always differ.
        code, summary, printed = run_flow(self, "signals", self.BEFORE + ["90.5s", ("y", 90.2)])
        self.assertIn("C16 Auto Lock: not measured, too short: the DS+ was left untouched 1 min 30 s by this PC's "
                      "clock, and Auto Lock is set to 1 min 31 s", summary)

    def test_auto_lock_a_bad_answer_is_asked_again(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        code, summary, printed = run_flow(self, "signals", self.BEFORE + ["soon", "30", "y", "30 s", ("y", 40)])
        self.assertEqual(code, 0, summary)
        for bad in ("soon", "30", "y"):
            self.assertIn("I can't read '%s' as a time. Type a number and a unit, s for seconds or m for minutes "
                          "(such as 30s, 1m or 2 min), and Enter; or just Enter to skip it." % bad, printed)
        self.assertIn("Auto Lock idle (40 s untouched, by this PC's clock; Auto Lock set to 30 s)", summary)
        code, summary, printed = run_flow(self, "signals", self.BEFORE + ["never", ""])
        self.assertIn("C16 Auto Lock: skipped (not measured)", summary)

    def test_auto_lock_enter_at_the_idle_skips(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        code, summary, printed = run_flow(self, "signals", self.BEFORE + ["1m", ("", 75)])
        self.assertEqual(code, 0, summary)
        self.assertIn("C16 Auto Lock: skipped (not measured; set to 1 min)", summary)
        self.assertNotIn("Auto Lock idle", summary)
        self.assertIn(cr.AUTOLOCK_BACK, printed, "it was set: set it back")

    def test_auto_lock_link_dropped(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        ask = cr.ask_check

        def dropped(h, label):
            if label == "after idle":
                raise cr.Abort("FAILED: ssh to the DS+ failed (exit 255) without a word")
            return ask(h, label)

        with mock.patch.object(cr, "ask_check", dropped):
            code, summary, printed = run_flow(self, "signals", self.BEFORE + ["1m", ("y", 70)])
        self.assertIn("C16 Auto Lock: the link dropped during the idle of 1 min 10 s (Auto Lock set to 1 min; the DS+ "
                      "may have slept: ssh to the DS+ failed (exit 255) without a word). To wake it: %s Then run make "
                      "device-check-rgds RGDS=root@<address>: its C16 line shows" % rl.WAKE, summary)
        self.assertIn(cr.AUTOLOCK_BACK, printed)

    @staticmethod
    def drop(wait=0):
        """An answer that ends the session while its prompt waits, as ssh's keepalives do once Auto Lock has slept
        the DS+ (about 40 s): the real Hands.key then sees the end."""
        def answer(h, prompt):
            h.clock.now += wait
            h.sess.p.kill()
            return cr.Hands.key(h, prompt)
        return answer

    def test_auto_lock_link_dropped_at_the_idle_prompt(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        code, summary, printed = run_flow(self, "signals", self.BEFORE + ["1m", self.drop(50)])
        self.assertEqual(code, 0, summary)
        self.assertIn("C16 Auto Lock: the link dropped during the idle, 50 s into it (Auto Lock set to 1 min; the DS+ "
                      "may have slept: the DS+ program ended without a result (exit -9): no message). To wake it: %s "
                      "Then run make device-check-rgds RGDS=root@<address>: its C16 line shows whether the probe lived "
                      "and what it got." % rl.WAKE, summary)
        self.assertIn(cr.AUTOLOCK_BACK, printed)
        self.assertNotIn("FAILED", summary, "the round's own line, not the step's failure")
        self.assertTrue(summary.endswith("C16 I19 Power: not asked for (it sleeps the DS+; hands lid measures what a "
                                         "sleep does to an app)"), summary)

    def test_auto_lock_link_dropped_before_the_idle(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        code, summary, printed = run_flow(self, "signals", self.BEFORE + [self.drop()])
        self.assertEqual(code, 0, summary)
        self.assertIn("C16 Auto Lock: the link dropped before the idle started (the DS+ may have slept: the DS+ "
                      "program ended without a result (exit -9): no message). To wake it: %s Then run make "
                      "device-check-rgds" % rl.WAKE, summary)
        self.assertIn(cr.AUTOLOCK_BACK_IF, printed, "no time was given: set it back only if it was set")
        self.assertIn("C16 I19 Power: not asked for", summary)

    def test_auto_lock_no_answer_is_no_drop(self):
        # Hands.key's own time limit is no dropped link: the step stops with it, as at every other prompt.
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))

        def silent(h, prompt):
            raise cr.Abort("no answer in 3600 s: stopped")

        code, summary, printed = run_flow(self, "signals", self.BEFORE + ["1m", silent])
        self.assertIn("no answer in 3600 s: stopped", summary)
        self.assertNotIn("link dropped", summary)

    def test_auto_lock_longer_than_the_probe_has(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))  # about 14 of its 15 minutes left
        code, summary, printed = run_flow(self, "signals", self.BEFORE + ["15m"])
        self.assertEqual(code, 0, summary)
        self.assertRegex(summary, r"C16 Auto Lock: not measured \(set to 15 min, and the probe has about 1[34] "
                                  r"minutes left: it would end by itself before the idle does\)")
        self.assertNotIn("Now leave the DS+ untouched", printed)

    def test_auto_lock_needs_its_idle_and_30_s_more(self):
        # About 300 s left. 250 s ends 280 s after the prompt (rounded up to the minute: WALL is 20 s past one), and
        # 280 + 30 > 300: not measured, though 250 s alone, or 280 s alone, would fit.
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 600))
        self.assertEqual(cr.idle_end(WALL, 250) - WALL, 280)
        code, summary, printed = run_flow(self, "signals", self.BEFORE + ["250s"])
        self.assertEqual(code, 0, summary)
        self.assertRegex(summary, r"C16 Auto Lock: not measured \(set to 4 min 10 s, and the probe has about [45] "
                                  r"minutes left: it would end by itself before the idle does\)")  # 300 s, or 299
        self.assertNotIn("Now leave the DS+ untouched", printed)
        # 200 s ends 220 s after it, and 220 + 30 fits: measured.
        self.assertEqual(cr.idle_end(WALL, 200) - WALL, 220)
        code, summary, printed = run_flow(self, "signals", self.BEFORE + ["200s", ("y", 221)])
        self.assertIn("C16 I17 I21 Auto Lock idle (3 min 41 s untouched, by this PC's clock; Auto Lock set to 3 min "
                      "20 s): the probe is still running", summary)

    def test_signals_ignored_when_the_probe_started(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60).replace(
            "SigIgn 0000000000000004 (QUIT)", "SigIgn 0000000000000006 (INT QUIT)"))
        code, summary, printed = run_flow(self, "signals", ["", "", "", "", ""])
        self.assertEqual(code, 0, summary)
        note = ("INT can't show here: ignored when the probe started, so its trap can't catch it (meshflash, a Go "
                "program, would get it)")
        lines = summary.splitlines()
        for start in ("C16 before:", "C16 I17 Menu:", "C16 I17 Return:", "C16 I17 Menu+Start:"):
            self.assertIn(note, [l for l in lines if l.startswith(start)][0], start)
        self.assertNotIn("QUIT can't", summary, "QUIT is bash's own")

    def test_touch_with_a_saved_value_left_says_how_to_put_it_back(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        self.t.write("/sys/class/anbernic_misc/tpctrl", "0\n")
        self.t.write(rl.WORK + "/touch-tpctrl.txt", "1\n")
        code, summary, printed = run_flow(self, "touch", [""])
        self.assertEqual(code, 2, summary)
        self.assertIn("C24 not started: an earlier touch step left tpctrl at 0; the value it saved before it is 1",
                      summary)
        self.assertNotIn("I14 tpctrl", summary, "it wrote nothing: nothing to put back")
        with open(self.root + rl.WORK + "/touch-tpctrl.txt") as f:
            self.assertEqual(f.read(), "1\n")

    def test_buttons_all_skipped_name_no_key(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        with mock.patch.object(cr, "collect_press", lambda h, devs, limit=cr.BUTTON_SECS: ([], "skipped")):
            code, summary, printed = run_flow(self, "buttons", ["y", ""])
        self.assertEqual(code, 0, summary)
        self.assertIn("C19 C16 the probe at the end: still holding", summary)
        self.assertIn("(Menu and Return not pressed: nothing about I17)", summary)

    def test_buttons_probe_gone_before_menu(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        calls = []

        def press(h, devs, limit=cr.BUTTON_SECS):
            calls.append(1)
            if len(calls) == 22:  # during 'another button': the probe ends with no stop line of its own
                os.remove(self.root + rl.PROBE_PID)
            return [], "skipped"

        with mock.patch.object(cr, "collect_press", press):
            code, summary, printed = run_flow(self, "buttons", ["y", "", "s"])
        self.assertIn("C19 C16 before 'Menu': the probe ended, with no stop line of its own", summary)
        self.assertIn("C19 C16 the probe at the end: ENDED, with no stop line of its own (killed, or the DS+ "
                      "restarted) (Menu and Return not pressed: nothing about I17)", summary)
        self.assertNotIn("hands signals tells", summary, "neither key was pressed")

    def menu_is(self, comm=None):
        """The fake DS+'s menu as another of dmenu_ln's programs (comm), or none running."""
        shutil.rmtree(self.root + "/proc/812")
        if comm:
            self.t.proc(1404, comm, ["/mnt/vendor/bin/" + comm], fds=("/dev/input/event5", "/dev/input/event0"))

    def test_buttons_name_muos2_as_the_menu(self):
        # The owner's DS+ runs muos2.bin as the menu (dmenu_ln, with /mnt/vendor/res2.ini): the same warning as for
        # dmenu.bin, and Enter alone stops there.
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        self.menu_is("muos2.bin")
        with mock.patch.object(cr, "collect_press", lambda h, devs, limit=cr.BUTTON_SECS: ([], "skipped")):
            code, summary, printed = run_flow(self, "buttons", [""])
        self.assertEqual(code, 2, summary)
        self.assertIn("the menu running: muos2.bin pid 1404", printed)
        self.assertIn("The menu (muos2.bin) is running, so each press would also move it.", printed)

    def test_buttons_with_no_menu_running(self):
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        self.menu_is(None)
        with mock.patch.object(cr, "collect_press", lambda h, devs, limit=cr.BUTTON_SECS: ([], "skipped")):
            code, summary, printed = run_flow(self, "buttons", [""])
        self.assertEqual(code, 0, summary)
        self.assertIn("the menu running: no (none of dmenu.bin, muos2.bin, muos3.bin)", printed)
        self.assertNotIn("is running, so each press", printed)


def frame_bytes(frames, t0=1764410400.0):
    """Event bytes for /dev/input/eventN from frames at the given times, [(t, [(type, code, value), ...])], each
    ended by SYN_REPORT (as timed() feeds Touches)."""
    out = b""
    for t, evs in frames:
        for y, c, v in list(evs) + [SYN]:
            u = t0 + t
            out += struct.pack("<qqHHi", int(u), int(round((u % 1) * 1e6)), y, c, v)
    return out


class TouchFlow(Base):
    """The whole touch step on the fake DS+: three corners, a ghost and a tap after them, each named as it comes."""

    def setUp(self):
        super().setUp()
        self.root = os.path.realpath(self.root)
        self.t = build_ds_plus(self.root)
        self.t.write(rl.PROBE_OUT, hold_out(int(time.time()) - 60))
        for code, a in TOUCH_AXES.items():
            self.t.write("/.fake-run/absinfo/event1-%s" % code, "%d %d %d 0 0 0\n" % (a["value"], a["min"], a["max"]))

    def run_taps(self, frames):
        os.remove(self.root + "/dev/input/event1")
        self.t.write("/dev/input/event1", frame_bytes(frames))
        h = scripted("touch", self.root, self.out, ["", ""])
        nxt = h.next

        def next_(timeout):
            kind, v = nxt(timeout)
            if kind == "dev" and v.get("eof"):  # every tap read: Enter, as the owner may press to end it sooner
                h.pending.append(("key", ""))
            return kind, v

        h.next = next_
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cr.do_hands(argparse.Namespace(step="touch", host=None), h=h)
        return code, "\n".join(h.summary), buf.getvalue()

    def test_three_corners_a_ghost_and_one_more(self):
        tap = StillTaps.b_tap
        code, summary, printed = self.run_taps(
            tap(1.0, 12, 9, 5, 1.15) + tap(1.5, 14, 10, 6, 1.51) + tap(2.0, 1012, 11, 7, 2.15) +
            tap(3.0, 1010, 760, 8, 3.15) + tap(4.0, 500, 400, 9, 4.15))
        self.assertEqual(code, 0, summary)
        self.assertIn("TOP-LEFT, then TOP-RIGHT, then BOTTOM-RIGHT (along the top edge, then down the right one)",
                      printed)
        # The live lines are the owner's only check on the order (corner_words' limit): the prompt says so.
        self.assertIn("Each tap shows here as it comes, with the corner it counts as: if one names a corner you didn't "
                      "tap, press Enter and run the step again.", printed)
        for line in ("  contact 1: down at (12,9), 1 frame, 150 ms: the top-left tap; next, TOP-RIGHT",
                     "  contact 2: down at (14,10), 1 frame, 10 ms: under 20 ms: one of I13's short contacts, not a "
                     "tap",
                     "  contact 3: down at (1012,11), 1 frame, 150 ms: the top-right tap; next, BOTTOM-RIGHT",
                     "  contact 4: down at (1010,760), 1 frame, 150 ms: the bottom-right tap: that's all three (Enter "
                     "here ends it sooner)",
                     "  contact 5: down at (500,400), 1 frame, 150 ms: after the three corners: not used"):
            self.assertIn(line + "\n", printed)
        # The taps on one line, the panel's reading on the next.
        self.assertIn("C24 I12 corners: top-left (12,9), top-right (1012,11), bottom-right (1010,760) of 1024x768; 1 "
                      "more tap after them not used, at (500,400)\nC24 I12 the panel: unrotated, as expected: screen "
                      "x from raw x, screen y from raw y\n", summary + "\n")
        self.assertIn("C24 I13 short contacts (down for under 20 ms", summary)
        self.assertIn("1, at (14,10) 10 ms", summary)
        self.assertIn("C24 I14 tpctrl: was 1, 0 for the step, put back to 1 and reads 1: ok", summary)

    def test_a_quarter_turn(self):
        tap = StillTaps.b_tap  # the panel's x runs up the screen, its y along it: x from raw y, y from raw x flipped
        code, summary, printed = self.run_taps(tap(1.0, 1000, 20, 5, 1.2) + tap(2.0, 1010, 750, 6, 2.2) +
                                               tap(3.0, 15, 760, 7, 3.2))
        self.assertIn("C24 I12 corners: top-left (1000,20), top-right (1010,750), bottom-right (15,760) of 1024x768\n"
                      "C24 I12 the panel: a quarter turn (the panel's axes turned anticlockwise from the screen's): "
                      "screen x from raw y, screen y from raw x flipped; yet its ranges are landscape (1024x768)",
                      summary)


class TouchSaved(Base):
    """The touch step's saved tpctrl: a run never saves over one it can't match, and a good run removes its own."""

    def setUp(self):
        super().setUp()
        self.root = os.path.realpath(self.root)
        self.t = build_ds_plus(self.root)
        self.t.write("/.fake-run/absinfo/event1-53", "0 0 1024 0 0 0\n")
        self.q = queue.Queue()
        self.s = None

    def tearDown(self):
        if self.s:
            self.s.kill()
        super().tearDown()

    def until(self, pred):
        while True:
            kind, v = self.q.get(timeout=TIMEOUT)
            if pred(kind, v):
                return v
            self.assertNotEqual(kind, "eof")

    def start(self):
        self.s = rl.Session(None, rl.hands_source(cr.TOUCH), ["--secs", "60", "--root", self.root, "--fake"], self.q,
                            local=True)
        self.until(lambda k, v: k == "dev" and v.get("k") == "S")
        self.s.send("go")

    def test_refuses_a_saved_value_tpctrl_doesnt_match(self):
        # An earlier run died after writing 0: tpctrl reads 0, and the file holds the value to put back.
        self.t.write("/sys/class/anbernic_misc/tpctrl", "0\n")
        self.t.write(rl.WORK + "/touch-tpctrl.txt", "1\n")
        before = snapshot(self.root)
        self.start()
        r = self.until(lambda k, v: k == "result")
        self.assertFalse(r["ok"])
        self.assertEqual(r["leftover"], {"saved": "1", "now": "0"})
        self.assertNotIn("saved", r)
        self.assertIn("an earlier touch step left tpctrl at 0; the value it saved before it is 1", r["why"])
        self.assertIn("ssh root@<address> 'cat /tmp/meshflash-ds0/touch-tpctrl.txt > "
                      "/sys/class/anbernic_misc/tpctrl'", r["why"])
        self.assertEqual(snapshot(self.root), before, "nothing written")

    def test_a_confirmed_put_back_removes_the_saved_copy(self):
        self.t.write(rl.WORK + "/touch-tpctrl.txt", "1\n")  # left by a run that died before writing 0: it matches
        self.start()
        self.until(lambda k, v: k == "dev" and v.get("k") == "R")
        self.s.send("stop")
        r = self.until(lambda k, v: k == "result")
        self.assertTrue(r["ok"] and r["restored"], r)
        self.assertFalse(os.path.exists(self.root + rl.WORK + "/touch-tpctrl.txt"))
        with open(self.root + "/sys/class/anbernic_misc/tpctrl") as f:
            self.assertEqual(f.read(), "1\n")


    def test_a_fifo_where_it_saves_blocks_nothing(self):
        # Only another root process could put one there; the step must not hang on it, nor write tpctrl.
        self.t.fifo(rl.WORK + "/touch-tpctrl.txt")
        before = snapshot(self.root)
        self.start()
        r = self.until(lambda k, v: k == "result")
        self.assertFalse(r.get("ok"), r)
        self.assertNotIn("saved", r)
        self.assertIn("isn't a plain file: nothing written", json.dumps(r))
        self.assertEqual(snapshot(self.root), before, "tpctrl and the folder untouched")

if __name__ == "__main__":
    unittest.main(verbosity=1)
