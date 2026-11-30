# meshflash on the Anbernic RG DS Plus: what the stock firmware offers, and what must change

Written 2026-11-29 from four research sweeps (display, input, launcher and files, USB and power), each checked by a
skeptic, and re-checked here against the sources where the skeptics disagreed or added something. Audience: the Go
programmer porting meshflash, and the owner. DS-0, the device check, read the owner's RG DS Plus on 30 Nov 2026:
section 7 gives each check's answer, and each fact it settles says so, with "DS-0, 30 Nov 2026" as its source.

The owner's decisions (29 Nov 2026), not asked again below: the **stock Anbernic Linux** firmware (not ROCKNIX,
KNULLI or GammaOS); typing through an **on-screen keyboard on the lower touchscreen**, used with the stylus; **one app
and one repository** for the CardputerZero and the RG DS Plus, the app telling which device it runs on.

**How to read the facts**

- Each fact has an id (H for the hardware and firmware, D display, I input, L launching and files, U USB and power;
  C is a device check in section 7) and one label:
  - **[confirmed]**: a primary source says it about the RG DS Plus on its stock firmware, DS-0 read it on the owner's
    DS+, or it is a fact of Go's or Linux's own source that holds on any device (said so where it applies);
  - **[likely]**: from the RG DS (not Plus), another firmware on the RG DS Plus (Omarchy Pocket's userland, nibOS,
    ROCKNIX), the same SoC or BSP, or inferred from stock evidence that falls short of saying it;
  - **[UNVERIFIED]**: no source settles it. Section 7 says how the device would.
- `[8] main.c:469-473` means source 8 (section 9), file `main.c`, lines 469-473. A section name in quotes is a
  heading in that source.
- "The DS+" is the RG DS Plus. "The RG DS" is the earlier model: 640×480 panels, eMMC, Android or its own Linux
  card. Facts about the RG DS are never more than **[likely]** here.
- "Stock" means firmware RG-DS-PLUS-EN16GB-20260915 (V1.0), the only OS image Anbernic lists (H10).

## Contents

0. The short version
1. What the RG DS Plus is
2. Display
3. Input
4. Launching and files
5. USB, kernel and power
6. What meshflash must change
7. What only the device can answer
8. Choices for the owner
9. Sources

---

## 0. The short version

1. **Yes, it can be ported, and the flashing code stays as it is.** The DS+ runs aarch64 Linux 6.1 with Python, SSH
   as root and a host-only USB-C port where a USB keyboard enumerated (H12, U1). The same static linux/arm64 binary
   can run on both devices. `internal/esp`, `internal/nrfdfu`, `internal/nodecli` and `internal/catalog` send the
   same bytes unchanged. The work is in drawing, input, device detection, folders and packaging (section 6).
2. **No /dev/fb0 to draw on.** Stock runs Weston on DRM (D1), and its kernel builds no framebuffer device (D12, DS-0).
   Stock-menu apps draw as Wayland clients of Weston at `/var/run/wayland-0` (D4). So meshflash needs a small pure-Go
   Wayland client (shared-memory buffers, one window on each panel), keeping `CGO_ENABLED=0` and adding no module.
3. **Touch works only after the app turns it on.** The menu writes 1 to `/sys/class/anbernic_misc/tpctrl` as it
   starts an app, and every published touch app writes 0 there (I14, DS-0). Touch can be read straight from evdev while
   Weston runs, as DSlot and the stock DS emulator do (I10). The Goodix panel reports ghost touches, so a key must count
   only once a contact has stayed down a moment (I13: two frames under protocol A, a time under B).
4. **The buttons are a gamepad.** `ANBERNIC-rk3568-keys` carries A 304, B 305, Y 306, X 307, L1 308, R1 309,
   Select 310, Start 311, L2 314, R2 315, L3 313, Menu 312 and the volume keys. The D-pad is a hat, not keys, and the
   stick is ABS_Z and ABS_RX (I2, I4, I8, DS-0). **The lid arrives
   as KEY_INSERT (close) and KEY_DELETE (open) on `rk805 pwrkey`** (I6). meshflash's Cardputer key table turns 111
   into Delete, so opening the lid could delete a character in a text box: that device must never go through it.
5. **Apps run as root, with `HOME=/` and their output sent to /dev/null.** The launcher runs `Roms/APPS/<name>.sh`
   from either card, through its `#!` line (L1, L3, L5, L6, L8, DS-0). The launch script must set the folders
   meshflash keeps its files in.
6. **The board goes in the host-only port, the one marked OTG**, with a plain USB-C to USB-C cable: the EHCI/OHCI pair
   at fd800000/fd840000, full speed on the OHCI (U1, U3, U8, DS-0). cdc_acm, which all of the owner's boards use, is
   built in; a CH340 board gets no port (U11, U12, DS-0).
7. **The biggest risks**: a sleep while a board is plugged in: a deep sleep resets the host port and the board
   re-enumerates (U22, DS-0), though the lid doesn't sleep the DS+ while an Apps program runs (I19, DS-0); the host
   port's current limit being unknown (U5); and which Weston output is the top panel, which must be read on the
   device, never hard-coded (D6).
8. **40 checks only the device can answer.** Section 7 lists each with its command (read-only unless marked) and,
   since DS-0 (30 Nov 2026), its answer.

---

## 1. What the RG DS Plus is

### 1.1 Hardware

- **H1** [confirmed] Rockchip RK3568, 4× Cortex-A55 at 408 MHz to 1.99 GHz, Mali-G52; 976,760 kB of RAM, no swap
  configured (`CONFIG_ZRAM=y`). Read from a stock unit on 2026-10-28 ([1] "SoC, memory, storage"); nibOS's stock
  probe measured "1 GB LPDDR3 (953 MB usable, 48 MB CMA)" ([5] "Measured on the stock OS").
  DS-0 read the same: MemTotal 976,760 kB, CMA 48 MB, no swap (C1; DS-0, 30 Nov 2026).
- **H2** [confirmed] Two 4.3-inch IPS panels, 1024×768 each: "Lower screen supports multi-touch and stylus input"
  ([13] spec table). Both are 297.67 ppi ([17] specs). A 12-pixel font cell is therefore about 1.0 mm tall
  (12 / 297.67 × 25.4).
- **H3** [confirmed] One touch controller, a GT9xx at i2c-5 0x14, on the lower panel only ([5] "Measured on the
  stock OS": "One GT9xx at i2c-5 0x14"; [17] "only the lower screen on the RG DS Plus registers touch inputs").
  The RG DS had two GT911s ([5] "How the DS+ differs").
- **H4** [confirmed] Two microSD slots and no eMMC. The OS card is TF1 (`mmcblk1`): "`/sys/class/anbernic_misc/
  boot_device` reads `1` (SD boot) and no `mmcblk0` exists" ([1] "SoC, memory, storage"; [5] intro). A ROCKNIX
  report says the DS+ "holds a fallback copy of that system on internal eMMC" [21]; the measurements contradict it,
  so that report is not used for hardware facts.
  DS-0 read the same (C2; DS-0, 30 Nov 2026).
- **H5** [confirmed] RTL8821C(S) Wi-Fi and Bluetooth over SDIO; the RK817 PMIC (charger, codec); a CW2015 fuel
  gauge; two AW88166 speaker amplifiers ([1] "Radios, audio, power"; [5] "Measured on the stock OS").
- **H6** [confirmed] Two USB-C ports: "a USB-C port for charging and OTG and a second, host-only USB-C port"
  ([5] intro). Which is which on the case: U2, U3.
- **H7** [confirmed] Anbernic lists "Polymer lithium battery 4000mAh" and "Charging 5V/1.5A" ([13] spec table).
  The stock device tree's CW2015 profile is for 4247 mAh ([5] "How the DS+ differs"). The difference does not
  matter to meshflash, which reads a percentage.
- **H8** [confirmed] A hall sensor on the lid: "Built-in Hall switch chip, Features a sleep mode when the cover is
  closed" ([13] spec table).
- **H9** [confirmed] A rumble motor, driven as force feedback (FF_RUMBLE) on the gamepad's input device
  ([8] `device.c:97-110`; [8] README "How it works": "The `moto` switch in sysfs didn't drive the motor in
  testing").

### 1.2 The stock firmware

- **H10** [confirmed] Anbernic's firmware page lists two DS+ downloads: "RG DS Plus-1.0.2" and
  "RG-DS-PLUS-EN16GB-20260915" ([14], "RG DS Plus"). The image is `RG-DS-PLUS-EN16GB-V1.0-20260915.IMG`, 15.5 GB
  ([5] "The files that aren't in git").
- **H11** [likely] "RG DS Plus-1.0.2" is not a new OS. It is the NNDDSS (DS emulator) v1.0.2 updater: a script,
  `nnddss-update-1-0-2.sh`, copied to `Roms/APPS` on TF2 and run from "Applications" then "Apps" ([16] p=47667,
  "TF2カードからアップデート可能"). That article does not name the firmware page's entry, so the match is by version
  number. Every fact below was read on V1.0 (20260915). An older DS+ image dated 20260818 is reported on Anbernic's
  Brazilian page; that was not checked.
- **H12** [confirmed] Linux 6.1.141 aarch64 (Rockchip BSP), Buildroot 2024.02, busybox init (`/etc/init.d/S*`),
  glibc, Python 3.11; `/proc/config.gz` is present; U-Boot `evb_rk3568` dated 2026-09-15; the kernel command line
  has `rw rootwait` ([1] "Boot", "Kernel and userland"). No systemd, so no logind.
  DS-0: 6.1.141 (`#43 SMP Tue Sep 15`), Buildroot 2024.02, Python 3.11.8, BusyBox 1.37.0 (C1; DS-0, 30 Nov 2026).
- **H13** [confirmed] The stock menu has Settings with "Auto Lock, Upper Screen Backlight, Lower Screen Backlight,
  Swap Screens, Single-Screen Display", and "Buttons Custom" ("customize the button mapping for the device's
  built-in buttons or an external controller") ([15] "Common Settings"). Apps are reached through "Applications"
  then "Apps" ([16] p=47667).
  Auto Lock's shortest setting is 1 min (C16; DS-0, 30 Nov 2026).
- **H14** [confirmed] Anbernic shows the stock firmware's "default mode, top/bottom screen swap, and either screen
  turned off" (image text on [13]). So either screen, not only the bottom one, can be switched off.
  On the owner's DS+, Single-Screen Display darkens the bottom screen, or the top one with the screens swapped (C12;
  DS-0, 30 Nov 2026).
- **H15** [likely] The RG DS's stock Linux "uses the same software" ([8] README "Compatibility", untested there),
  has the same gamepad device name (I1, [25]) and the same `/sys/class/anbernic_misc` class ([24]
  `RGDS_DISSECTION.md` §3-4). So device detection must tell a DS+ from an RG DS (U22). Its V1.1 added separate
  brightness per screen and "a new option to toggle single-screen display off" ([35]).
  The DS+ itself is told apart by `board.ini` (`RGdsplus`), its 184-byte `dmenu_attr.ini` and its two 1024×768 panels
  (U24).
- **H16** [likely] Other firmware on the same hardware names things differently: under nibOS (mainline) and ROCKNIX
  the connectors, backlights and input devices differ (D7, I23). Their facts are used here only where the stock
  ones are missing, and are labelled.

---

## 2. Display

### 2.1 Who owns the panels

- **D1** [confirmed] "`/etc/init.d/S49weston` starts Weston on DRM; `/etc/init.d/S60launch` starts the Anbernic
  launcher (`/mnt/vendor/bin/dmenu.bin`, ~140 MB RSS) through `/mnt/vendor/ctrl/loadapp.sh`" ([1] "Kernel and
  userland").
  On the owner's DS+ the launcher is `/mnt/vendor/bin/muos2.bin`, not `dmenu.bin`: `dmenu_ln` runs it because
  `/mnt/vendor/res2.ini` exists, and runs `dmenu.bin` only without `res2.ini`, `res3.ini` (`muos3.bin`) and
  `/mnt/mmc/dmenu.bin` (corrected: C1, C13, C21; DS-0, 30 Nov 2026).
- **D2** [confirmed] Weston holds DRM master and the launcher draws as one of its clients. No published source says
  so. The Hyprland spike on stock stops `dmenu.bin` first and Weston second ([4] `spike.sh:31-59`), which fits, and
  the youngelf SDK, read from the V1.0 image, calls Weston's outputs "Weston Display 0/1" for the menu's own helper
  ([11] README §3.2 quirk 1). DS-0: Weston (pid 777) alone holds `card0`, and the menu, `muos2.bin`, holds only input
  devices (C8, C21; DS-0, 30 Nov 2026).
