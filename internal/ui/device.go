package ui

import (
	"strings"

	"meshflash/internal/device"
)

// words are what the screens say differently on each device meshflash runs on (docs/rgdsplus-research.md 6.4): its
// name, where a board plugs in, what to plug in on a low battery, and its keys for the lock, quitting and Ctrl+C.
// Every screen's own keys stay as they are on both: on the RG DS Plus its buttons send them (SPEC.md 11, 8.2.1) and
// its bottom panel's tap buttons the rest, so Help and the hints read the same everywhere.
type words struct {
	device      string // Help's "<Name> <Version> for <device>"
	plugBoard   string // the Board screen with no board
	plugCharger string // Confirm's advice on a low battery, after "Flashing takes about a minute; "
	lockKey     string // Help's Keys line for the lock
	quitKey     string // Help's Keys line for Ctrl+C
	unlock      string // the lock page's hint, before the first unlock key
	unlockLast  string // and after it
	lockHelp    string // Help's footer paragraph on the lock
	dialout     bool   // Help's footer gives the dialout commands (a device whose user may lack the group)
	// refusedAsRoot: a port Linux refused is said plainly (refused), with no dialout commands: no group to join.
	refusedAsRoot bool
	// host names the device in a sentence: "the Zero's clock" (Settings.Host, the setup form's clock note).
	host    string
	buttons []string
	// buttonHint: the hint line names the device's buttons for the keys they send (buttonHint).
	buttonHint bool
}

// shownHint is the hint line as this device shows it.
func (wd *words) shownHint(h string) string {
	if wd.buttonHint {
		return buttonHint(h)
	}
	return h
}

// buttonNames are the RG DS Plus's buttons for the keys a hint names (SPEC.md 11, 30 Nov): its top panel's hint
// line says which button to press. Help and the bottom panel's tap buttons keep the keys' names, and the letter
// keys (u, s, c...) are the bottom panel's, so they stay as they are.
var buttonNames = map[string]string{
	"enter": "A", "esc": "B", "?": "X", "y": "Y", "tab": "select", "space": "R1", "b": "L1", "j/k": "▲▼",
}

// buttonHint rewrites each "key word" of a hint with the button for the key: "enter choose  s set up  ? help"
// becomes "A choose  s set up  X help". "any other key no" stays: any button but Y says no.
func buttonHint(h string) string {
	parts := strings.Split(h, "  ")
	for i, p := range parts {
		key, word, ok := strings.Cut(p, " ")
		if b, found := buttonNames[key]; found && ok && !strings.HasPrefix(p, "any other key") {
			parts[i] = b + " " + word
		}
	}
	return strings.Join(parts, "  ")
}

var cardputerWords = words{
	device:      "CardputerZero",
	plugBoard:   "Plug a LoRa board into the USB-A port.",
	plugCharger: "plug the Zero in if you can.",
	lockKey:     "hold tab       lock the screen (3 s); tab then enter unlocks",
	quitKey:     "Ctrl+C         quit, from anywhere (asks first while flashing; a setup stops where it is)",
	unlock:      "Tab then Enter to unlock",
	unlockLast:  "Enter to unlock",
	lockHelp: "Holding Tab 3 s locks meshflash: every key is then ignored but the unlock (any key wakes the screen, " +
		"then Tab, then Enter), and a flash or setup carries on. Nothing locks by itself. Holding Esc 3 s still " +
		"ends meshflash, locked or not (the launcher does that): a flash or setup under way stops the safe way, " +
		"and screen.log says what the board is left with.",
	dialout: true,
	host:    "the Zero",
}

// dsPlusWords are the RG DS Plus's: SPEC.md 11's answers (8.2.1 to 8.2.3, 8.5.3, the lid and Power of 30 Nov). It
// runs as root, so the dialout group never applies.
var dsPlusWords = words{
	device: "RG DS Plus",
	plugBoard: "Plug a LoRa board into the port marked OTG: a USB-C to USB-C cable, or a USB-C to USB-A OTG " +
		"adapter with the board's own cable.",
	plugCharger: "plug the charger in if you can.",
	lockKey:     "hold select    lock the screen (3 s), or press power; select then A unlocks",
	quitKey:     "select+start   quit, from anywhere (asks first while flashing; a setup stops where it is)",
	unlock:      "Select then A to unlock",
	unlockLast:  "A to unlock",
	lockHelp: "Holding Select 3 s, or pressing Power, locks meshflash: every button is then ignored but the " +
		"unlock (any button wakes the screens, then Select, then A), and a flash or setup carries on. Nothing " +
		"locks by itself. With the lid shut both screens are dark, and a flash or setup carries on. Holding B 3 s " +
		"ends meshflash, locked or not: a flash or setup under way stops the safe way, and screen.log says what " +
		"the board is left with.",
	buttons: []string{
		"A              enter",
		"B              esc; held 3 s, quit",
		"X              ?",
		"Y              y",
		"L1, R1         b and space: a page back, a page on",
		"D-pad          the arrows; up and down repeat when held",
		"select         tab",
		"Return         esc",
		"bottom screen  the other keys: tap one, or type in a text box",
	},
	buttonHint: true,
	// Owner away (30 Nov): the default taken for docs/handoff.md 8's item 7, questions 1 and 2.
	refusedAsRoot: true,
	host:          "the DS+",
}

// refused is what the Board and Setup say, where refusedAsRoot, for the ports Linux refused ("ttyACM0").
func refused(ttys []string) string {
	return "Linux refused meshflash " + strings.Join(ttys, " and ") + ", though meshflash runs as root."
}

// clockNote is the setup form's note when this device's clock isn't synchronised.
func (wd *words) clockNote() string {
	return "The" + strings.TrimPrefix(wd.host, "the") + "'s clock isn't synchronised: the node's clock won't be set."
}

// words are this device's.
func (m *Model) words() *words {
	if m.device == device.RGDSPlus {
		return &dsPlusWords
	}
	return &cardputerWords
}
