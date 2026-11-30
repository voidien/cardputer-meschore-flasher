# Changelog

## 0.1.0 (unreleased)

- Phase 1: the protocols, tested against fakes: catalog, serial port, USB identification, ESP32 and nRF52 flashing,
  and repeater/room-server setup over the serial console. Nothing to run yet: the screens come in Phase 2.
- Phase 2: the screens, against a fake world. Board, Choose board, Role, Version, Notes, Confirm, Download,
  Flashing, Result, Setup, Update catalog, Saved files and Help, at 53×14 (the LCD), 45×10 and 40×10 (the CLI app);
  the whole flow tested end to end, flashing and setting up fake boards in virtual time, never touching a real one.
- A screen lock: hold Tab 3 s; any key, then Tab, then Enter unlocks; the screen goes dark meanwhile, and a flash or
  setup carries on. Ctrl+C while a setup is being sent quits at once, writing to `screen.log` what the node was left
  with; while flashing it asks first.
- What was typed on the Setup form and not sent is kept per board (never a password) and comes back when the form
  reopens; the last radio sent and the board picked for each USB serial number are remembered.
- `screen.log` in `~/.cache/meshflash`, started afresh each run: one line for each flash, setup, download or catalog
  update that failed, and after a quit, an Esc hold or a crash, what a board was left with and how to recover it.
- Installing: `make build-arm64`, `make deploy` (no `sudo`) and `make install-desktop` (the home-screen entry
  "MeshFlash" and its icon: a green LoRa board with its antenna and a lightning bolt, on a teal tile).
- On the CardputerZero's LCD, meshflash draws its own ✓, ○ and ✎, which the device's Terminus font lacks, so a
  finished step shows "✓ Erased", never "? Erased".
- A demo build for a PC, `make demo` and `make run-small`: the same screens over fake boards, with no network and no
  serial ports; it never draws on a real screen.
- `--screen-test` names meshflash and shows the characters its screens use; `--backlight-sys` (for testing); an
  argument that isn't a flag is refused with the usage.
- After the Phase 2 check: a setup stopped by Esc and `y`, Ctrl+C or the end of meshflash stops between commands,
  sending nothing more and waiting (1 s at most) for the answer to the command already sent, so it says truly whether
  the node took its new radio; the TX power is remembered only once the node took it. A stop during the nRF52
  1200-baud touch, while a retry waits for the double press, or while an ESP32-S3 restarts into its ROM says what the
  board is really left with (in its bootloader, or its app still erased), and a board unplugged and plugged in again
  after a flash stopped part-way still asks for the double press. After a crash with a flash still running, holding
  Esc (or Ctrl+C in the CLI app) stops it the safe way and `screen.log` says how it ended; the LCD no longer keeps a
  stale "Flashing" picture if drawing fails. On the CardputerZero a battery that isn't listed asks before flashing.
- Screens: Role keeps the selected role's warnings above the list, in normal text; Board's `s` says to wait while the
  board is still being asked; a download's file name has a line of its own, cut with "…" when it is too long; Result
  and Setup's end scroll a paragraph at a time, never cutting a sentence; Confirm keeps the file's check at 40×10;
  Update catalog no longer says a saved catalog stays when there is none, and says so when Esc stops it; steps under way say what they do ("Waiting for it on
  USB", "Asking its version"); in the CLI app a held Esc no longer walks back through every screen.
- Setup form: Tab in a text box or a pick list keeps it and opens the next row, box or list alike, so Tab walks
  through the whole form; on the last row it keeps it and closes, ready for `y`, and Shift+Tab walks back the same way.
  A row the box or list can't show as it is (a name over 23 bytes, a bandwidth not in the list) stops the walk,
  unchanged, until you open it. Tab with nothing open still just moves.
- Phase 3 tools, run from the PC against the Zero (`docs/phase3.md`): `make device-check`, `device-run`,
  `device-shot`, `device-mem`, `device-logs` and `device-tools`, each printing a summary to paste; none needs `sudo`
  or draws on the LCD.
- The RG DS Plus port's first phase, DS-0, the device check (`docs/rgds-ds0.md`), run from the PC over ssh as root:
  `make device-check-rgds` reads the DS+'s facts and changes nothing; `make device-probe-rgds` puts a small probe in
  the menu's Apps (and takes it away again) to see what an app started there sees; `make device-hands-rgds STEP=...`
  runs the steps that need you at the DS+ (buttons, touch, signals, the lid, a board, the charger, the menu's settings,
  the battery, Weston), in your own terminal. Nothing of meshflash goes on the DS+ yet, nothing draws on its screens,
  and every program refuses to run on anything that isn't an RG DS Plus. The DS+'s address you give is shown as you
  gave it, so each command the tools suggest can be pasted as it is; any other address they read is masked.
  The touch step asks for three taps, top-left, top-right, bottom-right, and says which way the panel lies. The steps
  never ask you to press Power while the DS+ is awake; when it is asleep, the lid comes first, and a short Power press
  only as the last resort. The Auto Lock round asks the time Auto Lock is set to, and a shorter idle is not measured.
- After DS-0's first run on the DS+: the steps know `muos2.bin` as the menu too (the DS+ runs it in place of
  `dmenu.bin`), so the buttons step warns when the menu would also see the presses; the buttons step names the stick
  axis held longest, not the first to move; the Weston step names each screen (DSI-1, DSI-2); the check no longer
  counts a commented-out line as a Weston setting or an sshd_config comment as a setting, and also reads the model
  name the DS+ keeps in `/mnt/vendor/oem/board.ini`.
- The RG DS Plus port's second phase, DS-1, built and tested against fakes only: nothing has run on the DS+ yet. On an
  RG DS Plus, `--screen` puts the screens on the top panel (56×21, Terminus built in) and a keypad on the touch panel
  below: tap buttons for the screen's actions, and a keyboard in a text box that never shows what is typed. The buttons
  send the Cardputer's keys (A Enter, B Esc and held 3 s quits, X `?`, Y `y`, L1 and R1 a page, the D-pad the arrows,
  Select Tab and held 3 s locks, Select + Start Ctrl+C, Return Esc), Power locks, and with the lid shut both panels are
  dark while a flash or setup carries on. The hint line names the buttons; Help, the Board with no board, the low
  battery advice, the setup's clock and a refused port say what fits the DS+. The status line's battery is the lower
  of its two gauges, and its folders are root's even when the menu starts it with `HOME=/`.
- After a sleep during a flash or setup, the DS+ says how long it slept and that the board may have lost power, on
  that flash's or setup's screens and its result, and in `screen.log`.
- With no CA certificates on the device, a catalog update or download says so plainly and fetches nothing.
- Fixed in the DS+'s bottom panel before it ever ran: a tap made with the lid shut could type once the lid opened.