- **D3** [confirmed] DRM/KMS: "Two MIPI DSI panels, `card0-DSI-1` and `card0-DSI-2`, each 1024×768.
  `card0-Writeback-1` is the VOP writeback connector." Mali-G52 on the Arm kbase driver (`/dev/mali0`), the
  userland the Rockchip blob `libmali-bifrost-g52-g24p0-wayland-gbm.so`; "Panfrost is not built" ([1] "Display and
  GPU").
  DS-0 read the same connectors (C7; DS-0, 30 Nov 2026).
- **D4** [confirmed] "The stock firmware runs the Weston Wayland compositor with the two 1024×768 panels as separate
  outputs. The app opens one fullscreen SDL2 window on each" ([8] README "How it works"). The apps known to run from
  the stock menu reach it with `XDG_RUNTIME_DIR=/var/run` and `WAYLAND_DISPLAY=wayland-0`, which they set or default
  themselves ([8] `Terminal.sh:6-8`; [9] `DSlot.sh:8-12`; [12] `SonicMania_PLUS.sh`, `${XDG_RUNTIME_DIR:-/var/run}`
  and a `[ -S ]` check that exits with "O menu nao disponibilizou Wayland"). How the stock apps themselves (the menu,
  NNDDSS, RetroArch) draw is not published.
  DS-0: an Apps program gets both from the launcher (`loadapp.sh` sources `/etc/profile.d/myenv.sh`), and the socket
  is `/var/run/wayland-0` (C8, C13, C15; DS-0, 30 Nov 2026).
- **D5** [confirmed] The socket is `/var/run/wayland-0` alone, not `/var/run/0-runtime-dir/wayland-0`, though the
  youngelf template prefers that folder when it exists ([11] `App_Template.sh`, step 4; README §3.1 "Compositor
  Socket"). Read from the image, not from a running unit. On the owner's DS+ there is no `/var/run/0-runtime-dir`
  (corrected: C8; DS-0, 30 Nov 2026).

### 2.2 Layout: which output is which

- **D6** [likely] On the stock kernel, connector DSI-1 is the top panel and DSI-2 the bottom (touch) one:
  Omarchy Pocket, which keeps Anbernic's kernel and device tree, puts its deck on DSI-2 and verified touch typing on
  it ([4] `main.rs:1-4`, `monitors.lua:1`: "RG DS Plus: two 1024x768 DSI panels, DSI-1 on top, DSI-2 below"); the
  youngelf SDK says "`DSI-1` (Weston Display 0) ... Physical Upper Screen (unless `lcdswap=1`)" ([11] README §3.1).
  No source ties the connector names to the DSI controllers on stock.
  DS-0: Weston names the output at 0,0 DSI-1 and the one at 1024,0 DSI-2 (C9), and the device tree ties the bottom
  panel's backlight to `dsi@fe060000` and the top's to `dsi@fe070000` (C10). Which connector is which controller
  wasn't read: it stays to be read on the device, from which controller each connector hangs on (read-only) or at
  DS-3's first drawing, with the owner watching (DS-0, 30 Nov 2026).
- **D7** [likely] Connector names depend on the kernel, so meshflash must never hard-code them. Under mainline
  (nibOS) "`DSI-1` is the bottom (touch) panel, `DSI-2` the top" ([5] "How the DS+ differs"). Under ROCKNIX, DSI-2
  (top) is at 0,0 and DSI-1 (bottom) at 1024,0, and DSI-1 is powered off at idle ([21] follow-up report, "Display,
  compositor, and input as observed").
- **D8** [likely] Weston places the two outputs side by side, the top panel at x=0 and the bottom at x=1024. The
  youngelf SDK says `SDL_GetDisplayBounds(1)` "returns `{ x: 1024, y: 0, w: 1024, h: 768 }`" and that
  `/etc/profile.d/myenv.sh` sets `WESTON_OUTPUT_FLOW=horizontal` ([11] README §3.1); DSlot on stock uses "one
  [display] spanning both panels (Weston), touch on the right" ([9] `architecture.md` "Platforms"); Rockchip's
  Weston defaults to a horizontal flow ([27] armsom §1.2; the fork's `frontend/main.c`).
  DS-0: side by side, `WESTON_OUTPUT_FLOW=horizontal` in Weston's environment (from `/etc/profile.d/weston.sh`), DSI-1
  at 0,0 and DSI-2 at 1024,0; which panel is at 0 is D6's (C8, C9; DS-0, 30 Nov 2026).
- **D9** [confirmed] rgds-terminal, on stock, takes SDL display 0 as the top screen and display 1 as the bottom,
  and swaps them when `/sys/class/anbernic_misc/lcdswap` reads `1` (the stock Swap Screens setting); it refuses to
  start with fewer than two displays ("this app needs two screens") ([8] `main.c`, `lcd_swapped` and `app_init`).
  The youngelf template does the same through `SDL2_SWAP_LCD` ([11] `App_Template.sh`).
- **D10** [likely] The panels are native 1024×768 landscape (stock timings 1304×800 total, 62.8 MHz, 60.2 Hz,
  decoded from the stock device tree), and the top panel is mounted upside down but flips its own scan direction
  ("top panel flipped with MADCTL 0x03") ([5] "How the DS+ differs", "Panel refresh rate"). rgds-terminal draws
  unrotated and works, so software needs no rotation. No published source states the Weston outputs' transform.
  DS-0: both Weston outputs have transform normal, and `weston.ini` sets none (C8, C9; DS-0, 30 Nov 2026).

### 2.3 Pixel formats and a framebuffer

- **D11** [likely] If the BSP kernel builds DRM's fbdev emulation, `/dev/fb0` is 32 bits a pixel
  (`#define PREFERRED_BPP 32`, `drm_fb_helper_initial_config(helper, PREFERRED_BPP)`, [26]
  `rockchip_drm_fbdev.c:17,136`), and DRM's generic fb helper shows one framebuffer on every CRTC (cloned targets,
  `drm_client_modeset.c`), so it cannot hold a separate picture per panel. meshflash's `FramebufferGeometry`
  refuses anything but 16 bits ([38] `internal/screen/fb.go:41-43`).
  Moot on the owner's DS+: its kernel builds no fbdev emulation (D12).
- **D12** [confirmed] The stock kernel has no `/dev/fb0` at all. Rockchip's develop-6.1
  `rockchip_linux_defconfig` sets no `CONFIG_FB`, and `DRM_FBDEV_EMULATION` "depends on FB=y || FB=DRM_KMS_HELPER"
  ([26] defconfig; `drivers/gpu/drm/Kconfig:137-140`). Anbernic's config differs from Rockchip's (U9), and no source
  lists fb0 on the DS+.
  DS-0: no `/dev/fb*` and an empty `/sys/class/graphics`; `CONFIG_FB` is not set and `DRM_FBDEV_EMULATION` is absent
  (C4, C6; DS-0, 30 Nov 2026).
- **D13** [likely] A program driving KMS on the stock kernel itself (Omarchy Pocket, GBM/EGL) uses XRGB8888, each
  panel on its own CRTC, through legacy set_crtc and page_flip ([4] `gpu.rs:50,400-403`). On that path "the panels
  show the buffer of the flip before the last", so a burst's last frame appears only at the next flip ([2]
  "Demand presentation"). Not relevant to a Wayland client; relevant to the KMS fallback (D15).
- **D14** [confirmed] Rockchip's BSP defconfig sets `CONFIG_DRM_IGNORE_IOTCL_PERMIT=y` ([26] defconfig, re-read
  here), which removes DRM's master and auth checks from the ioctls ([26] `drm_ioctl.c:531-555`). If Anbernic's
  kernel has it, a second process could modeset while Weston runs and fight its page flips. That is not a safe way
  to share the panels, and meshflash must not rely on it.
  DS-0: Anbernic's kernel has it (C4; DS-0, 30 Nov 2026).

### 2.4 Taking the panels from Weston (the fallback, not recommended)

- **D15** [confirmed] The stop and restore sequence used on a stock DS+ on 2026-10-29: `touch /tmp/stopAPP.ini`
  (ends the `loadapp.sh` loop), `killall dmenu.bin`, `/etc/init.d/S49weston stop`; to restore, `rm -f
  /tmp/stopAPP.ini`, `/etc/init.d/S49weston start`, a 2 s sleep, `/etc/init.d/S60launch start` ([4]
  `spike.sh:31-59`). That a root process opening `card0` after this becomes DRM master is [likely]: Omarchy's
  "the first open of `card0` makes the program DRM master" describes its own systemd boot ([2] "Session").
- **D16** [confirmed] "On the stock firmware, touch stopped producing events after Weston was stopped" ([2]
  "Input"). Whether writing `tpctrl=0` afterwards brings it back was never tried. With a crash, the menu would not
  come back until a reboot. This is why section 8 recommends staying a Weston client.

### 2.5 Touch through Weston, and the vendor switches

- **D17** [confirmed] "Touches on the bottom panel are reported to the *top* window, with coordinates covering the
  bottom panel. The app only uses the position" ([8] README "How it works"; `main.c`, `finger_down`: "arrive on
  whichever window the compositor picked"). What happens with Swap Screens on is not reported.
- **D18** [confirmed] The cause: Rockchip's Weston ties an input device with no `WL_OUTPUT` udev property to the first
  output ([27] JeffyCN/weston `libinput-seat.c:116-131`), and its `/tmp/.weston_drm.conf` can rebind it
  (`output:<name>:input=...`), switch outputs off (`output:DSI-1:off`) or set a touch calibration ([27] armsom
  §2.10-2.12). The youngelf template writes `calibration:gt9xx-0:0.5 0 0.5 0 1 0` there and clears it on exit
  ([11] `App_Template.sh`, steps 2 and 5): by its numbers a calibration matrix that maps the touch onto the right
  half of a 2048-wide layout. Not read from a DS+.
  DS-0: no `/tmp/.weston_drm.conf`, and `weston.ini` binds no input; Weston's log ties the touch panel (event1), and
  every other input device it opens, to DSI-1, its first output (C8; DS-0, 30 Nov 2026).
- **D19** [confirmed] rgds-terminal's launch script, on stock: if `lcdoff` is not `0`, it writes `0` and runs
  `/mnt/vendor/bin/bright.dge`; it saves `tpctrl`, writes `0`, runs the app, and puts `tpctrl` back. It never puts
  `lcdoff` back ([8] `Terminal.sh:10-20`, comment "Make sure the bottom screen is on and its touch panel is enabled").
  The youngelf template also saves `lcdoff` and restores it on exit ([11] `App_Template.sh`, steps 3 and 5). What the
  values of `lcdoff` mean (which screen is off) was [UNVERIFIED] until DS-0: either screen can be off (H14). DS-0:
  Single-Screen Display sets `lcdoff` to 1 and the dark screen's backlight to 0 (the bottom's, or with the screens
  swapped the top's), and turning it off sets `lcdoff` back to 0 (C12; DS-0, 30 Nov 2026).
- **D20** [confirmed] The vendor class `/sys/class/anbernic_misc/` exists on stock with at least `lcdswap`, `lcdoff`,
  `tpctrl`, `runapp` and `boot_device`, which stock-menu apps read and write ([8] `Terminal.sh`; [9] `DSlot.sh`;
  [1]); Omarchy also lists `hallkey` and `brightness` ([2] "Power"), and the Sonic port uses `openbor_volume`
  ([12] `volume-control.sh:3`).
  DS-0 lists the class's 20 files: `boot_device`, `boot_mode`, `brightness`, `card_num`, `chrg_dev`, `hallkey`,
  `lcdoff`, `lcdswap`, `led_test`, `lowpwr_led`, `moto`, `nds_esckey`, `nds_pwrkey`, `openbor_volume`, `runapp`,
  `shutdown_cap`, `shutdown_voltage`, `spk_state`, `tpctrl` and `work_led` (C1, C11; DS-0, 30 Nov 2026).
- **D21** [UNVERIFIED] The menu's lower-screen helper may compete with an app's lower window. Per the youngelf SDK,
  `/mnt/vendor/subscreen/launch.sh` "sets `/sys/class/anbernic_misc/runapp` to `1` and spawns `subscreen.dge` on
  Display 1! If your app does not stop it, `subscreen.dge` will fight your Lower Screen window" ([11] README §3.2
  quirk 1). rgds-terminal, DSlot and the Sonic port do not stop it and draw on both panels.
  DS-0: `launch.sh` does so, and `subscreen.dge` runs while an Apps program does (C13, C15); whether it fights the
  app's lower window is DS-1's to see (DS-0, 30 Nov 2026).
- **D22** [confirmed] `/usr/libexec/weston-keyboard` and `weston-desktop-shell` are read at every stock start ([10]
  `hot-files.txt`), so Weston's own on-screen keyboard is probably configured. It shows only for clients that use
  the text-input protocol, which meshflash would not.
  DS-0: `weston-keyboard` and `weston-desktop-shell` run beside Weston, which offers `zwp_input_panel_v1`,
  `zwp_input_method_v1` and `zwp_text_input_manager_v1` (C9, C15; DS-0, 30 Nov 2026).

### 2.6 Backlights

- **D23** [confirmed] "`backlight1` and `dsi@fe070000` are the top screen", measured by switching each
  `/sys/class/backlight` entry off for 2 s and asking which screen went dark ([5] "Measured on the stock OS"; [6]
  `probe.sh:169-190`). The Sonic port agrees: "Stock mapping verified on the user's RGDS+: backlight=lower,
  backlight1=upper", using `/sys/class/backlight/backlight/brightness` for the lower one ([12]
  `screen-control.sh:2-3`).
  DS-0 agrees: the device tree puts `backlight` on `dsi@fe060000` and `backlight1` on `dsi@fe070000`, and Settings'
  Lower Screen Backlight slider moves `backlight` (C10, C12; DS-0, 30 Nov 2026).
- **D24** [confirmed] Both stock backlights run 0-255: the probe recorded "both screens at backlight 30/255" ([5]
  "Awake power"). Under mainline they run 0-1666 ([7] `display.md` "Brightness"). The stock Settings sliders may
  write `anbernic_misc/brightness` and run `bright.dge` instead: the youngelf SDK sets brightness through
  "`/sys/class/anbernic_misc/brightness` + `/mnt/vendor/bin/bright.dge`" ([11] README §3.2 quirk 4).
  DS-0: both run 0-255, and the Settings sliders write them directly (lowest 5, highest 140), leaving
  `anbernic_misc/brightness` at 514 (corrected: C10, C12; DS-0, 30 Nov 2026).
- **D25** [likely] meshflash's `FindBacklight` takes the first entry in `/sys/class/backlight` ([38]
  `internal/screen/backlight.go:38-39`). On stock that is `backlight`, the bottom panel.
  DS-0: those two are the only entries (C10; DS-0, 30 Nov 2026).

### 2.7 Fonts and sizes

- **D26** [confirmed] The firmware ships DejaVu (`/usr/share/fonts/dejavu/`) and Source Han Sans TrueType fonts
  ([8] `term.c:13-14`; README "Credits": "the DejaVu and Source Han Sans fonts that ship with the device's
  firmware").
  DS-0: 42 font files, DejaVu 21, Liberation 12, Source Han Sans CN 7 and two others (C14; DS-0, 30 Nov 2026).
- **D27** [confirmed] No source mentions a console PSF font on stock. meshflash's default,
  `/usr/share/consolefonts/Uni2-Terminus12x6.psf.gz` ([38] `internal/screen/font.go:37`), is a Debian path and is
  probably absent from the Buildroot root.
  DS-0: none in `/usr/share/consolefonts`, `/usr/share/kbd/consolefonts` or `/usr/lib/kbd/consolefonts` (C14; DS-0, 30
  Nov 2026).
- **D28** [confirmed] A working size reference on this panel: rgds-terminal's stylus keyboard fills the bottom
  panel with rows 15 key units wide (about 68 px a unit), a 72 px toolbar and 30 px DejaVu labels, and its terminal
  defaults to a 22 px font, "78x29 cells on a 1024x768 screen" ([8] `keyboard.c:10-15,148`; `main.c`,
  `DEFAULT_FONT_INDEX`).
- **D29** [confirmed] On this GPU driver, "Using render-target textures in one window corrupts the other window's
  output" ([8] README "How it works"). This matters only if meshflash ever drew through SDL or GL, not with
  shared-memory buffers.

The grids meshflash's 6×12 Terminus font gives on one 1024×768 panel (arithmetic from H2):

| Scale | Cell | Grid | Pixels used | Letter height |
| --- | --- | --- | --- | --- |
| ×1 | 6×12 | 170×64 | 1020×768 | 1.0 mm |
| ×2 | 12×24 | 85×32 | 1020×768 | 2.0 mm |
| ×3 | 18×36 | 56×21 | 1008×756 | 3.1 mm |
| ×4 | 24×48 | 42×16 | 1008×768 | 4.1 mm |

A Terminus 12×24 PSF (`ter-u24n`) gives the ×2 grid with sharper letters; a 16×32 one gives 64×24. internal/ui is
tested at 53×14 (the Cardputer's LCD), 45×10 and 40×10 ([38] `internal/ui/driver_test.go:53`).

---

## 3. Input

### 3.1 The devices

- **I1** [confirmed] From `/proc/bus/input/devices` on stock ([1] "Input"): `ANBERNIC-rk3568-keys` (gamepad,
  event5, js0); `gt9xx-0` ("Goodix touch, one panel", event1); `adc-keys` (event4); `dierct-keys-polled` (sic,
  event6); `rk805 pwrkey` (event0); `headset-keys` and `rockchip-rk817 Headset` (event2 and event3). The event
  numbers are one boot's: rgds-terminal and the nibOS probe find the gamepad by name ([8] `device.c`,
  `open_gamepad`; [6] `probe.sh`).
  DS-0: the same seven, at the same event numbers (C17; DS-0, 30 Nov 2026).
- **I2** [confirmed] Codes on `ANBERNIC-rk3568-keys`: A 304, B 305, Y 306, X 307, L1 308, R1 309, L2 314, R2 315,
  Select 310, Start 311 (by the printed letter; L1 is BTN_WEST and Start BTN_TR, not the usual layout). The D-pad
  is the ABS_HAT0X/ABS_HAT0Y hat, negative for left and up. Measured under the stock kernel ([2] "Input" table) and
  used by rgds-terminal on stock ([8] `device.c:16-20,79-85`, "same mapping as the stock apps"); the stock device
  tree's `gpio-keys-polled` node carries the same odd codes ([6] `probe.sh:56-59`).
  DS-0: each as I2 says, and the device tree's labels agree (`GPIO Key x` 307, `GPIO Key y` 306) (C18, C19; DS-0, 30
  Nov 2026).
- **I3** [confirmed] Menu (the RG button) is 312 (BTN_TL2). rgds-terminal declares `{ 312, PAD_MENU }` but never acts
  on it ([8] `device.c:19`); the youngelf SDK's table gives MENU 312 ([11] README §4.1). Under nibOS it is KEY_HOME
  ([7] `input.md`).
  DS-0: Menu sends 312 and, in the same press, 354; the device tree labels 312 `GPIO Key Menu` (C18, C19; DS-0, 30 Nov
  2026).
