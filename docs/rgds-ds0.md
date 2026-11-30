# DS-0: the device check on the RG DS Plus

The runbook for the port's first phase (SPEC.md 12, `docs/rgdsplus-research.md` 6.8): the facts section 7 of the
research can only get from the DS+ itself (checks C1 to C40), read on the stock firmware. Nothing in DS-0 changes how
the DS+ works, and nothing of meshflash is installed on it.

Who does what (the owner's decision, 29 Nov 2026):

- **The Claude session on the T14** runs the read-only check itself, and runs what writes on the DS+ (installing or
  removing the probe, the hold flag) only after you say go for that step. Before each command it says what the
  command does and what it touches.
- **You** do everything that needs your hands on the DS+ (its buttons, lid, touch screen, a board, the menu's
  settings), and run the hands-on steps in **your own terminal** on the T14: they ask you things as they go, which a
  Claude session can't show. Each saves its summary where the session reads it.
- Everything with a password is yours: `ssh-copy-id` and `passwd` below.

Every command runs on the T14 from this repository, as `make <target> RGDS=root@<address>` (the DS+'s address; there
is no default, and an empty `RGDS`, or an address without `root@`, is refused with how to set it). Each reaches the
DS+ as root with ssh in BatchMode: a key login, never a password prompt. The address you give is printed and saved
on the T14 as you gave it (your answer: "these are all local"), so each command the words give (`ssh root@... cat`,
the tpctrl put-back, the next `make`) can be pasted as it is; every other address in what the DS+ sends back is
masked. Where this runbook writes `root@<address>`, that is your DS+.
The scripts are `scripts/device/check_rgds.py` and `scripts/device/rgdslib.py` (Python 3.9+ on the T14, standard
library only; their docstrings say exactly what each step reads and writes) and the probe
`scripts/device/rgds/meshflash-probe.sh`. Output goes to `dist/rgds-ds0/` (git-ignored).

Before anything else, every program sent to the DS+ checks that it is one: it reads `/sys/class/anbernic_misc`,
`/proc/device-tree/compatible` and the device tree's model (for the refusal's words, such as "it looks like the
CardputerZero"), and unless the first exists and the second lists `rockchip,rk3568`, it refuses and reads nothing more,
so a wrong address (the CardputerZero, say) is never touched. Every one runs as `python3 -B`, so Python writes no
`__pycache__` on the DS+.

What no step ever does: open a serial port (`/dev/ttyACM*`, `ttyUSB*`, `ttyGS*`, `ttyS*`); grab an input device (they
are only read, so the system goes on seeing every press); write a backlight, `lcdoff`, `lcdswap`, `runapp`,
`brightness` or any other system file (the touch step's `tpctrl` alone, put back); run `bright.dge`; mount anything;
clear the kernel log; stop, kill or signal any process (the menu, `muos2.bin` or `dmenu.bin`; `weston`,
`loadapp.sh`...); touch `/etc`, `/root/.ssh` or a password; connect to Weston (except `STEP=weston`, which only lists
it); print or save an IP or MAC address, a Wi-Fi network name, a USB serial number or the environment beyond the
allowlist (`HOME USER LOGNAME PATH PWD SHELL TERM LANG LC_* XDG_* WAYLAND_* SDL_* LD_LIBRARY_PATH DISPLAY
WESTON_OUTPUT_FLOW`; every other variable by name only).

**If the DS+ sleeps or the link drops.** A closed lid sleeps the DS+ (I19), and so may Auto Lock (step 3a.4 can measure
that). To wake it, open the lid; if it is open already, close it for a moment and open it again (I19: it resumes in
about 3 s; a gamepad button may not wake it, its keys being polled, I2). Give its Wi-Fi a minute to come back, and check
the DS+ is on your Wi-Fi (your router's list of devices, as in step 0; if it shows the DS+ at another address, use that
one). Only if it still doesn't answer the T14 after that, and its screens stay dark, press Power once, briefly: the last
resort (your answer, 30 Nov 2026). Dark screens alone don't mean asleep: the holding probe may leave them dark, and an
awake DS+ off the Wi-Fi doesn't answer either. While the DS+ is awake, never press Power: it puts it to sleep, and step
3a.5 (the lid) measures what a sleep does. If it came to a Power press, tell Claude in which step (the summaries can't
know). Then run the step again: every step can be run again. A step whose link drops says so in plain words. The touch
step still puts `tpctrl` back on the DS+ (and if it can't confirm that, prints the one command that does); the lid
step's capture finishes on the DS+ by itself and is fetched when the DS+ answers again. A holding probe ends by itself
after 15 minutes (counted in seconds slept). A restart of the DS+ clears everything DS-0 put in `/tmp`, if `/tmp` is
memory there: the check's C25 line shows its filesystem, and `ACTION=remove` says which it is and, if it isn't memory,
what is left and the command to delete it (your call). If Auto Lock gets in the way of a step at the menu (3b), you may
set it longer for that step (your call; set it back at the end).

## 0. Your DS+, once

- **Who, where:** you, on the DS+ and on the T14.
- **Do:** on the DS+, Wi-Fi on, on the same network as the T14. Find its address: in its Wi-Fi settings, or your
  router's list of devices (`anbernic.local` may also work, if it runs Avahi: L21).
- **Run, in your terminal on the T14:** `ssh-copy-id root@<address>`. The first time, ssh shows the DS+'s key
  fingerprint and asks whether to trust it. The stock DS+ has nowhere to read it for comparison (no terminal), so say
  yes only at home, on your own Wi-Fi, with the address you read on the DS+ itself; from then on ssh refuses, with a
  warning, if a different key answers there. It then asks for the DS+'s root password, `root`, once (yours to type).
  Then `ssh root@<address> true` should end without asking anything.
- **Then, recommended:** `ssh root@<address>` and `passwd`, to set a new root password (yours to choose and type):
  until then anyone on the same Wi-Fi can log in to the DS+ as root (research 8.6.5). The key login keeps working.
- **Touches:** `/root/.ssh/authorized_keys` and, with `passwd`, the root password on the DS+; nothing else.
- **Tell the session:** the address to use (it goes in `RGDS=`, and the words on the T14 show it; never in a
  committed file).

## 1. The facts, read-only

- **Who, where:** Claude, on the T14.
- **Run:** `make device-check-rgds RGDS=root@<address>` (about a minute, at most about 3: the DS+ side stops itself at
  150 s; Claude gives the call a 4-minute timeout).
- **Reads only**, in one ssh: the checks section 7 marks read-only (C1, C2, C4 to C8, C9's "is wayland-info there",
  C10, C11, C13, C14, C17, C18, C21, C22, C25 to C29, C30 without the cold boot, C34 to C36, C37 only if debugfs is
  already mounted), and what DS-1 needs beside them. C36 searches the vendor's scripts, then its programs and
  libraries as bytes (as `grep -rl` would; only the names of those that match are kept). The script's docstring lists
  every file and the three programs it runs (`weston --version`, `busybox`, and a HEAD request to each site meshflash
  reads: flasher.meshcore.io, zephcore.meshcore.dev, github.com, which changes nothing there; `curl -q`, so no
  `~/.curlrc` is read).
- **Writes:** nothing on the DS+.
- **Result:** a summary of under 60 lines, each starting with the checks and facts it settles (`C4 U11 cdc_acm:
  ...`); a line that answers one of the four choices waiting for the check carries it in brackets (`C4 U12 [8.5.2]`,
  `C29 L23 L24 [8.7.2]`, `C35 ... [8.5.4]`, and the board step's `[8.5.3]`). `dist/rgds-ds0/check-<time>.log` and
  `.json` have everything (scrubbed of addresses and serials).

## 2. The Apps probe, once (your go)

The probe answers what an app started from the stock menu sees (C15): its user, HOME, environment, where its output
goes, what runs beside it, the vendor switches, which processes hold the input and DRM devices, whether the Wi-Fi is
connected. It is a short bash script; its header says what it reads.

- **Who, where:** Claude, on the T14, after you say go; then you, on the DS+.
- **Run:** `make device-probe-rgds RGDS=root@<address>` (`ACTION=install` is the default; a few seconds).
- **Writes:** `/mnt/mmc/Roms/APPS/meshflash-probe.sh` (TF1's Apps folder), written in place (no temporary file),
  synced, then read back and compared. If the write fails (the card full, say), what it wrote is removed again and it
  says why. It refuses, writing nothing, if TF1's card isn't mounted or is read-only, if the DS+ has no `/bin/bash`, if
  the probe is running, or if a `meshflash-probe.sh` or `.txt` is there that isn't the probe's (each of the probe's
  files carries its own mark line). For such a file it shows its first line and your own commands to look at it
  (`ssh root@<address> cat <file>`) and, if it is the probe's own (an error from a run, or empty), to delete it (`ssh
  root@<address> rm <file>`; your call).
- **Then you, on the DS+:** Applications, then Apps, then **meshflash-probe**. The screens may flicker; it ends within a
  few seconds and the menu comes back. It writes `meshflash-probe.txt` beside itself, and nothing else; its mark is the
  first thing it writes (a write that fails at once can leave the file empty). It writes nothing if the menu runs a copy
  from elsewhere, or feeds it to a shell (sourced by `sh`, or on stdin) from a working folder other than TF1's Apps:
  step 1 then still reads "no output yet", and says that, if you did start it from Apps, that is itself L3's answer.
  If the menu runs it with `sh` rather than through its `#!/bin/bash` line, sources it, or feeds it to bash on stdin
  (L3 doesn't say), it writes only that (its shell, and how it was called) and ends, or returns, so the menu's own
  script goes on: step 1 then says so (`C15 L3`), and that then the probe can't
  hold, so 3a can't run: Claude stops there and asks you (a probe that holds without bash would be a change to it).
- **Then Claude runs** `make device-check-rgds RGDS=root@<address>` again: its "7.4 inside an Apps program" lines now
  read the probe's output (C15 L3 to L8, D4, D21, I15, L22).

## 3. With your hands on the DS+, in your terminal

Each step below runs in **your own terminal on the T14** (it refuses anywhere else): `make device-hands-rgds
STEP=<step> RGDS=root@<address>`. Before it starts, it says what it reads and writes on the DS+ and what you will do,
then connects and waits for your Enter (19 minutes at most; then run it again); nothing is opened or written on the
DS+ before that Enter, and the step's own time limit counts from it. It prints what it sees as it goes. Ctrl+C stops
it at any time (the DS+'s side ends its own way). Each saves its summary as `dist/rgds-ds0/hands-<step>-<time>.txt`
(Claude reads it there; no need to paste) and every event in the `.log` beside it. Tell Claude when each is done,
and anything you saw that the summary can't know.

### 3a. With the probe holding

These four need the menu out of the way, so it doesn't act on the buttons: the probe started from Apps and kept
running. It holds for 15 minutes at most, and the four take about 10 to 15 together, so each step says how long the
probe has left, and refuses to start, with how to start it afresh, when that is less than the step needs (buttons 6
minutes, signals 4, lid 3, touch 2). If more than 10 minutes have passed, or a step says the probe ended, start it
afresh before the next step: `ACTION=release`, wait for the menu, `ACTION=hold`, then start it from Apps. If step 1's
`C15 L3` lines say the probe didn't run under bash, it can't hold, and each step here refuses and says so: stop
before 3a and tell Claude.

1. **The hold flag** (your go; Claude runs it, or you do): `make device-probe-rgds ACTION=hold RGDS=root@<address>`.
   Writes `/tmp/meshflash-ds0/hold` (memory, if `/tmp` is a tmpfs: it says if not). Then on the DS+, Applications, Apps,
   **meshflash-probe**: it writes its output and then keeps running, its pid in `/tmp/meshflash-ds0/probe.pid`, logging
   every TERM, HUP and INT it gets to `/tmp/meshflash-ds0/probe-signals.txt`, until the flag goes or 15 minutes pass.
   The screens may stay as they are, or go dark: that is the probe holding, not a crash. Each step below checks it is
   running and stops, with how to start it, if not. Optional, for step 4's last round: before starting the probe, set
   Auto Lock to its shortest in Settings (your call), and note the time it shows: step 4 asks for it. It then applies to
   steps 2 to 5 as well (a lock or sleep there: see "If the DS+ sleeps" above), and Settings is the menu's, which the
   holding probe keeps away: set it back the next time the menu is back, at a fresh start before step 3a.5 (release,
   wait for the menu, Settings, hold, Apps) or after step 3a.6's release (the signals step and the release remind you).
2. **`STEP=buttons`** (C18, C19: I2 to I5, I7, I8; 3 to 6 minutes). Reads key and stick events from every input device
   but the touch panel and the headset ones, read-only, and each axis's range (EVIOCGABS); writes nothing. You press
   each button it names, once: A, B, X, Y, L1, R1, L2, R2, Select, Start, L3, the D-pad's four ways, the stick's four
   ways (all the way, then let go), volume up and down, any other button you can find (the second ADC key of I7, if
   there is one; not Menu or Return, which come next), and last Menu (the RG button) and Return, which may end the
   probe. 15 s each; Enter skips one you can't find. **Never Power while the DS+ is awake**: it puts it to sleep. Press
   it briefly only to wake a DS+ that is still asleep after the lid, as the last resort ("If the DS+ sleeps" above).
   Before each prompt it asks the DS+ whether the probe still holds; if it has ended (its time limit, or a key), it says
   so and asks you to start it again from Apps, or to stop there. It shows which device sent which code, by the
   research's name first (`KEY 314 (I2: L2; kernel name BTN_SELECT)`: the kernel's names belong to other buttons on
   this pad), against the research's table. Its last line names the probe's state after Menu and Return only if they
   were pressed.
3. **`STEP=touch`** (C24: I12 to I14; a minute). Reads the touch panel's ranges and 15 s of its events. **Writes
   `/sys/class/anbernic_misc/tpctrl`**: it saves the value, writes 0 (touch on: I14), and puts the saved value back at
   the end whatever happens, then reads it back; the saved value is also kept in `/tmp/meshflash-ds0/touch-tpctrl.txt`
   in case the link drops, and removed again once the put-back reads back right. If an earlier run left that file
   holding a value tpctrl doesn't read now, the step writes nothing and says how to put that value back first. You tap
   the bottom panel's three corners with the stylus, once each, in this order: top-left, then top-right, then
   bottom-right (along the top edge, then down the right one, so each move runs along one of the screen's axes; your
   answer, 30 Nov 2026). Each contact shows as it comes, with the corner it counts as (or that it was too short, the
   same place again, after the three, or that no position came). The bottom screen shows the menu's lower-screen helper
   (`subscreen.dge`, L4) while an app runs, and with touch on a tap may reach what it draws there: at the end it asks
   whether a tap opened or changed anything, and says whether the probe still holds. It reports the ranges, multitouch
   protocol A or B, the three corners, and on a line of its own the way the panel lies that they settle: which of its
   axes runs along the screen's x and which along its y, and whether each is flipped (runs the other way), one of eight
   (unrotated, X flipped, Y flipped, turned 180 degrees, X and Y swapped, swapped across the other diagonal, or a
   quarter turn either way), with each screen axis's source ("screen x from raw y flipped"). It says so when the taps
   don't read as one of those (not near the corners, or a move across the panel instead of along an edge), when some
   fall outside the ranges or cover only part of them (the ranges may then be larger than what the panel reports), and
   when the ranges' shape doesn't fit what it found (portrait ranges without a swap, or landscape ones with a swap).
   The order matters: taps in another order that still run along two edges read as another of the eight. Those that go
   down or up an edge first read as a swap or a quarter turn, which landscape ranges flag; those that start at another
   corner and go along the top or bottom edge read as a flip or turned 180 degrees, and nothing flags them. So check
   each contact's line: if one names a corner you didn't tap, press Enter and run the step again. A tap near the corner
   before it (within a quarter of the panel) counts as that corner again, and taps after the three aren't used. It
   also reports any short contact, the ghosts I13 warns of: under two frames for protocol A, and under 20 ms for B or
   single touch, where the kernel passes on only frames that change, so a stylus held still sends one frame. If it
   can't confirm the put-back, it prints the exact command,
   `ssh root@<address> 'echo <value> > /sys/class/anbernic_misc/tpctrl'` (or, if the link dropped before the DS+ said
   what it saved, how to look and to put back the value kept in `/tmp/meshflash-ds0/touch-tpctrl.txt`); the menu also
   sets it itself when it next starts an app, and a restart resets it.
4. **`STEP=signals`** (C16: I17, I21; 2 to 4 minutes). Reads whether the probe is still running, its signals file and
   its log; writes nothing. You press Menu, then Return, then Menu and Start together, with Enter in the terminal after
   each. After each it says whether the probe is still running and what it was sent. A signal the probe was started with
   ignored (a launcher's `app &` starts it with INT ignored) can't be caught by its shell: the lines then say so, as
   "none" for it means unknown, and meshflash, a Go program, would get it. If one ends it, start it again from Apps for
   the next (the step asks). Then, optionally, C16's last part: it asks what Auto Lock is set to (your answer, 30 Nov
   2026). If you set it before the probe started (3a.1), type the time as a number and a unit, s for seconds or m for
   minutes (such as 30s, 1m or 2 min), and Enter; if you didn't, just Enter. An answer it can't read is asked again.
   It then says until when to leave the DS+ untouched: past Auto Lock's time, rounded up to a whole minute, as the
   T14's clock shows it. Don't wake the DS+ before typing y, even if its screens go dark: the step asks it first, and
   only if it gets no answer says how to wake it. Type y and Enter once the T14's clock shows that time (Enter alone
   skips it). If you typed y before Auto Lock's time had passed, by the T14's clock, the round is "not measured" (too
   short), and its line says both times: running the step again measures it (Menu, Return and Menu+Start come first).
   If the probe hasn't that time left, and 30 s more, it isn't measured either. Otherwise it says how long the DS+ was
   left and whether the probe lived, or, if the DS+ slept and the link dropped (at a prompt or after y), how to wake
   it, then to run section 1's check (`make device-check-rgds`) once it is awake: its C16 line shows whether the probe
   lived. Waking it by the lid then sends the lid's keys, so the probe's log may show them; if it came to a Power
   press, tell Claude (the summary can't know). The step never asks for Power: it sleeps an awake DS+, and step 5
   measures what a sleep does to an app.
5. **`STEP=lid`** (C20, C38: I6, I19, U21, U22; 2 to 3 minutes, 90 s more if the Wi-Fi must come back). Starts a capture
   that runs on the DS+ by itself for up to 60 s, so it finishes even if the DS+ sleeps and the link drops: rk805
   pwrkey's events, the kernel log's new lines (`dmesg`, never cleared; Wi-Fi lines dropped), the suspend counters
   (`/sys/power/wakeup_count`, `suspend_stats`), the clocks, `/dev/serial/by-id` (serials masked), the serial ports and
   each one's USB device number (`devnum`), before and after. **Writes** `/tmp/meshflash-ds0/lid-capture.py` (the
   capture), `lid.out` (its messages) and `lid.json` (what it saw). You close the lid for about 5 s, then open it, and
   press Enter. It then reconnects (for up to 90 s) and fetches `lid.json`: which keys the lid sent, whether "PM:
   suspend entry" appeared and for how long the DS+ slept, whether ssh stayed up, whether the probe survived (by its own
   stop line: "the time limit passed" is not the lid's doing). A board on the OTG port (never opened; **its antenna on
   first**: the DS+ powers it, and MeshCore transmits by itself) is optional: it shows whether the board re-enumerates,
   by its USB device number (a new one means it lost power or reset, though its port and masked by-id names may be the
   same) and the kernel's USB lines (USB disconnect, new USB device). Should the fetch fail, the capture's result stays
   on the DS+ until it restarts: `ssh root@<address> cat /tmp/meshflash-ds0/lid.json` shows it.
6. **Release** (your go; Claude or you): `make device-probe-rgds ACTION=release RGDS=root@<address>`. Removes the
   hold flag; the probe ends within a second and the menu comes back. It says so, or that it didn't, and reminds you
   to set Auto Lock back if you set it for step 4.

### 3b. At the menu

The probe not running (after 3a's release).

7. **`STEP=board`** (C31 to C34: U1 to U4, U8, U15; 3 to 5 minutes). Reads the serial ports' names (never opened),
   `/sys/bus/usb/devices` (VID:PID, speed, driver, the controller it hangs on; never a serial number),
   `/dev/serial/by-id` (masked), the USB role and the device tree's `dr_mode`, and which processes open a new port;
   writes nothing. **Fit the board's antenna first**: the DS+ powers it, and MeshCore transmits adverts by itself (a
   LoRa radio transmitting with no antenna can damage itself). You say which cable you use, plug one board into the
   port marked **OTG**, unplug it, then plug it into the port marked **DC/USB**, unplug it, and optionally try the
   other kind of cable (a USB-C to USB-C cable, or a USB-C to USB-A OTG adapter with the board's own cable) in OTG.
   The board is powered over USB only; nothing is sent to it.
8. **`STEP=charger`** (C39: U6; 1 to 2 minutes). With a board on the OTG port (never opened; its antenna on), reads
   every second the serial ports, `/dev/serial/by-id` (masked) and the chargers' online state, and every 2 s the
   kernel log's new lines; writes nothing. Step 7 ends with the board unplugged: plug it back into OTG first (the
   step refuses, with that, if no board's port is there). You plug the charger into DC/USB for about 5 s and unplug
   it. It reports any USB disconnect.
   (C39's power meter on a Heltec v4's first advert is yours to do by eye, if you have one: tell Claude what it read.)
9. **`STEP=settings`** (C12: D19, D20, D24, H14; about 5 minutes). Reads, after each change, `lcdswap`, `lcdoff`,
   `tpctrl`, `brightness`, `hallkey` and `runapp` and both backlights; writes nothing (you change the settings in the
   menu). In Settings you turn Swap Screens on and off, Single-Screen Display on (each screen, if it offers both) and
   off, and each backlight slider to its lowest and highest, with Enter in the terminal after each (type a note first,
   such as which screen went dark, if you like). If a backlight at its lowest darkens the screen showing Settings,
   press the other way on the same slider (the next prompt does that anyway). At the end it lists what to set back.
10. **`STEP=battery`** (C35: U16 to U18; a minute). At the menu (it refuses while the probe holds). Reads both
    gauges' capacity, status, voltage and current; writes nothing. You type the percentage the menu shows.
11. **`STEP=weston`** (C9: D3 to D10; a minute; you watching both screens). The one step that connects to Weston: it
    runs `wayland-info` or `weston-info`, if the DS+ has one, against Weston's socket (`/var/run/wayland-0`, or
    `/var/run/0-runtime-dir/wayland-0`), which lists Weston's globals and outputs and draws nothing; writes nothing.
    You say whether anything changed on the screens. With neither tool, it says so: DS-1's `--wayland-info` will list
    them instead.

Optional, if there is time (each your call): `STEP=buttons` again after changing one mapping in Buttons Custom (C23:
does it change what an app sees?), and `STEP=touch` again with Swap Screens on (C24's last line). Each needs the
probe holding, so, at the menu: change the setting, then `ACTION=hold` and start meshflash-probe from Apps (the step
refuses, and says so, otherwise), run the step, then `ACTION=release`, wait for the menu, and set the setting back.
Tell Claude which `hands-buttons` file is the C23 run and what you remapped (its summary can't know). And C30's cold
boot: Wi-Fi off, the DS+ switched fully off for a few minutes and on again, then note the time the menu shows against
a clock, Wi-Fi on, tell Claude both times, and Claude runs step 1 at once (its C30 line shows the DS+'s clock against
the T14's, and whether it is synced yet). C40 (holding sleep off) is not run: research 8.5.1 chose (a).

## 4. Remove the probe (your go)

- **Who, where:** Claude, on the T14, after you say go.
- **Run:** `make device-probe-rgds ACTION=remove RGDS=root@<address>` (a few seconds).
- **Writes:** removes `/mnt/mmc/Roms/APPS/meshflash-probe.sh` and `meshflash-probe.txt`, each only if it carries the
  probe's mark (otherwise it removes nothing and says which file isn't the probe's, with its first line and your own
  commands to look and delete), and never while the probe runs (it then says whether to release it first, or wait).
  `/tmp/meshflash-ds0/` is left as it is: it says whether `/tmp` is memory there (gone at the next restart) or not
  (then what is in it, what to look at first, such as a `touch-tpctrl.txt` the touch step couldn't confirm it put
  back, and `ssh root@<address> rm -r /tmp/meshflash-ds0` to delete it: your call; `ACTION=hold` and `release` give
  no such command, as the folder holds what 3a needs), and whether the hold flag is still on (`ACTION=release`
  removes it).
- **Result:** Apps lists no meshflash-probe any more.

## 5. Where the results go

- **Who, where:** Claude, on the T14.
- **Reads:** `dist/rgds-ds0/check-*.log`, `probe-*.txt` and `hands-*.txt` (and their `.log`s), and, for C3, the
  detection code of cbepx-me's toolkit on GitHub (L9: how it tells the two models apart; a desk check, nothing on the
  DS+).
- **Writes:** `docs/rgdsplus-research.md`: each check's answer under its C# in section 7 (with `root@<address>` for
  the DS+ wherever the words on the T14 show it: the address never goes in a committed file), and the label of each
  fact it settles changed (**[confirmed]** when the DS+ showed it, with "DS-0, <date>" as its source; a fact the DS+
  contradicts is corrected and says so). Then it commits that, one concern a commit, and asks the four choices that
  wait for the check (research 8.5.2 from C4, 8.5.3 from C31 to C33, 8.5.4 from C35, 8.7.2 from C29), and stops before
  DS-1.

## What DS-0 must settle

| Check | Step | Facts |
| --- | --- | --- |
| C1, C2: the model, the firmware, an RG DS told from a DS+ | 1 | H4, H12, H15, L26, U23, U24 |
| C3: what cbepx-me's toolkit reads as the board ID | 5 (a desk check on GitHub, not on the DS+) | L9, U24 |
| C4, C5: cdc_acm and the other serial drivers; modules | 1 | U10, U11, U12 (8.5.2) |
| C6 to C8, C10, C11: framebuffer, connectors, Weston, backlights, switches | 1 | D1 to D8, D11, D12, D14, D18 to D25 |
| C13, C14: the launcher's scripts, fonts | 1 | L4, D21, D26, D27 |
| C9: Weston's globals and outputs | 3b, weston | D3 to D10 |
| C12: what the menu's settings write | 3b, settings | D19, D20, D24, H14 |
| C15: an Apps program's user, HOME, environment, output, neighbours, shell | 2, then 1 | L3 to L8, D4, D21, I15, L22 |
| C16: what signals or ends an Apps program (Power: never while awake; a sleep: 3a, lid) | 3a, signals | I17, I21 |
| C17, C18, C21, C22: input devices, the device tree's codes, who reads them | 1 | I1 to I9, I15, I19 |
| C19: each button's device and code, and any button not named | 3a, buttons | I2 to I5, I7, I8 |
| C23: whether Buttons Custom changes the codes an app sees | optional, after 3b (Buttons Custom, then buttons) | I22 |
| C20, C38: the lid's keys, and whether it sleeps an app | 3a, lid | I6, I19, U21, U22 |
| C24: touch ranges, protocol, corners, ghosts, what a tap reaches | 3a, touch | I12 to I14, L4 |
| C25, C26: mounts, HOME, ssh | 1 | L6, L7, L13 to L17, L21 |
| C27 to C29: tools, icons, CA certificates, HTTPS | 1 | L11, L20, L23, L24 (8.7.2) |
| C30: the clock | 1 (the cold boot: optional) | L22, L25 |
| C31 to C33: which port hosts a board, which cable | 3b, board | U1 to U4, U8 (8.5.3) |
| C34: who else would open a new serial port | 1, 3b board | U14, U15 |
| C35: the two gauges against the menu | 1, 3b battery | U16 to U18 (8.5.4) |
| C36, C37: sleep (scripts and programs), the host port's regulator | 1 | U5, U20, I15, I19 |
| C39: the charger and the host port | 3b, charger | U5, U6 |
| C40: holding sleep off | not run: research 8.5.1 is (a) | U20 |
