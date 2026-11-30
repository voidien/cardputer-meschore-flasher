package screen

import (
	"strings"
	"sync"
	"testing"
	"time"

	tea "github.com/charmbracelet/bubbletea"
)

// padStep is one gamepad event, wait after the one before it.
type padStep struct {
	wait time.Duration
	e    Event
}

func press(wait time.Duration, code uint16) padStep {
	return padStep{wait, Event{Type: evKey, Code: code, Value: 1}}
}
func release(wait time.Duration, code uint16) padStep {
	return padStep{wait, Event{Type: evKey, Code: code, Value: 0}}
}
func hat(wait time.Duration, code uint16, v int32) padStep {
	return padStep{wait, Event{Type: evAbs, Code: code, Value: v}}
}

// padSends runs steps through a Pad in virtual time, then then more, and gives what it sent, space-separated: each
// key as its String, the lock as LOCK and a quit as QUIT.
func padSends(t *testing.T, steps []padStep, then time.Duration) string {
	t.Helper()
	clock := &virtualTimers{}
	var mu sync.Mutex
	var sent []string
	note := func(s string) {
		mu.Lock()
		defer mu.Unlock()
		sent = append(sent, s)
	}
	p := &Pad{
		Send: func(m tea.Msg) {
			switch m := m.(type) {
			case lockTestMsg:
				note("LOCK")
			case tea.KeyMsg:
				note(m.String())
			}
		},
		Quit: func() { note("QUIT") }, Lock: lockTestMsg{}, QuitHold: 3 * time.Second, LockHold: 3 * time.Second,
		after: clock.after,
	}
	for _, s := range steps {
		clock.advance(s.wait)
		p.Event(s.e)
	}
	clock.advance(then)
	mu.Lock()
	defer mu.Unlock()
	return strings.Join(sent, " ")
}

func padTap(code uint16) []padStep {
	return []padStep{press(0, code), release(80*time.Millisecond, code)}
}

func TestPadButtons(t *testing.T) {
	var steps []padStep
	for _, c := range []uint16{padA, padB, padX, padY, padL1, padR1, padSelect} {
		steps = append(steps, padTap(c)...)
	}
	if got, want := padSends(t, steps, 5*time.Second), "enter esc ? y b   tab"; got != want {
		t.Errorf("A B X Y L1 R1 Select: %q, want %q", got, want)
	}
}

// What sends nothing (SPEC.md 11, 8.2.4): Start alone, Menu (312, with 354), L2, R2, L3, the volume keys, the stick,
// a repeat value the pad never sends.
func TestPadSilentButtons(t *testing.T) {
	var steps []padStep
	for _, c := range []uint16{padStart, 312, 354, 314, 315, 313, 114, 115} {
		steps = append(steps, padTap(c)...)
	}
	steps = append(steps, padStep{0, Event{Type: evAbs, Code: 2, Value: -4096}}, // the stick across
		padStep{0, Event{Type: evAbs, Code: 3, Value: 4096}}, padStep{0, Event{Type: evSyn}},
		padStep{0, Event{Type: evKey, Code: padY, Value: 2}})
	if got := padSends(t, steps, 5*time.Second); got != "" {
		t.Errorf("sent %q", got)
	}
}

func TestPadHolds(t *testing.T) {
	for _, c := range []struct {
		name  string
		steps []padStep
		want  string
	}{
		{"B held 3 s quits", []padStep{press(0, padB), release(3100*time.Millisecond, padB)}, "esc QUIT"},
		{"B let go at 2.9 s", []padStep{press(0, padB), release(2900*time.Millisecond, padB)}, "esc"},
		{"Select held 3 s locks", []padStep{press(0, padSelect), release(3100*time.Millisecond, padSelect)},
			"tab LOCK"},
		{"Select then Start: Ctrl+C, never the lock",
			[]padStep{press(0, padSelect), press(200*time.Millisecond, padStart),
				release(4*time.Second, padStart), release(0, padSelect)}, "tab ctrl+c"},
		{"Start then Select: Ctrl+C alone",
			[]padStep{press(0, padStart), press(200*time.Millisecond, padSelect),
				release(4*time.Second, padSelect), release(0, padStart)}, "ctrl+c"},
		{"Y held: one y", []padStep{press(0, padY), release(5*time.Second, padY)}, "y"},
	} {
		if got := padSends(t, c.steps, 5*time.Second); got != c.want {
			t.Errorf("%s: %q, want %q", c.name, got, c.want)
		}
	}
}

// Up and Down repeat when held, after 450 ms and then every 50 ms; Left and Right don't (8.2.1).
func TestPadDPad(t *testing.T) {
	ups := padSends(t, []padStep{hat(0, absHat0Y, -1), hat(980*time.Millisecond, absHat0Y, 0)}, time.Second)
	if want := strings.TrimSpace(strings.Repeat("up ", 12)); ups != want {
		t.Errorf("Up held 0.98 s: %q, want 12 ups (at once, at 450 ms, then every 50 ms to 950)", ups)
	}
	if got := padSends(t, []padStep{hat(0, absHat0X, -1), hat(time.Second, absHat0X, 0),
		hat(0, absHat0X, 1), hat(time.Second, absHat0X, 0)}, time.Second); got != "left right" {
		t.Errorf("Left, then Right, each held a second: %q", got)
	}
	if got := padSends(t, []padStep{hat(0, absHat0Y, -1), hat(100*time.Millisecond, absHat0Y, 1),
		hat(480*time.Millisecond, absHat0Y, 0)}, time.Second); got != "up down down" {
		t.Errorf("Up rolled straight to Down: %q, want up, down, and Down's first repeat at 450 ms", got)
	}
	if got := padSends(t, []padStep{hat(0, absHat0Y, 1), hat(0, absHat0Y, 1), hat(100*time.Millisecond, absHat0Y, 0)},
		time.Second); got != "down" {
		t.Errorf("the same value twice: %q", got)
	}
}

// SYN_DROPPED: the kernel lost events, so a release may have gone unseen; nothing held keeps acting.
func TestPadEventsDropped(t *testing.T) {
	dropped := padStep{0, Event{Type: evSyn, Code: synDropped}}
	if got := padSends(t, []padStep{hat(0, absHat0Y, 1), dropped}, 5*time.Second); got != "down" {
		t.Errorf("a repeat after the drop: %q", got)
	}
	if got := padSends(t, []padStep{press(0, padB), dropped}, 5*time.Second); got != "esc" {
		t.Errorf("B's hold after the drop: %q", got)
	}
	if got := padSends(t, []padStep{press(0, padSelect), dropped, press(time.Second, padStart)}, 5*time.Second); got !=
		"tab" {
		t.Errorf("Select forgotten after the drop: %q, want no chord and no lock", got)
	}
}

// Return, on adc-keys, is Esc, once a press, with no hold (SPEC.md 11, 30 Nov).
func TestPadReturn(t *testing.T) {
	var got []string
	p := &Pad{Send: func(m tea.Msg) { got = append(got, m.(tea.KeyMsg).String()) }}
	for _, e := range []Event{{Type: evKey, Code: keyBack, Value: 1}, {Type: evKey, Code: keyBack, Value: 2},
		{Type: evKey, Code: keyBack, Value: 0}, {Type: evKey, Code: 28, Value: 1}} {
		p.ReturnEvent(e)
	}
	if strings.Join(got, " ") != "esc" {
		t.Errorf("%v", got)
	}
}