- **I4** [confirmed] L3 exists (the manual's "L3 Button + Volume +/-", [15]); its code was not published before DS-0.
  The youngelf table lists "R3 Stick Click" as 318 (BTN_THUMBR) ([11] README §4.1) on a device with one stick. DS-0:
  L3 is 313 (BTN_TR2 by its kernel name), `GPIO Key L3` in the device tree, which also lists `GPIO Key R3` 316, a
  button nobody found (C18, C19; DS-0, 30 Nov 2026).
- **I5** [confirmed] Volume down and up are 114 and 115, on `ANBERNIC-rk3568-keys` itself ([2] "Input"; [11]
  README §4.1).
  DS-0: the same (C19; DS-0, 30 Nov 2026).
- **I6** [confirmed] Power is 116 on `rk805 pwrkey`, and the lid comes in on the same device: "Anbernic's `rk805
  pwrkey` driver reports the lid hall sensor as KEY_INSERT (close) and KEY_DELETE (open), not as the SW_LID switch"
  ([2] "Power"; table "Lid close / open | 110 / 111 on `rk805 pwrkey`"). The nibOS stock probe agrees ("the stock OS
  reports it as keys on the PMIC's power key device", [5]). The hall line, GPIO0_C3, reads low while the lid is
  shut ([2] "Power").
  DS-0: the lid sent 110 on closing and 111 on opening, each a press and a release (C20; DS-0, 30 Nov 2026).
- **I7** [confirmed] The Return (Back) button is KEY_BACK (158) on an ADC key: "The stock DS+ firmware gives this key
  KEY_BACK (the RG DS tree, BTN_MODE)" ([7] DS+ `.dts`, `adc-keys-back`, `io-channels = <&saradc 0>`). Its device is
  probably `adc-keys`. A second ADC key (saradc 2) exists; its stock code is unknown.
  DS-0: Return is 158 on `adc-keys`, and the stock tree's `adc-keys` has that one key (`vol-up-key`, labelled `home`,
  1750 mV), so stock has no second ADC key (corrected: C18, C19; DS-0, 30 Nov 2026).
- **I8** [confirmed] The stick axes are ABS_Z, ABS_RX, ABS_RY and ABS_RZ, each -4096..4096 ([4] `main.rs:81-86`). The
  DS+ has one stick, and "The mux's other two inputs read the same stick again" ([7] DS+ `.dts`, adc-joystick), so
  two axes probably repeat the other two. Which two was unknown until DS-0.
  DS-0: the stick is ABS_Z across (left -4096, right +4096) and ABS_RX up and down (up -4096, down +3891 at its
  furthest); ABS_RY and ABS_RZ never passed a quarter of their range. A push up or down also swings ABS_Z, which
  flicks between 0 and full, so a reader must take the axis held furthest longest, not the first to move (C19; DS-0,
  30 Nov 2026).
- **I9** [confirmed] The stock SDL controller files are `/mnt/vendor/sbin/gamecontrollerdb.txt` and
  `/mnt/vendor/deep/nnddss/assets/gamecontrollerdb.txt` ([9] `ui.rs` at stock-0.2, `load_mappings`), and the gamepad's
  GUID is `1900b655010000000100000000010000` ([12] `gamecontrollerdb.inicial.txt`; [25]). What the stock entry says
  was [UNVERIFIED] until DS-0: the Sonic port's own file, the RG DS's entry and DSlot disagree. meshflash reads evdev,
  so it does not need it. DS-0: the `deep` entry is live and the `sbin` one commented out; C22 quotes both (DS-0, 30
  Nov 2026).

### 3.2 Touch

- **I10** [likely] Stock apps read the buttons straight from evdev ("as the stock apps do", [8] README "How it
  works"), and the stock DS emulator reads the touch panel straight from evdev while Weston runs ([9] `touch.rs:1`:
  "Reads the touch panel straight from evdev, the way the stock DS emulator does"; `architecture.md`: "Read
  directly, it gives real touches on both systems"). Neither app grabs the device. This is the apps' authors' word
  about the stock apps, not code anyone has read.
  DS-0: at the menu, `muos2.bin` reads the gamepad, the power key and `adc-keys` straight from evdev, beside Weston
  (C21; DS-0, 30 Nov 2026).
- **I11** [confirmed] The touch device is named `gt9xx-0` ([1] "Input"). The youngelf SDK names it `goodix-ts`
  from the image ([11] README §4.2), so match a name containing `gt9` or `goodix`, as DSlot does ([9] `touch.rs`,
  `try_open`), and allow an override.
- **I12** [confirmed] The stock device tree gives the DS+ touch `max-x = <1024>` and `max-y = <768>` ([11] README
  §4.2, from `/i2c@fe5e0000/gt9xx-0@14`; nibOS "1024×768", [5]). The RG DS tree says 640×480 ([24] `boot_fdt.dts`,
  `gt9xx-0@14`). A reader should take the ranges from EVIOCGABS, as DSlot does (ABS_MT_POSITION_X/Y, falling back to
  ABS_X/Y; it follows ABS_MT_TRACKING_ID and BTN_TOUCH and ignores slots: [9] `touch.rs`). Whether stock uses
  multitouch protocol A or B was unknown until DS-0. DS-0: EVIOCGABS gives ABS_MT_POSITION_X 0..1024 and
  ABS_MT_POSITION_Y 0..768 (ABS_X and ABS_Y the same), multitouch protocol B with 16 slots, and the panel lies
  unrotated (C24; DS-0, 30 Nov 2026).
- **I13** [likely] The Goodix panel "reports brief contacts at a finger's previous position (before this filter,
  `l`, `s`, Enter on the keyboard ran `lss`)"; the fix is that "A contact presses once it has stayed down two frames"
  ([2] "Touch."). Seen on the stock kernel under Omarchy's own userland. Counting frames works only under multitouch
  protocol A, where every frame arrives; under protocol B or single touch the input core drops a value that hasn't
  changed, so a still finger sends no frames, and a contact must be timed instead (DS-0's touch step judges one by the
  DS+'s event times, 20 ms; DS-0's second review, a desk check, 30 Nov 2026).
  DS-0's six taps had no contact under 20 ms (C24): too few to rule the ghosts out (DS-0, 30 Nov 2026).
- **I14** [confirmed] Touch needs `tpctrl` at 0: "# 0 turns the touch panel on. echo 0 >
  /sys/class/anbernic_misc/tpctrl" ([9] `DSlot.sh`); rgds-terminal writes it too ([8] `Terminal.sh:15-16`). Why,
  [likely]: the menu writes 1 when it starts an app, and "`tpctrl != 0` causes the kernel driver to silently drop
  all touch interrupts" ([11] README §3.2 quirk 5, from disassembly of the V1.0 image).
  DS-0: `/mnt/vendor/subscreen/launch.sh` writes 1 (`#disable tp input`) as an app starts, and the touch step's taps
  came with 0 (C13, C24; DS-0, 30 Nov 2026).

### 3.3 The launcher's keys, and quitting

- **I15** [confirmed] Whether a stock helper handles volume, brightness and power while an app runs. DSlot says of
  `/mnt/vendor/bin/portsCtrl.dge`: it "answers the volume, brightness and power keys. It only stays up while the
  "an app is running" flag is set. The stock menu sets that flag when it launches something" ([9] `DSlot.sh:14-25`).
  Against it: the youngelf SDK says `dmenu.bin` "exits, so `dmenu.bin` is no longer running to poll the physical
  Volume buttons" and handles them itself ([11] README §3.2 quirk 4), and the Sonic port handles the volume keys
  itself ([12] README). The safe course either way: meshflash binds none of those keys.
  DS-0: no stock helper is there while an Apps program runs. The menu has exited, `portsCtrl.dge` doesn't run, and
  only Weston has input devices open, not the gamepad that carries the volume keys (C15, C19; DS-0, 30 Nov 2026).
- **I16** [confirmed] The manual lists "RG Button + Volume +/- | Adjust upper screen brightness" and "L3 Button +
  Volume +/- | Adjust lower screen brightness", under RetroArch's shortcuts, and its Q&A suggests them "once the
  system should be loaded" ([15] "RetroArch Shortcuts", "Questions & Answers"). meshflash should leave these chords
  alone.
- **I17** [confirmed] "RG Button + START | Force quit" and "Return Button | One-key exit" are RetroArch's ([15]).
  Whether either reaches or kills an Apps program was [UNVERIFIED] until DS-0.
  DS-0: neither ends an Apps program or sends it TERM or HUP; INT is unknown (C16; DS-0, 30 Nov 2026).
- **I18** [confirmed] Stock-menu apps provide their own quit: rgds-terminal on Select + Start, `exit` or Exit tapped
  twice ([8] README "Using it"); the Sonic port on Select + Start held about a second ([12] README "Controls"); DSlot
  on Select + Start or Menu ([9] README). The process ending brings the menu back ([9] README). There is no
  launcher-level hold-to-quit like the Cardputer's Esc hold.
- **I19** [confirmed] Closing the lid sleeps the device: Anbernic's "sleep mode when the cover is closed" ([13]);
  "Closing and reopening the lid will resume function in about 3 seconds" ([20]); "メニューでもゲーム中でも" (in the menu and
  during games) ([18] "発熱・バッテリー・スリープ", firmware version not stated). What does it, and whether it happens while an
  Apps program runs, was [UNVERIFIED] until DS-0 (portsCtrl.dge, I15, would be the likely one). That the lid's sleep
  is a deep suspend was [UNVERIFIED] until DS-0: nibOS's "Deep suspend works on the stock boot chain" came from
  `rtcwake` in its probe ([5]; [6] `probe.sh` §7). DS-0: while an Apps program runs (the menu exited), closing the lid
  for 10 s does not sleep the DS+ (C20). At the menu a sleep is a deep suspend (`PM: suspend entry (deep)`, C39;
  `mem_sleep` defaults to deep, C36). The vendor scripts that write `mem` are `pwr_new.sh`, `pwr_old.sh` and
  `suspend_resume.sh`, and no program names `/sys/power/state` (C36), so the menu probably runs one of them (DS-0, 30
  Nov 2026).
- **I20** [confirmed] rgds-terminal ignores the kernel's key repeats (value 2) and makes its own for B, the D-pad,
  L1 and R1: 450 ms, then every 50 ms ([8] `main.c`, `REPEAT_DELAY_MS`, `on_button`; `device.c:75`). The kernel
  repeats only EV_KEY, so a hat D-pad never repeats by itself (Linux input core, any device).
- **I21** [likely] The Sonic port's launcher traps TERM and HUP and starts a `setsid` watcher that restores
  brightness and volume if the game dies ([12] `SonicMania_PLUS.sh`, `rgds_cleanup`, `screen-guard.sh`). That hints
  an app can be killed from outside; nothing documents it.
  DS-0: nothing signalled the probe through C16's presses (DS-0, 30 Nov 2026).
- **I22** [UNVERIFIED] Whether Settings, then Buttons Custom ([15]) changes the evdev codes an app sees, or only the
  launcher's and emulators' mapping.
- **I23** [likely] Other firmware names the same controls differently: under nibOS `gpio-keys-control`,
  `adc-joystick`, `gpio-keys-volume`, `adc-keys-back`, `gpio-keys-hall` (a real SW_LID) and "Goodix Capacitive
  TouchScreen" ([7] `input.md` "What the kernel sees"); under ROCKNIX `retrogame_joypad` ([21]). Device names and
  codes belong in a per-firmware table.
- **I24** [confirmed] A USB keyboard enumerated on the host-only port under stock ([5] "Measured on the stock OS").
  It shares the one host port with the LoRa board, so both at once need a hub.

---

## 4. Launching and files

### 4.1 Adding an app to the stock menu

- **L1** [confirmed] The Apps list shows each `*.sh` in `Roms/APPS` on TF1 (`/mnt/mmc/Roms/APPS`) and TF2
  (`/mnt/sdcard/Roms/APPS`), with `Roms/APPS/Imgs/<same name>.png` as its icon ([9] `docs/apps.md:3-5,40-41`; [8]
  README "Installation", "only TF1 has been tested"; [12] README, installed on TF2; [16] p=47667, Anbernic's own
  updater on TF2). A third-party app installs as three things: the script, a payload folder and the icon ([8]
  README: `Roms/APPS/Terminal.sh`, `Roms/APPS/Imgs/Terminal.png`, `Roms/APPS/terminal/dsterm`).
  DS-0: TF1's Apps lists five stock scripts, with 240×180 icons (C28; DS-0, 30 Nov 2026).
- **L2** [confirmed] The entry's name is the file name without `.sh`, underscores kept: `dsboot_install.sh` shows
  as "dsboot_install" ([10] README, install step 4), `Terminal.sh` as "Terminal" ([8]). No metadata file is used by
  any published app.
- **L3** [confirmed] How the menu runs the script (through its `#!` line, or `sh`/`bash` explicitly). Every
  published DS+ app script starts with `#!/bin/bash`. What each way asks of the launch script: run with `sh`, it must
  be plain sh (or re-exec itself under bash); sourced, it may use bash but must not `exit` or `exec`, which would end
  the menu's own shell; fed on stdin or with `-c`, it has no path of its own, so it can't find its folder from `$0`.
  DS-0's probe records which (C15; DS-0's second review, a desk check, 30 Nov 2026).
  DS-0: through its `#!` line: the probe ran under bash 5.2.15 with its own path as `$0`, started by `sh /tmp/.next`,
  whose second line is the script's quoted path (C15; DS-0, 30 Nov 2026).
