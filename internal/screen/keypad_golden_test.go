package screen

import (
	"strings"
	"testing"

	"github.com/charmbracelet/x/exp/golden"
)

// The bottom panel's layouts as text goldens (docs/ds1-design.md, after the pictures the owner saw): each cell of a
// key that holds no label is ░, so the keys' blocks and the gaps between them show; a label's characters are as
// drawn. 42×16 cells, the DS+'s bottom panel at KeypadScale.
func TestKeypadLayouts(t *testing.T) {
	for _, c := range []struct {
		name   string
		typing bool
		hint   string
		taps   []string // keys tapped first, by their top label
	}{
		{name: "board", hint: "enter choose  s set up  u update  ? help"},
		{name: "files", hint: "j/k move  x delete  esc back  ? help"},
		{name: "help", hint: "j/k scroll  space page  any other key back"},
		{name: "confirm", hint: "y flash  u update  w full wipe  ? help"},
		{name: "question", hint: "y yes  any other key no"},
		{name: "keyboard", typing: true},
		{name: "keyboard-shift", typing: true, taps: []string{"aA"}},
		{name: "keyboard-symbols", typing: true, taps: []string{"#+="}},
	} {
		t.Run(c.name, func(t *testing.T) {
			k := NewKeypad(42, 16)
			k.Show(c.typing, false, c.hint)
			for _, label := range c.taps {
				tapKey(t, k, label)
			}
			golden.RequireEqual(t, keypadText(k.Grid()))
		})
	}
}

// keypadText is the grid as text, a key's unlabelled cells ░.
func keypadText(g Grid) string {
	var b strings.Builder
	for y, row := range g {
		if y > 0 {
			b.WriteByte('\n')
		}
		for _, c := range row {
			if c.Reverse && c.R == ' ' {
				b.WriteRune('░')
			} else {
				b.WriteRune(c.R)
			}
		}
	}
	return b.String()
}
