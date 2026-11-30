package screen

import (
	"crypto/sha256"
	"fmt"
	"testing"
)

// The built-in font is the Cardputer's, unchanged, and draws every glyph meshflash's screens use.
func TestBuiltinFont(t *testing.T) {
	if got := fmt.Sprintf("%x", sha256.Sum256(terminus)); got != "7786a720a0da0ca33222a6ac97f035a044cb42c60debd5fd4b798e745b6f448e" {
		t.Errorf("the built-in font changed: sha256 %s", got)
	}
	f, err := BuiltinFont()
	if err != nil {
		t.Fatal(err)
	}
	if f.W != 6 || f.H != 12 {
		t.Errorf("a %d×%d font, want 6×12", f.W, f.H)
	}
	f.AddStandIns()
	for _, r := range "AZaz09?▲▼●…▸←" { // ← is the bottom panel's Backspace (keypad.go)
		if !f.Has(r) {
			t.Errorf("no glyph for %q", r)
		}
	}
}