- **L4** [confirmed] How an app starts, from static reverse engineering of the V1.0 image: `dmenu.bin` writes two lines
  to `/tmp/.next`, `/mnt/vendor/subscreen/launch.sh apk apps 0 &` and the script's path, then exits;
  `/mnt/vendor/ctrl/dmenu_ln` runs them; `launch.sh` sets `runapp` to 1 and starts `subscreen.dge` ([11] README §3.2
  quirks 1 and 4). On the original RG35XX, `dmenu_ln` "is just a shell script that will start
  /mnt/vendor/bin/dmenu.bin" ([36]), consistent with a loop that runs the app and then the menu again.
  DS-0, on the owner's DS+: the menu is `muos2.bin` (D1); `/tmp/.next` holds `/mnt/vendor/subscreen/launch.sh apk apps
  0 &` and the script's quoted path; the app's ancestors are `sh /tmp/.next`, `dmenu_ln` and `loadapp.sh`, the menu
  has exited by then, and `launch.sh` writes 1 to `tpctrl` and `runapp` and starts `subscreen.dge` (C13, C15;
  corrected: DS-0, 30 Nov 2026).
- **L5** [confirmed] Apps run as root. `dsboot_install`, chosen in Apps on V1.0, replaces `/etc/init.d/rcS` and
  `/etc/fstab` and reboots ([10] `dsboot_install.sh:2-4,113-116`); stock-menu apps write `/sys/class/anbernic_misc/*`
  with no sudo ([8], [9]); rgds-terminal's shell starts in `/root` ([8] README "Good to know"). No published `id`
  output.
  DS-0: `uid=0(root) gid=0(root) groups=0(root)` (C15; DS-0, 30 Nov 2026).
- **L6** [confirmed] HOME under the launcher. busybox init does not set HOME
  (`//putenv((char *) "HOME=/");`, [32] `init.c`), so children get the kernel's `HOME=/` unless a stock script sets
  it. rgds-terminal falls back to `/root` only when HOME is unset or empty ([8] `main.c`, `spawn_shell`), yet its
  README says the shell starts in `/root`: a hint that the menu passes `HOME=/root` or no HOME, not `/`.
  DS-0: `HOME=/`, in the working folder `/` (C15; DS-0, 30 Nov 2026).
- **L7** [confirmed] (Go source, any Linux) `os.UserConfigDir` is `$XDG_CONFIG_HOME`, else `$HOME/.config`, and
  fails with "neither $XDG_CONFIG_HOME nor $HOME are defined"; `UserCacheDir` is the same with `.cache` ([31]
  `src/os/file.go`). meshflash's `store.OpenApp` and `catalog.DefaultCacheDir` use them ([38]
  `internal/store/store.go:44-59`, `internal/catalog/client.go:95-101`). With `HOME=/` its folders would be
  `/.config/meshflash` and `/.cache/meshflash`; over SSH, as root, `/root/.config/meshflash`. The two could differ.
  DS-0 settles it: `/.config/meshflash` from Apps, `/root/.config/meshflash` over SSH, so the launch script must set
  the folders (C15, C26; DS-0, 30 Nov 2026).
- **L8** [confirmed] Output: DS+ apps send stdout and stderr to their own log ([8] `Terminal.sh:18`; [9] `DSlot.sh`;
  [12]). On Anbernic's H700 stock OS (RG35XX Plus and others), Grout's author says "The stock launcher runs apps with
  stdout and stderr sent to /dev/null" ([34] `Grout.sh:3-4`). Whether the DS+ does was unknown until DS-0. DS-0: so
  does the DS+: stdin, stdout and stderr are `/dev/null` (`dmenu_ln` runs `sh /tmp/.next > /dev/null 2>&1`) (C13, C15;
  DS-0, 30 Nov 2026).
- **L9** [confirmed] cbepx-me's toolkit for the RK3568 RG DS and DS+ stock OS warns: "Do not place the program in
  `/mnt/mmc/Roms/APPS`. Use PORTS or the recommended path." It gives no reason ([33] "Installation"). It also
  "Auto-detects `rgdsplus`, `rgds` profiles" by a board ID ([33] "Features"), so something on stock tells the two
  models apart.
  Its board ID is the first line of `/mnt/vendor/oem/board.ini`, `RGdsplus` on the owner's DS+ (C1, C3; DS-0, 30 Nov
  2026).
- **L10** [likely] A stock Ports menu reads `/mnt/mmc/Ports`, and PortMaster lives on `/mnt/ports` (ext4) ([25]
  intro, RG DS; [1] partition table, DS+). Whether the DS+'s Ports menu lists flat `*.sh` files or
  `Ports/<App>/launch.sh` is unknown: [25] uses the first, [11] the second.
- **L11** [confirmed] Icons: rgds-terminal's and the youngelf SDK's are 240×180 RGBA PNGs; the Sonic port ships
  512×512 (a palette PNG) ([8] `app/Imgs/Terminal.png` header; [11] README "assets/icon.png # 240x180 RGBA"; [12]).
  The menu takes all of them; the size it shows is not published.
  DS-0: the stock Apps icons are all 240×180 RGBA (C28; DS-0, 30 Nov 2026).
- **L12** [confirmed] Start at power-on: on V1.0 the stock boot runs `update/update.sh` from a card through
  `/mnt/mod/ctrl/autostart` ([9] README "Start at power-on"). meshflash does not need it.
  DS-0: `loadapp.sh` runs `/mnt/mod/ctrl/autostart`, if it exists, before the menu (C13; DS-0, 30 Nov 2026).

### 4.2 Mounts and where files can live

- **L13** [confirmed] The TF1 card's partitions, read on a running 16 GB unit: p6 `rootfs` ext4 `/` (5 GB, 811 MB
  used), p7 `ports` ext4 `/mnt/ports` (512 MB), p8 `vendor` ext4 `/mnt/vendor` (1 GB, the launcher), p9 `oem` ext4
  `/oem` (3 GB), p10 `userdata` ext4 `/userdata` (1 GB), p11 `ROMS` vfat `/mnt/mmc` (3.3 GB) ([1] "GPT layout of
  the card"). Two other sources number them differently (the youngelf SDK; nibOS's "stock root (partition 8)",
  [5]); the measured table is the best source.
  DS-0: the same layout (C25; DS-0, 30 Nov 2026).
- **L14** [confirmed] On a PC the TF1 card shows "as a drive called ROMS" (the vfat `/mnt/mmc`); TF2 is
  `/mnt/sdcard`, "usually exFAT, which the DS+ reads much more slowly" ([9] README, install step 2); a FAT32 card in
  TF2 gets its folders made on first boot ([37]; [15]).
  DS-0: TF2 is mounted as `fuseblk` (C25; DS-0, 30 Nov 2026).
- **L15** [confirmed] The root filesystem is read-write (`rw rootwait` on the command line, [1] "Boot"), and the
  stock fstab names the four system partitions by PARTLABEL ([10] `dsboot_install.sh:10-12`).
- **L16** [confirmed] Programs run from the cards, so they are not mounted `noexec`: dsterm from TF1's vfat ([8]
  `Terminal.sh:18`), the Sonic binary from TF2 after `chmod +x` ([12]). The mount options are not published.
  DS-0: neither `/mnt/mmc` nor `/mnt/sdcard` is `noexec`, and the probe ran from TF1 (C15, C25; DS-0, 30 Nov 2026).
- **L17** [confirmed] On a vfat or exFAT mount, a `chmod` the mount can't represent is dropped and reports success
  ("We don't return -EPERM here. Yes, strange, but this is too old behavior.", [30] v6.1 `fs/fat/file.c`
  `fat_setattr`; `fs/exfat/file.c` `exfat_setattr`). So meshflash's 0600 and 0700 would not hold on a card, and FAT
  has no journal for its write-then-rename. Mainline v6.1; the BSP's exFAT driver is not checked.
  DS-0: `/mnt/mmc` is mounted with `fmask=0000,dmask=0000`, so every file there reads 0777 (the probe read
  `-rwxrwxrwx`) (C25; DS-0, 30 Nov 2026).
- **L18** [confirmed] Stock-menu apps keep their settings beside themselves on the card: DSlot "beside the binary,
  on the card" ([9] `architecture.md` "Platforms"); rgds-terminal in `Roms/APPS/terminal/settings.conf` ([8] README
  "Good to know").

### 4.3 Tools, SSH, network and TLS

- **L19** [confirmed] Python 3.11 is on stock ([1] "Kernel and userland"). PySDL2 and SDL2_ttf are [likely]: the
  nibOS probe's progress screen uses them and its results were read on stock ([6] `progress.py:2-9`).
  DS-0: Python 3.11.8 (C1; DS-0, 30 Nov 2026).
- **L20** [confirmed] The probe used `evtest`, `stdbuf`, `timeout`, `i2cget`, `lsusb` and `rtcwake` on stock ([6]
  `probe.sh:86` and §6-7); some are guarded by a `have` check, but the published results imply they ran.
  `/usr/bin/mount` (util-linux) is in the boot read-ahead list ([10] `hot-files.txt:87`).
  DS-0: `evtest`, `stdbuf`, `timeout`, `i2cget`, `lsusb` (BusyBox) and `rtcwake` are there; `curl` is not (C27; DS-0,
  30 Nov 2026).
- **L21** [confirmed] SSH: "`root` / `root`, OpenSSH `sshd` started by `/etc/init.d/S50sshd`" ([1] "Access").
  `PermitRootLogin yes` and the password read from the V1.0 image's `/etc/shadow` are [likely] ([11] README
  "Method B"), as is Avahi with the name `anbernic.local` (the same source only). Whether a Settings switch turns
  SSH on or off is [UNVERIFIED] (rgds-terminal says "If SSH is enabled on the device", [8]).
  DS-0: `PermitRootLogin yes`, the rest at OpenSSH's defaults, and avahi-daemon runs (C26; DS-0, 30 Nov 2026).
- **L22** [confirmed] Wi-Fi is NetworkManager with wpa_supplicant, and `nmcli` works ([1] "Kernel and userland").
  [likely]: the vendor launch script switches Wi-Fi and Bluetooth off before the menu switches them on per the
  user's settings ([10] `radios-wait:2-5`), and a time-sync service starts at boot ([10] README).
  DS-0: `loadapp.sh` runs `nmcli networking off` and `bluetoothctl power off` before the menu, and `chronyd` keeps the
  time (C13, C30; DS-0, 30 Nov 2026).
- **L23** [confirmed] Whether a CA certificate bundle exists. The HTTPS libraries are there
  (`/usr/lib/libcurl.so.4.8.0`, `libssl.so.3`, `libcrypto.so.3`, `libgnutls.so.30`, [10] `hot-files.txt:5,33,36`),
  and DSlot calls `curl` on https URLs without `-k` ([9] `details.rs`), but no source lists the file.
  DS-0: `/etc/ssl/certs/ca-certificates.crt` holds 140 certificates (208 kB), and `/etc/ssl/certs` has 281 entries;
  there is no `curl` program (C27, C29; DS-0, 30 Nov 2026).
- **L24** [confirmed] (Go source, any Linux) Go's `crypto/x509` reads the first of `/etc/ssl/certs/
  ca-certificates.crt`, `/etc/pki/tls/certs/ca-bundle.crt`, `/etc/ssl/ca-bundle.pem`, `/etc/pki/tls/cacert.pem`,
  `/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem` and `/etc/ssl/cert.pem`, then the folders `/etc/ssl/certs` and
  `/etc/pki/tls/certs`; `SSL_CERT_FILE` and `SSL_CERT_DIR` override them ([31] `root_linux.go`, `root_unix.go`).
- **L25** [likely] A Go program with TLS already runs from `Roms/APPS` on Anbernic's H700 stock OS (Grout), whose
  docs say to set the date and time and join Wi-Fi so NTP keeps the clock right ([34] install-anbernic). That is
  another Anbernic platform, not the DS+.
- **L26** [confirmed] The firmware version is in `/mnt/vendor/oem/version.ini` ([10] `dsboot_install.sh:103`; [9]
  `DSlot.sh`). A 2024 blog post reports the same file on the RG35XX H's stock OS ([UNVERIFIED], not re-read here),
  and the RG DS runs the same software (H15), so it alone cannot be trusted to name the model.
  DS-0: dated 20260915 (C1; DS-0, 30 Nov 2026).

### 4.4 The Cardputer's install, for comparison

`make deploy` copies `dist/meshflash` over key-only SSH (BatchMode) to `~/.local/bin` under a temporary name and
renames it; `make install-desktop` uses sudo to put `meshflash.desktop` (`Exec=@BIN@ --screen`) and a 100×100 icon
in APPLaunch's root-owned folders ([38] `Makefile:54-70`, `packaging/meshflash.desktop.in`). None of it carries
over: the DS+ has no `.desktop` launcher, no sudo and no user `void`.

---

## 5. USB, kernel and power

### 5.1 The ports

- **U1** [confirmed] "The second port is host-only (EHCI/OHCI at `fd840000`); a USB keyboard enumerated" ([5]
  "Measured on the stock OS"). A bus-powered keyboard enumerating means the port gives VBUS. In the RG DS's stock
  tree that pair is EHCI `usb@fd800000` and OHCI `usb@fd840000` ([24] `boot_fdt.dts`).
  DS-0: a Wio Tracker L1 on the port marked OTG enumerated under `fd840000.usb` (C31; DS-0, 30 Nov 2026).
- **U2** [confirmed] The DWC3 controller `fcc00000.usb` works as a USB gadget on the stock kernel (configfs ACM,
  giving `ttyGS0`, and FunctionFS), "already in device mode" ([3] "Gadget"). That it is the charging port was [likely]
  until DS-0: nibOS says the charging port "is the port a computer would see" ([7] `using.md`); Omarchy calls it "the
  OTG USB-C port" ([1] "Access"), which clashes with the case labels (U3) and probably names the controller. DS-0: the
  charger in DC/USB brings `ac` and `usb` online, a board there gets no port, and there is no `usb_role` class; the
  stock tree says `dr_mode = "otg"` for `usb@fcc00000` (C31, C32, C39; DS-0, 30 Nov 2026).
- **U3** [confirmed] The case labels are "DC/USB" (charging and data) and "OTG" ([18] "本体外観": "DC/USB表記の充電・
  データ用とOTG用に分かれ", a sample unit; [19] "1 for OTG and the other for charging"). nibOS (mainline) puts
  keyboards "in the other, host-only USB-C port (with a USB-C adapter or cable)" and says "The port marked **OTG** is
  not for" connecting to a computer ([7] `using.md`). So the port marked OTG is the host-only one, where a LoRa
  board goes, and a plain USB-C cable probably works there.
  DS-0: so it is, and a plain USB-C to USB-C cable works there (C31, C33; DS-0, 30 Nov 2026).
- **U4** [confirmed] Whether the charging port can act as a host on stock. The mainline-style trees set its DWC3 to
  `dr_mode = "peripheral"` ([7] DS+ `.dts`; [22]; [23] 066676: "1 USB 2.0 port in host mode, 1 USB 2.0 port in
  peripheral mode"), but the RG DS stock tree declares it `otg` with an extcon, and the BSP's `rk817_charger.c`
  switches `otg_switch` on from that extcon ([24]; [26]). Nobody had tested it before DS-0. It changes only what Help
  says. DS-0: it doesn't: a board on DC/USB with a USB-C to USB-C cable got no port in 60 s, though the stock tree
  says `otg` (C32; DS-0, 30 Nov 2026).
- **U5** [UNVERIFIED] The host port's VBUS source and current limit. No regulator in the RG DS stock tree is tied to
  it ([24]). If it is the RK817's boost converter, the limit is 1.5 to 2.1 A (the datasheet gives both, [28]
  §4.3.4 and the DC table); on the Miyoo Flip (RK3566 with RK817) the host port has its own GPIO-switched supply
  ([29] "USB"). Whether VBUS stays up through a deep sleep is unknown.
  [likely] DS-0: with no board, `vcc5v0_otg` is on at 5 V and the RK817's boost (`otg_switch`) off (C37), so the host
  port is probably fed by `vcc5v0_otg`; its limit is still unknown. Through a deep sleep the board disconnected and
  came back on resume (C39, U22) (DS-0, 30 Nov 2026).
- **U6** [confirmed] Whether plugging a charger in or out disturbs the host port's VBUS. The RK817 rule that the
  OTG switch is "forbidden" while USB input is present ([28] §4.3.4) is about the charging port's own pin, not the
  host port.
  DS-0: plugging the charger into DC/USB and out again left the board's port up (C39); a deep sleep a second after the
  unplug dropped it (U22) (DS-0, 30 Nov 2026).
- **U7** [likely] The RG DS stock tree also enables a second host pair, EHCI `fd880000` and OHCI `fd8c0000` ([24]).
  On the DS+ only the probe's "fd840000" is known.
- **U8** [confirmed] The owner's boards are full speed, so on the host port they attach to the OHCI companion. The RG
  DS stock tree gives that OHCI the PHY's `utmi` clock ([24] `usb@fd840000`), which mainline added in 2026 because
  "the system may freeze when registers are accessed, i.e. during suspend in ohci_suspend()" ([23] 072461); on the
  Miyoo Flip, "Leaving usb_host0_ohci disabled then broke full-speed devices on that same port" ([29]). The tty's
  USB path stays the same across a board's resets, which meshflash follows.
  DS-0: the Wio Tracker L1 (nRF52840) attached at full speed to the OHCI, `usb4` (C31; DS-0, 30 Nov 2026).
- **U9** [UNVERIFIED] No report was found, for or against, of the ESP32-S3 USB-Serial-JTAG's DTR/RTS reset or the
  nRF52's 1200-baud touch on Rockchip's EHCI/OHCI. Both are ordinary cdc-acm requests.

### 5.2 The kernel's serial drivers

- **U10** [confirmed] The two Omarchy documents disagree about modules: device.md says "There is no initramfs and no
  `/lib/modules`: every driver is built in" ([1] "Boot"), and omarchy-pocket.md says the Wi-Fi and Bluetooth drivers
  (`RTL8821CS.ko`, `hci_uart.ko`, `rtk_btusb.ko`) "are modules of the stock kernel in the stock rootfs's flat
  `/lib/modules`" ([2] "Network"); `/usr/lib/modules/hci_uart.ko` is in the boot read-ahead list ([10]
  `hot-files.txt:101`). So the stock kernel loads modules, and a serial driver could be one.
  DS-0: those three are the only modules, with no `modules.dep`; every serial driver is built in (C5; DS-0, 30 Nov
  2026).
- **U11** [confirmed] cdc_acm is there. Rockchip's develop-6.1 defconfig has `CONFIG_USB_ACM=y`,
  `CONFIG_USB_SERIAL_CP210X=y`, `CONFIG_USB_SERIAL_FTDI_SIO=y` and `CONFIG_USB_SERIAL_PL2303=y` ([26] defconfig,
  re-read here), and the stock kernel's ACM gadget function works ([3]). But Anbernic changed that config (the stock
  kernel has a CW2015 gauge driver and the RTL8821CS module, neither in the defconfig), so only `/proc/config.gz` on the
  device settles it. The owner's boards (Heltec v4, ESP32-S3 native USB; RAK 4631, Seeed Xiao nRF52, Wio Tracker L1
  Pro, nRF52840) are all CDC-ACM ([38] `SPEC.md` §11; `docs/meshcore-flashing.md` §6).
  DS-0: built in on the DS+ too: `USB_ACM=y`, `CP210X=y`, `FTDI_SIO=y`, `PL2303=y`, and `GENERIC`, `OPTION`,
  `QUALCOMM`, `SIERRAWIRELESS` and others (C4; DS-0, 30 Nov 2026).
- **U12** [confirmed] ch341 (CH340, CH340K: 1a86:7523, 7522). The defconfig leaves it out ([26]); whether Anbernic
  built it was unknown until DS-0. None of the owner's boards needs it. A CH9102 (1a86:55d4) isn't in ch341's table:
  it binds cdc_acm as a ttyACM (`docs/meshcore-flashing.md`), as the owner's boards do (corrected: DS-0's second
  review, a desk check, 30 Nov 2026). DS-0: `CONFIG_USB_SERIAL_CH341` is not set and no module carries it: a CH340 or
  CH340K board gets no port (C4, C5; DS-0, 30 Nov 2026).
- **U13** [confirmed] The stock kernel has no USB network gadget function and no TUN: "`CONFIG_USB_CONFIGFS_RNDIS`,
  `ECM`, `NCM` are unset) and no PPP, SLIP or TUN" ([3] intro).
- **U14** [confirmed] `CONFIG_DEVTMPFS` is set ([1] "Kernel and userland"), so `/dev/ttyACM*` appear without udev.
  That they are owned by root is [likely]; it matters only if apps don't run as root (L5).
  DS-0: `udevd` runs too, and `ttyACM0` appeared at once (C31, C34; DS-0, 30 Nov 2026).
- **U15** [confirmed] (Linux, any device) TIOCEXCL makes further opens fail "with EBUSY, except for a process with
  the CAP_SYS_ADMIN capability" ([30] man7). If everything on the DS+ runs as root, meshflash's exclusive open
  stops nothing else from opening the board's tty; the research already asks for a `/proc/*/fd` scan before the
  1200-baud touch ([38] `docs/meshcore-flashing.md` §5, "DTR drops only on the last close").
  DS-0: no modem manager, brltty or getty runs, and nobody opened the new port in 5 s (C31, C34; DS-0, 30 Nov 2026).

### 5.3 Battery

- **U16** [confirmed] Two batteries are listed: "Battery gauge: `cw2015-battery`; charger: RK817
  (`/sys/class/power_supply/{ac,usb,battery}`)" ([1] "Radios, audio, power"); the probe read a current from each
  ("~0.58 A (rk817) / ~0.89 A (cw2015)", [5]).
  DS-0: both, beside `ac` and `usb` (C35; DS-0, 30 Nov 2026).
- **U17** [confirmed] In the BSP drivers, `battery` (RK817) and `cw2015-battery` are both of type Battery with
  `capacity` and `status`, and `ac` and `usb` are of types Mains and USB ([26] `rk817_battery.c:2674`,
  `rk817_charger.c:432,440`, `cw2015_battery.c:577`).
  DS-0: as listed (C35; DS-0, 30 Nov 2026).
- **U18** [likely] The stock "100%" reads high: "the stock "100%" is the CW2015's voltage guess: it lit "full" while
  the RK817's count said ~70%" ([7] `battery.md`, citing a third-party write-up on patched stock firmware). Which
  supply the stock status bar shows was [UNVERIFIED] until DS-0; which is more accurate on the BSP drivers still is.
  DS-0: the stock status bar shows `cw2015-battery`'s percentage (89%, the RK817 82%), and the RK817 read 7 to 9
  points lower all through DS-0 (C35; DS-0, 30 Nov 2026).
- **U19** [confirmed] meshflash's `findBattery` and `screen.Battery` take the first power supply of type Battery in
  name order ([38] `internal/app/deps.go:121-131`, `internal/screen/battery.go:19-30`), so on the DS+ they would pick
  `battery` (RK817) before `cw2015-battery`, by accident (code fact, given U16 and U17).

### 5.4 Sleep, and holding it off

- **U20** [confirmed] (Linux, any device) `/sys/power/wake_lock` only creates a wakeup source; while one is active,
  "reads from the /sys/power/wakeup_count file block or return false" ([30] `sysfs-power`). It does not stop a plain
  `echo mem > /sys/power/state`, which is what a vendor script would likely write. Whether the file exists on stock
  (`CONFIG_PM_WAKELOCKS`) was [UNVERIFIED] until DS-0. DS-0: `CONFIG_PM_WAKELOCKS` is not set, so the file doesn't
  exist (C4, C36; DS-0, 30 Nov 2026).
- **U21** [likely] On the stock kernel the USB PHY is a wake source: "other sources wake it with the lid shut (the
  USB PHY, the PMIC, the hall line on resume)" ([2] "Power", Omarchy's userland). A board plugged in or reset on the
  host port could wake the device or keep it awake.
- **U22** [confirmed] Under mainline, "The USB host controller hangs suspend (OHCI `fd840000.usb`), even with nothing
  plugged in" ([5] "Known issues", nibOS). On stock, "Deep suspend works on the stock boot chain" ([5]), by
  `rtcwake` (I19). Whether a board on the host port survives a stock sleep was unknown until DS-0.
  DS-0: on stock, no: a deep sleep at the menu reset the root hubs, and a board on the host port disconnected and came
  back on resume as a new USB device (C39; DS-0, 30 Nov 2026).

### 5.5 Telling the device

- **U23** [confirmed] The RG DS's stock device tree names a Rockchip reference board, not Anbernic: `compatible =
  "rockchip,rk3568-deep-lp3-v10", "rockchip,rk3568"; model = "Rockchip RK3568 DEEP LP3 V10 Board"` ([24]
  `boot_fdt.dts:7-8`, re-read here). The DS+'s stock string is not published (nibOS's probe prints it but its report
  leaves it out). "Anbernic RG DS Plus" is ROCKNIX's tree ([21] follow-up: "`/proc/device-tree/model` of `Anbernic
  RG DS Plus`").
  DS-0: the DS+'s stock strings are the same: `Rockchip RK3568 DEEP LP3 V10 Board`, `rockchip,rk3568-deep-lp3-v10`,
  `rockchip,rk3568` (C1; DS-0, 30 Nov 2026).
- **U24** [confirmed] `/sys/class/anbernic_misc` marks an Anbernic BSP kernel, on the RG DS as well as the DS+ ([24]
  `RGDS_DISSECTION.md` §3-4), and `version.ini` exists on other Anbernic stock systems too (L26). Something
  DS+-specific is needed beside them: the two 1024×768 DSI modes (D3), one touch device (I1, H3), `boot_device` 1
  with no `mmcblk0` (H4), or the board ID cbepx-me's toolkit reads (L9).
  DS-0: on the owner's DS+, `board.ini` reads `RGdsplus`, the menu's `dmenu_attr.ini` is 184 bytes, and there are two
  1024×768 DSI connectors (C1, C7; DS-0, 30 Nov 2026).

---

## 6. What meshflash must change

The rule throughout: one source tree and one binary (`GOOS=linux GOARCH=arm64 CGO_ENABLED=0`, as today), choosing
the device's backends at start. The Cardputer's behaviour, goldens and tests stay as they are.

### 6.1 Unchanged

- **`internal/esp`, `internal/nrfdfu`, `internal/nodecli`**: no change. The board sees the same bytes; the DS+ is
  only another Linux host with cdc-acm (U11). Their recordings in `reference/` stay valid.
- **`internal/catalog`**: no change to what it fetches or decodes. Only its TLS roots may need a fallback (6.5), and
  its cache folder comes from the environment the launch script sets (6.4).
- **`internal/serialport`**: the same API and Linux code. One addition, already called for by the research for every
  host: before the 1200-baud touch and before a flash, scan `/proc/*/fd` for another holder of the tty and refuse
  with its name, because TIOCEXCL does not stop root (U15). Say so in its doc comment and in SPEC §6.1.
- **`internal/usbid`**: `Scan` unchanged (the sysfs layout from tty to USB device is the same, U8). `DialoutHint` is
  the Zero's (`sudo usermod -aG dialout void`, [38] `internal/usbid/dialout.go:12`); `DialoutStatus` already answers
  yes for root, so on the DS+ the hint should never show, but it must become per device rather than name `void`.
  Optional, owner's choice 8.5: an `Unbound` helper listing USB devices whose VID:PID is a bridge in `table.go` with
  no driver bound, so the Board screen can say why a CH340 board shows no port (U12).
- **`internal/store`**: unchanged. Its folders follow `XDG_CONFIG_HOME`/`XDG_CACHE_HOME` (L7), which the launch
  script sets.

### 6.2 internal/screen: a second display backend

What the package does today: one `Screen` over `/dev/fb0` (RGB565, 16 bits only, [38] `fb.go:41-43`), the font
`Uni2-Terminus12x6.psf.gz`, one keyboard device (`DefaultKeyboard`, the TCA8418), Esc and Tab holds keyed to codes 1
and 15 (`run.go`, `keys.go:16-37`), the first backlight in `/sys/class/backlight`, gated on drawing to
`DeviceFramebuffer` (`backlight.go:146-162`). For the DS+:

1. **A Wayland transport, `internal/screen/wl` (new).** A hand-written client of the Wayland wire protocol over the
   unix socket `$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY` (default `/var/run/wayland-0`, D4, D5), using only
   `golang.org/x/sys/unix` (`Sendmsg` with `UnixRights` for file descriptors, `MemfdCreate`, `Ftruncate`, `Mmap`).
   The subset: `wl_display` (sync, error, delete_id), `wl_registry`, `wl_compositor` (surfaces), `wl_shm` and
   `wl_shm_pool` (XRGB8888, which every compositor is expected to offer), `wl_buffer` (release), `wl_surface` (attach,
   damage_buffer, frame, commit), `wl_output` (geometry, mode, and `name` from version 4), `xdg_wm_base` (answer
   `ping`, or Weston marks the app unresponsive), `xdg_surface` (configure, ack), `xdg_toplevel`
   (`set_fullscreen(output)`, close). No touch or keyboard through Wayland: input comes from evdev (6.3). About a
   thousand lines with tests; no new module (CLAUDE.md's dependency list), unless the owner picks one (8.7).
2. **Two outputs.** One fullscreen surface per `wl_output`. The **top** one gets the grid `Screen` that runs the
   Bubble Tea model; `tea.WindowSizeMsg` comes from its `Cols`/`Rows`. The **bottom** one gets the on-screen keyboard
   (6.3). Which is which: never by connector name (D7). Take the output order (first = top on stock, D6, D8), check
   the output's `name` against the expected one once the device check has read it, and apply `lcdswap` as
   rgds-terminal does (D9), so the keyboard always lands on the touch panel.
3. **Pixel formats.** `Geometry` gains a format: RGB565 little-endian (2 bytes, the Zero) or XRGB8888 little-endian
   (4 bytes: B, G, R, 0; stride 4096 at 1024 px). The palette is kept per format (today `[18]uint16`, `fb.go:54-61`),
   and `Clear` and `drawRow` write bytes-per-pixel instead of the hard-coded 2 (`fb.go:101,145-151`).
4. **A glyph scale.** An integer scale in `NewScreen` and `drawRow` (each font pixel drawn as a scale×scale block),
   or a larger PSF; the owner picks the size (8.1). At ×3 the top panel is 56×21 cells, centred with 8 and 6 px
   margins (section 2.7).
5. **A flush step.** `Screen` writes through `io.WriterAt`, which a `[]byte` over an mmap'd `wl_shm` pool satisfies.
   Wayland also needs attach, `damage_buffer` for the text rows that changed, and commit after each `Draw`/`Clear`:
   an optional `Flusher` the backend provides. Use two buffers per surface and copy the changed rows forward, so
   meshflash never writes a buffer Weston still holds (`wl_buffer.release`). `run.go` already drops frames it can't
   draw in time (its one-frame channel), so a slow compositor only coalesces frames.
6. **Leaving.** On the Zero, `leave()` blanks `/dev/fb0` so the launcher redraws cleanly (S8). Under Weston, destroy
   the surfaces and close the socket: what was beneath shows again. Keep the "light on before returning" guarantee
   for both panels.
7. **Backlights.** `FindBacklight` must not take the first entry: on stock that is `backlight`, the bottom panel
   (D23, D25). The lock's dark screen saves and restores both `backlight` and `backlight1` (0-255, D24), or uses what
   the owner picks (8.4). The safety gate `onLCD := o.Framebuffer == DeviceFramebuffer` becomes a backend-level
   "drawing on the real device" flag (on the DS+: connected to the real compositor socket on a detected DS+), so a
   test or a PC run can still never touch a real backlight.
8. **The font.** `DefaultFont` becomes per device. The Zero keeps its system Terminus; the DS+ probably has none
   (D27). Ship Terminus with meshflash (OFL 1.1; add it to `THIRD_PARTY_NOTICES`), embedded or beside the binary
   (8.1). `AddStandIns` (✓ and the others) still applies.
9. **Tests and the PC.** A fake compositor on a `unix.Socketpair` that records the requests and plays the events
   (globals, two outputs with names and modes, configure, ping, release), in virtual time. The demo build gains a
   DS+ mode that writes each output into its own regular file (raw XRGB8888, 1024×768) and refuses anything else,
   as `--framebuffer` does today; it never connects to `/var/run/wayland-0`. Goldens of both panels' pixels at the
   chosen scale.

### 6.3 internal/screen: input

1. **A general evdev reader.** `ReadKeyEvents` keeps only EV_KEY (type 1). The DS+ needs type, code and value with
   EV_SYN framing: the D-pad and touch are EV_ABS (I2, I12). The Cardputer's `Keyboard` becomes one translator among
   several.
2. **Finding devices** (new `devices.go`): by `/sys/class/input/eventN/device/name`, never by event number (I1).
   Open only `ANBERNIC-rk3568-keys`, the touch device (`gt9` or `goodix` in its name, I11), `adc-keys` (Return, once
   its code is confirmed, I7) and `rk805 pwrkey`. Never the headset devices.
3. **The gamepad** (new `gamepad.go`): codes 304-315, 312 and the hat become the same `tea.KeyMsg`s a Cardputer key
   sends, as the owner maps them (8.2). The D-pad repeats in software on the existing `afterFunc` clock (it never
   repeats in the kernel, I20): Up and Down only, about 450 ms then every 50 ms, as rgds-terminal does. The button
   that answers `y` never repeats, so `Model.yHeld` and the held-`y` rule keep working. The volume keys (114, 115),
   Menu's and L3's chords with volume (I16) and the stick send nothing.
4. **Holds.** `holds{esc, tab}` are keyed to the Cardputer's codes (`keyEsc`, `keyTab`, [38] `run.go:264-280`).
   Key them to logical actions instead, so a held B (or whatever quits, 8.2) quits after 3 s and the lock's button
   held sends `TabHeld`. `Options.Keyboard` (one path) becomes a list of inputs, each with its translator.
5. **Power and lid** (new `power.go`): `rk805 pwrkey` is read on its own and turned into `LidClosed`, `LidOpened`
   and `PowerKey` messages. **It must never pass through the Cardputer translator**, which maps 110 to
   `tea.KeyInsert` and 111 to `tea.KeyDelete` ([38] `keys.go:36-37,63-65`); `internal/ui/editor.go:114-117` deletes the
   character after the cursor on Delete, so opening the lid in a text box could delete a character.
6. **Touch** (new `touch.go`): ranges from EVIOCGABS (`golang.org/x/sys/unix`); protocol A and B both handled, and
   BTN_TOUCH; one contact followed at a time. A contact counts only after two frames down (I13), and a key acts on
   lift inside the same key, so a ghost can never type `y` or Enter. Mapped onto the bottom panel unrotated, pending
   the corner check (section 7, C24). The contact rule is two frames under protocol A and a time under protocol B and
   single touch (I13).
7. **The on-screen keyboard** (new `osk.go`). Simplest with what exists: draw the bottom panel as a second `Grid`
   with the same font at a larger scale (×4 gives 42×16 cells; a key of 4×3 cells is 96×144 px, wider than
   rgds-terminal's 68 px unit, D28), and hit-test touches by cell. No new drawing code. Every key sends the
   `tea.KeyMsg` the Cardputer key would, so internal/ui sees no difference. What it shows outside a text box, and its
   layout, are the owner's (8.3).
8. **Haptics** (optional, 8.3): an FF_RUMBLE pulse on a key press, uploaded once with EVIOCSFF on the gamepad's fd
   opened read-write (H9).

### 6.4 internal/ui

internal/ui never does I/O, and its layout is a character grid tested at 53×14, 45×10 and 40×10. For the DS+:

- **The grid size.** The top panel's grid is larger (56×21 at ×3). The model already lays out from
  `tea.WindowSizeMsg`; add the chosen size to `sizes` in `driver_test.go:53` and goldens at it, and check every
  screen whose paging or scrolling assumes 10 to 14 rows (Notes, Result, Help, Setup).
- **Device words.** The device-specific text becomes per-device options passed in by internal/app: "for
  CardputerZero" in Help (`frame.go:591`); "Plug a LoRa board into the USB-A port." (`board.go:434`; on the DS+, the
  USB-C port marked OTG, U3); "plug the Zero in" (`confirm.go:329`); the dialout block (`board.go:405`,
  `frame.go:600`); "the Zero's clock" in comments only.
- **Keys in Help and hints.** Help (S19) and the key hints name the DS+'s buttons on the DS+, with Help goldens per
  device. The screens' one-key actions (`u`, `s`, `c`, `r`, `n`, `d`, `w`, `p`, `x`, `f`, Space/`b`, `?`) stay as
  they are; on the DS+ they come from the bottom panel's tap buttons or from buttons, as the owner picks (8.2, 8.3).
- **What the keyboard panel needs to know.** A small interface the model implements without I/O, like
  `screen.Dimmable` today: whether a text box is open (and whether it is a password), and the current screen's
  actions with their labels. internal/screen reads it after each View.
- **The lock.** Its rules stay (`lock.go`); the hold and unlock keys come from the device (8.4).
- **Tests to add**: every gamepad button but the confirming one answers no to a `y` question; lid and power events
  change no text and answer no question; a ghost touch types nothing; the password is never in a golden of the
  bottom panel (its keys light up, the typed text is never drawn there).

### 6.5 internal/app and cmd/meshflash

- **Device detection** ([38] `deps.go:109-119`, `onZero`): becomes a device kind: CardputerZero (model "Raspberry
  Pi Compute Module 0", as now), RG DS Plus, or other. The DS+ is told by `/sys/class/anbernic_misc` plus
  `rockchip,rk3568` in `/proc/device-tree/compatible` plus something DS+-specific (U24): two DSI connectors whose
  first mode is 1024×768 (`/sys/class/drm/card0-DSI-*/modes`), which an RG DS (640×480) can't match. Add the model
  string once the device check has read it. One function, tested on a fake `/sys` and `/proc`.
- **Battery** (`deps.go:73-106`): name the supply per device instead of the first of type Battery (U19): the Zero
  `bq27220-0`, the DS+ the owner's pick (8.5). The DS+ always has a battery, so `seen` starts true there, as on the
  Zero. Fix `screen.PowerSupplies`' comment, which names only `bq27220-0`.
- **Clock**: `clockSynced` (adjtimex) needs no change.
- **Flags**: `--gamepad`, `--touch` and `--power-key` (FIFOs of evdev events, for the demo and tests, beside
  `--keyboard`), and the DS+ demo's per-output files (6.2). Tests feed recorded event bytes in virtual time.
- **Folders**: when the device is the DS+ and `HOME` is empty or `/` with no `XDG_*` set, say so at start rather
  than write to `/.config` (L6, L7). The launch script normally sets them (6.6).
- **TLS** (internal/catalog's client): if the device has no CA bundle (L23), either carry roots
  (`golang.org/x/crypto/x509roots/fallback`, used only when the system has none: a new module) or have the launch
  script set `SSL_CERT_FILE` to a bundle shipped beside the binary (8.7). Report "certificate is not yet valid" as a
  clock problem: the stock time sync needs Wi-Fi (L22).
- **Lid and sleep** (new, small, e.g. `internal/power`, used by internal/flash; no I/O in internal/ui): log
  `LidClosed`/`LidOpened` during a flash or setup in `screen.log`; show "Keep the lid open" on Confirm and Flashing
  on the DS+; after a resume, say the board may have lost power (U5, U22). Holding sleep off is unproven: a wake lock
  probably doesn't stop it (U20), and an EVIOCGRAB of `rk805 pwrkey` would also take the power key. Only if the
  device check shows the sleep comes from a program reading event0, and the owner agrees (8.5).

### 6.6 packaging/ and the Makefile

- **`packaging/rgdsplus/MeshFlash.sh`** (new), the Apps entry, `#!/bin/bash`:
  - `cd` to its own folder; send stdout and stderr to a log beside it (L8);
  - set `XDG_CONFIG_HOME` and `XDG_CACHE_HOME` to the folders the owner picks (8.6), so a menu run and an SSH run
    share them (L7);
  - default `XDG_RUNTIME_DIR` and `WAYLAND_DISPLAY` with `${VAR:-...}` (`/var/run/0-runtime-dir` if it exists,
    else `/var/run`; `wayland-0`), and stop with a message if `[ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]` fails (D4,
    D5);
  - save `tpctrl` and write 0 (I14); if `lcdoff` isn't 0, save it, write 0 and run `/mnt/vendor/bin/bright.dge`
    (D19), as the owner picks (8.3);
  - run `meshflash --screen` in the foreground, with `trap` on TERM and HUP that forwards the signal and still
    restores (I21); then put `tpctrl` (and `lcdoff`, if chosen) back;
  - leave `runapp` and `subscreen.dge` alone unless the device check shows `subscreen.dge` covering the bottom
    window (D21).
