package screen

import (
	"strings"
	"testing"

	tea "github.com/charmbracelet/bubbletea"
)

// tapKey taps the key whose top line is label (the first one), down and up in its first cell.
func tapKey(t *testing.T, k *Keypad, label string) (tea.Msg, bool) {
	t.Helper()
	for _, c := range k.keys {
		if c.top == label {
			return k.Tap(c.x, c.y, c.x+c.w-1, c.y+c.h-1)
		}
	}
	t.Fatalf("no key %q among %v", label, keyLabels(k))
	return nil, false
}

func keyLabels(k *Keypad) []string {
	var s []string
	for _, c := range k.keys {
		s = append(s, c.top)
	}
	return s
}

func sends(t *testing.T, k *Keypad, label, want string) {
	t.Helper()
	msg, ok := tapKey(t, k, label)
	km, isKey := msg.(tea.KeyMsg)
	if !ok || !isKey || km.String() != want {
		t.Errorf("tapping %q sent %v (%v), want %q", label, msg, ok, want)
	}
}

// Outside a text box: one tap button per action of the hint, then Enter, Esc and ? where the hint has none.
func TestKeypadButtons(t *testing.T) {
	k := NewKeypad(42, 16)
	k.Show(false, false, "enter choose  s set up  u update  ? help")
	if got := strings.Join(keyLabels(k), ","); got != "enter,s,u,?,esc" {
		t.Errorf("buttons %s", got)
	}
	sends(t, k, "enter", "enter")
	sends(t, k, "s", "s")
	sends(t, k, "u", "u")
	sends(t, k, "?", "?")
	sends(t, k, "esc", "esc")

	k.Show(false, false, "j/k move  x delete  esc back  ? help")
	if got := strings.Join(keyLabels(k), ","); got != "▲,▼,x,esc,?,enter" {
		t.Errorf("buttons %s", got)
	}
	sends(t, k, "▲", "up")
	sends(t, k, "▼", "down")

	// No hint (the lock's page): no buttons.
	k.Show(false, false, "")
	if len(k.keys) != 0 {
		t.Errorf("buttons with no hint: %v", keyLabels(k))
	}

	// A question: y says yes; the rest, no (Esc, never a yes).
	k.Show(false, false, "y yes  any other key no")
	if got := strings.Join(keyLabels(k), ","); got != "y,esc,enter,?" {
		t.Errorf("a question's buttons %s", got)
	}
	sends(t, k, "y", "y")
	sends(t, k, "esc", "esc")
}

func TestKeypadTapsInsideOneKey(t *testing.T) {
	k := NewKeypad(42, 16)
	k.Show(false, false, "enter choose  u update")
	a, b := k.keys[0], k.keys[1]
	if _, ok := k.Tap(a.x, a.y, b.x, b.y); ok {
		t.Error("a tap from one key to the next sent something")
	}
	if _, ok := k.Tap(0, 0, 0, 0); ok {
		t.Error("a tap in the margin sent something")
	}
	if _, ok := k.Tap(a.x+a.w, a.y, a.x+a.w, a.y); ok {
		t.Error("a tap in the gap between keys sent something")
	}
}

// In a text box: QWERTY with a number row, Shift for one capital, the symbols page, and the five fixed keys.
func TestKeypadKeyboard(t *testing.T) {
	k := NewKeypad(42, 16)
	if !k.Show(true, false, "enter keep  esc cancel  tab next") {
		t.Fatal("opening a text box changed nothing")
	}
	for _, c := range [][2]string{{"q", "q"}, {"1", "1"}, {"←", "backspace"}, {"space", " "}, {"tab", "tab"},
		{"esc", "esc"}, {"enter", "enter"}, {".", "."}} {
		sends(t, k, c[0], c[1])
	}
	if _, ok := tapKey(t, k, "aA"); ok {
		t.Error("Shift sent a key")
	}
	sends(t, k, "Q", "Q")
	sends(t, k, "q", "q") // one capital, then letters again
	if _, ok := tapKey(t, k, "#+="); ok {
		t.Error("the page key sent a key")
	}
	sends(t, k, "!", "!")
	sends(t, k, "\"", "\"")
	tapKey(t, k, "abc")
	sends(t, k, "a", "a")

	// Each text box starts on letters, Shift off.
	tapKey(t, k, "#+=")
	k.Show(false, false, "enter edit")
	k.Show(true, true, "")
	if labels := strings.Join(keyLabels(k), ""); !strings.Contains(labels, "qwertyuiop") {
		t.Errorf("a new text box opened on %s", labels)
	}
	// The keys fit the panel: 42×16 cells.
	for _, c := range k.keys {
		if c.x < 0 || c.y < 0 || c.x+c.w > 42 || c.y+c.h > 16 {
			t.Errorf("key %q at %d,%d %d×%d runs off the panel", c.top, c.x, c.y, c.w, c.h)
		}
	}
}

// Nothing typed is ever drawn: a password's keyboard draws as any keyboard does, and a key pressed lights nothing.
func TestKeypadShowsNoTyping(t *testing.T) {
	k := NewKeypad(42, 16)
	k.Show(true, false, "")
	plain := k.Grid()
	k.Show(true, true, "")
	tapKey(t, k, "s")
	if got := k.Grid(); !sameGrid(got, plain) {
		t.Error("the keyboard looks different for a password, or after a key")
	}
}

func sameGrid(a, b Grid) bool {
	if len(a) != len(b) {
		return false
	}
	for y := range a {
		if !sameRow(a[y], b[y]) {
			return false
		}
	}
	return true
}
