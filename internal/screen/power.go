package screen

// The power key's device, rk805 pwrkey, sends Power and the lid (research I6; DS-0's lid step, 30 Nov 2026).
const (
	keyPower     = 116
	keyLidClosed = keyInsert // 110: the lid's hall sensor, closing
	keyLidOpened = keyDelete // 111: opening
)

// PowerKey turns the power key device's events into the DS+'s two actions: a press of Power, which locks the
// screen (SPEC.md 11, 30 Nov), and the lid closing and opening, which darkens and relights both panels. Its events
// never go through Keyboard, which makes 110 and 111 Insert and Delete: opening the lid in a text box would delete
// a character (internal/ui's editor deletes after the cursor on Delete).
type PowerKey struct {
	Power func()
	Lid   func(closed bool)
}

// Event takes one event from the power key's device. Only presses act: a release, or a long press's repeat, does
// nothing more.
func (k PowerKey) Event(e Event) {
	if e.Type != evKey || e.Value != 1 {
		return
	}
	switch e.Code {
	case keyPower:
		if k.Power != nil {
			k.Power()
		}
	case keyLidClosed, keyLidOpened:
		if k.Lid != nil {
			k.Lid(e.Code == keyLidClosed)
		}
	}
}