- **The icon**: `packaging/make_icon.py` also draws `packaging/rgdsplus/Imgs/MeshFlash.png` at 240×180 (L11), until
  the device check reads the stock icons' size. Shown to the owner before committing (S33).
- **Makefile**: `build-arm64` is unchanged (the same binary). New `deploy-rgds HOST=root@<address>`: copy
  `dist/meshflash` to the payload folder as `meshflash.new` and rename it, copy `MeshFlash.sh` and the icon, `sync`,
  print `--version`; BatchMode needs the owner's key in `/root/.ssh/authorized_keys` first (L21), which is the
  owner's to install. New `package-rgds`: a zip of `Roms/APPS/{MeshFlash.sh,Imgs/MeshFlash.png,meshflash/}` to copy
  onto the ROMS drive from a PC. New `device-check-rgds`: section 7's read-only checks over SSH, like
  `make device-check`. `deploy` and `install-desktop` stay the Cardputer's.
- **`scripts/device/`**: a DS+ check (`check_rgds.py`) that logs in as root and runs section 7 read-only, and the
  Apps probe script (C15) for the owner to copy onto the card.

### 6.7 The docs

- **SPEC.md**: §1 and §2 ("the Zero's USB-A port", `/dev/fb0`, the backlight) per device; §4 and §5 the DS+'s keys
  and the bottom panel; §6.1 the battery rule (it names the Zero's model string), the lid rule and the TIOCEXCL-as-
  root caveat; §8 where the DS+ keeps its files; §9.2 and §9.3 the DS+'s install (no sudo, no dialout); §12 the DS+
  phases (below). Each change gets a line under "Changes to this spec".
- **CLAUDE.md**: the hard rules extend to the DS+: never draw on its panels or connect to its real Weston socket
  unless the owner is watching; tests never write `/sys/class/anbernic_misc` or a real backlight; the launch
  script's writes to `anbernic_misc` happen only on the device.
- **README.md** (installing by card copy and by `make deploy-rgds`, the root/root SSH note, how to quit, how to
  remove: delete the three things), **CHANGELOG.md** (the new device), **THIRD_PARTY_NOTICES** (Terminus, if
  shipped).
- This file stays as the research, like `docs/meshcore-flashing.md`.

### 6.8 Phases for the port

As SPEC §12 does, one at a time, each ending with a report:

1. **DS-0, the device check**: section 7's read-only commands, run by the owner (or a Claude session on the PC, with
   the owner's go), and the owner's answers to section 8. Nothing written to the device but the Apps probe's one
   text file.
2. **DS-1, backends against fakes**: the Wayland client and its fake compositor, the evdev readers, the keyboard
   panel, device detection, the battery and folders; goldens at the DS+ size; `make test` as today.
3. **DS-2, packaging and the PC demo**: the launch script, icon, `deploy-rgds`, `package-rgds`; the demo drawing both
   panels into files.
4. **DS-3, on the device with the owner**: first drawing on the real Weston, then touch, then a board.

---

## 7. What only the device can answer

All run over SSH as root (`ssh root@<address>`) unless marked. "Read-only" means they read files and run programs
that change nothing. Items marked **(writes)** or **(owner present)** change something or need hands on the device,
and run only with the owner there. No item opens a serial port, draws on a panel or connects to Weston, except C9's
optional listing, which connects without drawing.

### 7.1 Identity and firmware

- **C1** The model and compatible strings, the vendor class and the firmware version (U23, U24, L26):

  ```bash
  tr -d '\0' < /proc/device-tree/model; echo; tr '\0' '\n' < /proc/device-tree/compatible
  ls /sys/class/anbernic_misc/; cat /mnt/vendor/oem/version.ini; uname -a
  ```


  **DS-0, 30 Nov 2026:** Model `Rockchip RK3568 DEEP LP3 V10 Board`, compatible `rockchip,rk3568-deep-lp3-v10` and
  `rockchip,rk3568` (U23). `/sys/class/anbernic_misc` holds `boot_device`, `boot_mode`, `brightness`, `card_num`,
  `chrg_dev`, `hallkey`, `lcdoff`, `lcdswap`, `led_test`, `lowpwr_led`, `moto`, `nds_esckey`, `nds_pwrkey`,
  `openbor_volume`, `runapp`, `shutdown_cap`, `shutdown_voltage`, `spk_state`, `tpctrl` and `work_led`. `version.ini`
  is dated 20260915 (L26). Linux 6.1.141 (`#43 SMP Tue Sep 15`) aarch64, Buildroot 2024.02, Python 3.11.8, BusyBox
  1.37.0; MemTotal 976,760 kB (953 MB), CMA 48 MB, no swap (H1, H12). `/mnt/vendor/oem/board.ini` reads `RGdsplus` and
  the menu's `/mnt/data/dmenu/dmenu_attr.ini` is 184 bytes, as C3's toolkit expects of a DS+ (U24). The menu is
  `/mnt/vendor/bin/muos2.bin`, not `dmenu.bin`: `dmenu_ln` runs it because `/mnt/vendor/res2.ini` (an empty file)
  exists (C13). `/mnt/mod`, `/mnt/mmc/anbernic/mod` and `Roms/APPS/mod_set` exist; the owner installed nothing beyond
  Anbernic's image (their answer), so they are the stock image's.

- **C2** No eMMC, and the boot card (H4): `cat /sys/class/anbernic_misc/boot_device; ls /dev/mmcblk*`

  **DS-0, 30 Nov 2026:** `boot_device` reads 1; `mmcblk1` and `mmcblk2`, no `mmcblk0` (H4).

- **C3** What cbepx-me's toolkit reads as the board ID (L9): read its detection code on GitHub (no device command).

  **DS-0, 30 Nov 2026:** A desk check of the toolkit's release 1.1.1 (`RGds+plus_mod_v1.1.1.zip`; the repository holds
  only a README). `Ports/mod/main.py` reads the model from the first line of `/mnt/vendor/oem/board.ini` (`RGds` is 4,
  `RGdsplus` 6, anything else `Unknown`). `dmenu_attr.py` picks its profile from `DMENU_ATTR_PROFILE`, then the size
  of `/mnt/data/dmenu/dmenu_attr.ini` (184 bytes on the DS+, 176 on the RG DS), then `board.ini`, and defaults to
  `rgdsplus` (lines 13-94). It installs from Ports, and its readme still gives no reason for keeping out of
  `Roms/APPS` (L9). C1 now reads both files.

### 7.2 Kernel

- **C4** The serial and display options (U11, U12, D12, D14, U20):

  ```bash
  zcat /proc/config.gz | grep -E '^(# )?CONFIG_(USB_ACM|USB_SERIAL|USB_SERIAL_(CP210X|CH341|FTDI_SIO|PL2303)'\
  '|FB|DRM_FBDEV_EMULATION|FRAMEBUFFER_CONSOLE|DRM_IGNORE_IOTCL_PERMIT|PM_WAKELOCKS|MODULES)[ =]'
  ```


  **DS-0, 30 Nov 2026:** `CONFIG_USB_ACM=y`; `USB_SERIAL=y` with `CP210X`, `FTDI_SIO`, `PL2303`, `GENERIC`, `KEYSPAN`,
  `OPTION`, `OTI6858`, `QUALCOMM`, `SIERRAWIRELESS` and `WWAN` built in; `CH341` not set (U11, U12). `FB` not set and
  `DRM_FBDEV_EMULATION` absent (D12); `DRM_IGNORE_IOTCL_PERMIT=y` (D14); `PM_WAKELOCKS` and `PM_AUTOSLEEP` not set,
  `SUSPEND=y` (U20); `MODULES`, `DEVTMPFS`, `USB_EHCI_HCD`, `USB_OHCI_HCD`, `DEBUG_FS`, `INPUT_EVDEV` and `VT` all
  `y`.

