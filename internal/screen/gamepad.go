package screen

import (
	"sync"
	"time"

	tea "github.com/charmbracelet/bubbletea"
)

// The RG DS Plus's gamepad codes (research I2 to I5 and I8, as DS-0 read them on the owner's DS+, 30 Nov 2026).
// The kernel's names for these codes (BTN_SOUTH, BTN_TL...) belong to other buttons on this pad: the comments give
// the buttons' printed names.
const (
	padA      = 304
	padB      = 305
	padY      = 306
	padX      = 307
	padL1     = 308
	padR1     = 309
	padSelect = 310
	padStart  = 311
	absHat0X  = 16 // the D-pad across: -1 left, +1 right
	absHat0Y  = 17 // the D-pad up and down: -1 up, +1 down
)

// The D-pad's own repeat, as rgds-terminal's (research I20): a hat never repeats in the kernel, and the pad has no
// EV_REP, so a held Up or Down repeats here: once at once, again after padRepeatDelay, then every padRepeatEvery.
const (
	padRepeatDelay = 450 * time.Millisecond
	padRepeatEvery = 50 * time.Millisecond
)

// Pad turns the gamepad's events into the messages the Cardputer's keys send, as the owner mapped them (SPEC.md 11,
// 8.2.1 to 8.2.4): the D-pad the arrows, Up and Down repeating when held; A Enter; B Esc; X ?; Y y, once a press and
// never repeated, so a held Y answers nothing a held y wouldn't; L1 b and R1 Space, a page back and on; Select
// Tab. The holds are by action, not by code, as the Cardputer's Esc and Tab holds: B held for QuitHold quits; Select
// held for LockHold sends Lock (the screen lock). Select and Start down together are Ctrl+C, and Start pressed
// while Select is down cancels Select's hold, so the chord never locks (8.2.3). Volume, the stick, Menu, L2, R2, L3
// and the rest send nothing (8.2.4; nothing on stock acts on them while an app runs, research I15).
type Pad struct {
	Send     func(tea.Msg)
	Quit     func()
	Lock     tea.Msg // nil: Select's hold does nothing
	QuitHold time.Duration
	LockHold time.Duration
	after    afterFunc // nil: time.AfterFunc

	once      sync.Once
	mu        sync.Mutex
	quit      keyHold
	lock      keyHold
	selDown   bool
	startDown bool
	hat       [2]int32 // where the hat is now, across and up-down
	repeat    func() bool
	repGen    int
}

func (p *Pad) init() {
	p.once.Do(func() {
		p.quit = keyHold{hold: p.QuitHold, fire: p.Quit, after: p.after}
		p.lock = keyHold{hold: p.LockHold, fire: func() {
			if p.Lock != nil {
				p.Send(p.Lock)
			}
		}, after: p.after}
	})
}

// Event takes one event from the gamepad.
func (p *Pad) Event(e Event) {
	p.init()
	switch {
	case e.Type == evSyn && e.Code == synDropped:
		// Events were lost: what was held may have been let go unseen. Let go of everything, as a release would.
		p.mu.Lock()
		p.selDown, p.startDown, p.hat = false, false, [2]int32{}
		p.stopRepeat()
		p.mu.Unlock()
		p.quit.key(0)
		p.lock.key(0)
	case e.Type == evKey:
		p.button(e.Code, e.Value)
	case e.Type == evAbs && (e.Code == absHat0X || e.Code == absHat0Y):
		p.hatMoved(e.Code, e.Value)
	}
}

func (p *Pad) button(code uint16, value int32) {
	if value == 2 {
		return // the pad has no EV_REP; were one sent, a held button is still one press
	}
	down := value == 1
	switch code {
	case padB:
		p.quit.key(value)
		if down {
			p.Send(tea.KeyMsg{Type: tea.KeyEsc})
		}
	case padSelect:
		p.mu.Lock()
		p.selDown = down
		start := p.startDown
		p.mu.Unlock()
		if down && start {
			p.Send(tea.KeyMsg{Type: tea.KeyCtrlC}) // Start first, then Select: the chord all the same
			return
		}
		p.lock.key(value)
		if down {
			p.Send(tea.KeyMsg{Type: tea.KeyTab})
		}
	case padStart:
		p.mu.Lock()
		p.startDown = down
		sel := p.selDown
		p.mu.Unlock()
		if down && sel {
			p.lock.key(0) // the chord, not the lock
			p.Send(tea.KeyMsg{Type: tea.KeyCtrlC})
		}
	default:
		if !down {
			return
		}
		switch code {
		case padA:
			p.Send(tea.KeyMsg{Type: tea.KeyEnter})
		case padX:
			p.Send(runes('?'))
		case padY:
			p.Send(runes('y'))
		case padL1:
			p.Send(runes('b'))
		case padR1:
			p.Send(tea.KeyMsg{Type: tea.KeySpace, Runes: []rune{' '}})
		}
	}
}

// hatMoved takes the D-pad: a move to -1 or +1 is that arrow, once; Up and Down then repeat until the hat moves
// again or comes back to 0.
func (p *Pad) hatMoved(code uint16, value int32) {
	axis := 0
	if code == absHat0Y {
		axis = 1
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.hat[axis] == value {
		return
	}
	p.hat[axis] = value
	p.stopRepeat()
	if value == 0 {
		return
	}
	var key tea.KeyType
	switch {
	case axis == 0 && value < 0:
		key = tea.KeyLeft
	case axis == 0:
		key = tea.KeyRight
	case value < 0:
		key = tea.KeyUp
	default:
		key = tea.KeyDown
	}
	p.Send(tea.KeyMsg{Type: key})
	if axis == 1 {
		p.startRepeat(key, padRepeatDelay)
	}
}

// keyBack is Return, beside the screens, on adc-keys (research I7, DS-0's C19).
const keyBack = 158

// ReturnEvent takes an event from adc-keys: Return pressed is Esc, as B (SPEC.md 11, 30 Nov). It has no hold:
// only B held quits.
func (p *Pad) ReturnEvent(e Event) {
	if e.Type == evKey && e.Code == keyBack && e.Value == 1 {
		p.Send(tea.KeyMsg{Type: tea.KeyEsc})
	}
}

// startRepeat sends key again after d, and then every padRepeatEvery, until stopRepeat. Called with p.mu held.
func (p *Pad) startRepeat(key tea.KeyType, d time.Duration) {
	after := p.after
	if after == nil {
		after = realAfter
	}
	p.repGen++
	gen := p.repGen
	p.repeat = after(d, func() {
		p.mu.Lock()
		if p.repGen != gen {
			p.mu.Unlock()
			return // stopped while this was on its way
		}
		p.Send(tea.KeyMsg{Type: key})
		p.startRepeat(key, padRepeatEvery)
		p.mu.Unlock()
	})
}

// stopRepeat stops the D-pad's repeat, if one runs. Called with p.mu held.
func (p *Pad) stopRepeat() {
	p.repGen++
	if p.repeat != nil {
		p.repeat()
		p.repeat = nil
	}
}
