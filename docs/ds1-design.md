# DS-1: the RG DS Plus backends, against fakes

The plan for SPEC.md 12's DS-1, kept here so each piece can be built and committed on its own. The research behind
it is `docs/rgdsplus-research.md` section 6, with DS-0's answers in section 7; the owner's choices are SPEC.md 11's
RG DS Plus table. Nothing in DS-1 touches the DS+: every piece runs against fakes (a fake compositor on a socket
pair, recorded evdev bytes, fake `/sys` trees), in virtual time.

## The pieces, in build order

Where it stands (30 Nov 2026): pieces 1 to 10 are done and committed, and so is 12's look check. The owner saw the
pictures (`MESHFLASH_PICTURES=<folder> go test -run TestPictures ./internal/ui`) and answered: the look as drawn,
the DS+'s hint line naming its buttons, L1/R1/Select as built, Return as Esc (SPEC.md 11; all built and committed).
Terminus 6x12 is built in (`internal/screen/builtin.go`, OFL in THIRD_PARTY_NOTICES).

Then (30 Nov, the owner away; each default in `docs/handoff.md` 8, item 7): the 56×21 goldens and the keypad's
text goldens; the DS+'s words for its clock and a refused port, which the goldens showed were still the Zero's;
piece 11, the wiring (`--screen` on a detected DS+ runs `RunPanels`; `--wayland`, `--gamepad`, `--touch`,
`--power-key`, `--return`; `Real` only for the release build on the default socket; the demo refuses the DS+'s own
compositor; no rumble); the message after a sleep during a flash or setup (`CLOCK_BOOTTIME` against
`CLOCK_MONOTONIC`); a flaky `TestRunPanels` fixed (a tap made with the lid shut typed once it opened); and
8.7.2's clear error when the device has no CA certificates. `make test` passed after the wiring and the sleep.

Piece 13 (SPEC.md, with CHANGELOG and README) followed the same day: DS-1 is done. Left out: the rumble on a key
(8.3.4, optional) and the `/proc` port-holder scan (research 6.1, not one of these pieces; `docs/handoff.md` 8, item 7).
Next is DS-2, on the owner's go.

1. **Device, battery, folders** (done: `internal/device`, `internal/app/deps.go`). `device.Detect`; the lower of
   the DS+'s two gauges (8.5.4); `HOME=/` from the menu replaced by passwd's home (8.6.3).
2. **Pixel formats and a glyph scale** (`internal/screen/fb.go`). `Geometry.Format`: RGB565 (2 bytes, the Zero) or
   XRGB8888 little-endian (4 bytes: B, G, R, 0). `Screen.Scale`: each font pixel a scale×scale block. The Zero's
   path and goldens are unchanged (scale 1, RGB565).
3. **Input events** (`internal/screen/evdev.go`, `devices.go`). A reader of whole `input_event`s (type, code,
   value, time) with `EV_SYN` framing, and finding a device by `/sys/class/input/eventN/device/name`, never by
   number (I1): `ANBERNIC-rk3568-keys`, `gt9xx-0` (any name with `gt9` or `goodix`), `adc-keys`, `rk805 pwrkey`.
4. **The gamepad** (`gamepad.go`): codes to the `tea.KeyMsg`s the Cardputer's keys send (SPEC 11, 8.2.1): the
   D-pad's hat to the arrows, Up and Down repeating in software (450 ms, then every 50 ms, I20); A Enter, B Esc, X
   `?`, Y `y` (never repeating), L1 and R1 paging. Holds by action, not by code: B held 3 s quits (the Esc hold),
   Select held 3 s locks (the Tab hold); Select + Start is Ctrl+C, and Start while Select is down cancels the
   lock's hold (8.2.3). Volume, the stick, Menu, L2, R2 and L3 send nothing (8.2.4, I15, I16).
5. **Power and lid** (`power.go`): `rk805 pwrkey` read on its own, never through the Cardputer's translator (which
   makes 110 and 111 Insert and Delete): KEY_POWER pressed locks (SPEC 11, 30 Nov); the lid's KEY_INSERT and
   KEY_DELETE darken and relight both panels, a flash carrying on, each logged.
6. **Touch** (`touch.go`): ranges from EVIOCGABS (0..1024 by 0..768 on the DS+, I12), protocol B (and A and single
   touch), one contact followed; a contact counts once down 20 ms (I13), and a key acts on lift inside the key it
   went down on, so a ghost never types. Unrotated (C24).
7. **The Wayland client** (`internal/screen/wl`): the wire protocol over the unix socket, `golang.org/x/sys/unix`
   only; `wl_display`, `wl_registry`, `wl_compositor`, `wl_shm` (XRGB8888), `wl_shm_pool`, `wl_buffer`,
   `wl_surface`, `wl_output` (v3 on the DS+: no name event), `zxdg_output_manager_v1` (the names, DSI-1 and
   DSI-2, C9), `xdg_wm_base` (ping answered), `xdg_surface`, `xdg_toplevel` (`set_fullscreen` on an output). A
   `Window` is one fullscreen surface with two shm buffers: an `io.WriterAt` into the one Weston isn't holding, and
   a flush (attach, `damage_buffer` for the rows written, commit). A fake compositor (`wl/wltest`, imported only by
   tests) plays Weston 14's globals and two outputs as DS-0 listed them.
8. **The panels' contents** (`internal/ui`): the model says, without I/O, what the bottom panel needs after each
   View (a `Panel` method, as `Dark` is): whether a text box is open and whether it is a password, and the current
   screen's one-key actions with their labels. Device words per device (Help's "for CardputerZero", the USB-A
   port, the dialout block, "Keep the lid open" never on the DS+). Goldens at 56×21 (the top panel at ×3).
9. **The bottom panel** (`osk.go`): a second grid in the same font at ×4 (42×16 cells): outside a text box, big tap
   buttons for the screen's actions plus Enter, Esc and `?` (8.3.1); inside one, QWERTY with a number row and a
   symbols page, Enter, Esc, Tab and Backspace always shown (8.3.2); a password's text never drawn there (8.3.3).
   A short rumble on each key (8.3.4). Touches hit-tested by cell. The tap buttons are read from the hint line
   View drew (`ui.Model.Panel`): its "key word" pairs, two spaces apart, so no screen keeps a second list.
10. **The DS+ run loop** (`panels.go`): `RunPanels`, the twin of `Run`: two windows (the top one by output order
    and `lcdswap`, D6, D9; never by a hard-coded name), the inputs, both backlights (`backlight` is the bottom,
    `backlight1` the top, D23), dark while locked or the lid is shut, lit again before it returns; a backlight is
    touched only when connected to the real compositor on a detected DS+, so a test never writes a real one.
11. **Wiring** (`internal/app`, `cmd/meshflash`): `--screen` on a detected DS+ runs `RunPanels`; test inputs
    (`--gamepad`, `--touch`, `--power-key`: FIFOs of evdev events) beside `--keyboard`; `--wayland` names the
    socket (default `$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY`). The demo build never connects to a real socket.
12. **Pictures, then goldens**: both panels rendered from fakes into PNGs and shown to the owner before their goldens
    are committed (SPEC 11, 30 Nov).
13. **SPEC.md**: what differs on the DS+, with a line under "Changes to this spec".

## Rules kept throughout

- The Cardputer's behaviour, goldens and tests stay as they are; the release binary links no fake and no test code.
- internal/ui does no I/O; internal/serialport alone touches a tty.
- No test connects to a real Wayland socket, reads a real input device, or writes a real backlight or
  `/sys/class/anbernic_misc`.
- Questions for the owner are batched with the pictures (step 12) where they are about the look or the keys.