- **C5** The drivers loaded or loadable (U10):

  ```bash
  ls /sys/bus/usb/drivers/ /sys/bus/usb-serial/drivers/ 2>&1
  ls -la /lib/modules /usr/lib/modules 2>&1; lsmod 2>&1
  ```

  **DS-0, 30 Nov 2026:** `/lib/modules` (and `/usr/lib/modules`, the same folder) holds three modules, `RTL8821CS.ko`,
  `hci_uart.ko` and `rtk_btusb.ko`, with no `modules.dep` or `modules.alias`; `RTL8821CS` and `hci_uart` are loaded.
  The USB drivers include `cdc_acm`, `cp210x`, `ftdi_sio`, `pl2303`, `usbserial_generic`, `option`, `qcserial`,
  `sierra` and `keyspan`: every serial driver is built in (U10).

### 7.3 Display

- **C6** Framebuffer and DRM nodes (D11, D12):

  ```bash
  ls -l /dev/dri /dev/fb* /sys/class/graphics/ 2>&1
  for f in name virtual_size bits_per_pixel stride; do echo "$f=$(cat /sys/class/graphics/fb0/$f 2>&1)"; done
  ```


  **DS-0, 30 Nov 2026:** No `/dev/fb*` and an empty `/sys/class/graphics`; `/dev/dri` holds `card0` and `renderD128`
  (D11, D12).

- **C7** The connectors under Weston (D3, U24):

  ```bash
  for c in /sys/class/drm/card0-*; do
    echo "$c $(cat $c/status) $(cat $c/enabled) $(cat $c/dpms) $(head -1 $c/modes)"
  done
  ```


  **DS-0, 30 Nov 2026:** `card0-DSI-1` and `card0-DSI-2` connected, enabled and On, each first mode 1024x768;
  `card0-Writeback-1` connected and disabled, 1920x1080 first (D3).

- **C8** Weston's configuration (D5, D8, D18, D22), then its log (`ls /var/log /tmp/*weston* 2>&1`) for "Output"
  and "associating input device":

  ```bash
  cat /etc/init.d/S49weston /etc/profile.d/*.sh /etc/xdg/weston/weston.ini 2>&1
  ls /etc/xdg/weston/ /var/run/0-runtime-dir 2>&1; ls -l /var/run/wayland-0* 2>&1
  cat /tmp/.weston_drm.conf 2>&1; ps -ef | grep '[w]eston'; weston --version 2>&1
  tr '\0' '\n' < /proc/$(pidof weston)/environ | grep -E 'WESTON|XDG|WAYLAND'
  ```


  **DS-0, 30 Nov 2026:** Weston 14.0.2 (`libweston-14`), pid 777, `/usr/bin/weston --warm-up` as root, holds `card0`
  alone (D1, D2). Its socket is `/var/run/wayland-0` (also seen at `/run/wayland-0`), and there is no
  `/var/run/0-runtime-dir` (D4, D5). Its environment has `XDG_RUNTIME_DIR=/var/run`, `WAYLAND_DISPLAY=wayland-0`,
  `WESTON_OUTPUT_FLOW=horizontal` (set in `/etc/profile.d/weston.sh`, whose `vertical` line is commented out; D8),
  `HOME=/` and `LANG=zh_CN.UTF-8`, and by name `WESTON_DISABLE_ATOMIC`, `WESTON_DRM_CONFIG`, `WESTON_FREEZE_DISPLAY`
  and others. `weston.ini`: `idle-time=0`, `locking=false`, `panel-position=none`, a black background, `[output]`
  sections for DSI-1 and DSI-2 with `scale=1` and no transform or position, `touchscreen_calibrator=true`,
  `vt-switching=false`. No `/tmp/.weston_drm.conf`. Its log enables DSI-1, then DSI-2, and associates event4, event6,
  event0, event1 (the touch panel) and event2 with DSI-1, its first output (D18).

- **C9** Which globals Weston offers (xdg_wm_base and wl_output versions, wl_shm formats), and each output's name,
  position and mode: `ls /usr/bin/weston-info /usr/bin/wayland-info 2>&1`, and run one if present with
  `XDG_RUNTIME_DIR=/var/run WAYLAND_DISPLAY=wayland-0`. If neither exists, meshflash's Wayland client gets a
  `--wayland-info` mode in DS-1 that lists them without drawing (owner present: it connects to the real Weston).

  **DS-0, 30 Nov 2026:** (`STEP=weston`, the owner watching both screens; nothing changed on them)
  `/usr/bin/wayland-info` lists `wl_compositor` v5, `wl_subcompositor` v1, `wp_viewporter` v1,
  `zxdg_output_manager_v1` v2, `wp_presentation` v1, `wl_shm` v2, `zwp_linux_dmabuf_v1` v3, `wl_seat` v7, two
  `wl_output` v3, `zwp_input_panel_v1` v1, `zwp_input_method_v1` v1, `zwp_text_input_manager_v1` v1, `xdg_wm_base` v5
  and `weston_desktop_shell` v1, among 26 globals (`weston_capture_v1`, `weston_touch_calibration`,
  `mali_buffer_sharing` v5...). `wl_shm` offers XR24 and AR24, RG16 (RGB565) and 17 more. The outputs: DSI-1 at 0,0
  and DSI-2 at 1024,0, named by `xdg_output_v1` (`wl_output` v3 carries no name), each 1024x768 at 60.199 Hz,
  transform normal; Weston gives DSI-1 a physical size of 229×143 mm and DSI-2 119×143 mm (D6, D8, D10).

- **C10** The backlights, their ranges and panels (D23, D24):

  ```bash
  for b in /sys/class/backlight/*; do
    echo "$b $(cat $b/brightness)/$(cat $b/max_brightness) bl_power=$(cat $b/bl_power 2>/dev/null)" \
      "$(readlink -f $b/device/of_node)"
  done
  ```


  **DS-0, 30 Nov 2026:** `backlight` 30/255, the panel of `dsi@fe060000`, and `backlight1` 30/255, of `dsi@fe070000`;
  `bl_power` 0 on both, and no other entry (D23, D24, D25).

- **C11** The vendor switches (D19, D20):

  ```bash
  for f in lcdswap lcdoff tpctrl brightness hallkey runapp boot_device openbor_volume; do
    echo "$f=$(cat /sys/class/anbernic_misc/$f 2>&1)"
  done
  file /mnt/vendor/bin/bright.dge 2>&1
  ```


  **DS-0, 30 Nov 2026:** At the menu: `lcdswap=0 lcdoff=0 tpctrl=0 brightness=514 hallkey=3 runapp=0 boot_device=1
  openbor_volume=0`; with an Apps program running (C15, and Apps' `mod_set` at the first check): `tpctrl=1 runapp=1`.
  `bright.dge` is an aarch64 ELF (D19, D20).

- **C12** (owner present) C11 again after each of Settings' Swap Screens, Single-Screen Display (each screen) and
  each backlight slider, to learn what `lcdswap`, `lcdoff` and `brightness` hold.

  **DS-0, 30 Nov 2026:** (`STEP=settings`) Swap Screens on, then off: none of the switches or backlights changed.
  Single-Screen Display on: `backlight` 30 → 0 and `lcdoff` 0 → 1, the bottom screen dark. With the screens swapped in
  that mode the top went dark instead (`backlight` back to 30, `backlight1` 30 → 0; the owner's note). Single-Screen
  Display off: `backlight1` back to 30, `lcdoff` 1 → 0, and `lcdswap` 0 → 1. The Upper Screen Backlight slider moved
  `backlight1` (lowest 5, highest 140), the Lower one `backlight` (5 to 140); `brightness` stayed 514 throughout (D19,
  D20, D24, H14). Afterwards `lcdswap` read 1 with both screens on, and both backlights 50: the owner's settings, left
  so.

- **C13** The launcher's scripts (L4, D21):

  ```bash
  cat /etc/init.d/S60launch /mnt/vendor/ctrl/loadapp.sh /mnt/vendor/ctrl/dmenu_ln 2>&1
  cat /mnt/vendor/subscreen/launch.sh 2>&1; ls /mnt/vendor/bin/
  ```


  **DS-0, 30 Nov 2026:** `dmenu_ln` runs `$CMD`, the menu, with its output to `/dev/null`: `/mnt/vendor/bin/muos2.bin`
  when `/mnt/vendor/res2.ini` exists, `muos3.bin` for `res3.ini`, else `/mnt/mmc/dmenu.bin` if it exists, else
  `/mnt/vendor/bin/dmenu.bin` (and `vp.dge` or `charg.dge` while `/tmp/vpRun.ini` or `/tmp/chargRun.ini` exists). When
  it exits it runs `sh /tmp/.next > /dev/null 2>&1`. `loadapp.sh` sources `/etc/profile.d/myenv.sh`
  (`WAYLAND_DISPLAY=wayland-0`, `XDG_RUNTIME_DIR=/var/run`, `LANG=zh_CN.UTF-8`), sets `SDL_VIDEO_DOUBLE_BUFFER=1` and
  `SDL_RENDER_VSYNC=1`, waits for Weston's socket, runs `hwclock --hctosys -l` (the RTC keeps local time), `nmcli
  networking off`, `bluetoothctl power off` and `/mnt/mod/ctrl/autostart` if present, then loops on `dmenu_ln` until
  `/tmp/stopAPP.ini` exists. `/mnt/vendor/subscreen/launch.sh` writes 1 to `tpctrl` (`#disable tp input`) and to
  `runapp`, then starts `subscreen.dge` unless it runs already (L4, L12, L22, D21, I14).

- **C14** Fonts (D26, D27): `ls /usr/share/consolefonts /usr/share/kbd/consolefonts /usr/share/fonts 2>&1`

  **DS-0, 30 Nov 2026:** No PSF console font in `/usr/share/consolefonts`, `/usr/share/kbd/consolefonts` or
  `/usr/lib/kbd/consolefonts`; `/usr/share/fonts` has 42 files: DejaVu 21, Liberation 12, Source Han Sans CN 7, one in
  `TTF` and one in `truetype` (D26, D27).

### 7.4 Inside an Apps program

- **C15** (writes one file on the card) Copy this as `/mnt/mmc/Roms/APPS/envprobe.sh`, choose "envprobe" in Apps,
  and read `envprobe.txt` beside it (L5, L6, L8, D4, D21, I15, L22). It answers the user, HOME, the environment,
  where output goes, what runs beside an app, which processes hold input and DRM devices, and Wi-Fi:

  ```bash
  #!/bin/bash
  out="$(dirname "$0")/envprobe.txt"
  {
    id; pwd; echo "HOME=[$HOME]"; env | sort
    ls -l /proc/$$/fd; echo "parent: $(tr '\0' ' ' < /proc/$PPID/cmdline)"
    cat /tmp/.next 2>&1
    ps -ef | grep -E 'dmenu|loadapp|subscreen|portsCtrl|weston' | grep -v grep
    for f in lcdswap lcdoff tpctrl runapp; do echo "$f=$(cat /sys/class/anbernic_misc/$f 2>&1)"; done
    for p in /proc/[0-9]*; do
      ls -l $p/fd 2>/dev/null | grep -q -E 'input/event|dri/card' && echo "${p#/proc/} $(tr '\0' ' ' < $p/cmdline)"
    done
    nmcli -t -f STATE general; nmcli radio wifi; ip -4 addr; date -u
  } > "$out" 2>&1
  ```


  **DS-0, 30 Nov 2026:** DS-0's probe (`scripts/device/rgds/meshflash-probe.sh`, installed as
  `Roms/APPS/meshflash-probe.sh` and run from Apps) ran under bash 5.2.15 with
  `$0=/mnt/mmc/Roms/APPS/meshflash-probe.sh`: the menu runs the script through its `#!` line, by its quoted path on
  the second line of `/tmp/.next` (L3). `uid=0(root) gid=0(root) groups=0(root)`, `HOME=/`, the working folder `/`,
  umask 0022 (L5, L6). Its environment: `PATH=/sbin:/usr/sbin:/bin:/usr/bin`, `SHELL=/bin/sh`, `TERM=vt102`,
  `USER=root`, `LANG=zh_CN.UTF-8`, an `LD_LIBRARY_PATH` with `/mnt/ports/libs/...`, `XDG_RUNTIME_DIR=/var/run`,
  `WAYLAND_DISPLAY=wayland-0`, `WAYLAND_DEBUG=0`, `SDL_VIDEO_DOUBLE_BUFFER=1`, `SDL_RENDER_VSYNC=1`, and by name
  `LANGUAGE` and `SHLVL` (D4). stdin, stdout and stderr are `/dev/null` (L8). Its ancestors: `sh /tmp/.next`,
  `/bin/bash /mnt/vendor/ctrl/dmenu_ln`, `/bin/bash /mnt/vendor/ctrl/loadapp.sh`; `/tmp/.next` holds
  `/mnt/vendor/subscreen/launch.sh apk apps 0 &` and the script's path (L4). Beside it: `subscreen.dge apk apps 0`,
  `weston`, `weston-keyboard`, `weston-desktop-shell` and `loadapp.sh`, and no `dmenu.bin` or `portsCtrl` (D21, I15).
  The probe didn't look for `muos2.bin` by name, but only Weston had input or DRM devices open: `card0`, event0,
  event1, event2, event4 and event6, not the gamepad's event5 (I15). The switches: `tpctrl=1 runapp=1 lcdswap=0
  lcdoff=0`. Wi-Fi connected and enabled (L22). It started with INT and QUIT ignored (SigIgn 0x6: a `&` job of a
  non-interactive sh; C16).

- **C16** (owner present; writes a log) Whether anything signals or kills an app (I17, I21): a script like C15 that sets
  `trap 'echo "$(date +%s) TERM" >> "$(dirname "$0")/sig.txt"' TERM` (and the same for HUP and INT) and sleeps; press
  Menu, Menu + Start and Return, and leave it idle past Auto Lock's time. Power is never pressed while the DS+ is awake
  (it sleeps it, and C20 and C38's lid step measures what a sleep does); it is pressed briefly only to wake a DS+ still
  asleep after the lid, as the last resort (the owner's answer, 30 Nov 2026). DS-0's step asks the time Auto Lock is
  set to, as a number and a unit (H13 names the setting, not its choices), and an idle shorter than that, by the PC's
  clock, is "not measured" (the owner's answer, 30 Nov 2026). Through the idle the DS+ is left alone, even with its
  screens dark: waking it then (the lid is itself a sleep) would be measured as Auto Lock's doing, so the step asks the
  DS+ after it and gives the wake words only when no answer comes. A shell can't trap a signal it was started with
  ignored, and a non-interactive sh starts `app &` with INT and QUIT ignored, so a script can miss an INT that meshflash
  would get (Go's signal.Notify takes an ignored signal back): DS-0's probe records which signals it started with
  ignored, and its summary says when INT can't show (DS-0's second review, a desk check, 30 Nov 2026).

  **DS-0, 30 Nov 2026:** (`STEP=signals`, the probe holding, the menu not running) Menu, Return, then Menu with Start:
  after each the probe still ran and had been sent no TERM or HUP; INT can't show, as the probe started with it
  ignored (C15) (I17, I21). Auto Lock was set to its shortest, 1 min (H13); the idle round was skipped, so what Auto
  Lock does to an Apps program is not measured. Power was not pressed.

### 7.5 Input

- **C17** The devices and their capabilities (I1, I20); bit 0x100000 of `ev` is EV_REP, 0x200000 EV_FF:

  ```bash
  cat /proc/bus/input/devices
  for e in /sys/class/input/event*; do
    echo "$e $(cat $e/device/name) ev=$(cat $e/device/capabilities/ev) abs=$(cat $e/device/capabilities/abs)"
  done
  ```


  **DS-0, 30 Nov 2026:** As I1: event0 `rk805 pwrkey` (keys 110, 111, 116), event1 `gt9xx-0` (BTN_TOUCH; ABS_X, ABS_Y
  and the MT slot, touch and width major, position and tracking-ID axes; INPUT_PROP_DIRECT), event2 `headset-keys`
  (164), event3 `rockchip-rk817 Headset` (switches 2 and 4), event4 `adc-keys` (158), event5 `ANBERNIC-rk3568-keys`
  (keys 1, 114, 115, 304-316 and 354; ABS_Z, ABS_RX, ABS_RY, ABS_RZ, ABS_HAT0X, ABS_HAT0Y; force feedback; no EV_REP;
  also `js0`), event6 `dierct-keys-polled` (keys 17, 20, 25, 29-31, 33, 38, 42, 46, 47, 50, 56, 102-106, 108 and 109:
  letters, Ctrl, Shift, Alt, Home, the arrows and Page Up and Down). event6 sent nothing through C19's presses.

- **C18** The stock device tree's key codes (I3, I4, I7), then the same loop for the `adc-keys` and `dierct-keys`
  nodes the first line lists:

  ```bash
  ls /proc/device-tree | grep -i -E 'key|joy|hall'
  for n in /proc/device-tree/gpio-keys-polled/*/; do
    printf '%s %s 0x%s\n' "$(basename $n)" "$(tr -d '\0' < $n/label 2>/dev/null)" \
      "$(od -An -tx1 $n/linux,code | tr -d ' \n')"
  done
  ```


  **DS-0, 30 Nov 2026:** `gpio-keys-polled` gives A 304, B 305, X 307, Y 306, L1 308, R1 309, L2 314, R2 315, L3 313,
  R3 316, Menu 312, Select 310, Start 311, Vol+ 115 and Vol- 114, and the D-pad as the EV_ABS codes 16 and 17.
  `adc-keys` has one key, `vol-up-key`, labelled `home`, code 158, at 1750 mV: no second ADC key (I2, I3, I4, I7).

- **C19** (owner present) Each button once while `timeout 30 evtest /dev/input/eventN` runs on the gamepad, then
  `adc-keys`, then `dierct-keys-polled`: Menu, Return, L3, the second ADC key, the stick in each direction (I3, I4,
  I7, I8).

  **DS-0, 30 Nov 2026:** (`STEP=buttons`, the probe holding, the menu not running) Each press on
  `ANBERNIC-rk3568-keys` (event5) unless named: A 304, B 305, L1 308, R1 309, L2 314, R2 315, Select 310 and Start
  311, as I2; X and Y the owner pressed in each other's place (their correction: X is 307 and Y 306, as I2 and the
  device tree say); L3 313; the D-pad's HAT0Y -1 up and +1 down, HAT0X -1 left and +1 right, as I2; volume up 115 and
  down 114, as I5; Menu 312 and 354 together, as I3; Return 158 on `adc-keys` (event4), as I7; no other button in 15
  s. The stick: left ABS_Z to -4096, right ABS_Z to +4096, up ABS_RX to -4096, down ABS_RX to +3891; pushed up or
  down, ABS_Z also flicked between 0 and up to full; ABS_RY and ABS_RZ never passed a quarter of their range (I8).
  After Menu and Return the probe still held (I17).

- **C20** (owner present) The lid and power keys: `timeout 30 evtest <rk805 pwrkey's event>` while closing and
  opening the lid once (I6).

  **DS-0, 30 Nov 2026:** (`STEP=lid`, the probe holding, the menu not running) Closing the lid sent KEY_INSERT 110, a
  press and a release a second apart, and opening it KEY_DELETE 111 the same way, on `rk805 pwrkey` (I6). The DS+ did
  not sleep: no "PM: suspend entry" in the kernel log, `suspend_stats` success 3 before and after, ssh up throughout
  (its longest silence 2.1 s), the probe still holding (I19).

- **C21** Who reads the power key and the gamepad (I15, I19), once from SSH at the menu (C15 does it inside an app):

  ```bash
  for p in /proc/[0-9]*; do
    ls -l $p/fd 2>/dev/null | grep -q 'input/event' && echo "${p#/proc/} $(tr '\0' ' ' < $p/cmdline)"
  done
  ```


  **DS-0, 30 Nov 2026:** At the menu: `muos2.bin` (the menu) reads event0, event4 and event5, and Weston event0,
  event1, event2, event4 and event6; nobody reads event3 (I10, I15, I19). At the first check, with Apps' `mod_set`
  running in the menu's place, `python3 /mnt/mmc/Roms/APPS/mod_set/main.py` read event5.

- **C22** The SDL mapping, for the record (I9):
  `grep 1900b655 /mnt/vendor/sbin/gamecontrollerdb.txt /mnt/vendor/deep/nnddss/assets/gamecontrollerdb.txt`

  **DS-0, 30 Nov 2026:** `/mnt/vendor/deep/nnddss/assets/gamecontrollerdb.txt` has this entry, and
  `/mnt/vendor/sbin/gamecontrollerdb.txt` the same GUID commented out, with `a:b0,b:b1,x:b3,y:b2,back:b8,guide:b6` and
  the rest as here (I9):

  ```text
  1900b655010000000100000000010000,ANBERNIC-rk3568-keys,platform:Linux,a:b1,b:b0,x:b2,y:b3,back:b6,guide:b13,start:b7,leftstick:b9,rightstick:b12,leftshoulder:b4,rightshoulder:b5,dpup:h0.1,dpleft:h0.8,dpdown:h0.4,dpright:h0.2,leftx:a0,lefty:a1,rightx:a2,righty:a3,lefttrigger:b10,righttrigger:b11,
  ```

- **C23** (owner present) Whether Buttons Custom changes evdev codes (I22): change one mapping, run C19 for that
  button, change it back.

  **DS-0, 30 Nov 2026:** Not run (optional).

- **C24** (owner present; writes `tpctrl` and puts it back) Touch ranges and protocol (I12, I13): the header of
  `timeout 1 evtest <touch event>` (ABS_MT_POSITION_X/Y ranges, ABS_MT_SLOT or not). Then, with `tpctrl` at 0 (save it,
  `echo 0 > /sys/class/anbernic_misc/tpctrl`, put it back after), touch the bottom panel's top-left, top-right and
  bottom-right corners with the stylus, in that order, during
  `timeout 15 evtest <touch event> | grep -E 'POSITION|TRACKING|SLOT|BTN_TOUCH|SYN_MT'`. Expect about (0,0), (1023,0)
  and (1023,767) if unrotated. Repeat with Swap Screens on. Two taps on one diagonal can't tell unrotated from X and Y
  swapped, nor a flip from a quarter turn (DS-0's second review, a desk check, 30 Nov 2026), so DS-0's step takes three,
  in that order (the owner's answer, 30 Nov 2026): the move from top-left to top-right runs along the screen's x and the
  one from top-right to bottom-right along its y, so each shows which raw axis it is and which way it runs. The step
  names which of the eight ways the panel lies (unrotated, X flipped, Y flipped, turned 180 degrees, X and Y swapped,
  swapped across the other diagonal, or a quarter turn either way) and each screen axis's source. A flipped axis runs
  the other way: the screen's coordinate counts down from that raw axis's max (max - raw), an unflipped one up from its
  min (raw - min), each scaled from the raw axis's own range (min..max, EVIOCGABS) to the screen's 1024 or 768. Taps in
  another order along two edges read as another of the eight, as a mirrored order on one panel is the right order on a
  mirrored panel: the four that go down or up an edge first read as a swap or a quarter turn, which the step flags
  against landscape ranges (the panel is 1024x768 landscape, D3); the three that go along the top or bottom edge from
  another corner read as a flip or turned 180 degrees, and only the step's live lines, which name each tap by its
  place in the order, show them.

  **DS-0, 30 Nov 2026:** (`STEP=touch`, the probe holding; `tpctrl` 1, set to 0 for each run and put back, reading 1
  after) EVIOCGABS: ABS_X and ABS_MT_POSITION_X 0..1024, ABS_Y and ABS_MT_POSITION_Y 0..768, ABS_MT_SLOT 0..15, touch
  and width major 0..255, tracking ID 0..255. Protocol B. Two runs of three taps: top-left (45,16) and (33,38),
  top-right (1021,17) and (1022,40), bottom-right (1023,764) and (1023,766): unrotated, screen x from raw x and screen
  y from raw y; no contact under 20 ms (I12, I13). Nothing opened or changed on the screens, with `subscreen.dge`
  running (D21). A first run, stopped before any tap, read no contact. Not repeated with Swap Screens on.

### 7.6 Files, SSH and the network

- **C25** Mounts and filesystems (L13, L14, L16):

  ```bash
  grep -E ' / | /mnt/| /userdata | /oem ' /proc/mounts; df -hT / /mnt/mmc /mnt/sdcard /userdata 2>&1
  ls -l /dev/disk/by-partlabel/ 2>&1; cat /proc/partitions
  ```


  **DS-0, 30 Nov 2026:** `/` ext4 (`/dev/root`, rw, 1.6 GB free of 5.3 GB); `/userdata` ext4 (1.0 of 1.1 GB free);
  `/mnt/vendor`, `/oem` and `/mnt/ports` ext4 (noatime); `/mnt/mmc` vfat (`mmcblk1p11`, 3.0 of 3.4 GB free;
  `fmask=0000,dmask=0000`, no `noexec`); `/mnt/sdcard` fuseblk (TF2, `mmcblk2p1`, 12.6 of 62.2 GB free); `/tmp` and
  `/run` tmpfs (0.5 GB); debugfs on `/sys/kernel/debug`. The partition labels: uboot p1, misc p2, boot p3, recovery
  p4, backup p5, rootfs p6, ports p7, vendor p8, oem p9, userdata p10, ROMS p11 (L13, L14, L16, L17).

- **C26** Home and SSH (L6, L21):

  ```bash
  ls -ld /root /root/.ssh /userdata 2>&1
  grep -E '^(PermitRootLogin|PasswordAuthentication|PubkeyAuthentication)' /etc/ssh/sshd_config
  ls /etc/init.d/; ps -ef | grep -E '[s]shd|[a]vahi'
  ```


  **DS-0, 30 Nov 2026:** Over SSH: uid 0 (root), `HOME=/root` as `/etc/passwd` says; `/root` and `/root/.ssh` are
  `drwx------`, `/root/.config` exists, `/root/.cache` doesn't. `sshd_config` sets `PermitRootLogin yes` and leaves
  the rest at OpenSSH's defaults (commented out). sshd and avahi-daemon (uid 100) run; `/etc/init.d` has
  `S45network-manager`, `S49chronyd`, `S49weston`, `S50avahi-daemon`, `S50sshd`, `S60launch` and `S99-auto-reboot`
  among 27 (L6, L21).

- **C27** The tools (L20): `ls -l /bin/sh /bin/ls /usr/bin/stdbuf /usr/bin/timeout /usr/bin/evtest 2>&1;
  busybox 2>&1 | head -1`

  **DS-0, 30 Nov 2026:** `/bin/sh` is bash; `ls`, `stdbuf` and `timeout` are coreutils; `evtest`, `file`, `i2cget`,
  `rtcwake`, `nmcli` and `strace` are there; `lsusb`, `hwclock`, `fuser`, `wget` and `zcat` are BusyBox 1.37.0; there
  is no `curl` (L20).

- **C28** The icons' size (L11):

  ```bash
  python3 -c "import struct, glob
  for f in glob.glob('/mnt/mmc/Roms/APPS/Imgs/*.png'): print(f, struct.unpack('>II', open(f, 'rb').read(24)[16:24]))"
  ```


  **DS-0, 30 Nov 2026:** TF1's Apps holds five scripts (`Bezel_Custom_Manager`, `Clock`, `Image_Browser`,
  `System_Settings`, `System_Tools`) and seven icons in `Imgs`, every one a 240×180 RGBA PNG; two icons have no script
  beside them (`在线升级与应用商店`, `游戏管理器`). TF2 has no Apps entries (L1, L11).

- **C29** CA certificates and HTTPS (L23, L24); the last line is a HEAD request, which reads and changes nothing:

  ```bash
  ls -l /etc/ssl/certs/ca-certificates.crt /etc/ssl/cert.pem /etc/pki/tls/certs/ca-bundle.crt \
    /etc/ssl/ca-bundle.pem 2>&1
  ls /etc/ssl/certs 2>&1 | wc -l
  curl -sSI https://flasher.meshcore.io/config.json | head -1
  ```


  **DS-0, 30 Nov 2026:** `/etc/ssl/certs/ca-certificates.crt`, 208 kB, 140 certificates: the first file Go reads, so
  Go would have 140 roots, and the 281 entries of `/etc/ssl/certs` add none; no `/etc/pki/tls/certs` (L23, L24). There
  is no `curl` on the device, so no HEAD request was made.

- **C30** The clock (L22): `date -u; hwclock -r 2>&1; ps -ef | grep -i -E '[n]tp|[c]hrony|[t]imesync'`; then
  whether the time survives a cold boot with Wi-Fi off (owner present).

  **DS-0, 30 Nov 2026:** The DS+'s clock matched the T14's to within 2 to 8 s at each of four checks. `chronyd` (pid
  766, uid 101) keeps it; `adjtimex` read synced at two checks and not at the other two, one of them just after a
  wake. The RTC (`rk808-rtc`) keeps local time (`hwclock --hctosys -l` in `loadapp.sh`) (L22, L25). The cold boot was
  not run.

### 7.7 USB

- **C31** (owner present: a board plugged into the port marked OTG, never opened) Which controller and speed (U1,
  U3, U8); expect the tty under `fd840000.usb`:

  ```bash
  ls -l /dev/ttyACM* /dev/ttyUSB* /dev/serial/by-id 2>&1; readlink -f /sys/class/tty/ttyACM0/device
  for d in /sys/bus/usb/devices/*-*; do
    echo "$d $(cat $d/idVendor 2>/dev/null):$(cat $d/idProduct 2>/dev/null) $(cat $d/speed 2>/dev/null)"
  done
  ```


  **DS-0, 30 Nov 2026:** (`STEP=board`) A Seeed Wio Tracker L1 (2886:1667, nRF52840) on the port marked OTG with a
  USB-C to USB-C cable: USB device 4-1, full speed (12 Mb/s) under `fd840000.usb` (`usb4`, the Generic Platform OHCI
  controller), driver `cdc_acm`, `ttyACM0`, the by-id name `usb-Seeed_<serial>-if00`; nobody opened it in 5 s. The
  root hubs: `usb1` and `usb3` EHCI (1d6b:0002), `usb2` and `usb4` OHCI (1d6b:0001); no `usb_role` class; `dr_mode` is
  `otg` for `/usbdrd/usb@fcc00000` and `host` for `/usbhost/usb@fd000000` (U1, U3, U8, U15).

- **C32** (owner present) The same board on the port marked DC/USB, to confirm it does not host (U2, U4): C31
  again, and `cat /sys/class/usb_role/*/role 2>&1; tr -d '\0' < /proc/device-tree/usbdrd/usb@fcc00000/dr_mode`.

  **DS-0, 30 Nov 2026:** The same board and cable on the port marked DC/USB: nothing appeared in 60 s (U2, U4).

- **C33** (owner present) Which cable works: a USB-C to USB-C cable straight to each board, then a USB-C to USB-A
  OTG adapter with the board's own cable (U3).

  **DS-0, 30 Nov 2026:** Only the USB-C to USB-C cable was tried, and it works in OTG (U3).

- **C34** Anything else that would open a new tty (U15):

  ```bash
  ps -ef | grep -i -E '[m]odem|[b]rltty|[g]etty'; ls /usr/sbin/ModemManager 2>&1
  ps -ef | grep -E '[u]devd|[m]dev'
  ```

  **DS-0, 30 Nov 2026:** No serial port before a board; no ModemManager, brltty, getty or other modem tool; `udevd -d`
  runs (at times a second, its worker); no kernel hotplug helper (U14, U15).

### 7.8 Power

- **C35** The batteries (U16-U18), compared with the menu's percentage at the same moment:
  `grep . /sys/class/power_supply/*/type /sys/class/power_supply/*/capacity /sys/class/power_supply/*/status`

  **DS-0, 30 Nov 2026:** (the check, then `STEP=battery` at the menu) `battery` (RK817) and `cw2015-battery` are both
  of type Battery, `ac` (Mains) and `usb` (USB) offline. At the battery step the menu showed 89%: `cw2015-battery` 89%
  (3.98 V), `battery` 82% (3.96 V), both Discharging. Through DS-0, `battery` read 7 to 9 points below
  `cw2015-battery` (91 against 100 at the first check, 81 against 88 at the third) (U16, U17, U18).

- **C36** Sleep (U20, I19):

  ```bash
  cat /sys/power/state /sys/power/mem_sleep /sys/power/autosleep 2>&1; ls /sys/power/
  grep -rl -e /sys/power/state -e 'echo mem' /mnt/vendor /etc/init.d 2>/dev/null
  ```


  **DS-0, 30 Nov 2026:** `/sys/power/state` is `freeze mem` and `mem_sleep` `s2idle [deep]`, so `mem` is a deep
  suspend; no `autosleep` and no `wake_lock`. The vendor scripts that sleep it: `/mnt/vendor/ctrl/pwr_new.sh` and
  `pwr_old.sh` (`echo -n mem > /sys/power/state`) and `suspend_resume.sh` (`echo mem > /sys/power/state`); none of the
  125 vendor programs and libraries names `/sys/power/state` (U20, I19).

- **C37** The host port's regulator (U5): `ls /sys/kernel/debug/regulator 2>&1` (read-only if debugfs is mounted;
  mounting it is a change, so ask first), then `cat /sys/kernel/debug/regulator/regulator_summary`.

  **DS-0, 30 Nov 2026:** debugfs is mounted at `/sys/kernel/debug`. `regulator_summary`, with no board plugged in:
  `vcc5v0_otg` on at 5000 mV (one consumer), `vcc5v0_usb` at 5000 mV (two), and the RK817's `otg_switch` (its boost
  converter) off (U5).

- **C38** (owner present; writes a log) The lid during an app: an Apps script that runs `dmesg -c >/dev/null` (this
  clears the kernel log), sleeps 40 s and saves `dmesg` beside itself; close the lid for 5 s and open it. Look for
  "PM: suspend entry", and whether a board on the host port re-enumerates. A by-id name comes back the same after a
  re-enumeration, so the names before and after can't show one: DS-0's lid step compares each port's USB device
  number and reads the kernel's USB disconnect and new-device lines (DS-0's second review, a desk check, 30 Nov 2026).

  **DS-0, 30 Nov 2026:** (`STEP=lid`, C20) No board was plugged in, so no re-enumeration was watched; the kernel's USB
  lines showed no disconnect and no new device, and its 6 new lines none about sleep (U21, U22). C39's run saw a board
  through a sleep instead.

- **C39** (owner present) With a board on the host port, plug and unplug the charger during `dmesg -w` and look for
  a USB disconnect (U6). With a USB power meter on the port, watch a Heltec v4 during its first advert (U5).

  **DS-0, 30 Nov 2026:** (`STEP=charger`, at the menu) With the Wio Tracker L1 on OTG, the charger in DC/USB for about
  9 s: `ac` and `usb` online 0 → 1 → 0 (the kernel: `charger = USB_DCP_CHARGER`), and the board's port stayed. About a
  second after the unplug the DS+ went into a deep suspend (`PM: suspend entry (deep)`) and resumed. On resume the
  root hubs "lost power or [were] reset" and `usb 4-1: USB disconnect, device number 4`; the board came back as device
  5, `ttyACM0` again. The owner saw nothing go dark. What started the sleep is not known: Auto Lock may still have
  been at its 1 min (C16) (U6, U21, U22). No power meter reading (U5).

- **C40** (owner present; only if 8.5 picks it) Whether sleep can be held off: C38 again while
  `evtest --grab <rk805 pwrkey's event>` holds the power device, and again after `echo meshflash >
  /sys/power/wake_lock` if the file exists (then `echo meshflash > /sys/power/wake_unlock`).

  **DS-0, 30 Nov 2026:** Not run: 8.5.1 is (a).

---

## 8. Choices for the owner

Each choice changes what you see, which buttons you press, what gets saved or what is hard to undo. The recommended
option is first. Your decided answers (stock firmware, an on-screen keyboard on the lower touchscreen, one app for
both devices) are not asked again.

**Answered 29 Nov 2026** (`SPEC.md` §11 has the table). The owner took the recommended option everywhere but 8.2.3,
where it is (b): B held 3 s, or Select + Start, which acts as Ctrl+C (asks first during a flash, quits at once during a
setup, ignored while locked). For 8.6.6 the Claude session on the T14 runs the read-only check, and anything that
writes only on the owner's go. 8.5.1 is (a), so C40 is not run. Four waited for the device check: 8.5.2 (C4), 8.5.3
(C31-C33), 8.5.4 (C35) and 8.7.2 (C29).

**Answered 30 Nov 2026, after DS-0:** 8.5.2 (a); 8.5.3 a fourth option, the port marked OTG with a USB-C to USB-C
cable or a USB-C to USB-A OTG adapter (DS-0 tested the cable alone); 8.5.4 (a), in DS-0 the RK817's reading; 8.7.2
(c), the system's roots only, since the DS+ has 140 where Go looks.

### 8.1 The screens

1. **How meshflash gets the two screens.**
   - (a) **As a window on the stock compositor (Weston)**, the way rgds-terminal, DSlot and the Sonic port do. The menu
     and Weston keep running, touch keeps working, and if meshflash crashes the menu is simply there again (D4, D16).
   - (b) Stop the stock menu and Weston, draw on the panels directly, restart them on exit. Touch is known to stop once
     Weston stops, and a crash leaves no menu until a reboot (D15, D16).
2. **How big the text is on the top screen.**
   - (a) **The same Terminus 6×12 font at three times its size: 56 columns × 21 rows, letters about 3 mm tall**, the
     same blocky look as the Cardputer, with more rows for Notes and Help.
   - (b) Four times: 42×16, letters about 4 mm, closest to the 40×10 and 45×10 layouts meshflash was designed at.
   - (c) A sharper Terminus 12×24 file: 85×32, letters about 2 mm.
   - (d) The firmware's DejaVu TrueType fonts (D26): needs a font renderer meshflash doesn't have.
3. **Where the DS+'s font comes from.**
   - (a) **Built into meshflash** (a few kilobytes, OFL licence listed in THIRD_PARTY_NOTICES): one fewer file to copy,
     and it can't go missing. The Cardputer keeps using its own system font.
   - (b) A Terminus file shipped in meshflash's folder on the card.
   - (c) Only a font already on the device: none of the known ones is a console font (D27).
4. **Screen Swap.**
   - (a) **Follow it so the keyboard is always on the touch screen**: meshflash reads the swap setting, as rgds-terminal
     does (D9), and never puts its text on the touch panel.
   - (b) Ignore it and use Weston's order.

### 8.2 The buttons

1. **The button for each action outside a text box.**
   - (a) **D-pad moves (Up and Down repeat when held); A is Enter; B is Esc (back; on the Board it quits); X is `?`
     (Help); L1 and R1 page (Space and `b`); every one-letter action (`u`, `s`, `c`, `r`, `n`, `d`, `w`, `p`, `x`, `f`)
     is a tap button on the bottom screen.** Buttons by their printed letters (I2). Volume, the stick and Menu's chords
     do nothing in meshflash (I15, I16). One mapping on every screen, so Help reads the same everywhere.
   - (b) The same, but the one-letter actions also on buttons per screen (for example Start = `u` on the Board), which
     needs a different Help for each screen.
   - (c) Only the touch screen; the buttons do nothing but move.
2. **How a write is confirmed** (the `y` on Confirm, Setup, Saved files and the stop question).
   - (a) **The Y button or the on-screen `y` key, one press**: a held Y answers nothing, as a held `y` does on the
     Cardputer, and no other button says yes. The question says `y`, and Y is the button that matches it.
   - (b) Only the on-screen `y` key, so no physical button can ever start a flash.
   - (c) Y held for one second.
3. **Quitting.** The stock menu has no hold-to-quit (I18).
   - (a) **B held 3 seconds quits**, under the same rules as Esc held on the Cardputer; a flash or setup under way is
     stopped the safe way first. One button, no chord, the rule you already know.
   - (b) (a) and also Select + Start, as other DS+ apps quit. A chord departs from S18.
   - (c) Only an on-screen Quit key.
4. **The analog stick.**
   - (a) **Ignored.** Nothing in meshflash needs it, and the D-pad already moves.
   - (b) Moves like the D-pad.
5. **A USB keyboard on the host port** (through a hub, shared with the board, I24).
   - (a) **It works too, with a PC US layout.** Handy for long names; it needs one more key table (`keys.go`'s symbols
     are the Cardputer's).
   - (b) Not supported on the DS+.

### 8.3 The bottom screen and its keyboard

1. **What the bottom screen shows when no text box is open.**
   - (a) **Big tap buttons for the current screen's keys** (the ones Help lists, with their names), plus Enter, Esc and
     `?`; the full keyboard only while a text box is open. Every action stays one tap, with room for large keys.
   - (b) The full keyboard always, with keys that do nothing greyed out.
   - (c) Dark (backlight off) until a text box opens.
2. **The keyboard's layout.**
   - (a) **QWERTY with a number row, and a symbols page behind one key**; Enter, Esc, Tab and Backspace always on screen
     (S21); keys about 96 px wide (four ×4 cells, 6.3). The familiar layout, and ten keys fit across the panel.
   - (b) (a), plus a number pad that opens by itself for number-only rows (frequency, bandwidth, TX power, lat/lon).
   - (c) Alphabetical (ABC) rows.
3. **The password row.**
   - (a) **The keyboard shows no typed text; the top screen shows dots, as on the Cardputer.** The same rule on both
     devices.
   - (b) Also no key lights up when pressed, so nobody watching sees the keys.
4. **A buzz on each key press** (the rumble motor, H9).
   - (a) **A short buzz on each touch key**, as rgds-terminal does, because glass gives no feel.
   - (b) No buzz.
5. **If a screen is off (single-screen mode) when meshflash starts.**
   - (a) **Turn it on for the run and leave it on**, and put the touch setting back on exit, as rgds-terminal does
     (D19).
   - (b) Turn it on, and put it back off on exit, as the youngelf template does.
   - (c) Refuse to start and say why.

### 8.4 The screen lock

1. **How it locks.**
   - (a) **Select held 3 seconds**, under the same rules as Tab held on the Cardputer; to unlock, any button wakes it,
     then Select, then A. The Cardputer's rules, on a button that does nothing else in meshflash.
   - (b) No lock on the DS+: the lid is the cover (but closing it may sleep the device mid-flash, 8.5).
2. **What its dark screen does.**
   - (a) **Both backlights off, each brightness put back on unlock.** As on the Cardputer, and it saves the most
     battery.
   - (b) Only the top screen dark; the bottom shows the unlock steps.
   - (c) The stock single-screen switch for the bottom panel and the backlight for the top.

### 8.5 Safety

1. **The lid closed during a flash or setup.**
   - (a) **"Keep the lid open" on Confirm and Flashing, the lid logged in `screen.log`, and after a wake a message that
     the board may have lost power and how to recover it.** Holding sleep off is unproven (U20) and would also take the
     power key, so not attempted.
   - (b) (a), plus holding sleep off while writing, if the device check (C40) finds a way that works.
   - (c) Leave the stock behaviour and say nothing.
2. **A board with a USB chip this firmware has no driver for** (a CH340, if C4 shows no ch341; a CH9102 uses
   cdc_acm, as your boards do; none of your boards has a CH340).
   - (a) **The Board screen says it is plugged in but this firmware can't talk to its USB chip.** Otherwise the board
     just never appears, with no reason given.
   - (b) Show nothing, as now.
3. **How Help tells you to connect a board.**
   - (a) **Tested on the device first (C31-C33), then written down**: which port (probably the one marked OTG) and which
     cable.
   - (b) Always "a USB-C to USB-A OTG adapter in the port marked OTG".
4. **Which battery reading the status line and the under-30% warning use** (U16-U18).
   - (a) **The lower of the two gauges**, so the warning is never late, whichever reads high.
   - (b) The PMIC's (`battery`, RK817).
   - (c) The fuel gauge's (`cw2015-battery`), probably what the menu shows.

### 8.6 Installing, and where files go

1. **Where meshflash appears and lives.**
   - (a) **Apps → MeshFlash, on TF1**: `Roms/APPS/MeshFlash.sh`, `Roms/APPS/Imgs/MeshFlash.png` and the program in
     `Roms/APPS/meshflash/`. One folder to copy or delete, installable from a PC, as every DS+ app tested does. A
     community toolkit warns against `/mnt/mmc/Roms/APPS` without saying why (L9).
   - (b) The Ports menu (`/mnt/mmc/Ports`), which that toolkit recommends; its layout on the DS+ is unconfirmed (L10).
   - (c) The TF2 card: it survives a reflash of TF1, but is often exFAT and less tested.
2. **The entry's name** (the file name is what the menu shows, L2).
   - (a) **MeshFlash**, with a 240×180 icon redrawn from the Cardputer's and shown to you first (S33). The same name as
     on the Cardputer's home screen.
   - (b) meshflash.
3. **Where settings and downloads go.**
   - (a) **`/root/.config/meshflash` and `/root/.cache/meshflash` on the ext4 system partition**: the same folders as a
     run over SSH, crash-safe renames, real file permissions; lost if TF1 is reflashed.
   - (b) Beside the program on the card (FAT): visible from a PC, as DSlot and rgds-terminal do; no permissions and no
     journal (L17).
   - (c) `/userdata/meshflash` (ext4, 1 GB).
4. **Installing and updating.**
   - (a) **`make deploy-rgds` over Wi-Fi SSH as root**, after you add your SSH key once (`ssh-copy-id root@<address>`,
     password root: yours to run), like `make deploy` on the Cardputer.
   - (b) A zip you copy into `Roms/APPS` on the ROMS drive from a PC.
   - (c) Both.
5. **The root password.** The stock system accepts SSH as root with the password root on any network it joins (L21).
   - (a) **After your key is installed, you set a new root password with `passwd`** (yours to run). Otherwise anyone on
     the same Wi-Fi can log in as root.
   - (b) Leave it as it is.
6. **The device check (section 7).**
   - (a) **A read-only script you run once over SSH, plus the one Apps probe (C15)**, each printing a summary to paste
     back, as on the Cardputer.
   - (b) You type the commands yourself.
   - (c) Skip it and build on these facts, checking in DS-3.

### 8.7 The code

1. **The Wayland client.**
   - (a) **Written in meshflash, standard library and `golang.org/x/sys` only**, as CLAUDE.md's dependency list stands.
   - (b) A Go Wayland module (a new dependency).
2. **If the device has no CA certificates** (L23).
   - (a) **Mozilla's root list built into meshflash, used only when the system has none** (adds the
     `golang.org/x/crypto` module). No extra file to keep, and the system's own roots still win when present.
   - (b) A certificate file shipped beside the program, named by the launch script.
   - (c) An error, and nothing fetched over HTTPS.

---

## 9. Sources

All fetched or re-read 2026-11-24 to 2026-11-29 through the web_fetch tool. GitHub files at their default branch
on those dates unless a tag is named. No firmware image was downloaded.

1. Omarchy Pocket, `docs/device.md`, "RG DS Plus: device facts", read from a stock unit on 2026-10-28.
   https://github.com/pocket-nexus/omarchy-pocket/blob/main/docs/device.md
2. Omarchy Pocket, `docs/omarchy-pocket.md` (its own userland on the stock kernel and device tree).
   https://github.com/pocket-nexus/omarchy-pocket/blob/main/docs/omarchy-pocket.md
3. Omarchy Pocket, `docs/usb-link.md`. https://github.com/pocket-nexus/omarchy-pocket/blob/main/docs/usb-link.md
4. Omarchy Pocket, `experiments/hyprland-libmali/spike.sh` and `monitors.lua`, `docs/hyprland-on-libmali.md`,
   `host/src/main.rs`, `host/src/gpu.rs`. https://github.com/pocket-nexus/omarchy-pocket
5. nibOS, `boards/rg-ds-plus/README.md` ("How the DS+ differs", "Measured on the stock OS" from the 2026-10-15
   probe, "Known issues"). https://github.com/abradburne/nibos/blob/main/boards/rg-ds-plus/README.md
6. nibOS, `tools/stock-probe/` (`README.md`, `Roms/APPS/nibos/probe.sh`, `progress.py`).
   https://github.com/abradburne/nibos/tree/main/tools/stock-probe
7. nibOS (mainline), `docs/engineering/display.md`, `input.md`, `battery.md`, `suspend-and-wifi.md`;
   `docs/using.md`; `boards/rg-ds-plus/dts/rk3568-anbernic-rg-ds-plus.dts`. https://github.com/abradburne/nibos
8. rgds-terminal (tested on DS+ stock): `README.md`, `app/Terminal.sh`, `src/main.c`, `src/device.c`,
   `src/keyboard.c`, `src/term.c`, `app/Imgs/Terminal.png`. https://github.com/NilsSlui/rgds-terminal
9. DSlot: `README.md`, `docs/apps.md`, `docs/architecture.md`, `src/details.rs`; tag stock-0.2:
   `card/Roms/APPS/DSlot.sh`, `src/touch.rs`, `src/ui.rs`. https://github.com/abradburne/dslot
10. dsboot: `README.md`, `docs/benchmarks.md`, `card/Roms/APPS/dsboot_install.sh`,
    `card/Roms/APPS/dsboot/hot-files.txt`, `radios-wait`. https://github.com/abradburne/dsboot
11. youngelf, RG DS Plus C SDK, reverse-engineered from the V1.0 image: `sdk/README.md`,
    `sdk/scripts/App_Template.sh`, `deploy_over_ssh.sh`, `assets/icon.png`.
    https://github.com/youngelf/anbernic_rgds_plus/tree/main/sdk
12. SonicMania-RGDSPlus (a stock-OS port): `APPS/SonicMania_PLUS.sh`, `APPS/SonicMania_RGDSPlus/tools/
    screen-control.sh`, `volume-control.sh`, `screen-guard.sh`, `gamecontrollerdb.inicial.txt`, `README.md`.
    https://github.com/PolluxPT/SonicMania-RGDSPlus
13. Anbernic, RG DS Plus product page (spec table and image text). https://anbernic.com/products/rg-ds-plus
14. Anbernic, firmware page, "RG DS Plus" and "RG DS". https://anbernic.com/pages/system-update
15. Anbernic RG DS Plus user manual (manuals.plus copy, "Common Settings", "RetroArch Shortcuts", "Questions &
    Answers"). https://manuals.plus/anbernic/rg-ds-plus-manual
16. retro-gamer.jp: NNDDSS v1.0.2 for the RG DS Plus (2026-09-22), https://retro-gamer.jp/?p=47667; RG DS review,
    https://retro-gamer.jp/?p=40894
17. Retro Handhelds, "Anbernic RG DS Plus First Impressions" (2026-09-10).
    https://retrohandhelds.gg/anbernic-rg-ds-plus-first-impressions
18. yoshives, RG DS Plus review (sample unit). https://yoshives.com/anbernic-rg-ds-plus-review
19. Notebookcheck, RG DS Plus spec sheet. https://www.notebookcheck.net/Anbernic-RG-DS-Plus-full-spec-sheet-and-
    pricing-revealed-ahead-of-launch.1394454.0.html
20. Reddit r/ANBERNIC, "RG DS Plus so far". https://www.reddit.com/r/ANBERNIC/comments/1wr35oq/rg_ds_plus_so_far
21. parc.yolo.scapegoat.dev, RG DS Plus on ROCKNIX: the ds-demo deep dive (2026-10-12) and "Follow-Up: First Boot on
    ROCKNIX". https://parc.yolo.scapegoat.dev/note/projects/2026/10/12/project-report-follow-up-anbernic-rg-ds-plus-
    first-boot-on-rocknix-the-dual-screen-stack-and-a-black-screen-diagnosis
22. ROCKNIX distribution: the RG DS Plus device tree; release 20261001 ("rk3566: add Anbernic RG DS Plus support").
    https://github.com/ROCKNIX/distribution
23. linux-rockchip list: "Add Anbernic RG-DS", https://lists.infradead.org/pipermail/linux-rockchip/2026-January/
    066676.html; the RK356x EHCI/OHCI clock patch, https://lists.infradead.org/pipermail/linux-rockchip/2026-June/
    072461.html
24. archyds, analysis of the RG DS stock Linux V1.0-260513: `analysis/reports/boot_fdt.dts`,
    `analysis/RGDS_DISSECTION.md`. https://github.com/cloudwithax/archyds
25. omerkot, PortMaster on the RG DS stock Linux (gist). https://gist.github.com/omerkot/
    f5b80769561db5283d254fb5d4fcaa45
26. Rockchip kernel, branch develop-6.1: `arch/arm64/configs/rockchip_linux_defconfig`,
    `drivers/gpu/drm/rockchip/rockchip_drm_fbdev.c`, `drivers/gpu/drm/Kconfig`, `drivers/gpu/drm/drm_ioctl.c`,
    `drivers/power/supply/rk817_battery.c`, `rk817_charger.c`, `cw2015_battery.c`.
    https://github.com/rockchip-linux/kernel/tree/develop-6.1
27. Rockchip's Buildroot Weston: ArmSoM, https://blog.armsom.org/articles/190-rockchip-buildroot-weston; Rockchip's
    Weston fork (JeffyCN/weston), `frontend/main.c`, `libweston/libinput-seat.c`.
28. Rockchip RK817 datasheet V2.1 (2023-03-20), §4.3.4 and the DC characteristics.
    https://www.armdesigner.com/download/Rockchip_RK817_Datasheet_V2.1-20230320.pdf
29. Zetarancio, Miyoo Flip mainline notes, `docs/drivers-and-dts/dts-porting.md` ("USB").
    https://github.com/Zetarancio/Miyoo-Flip-Mainline-Linux-Reverse-Engineering
30. Linux: `Documentation/ABI/testing/sysfs-power`, https://www.kernel.org/doc/Documentation/ABI/testing/sysfs-power;
    v6.1 `fs/fat/file.c` and `fs/exfat/file.c`; TIOCEXCL(2const), https://man7.org/linux/man-pages/man2/
    TIOCEXCL.2const.html
31. Go 1.25.4: `src/os/file.go` (`UserConfigDir`, `UserCacheDir`), `src/crypto/x509/root_linux.go`,
    `root_unix.go`.
32. busybox, `init/init.c` (`init_main`). https://github.com/mirror/busybox
33. cbepx-me, Anbernic RK3568 RGds/RGdsplus Stock OS Modification (README).
    https://github.com/cbepx-me/Anbernic-RK3568-RGdsxx-StockOS-Modification
34. Grout (a Go app on Anbernic's H700 stock OS): `scripts/Anbernic/Grout.sh`,
    https://github.com/rommapp/grout; install guide, https://grout.romm.app/getting-started/install-anbernic
35. Steam Deck HQ, "Anbernic releases Linux for the RG DS", https://steamdeckhq.com/news/anbernic-releases-linux-for-
    the-rg-ds; Anbernic, "RG DS Linux V1.1 update", https://anbernic.com/blogs/news/rg-ds-linux-v1-1-update
36. tinyhack.com, "Stock RG35XX boot sequence" (2023-12). https://tinyhack.com/2023/12
37. Joey's Retro Handhelds, RG DS Plus setup guide. https://www.joeysretrohandhelds.com/guides/anbernic-rg-ds-plus-
    setup-guide
38. This repository: `internal/screen/{fb,run,keys,backlight,battery,font}.go`, `internal/app/deps.go`,
    `internal/usbid/dialout.go`, `internal/store/store.go`, `internal/catalog/client.go`, `internal/ui/{board,frame,
    confirm,editor}.go`, `internal/ui/driver_test.go`, `Makefile`, `packaging/`, `SPEC.md`,
    `docs/meshcore-flashing.md`.
