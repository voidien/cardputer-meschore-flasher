package ui

// The RG DS Plus's words (device.go) and what its bottom panel is told (panel.go). Its goldens at 56×21 come with
// the panels' pictures (docs/ds1-design.md, step 12); these check the words themselves at the Cardputer's sizes.

import (
	"strings"
	"testing"

	"meshflash/internal/device"
	"meshflash/internal/flash"
)

func onDSPlus(o *Options) { o.Device = device.RGDSPlus }

func TestDSPlusWords(t *testing.T) {
	d := newDriver(t, 53, 14, screensBackend(t), onDSPlus)
	d.settle()
	if v := d.view(); !strings.Contains(v, "port marked OTG") || strings.Contains(v, "the USB-A port") {
		t.Errorf("the Board with no board:\n%s", v)
	}
	d.keys("?")
	keys, footer := d.m.helpLines()
	help := strings.Join(append(keys, footer...), "\n")
	for _, want := range []string{"for RG DS Plus", "hold select", "select+start", "A              enter",
		"B              esc; held 3 s, quit", "pressing Power", "lid shut"} {
		if !strings.Contains(help, want) {
			t.Errorf("Help lacks %q", want)
		}
	}
	for _, not := range []string{"CardputerZero", "dialout", "hold tab", "Ctrl+C         quit"} {
		if strings.Contains(help, not) {
			t.Errorf("Help on the DS+ says %q", not)
		}
	}
	// And the Cardputer's are as they were.
	c := newDriver(t, 53, 14, screensBackend(t))
	ck, cf := c.m.helpLines()
	if ch := strings.Join(append(ck, cf...), "\n"); !strings.Contains(ch, "for CardputerZero") ||
		!strings.Contains(ch, "hold tab") || strings.Contains(ch, "select") {
		t.Errorf("the Cardputer's Help changed:\n%s", ch)
	}
}

func TestDSPlusLockPage(t *testing.T) {
	d := newDriver(t, 53, 14, screensBackend(t), onDSPlus)
	d.settle()
	d.send(LockMsg{})
	if v := d.view(); !strings.Contains(v, "Select then A to unlock") {
		t.Errorf("the lock page:\n%s", v)
	}
}

// On the DS+ the hint line names its buttons; the bottom panel still reads the keys' names.
func TestDSPlusHintLine(t *testing.T) {
	d := boardAt(t, 53, 14, []flash.Port{xiaoPort("ttyACM0")}, nil, nil)
	d.settle()
	cardputer := lastLine(d.view())
	ds := newDriver(t, 53, 14, screensBackend(t, xiaoPort("ttyACM0")), onDSPlus)
	ds.settle()
	line := lastLine(ds.view())
	if !strings.HasPrefix(line, "A choose") || !strings.Contains(line, "X help") || strings.Contains(line, "enter") {
		t.Errorf("the DS+'s hint line: %q", line)
	}
	if _, _, hint := ds.m.Panel(); hint != cardputer {
		t.Errorf("the panel's hint %q, want the keys' names %q", hint, cardputer)
	}
	for in, want := range map[string]string{
		"j/k scroll  space page  any other key back": "▲▼ scroll  R1 page  any other key back",
		"y yes  any other key no":                    "Y yes  any other key no",
		"enter keep  esc cancel  tab next":           "A keep  B cancel  select next",
		"j/k move  x delete  esc back  ? help":       "▲▼ move  x delete  B back  X help",
	} {
		if got := buttonHint(in); got != want {
			t.Errorf("buttonHint(%q) = %q, want %q", in, got, want)
		}
	}
}

func lastLine(v string) string { return v[strings.LastIndex(v, "\n")+1:] }

// Panel: the hint's actions when no text box is open; the keyboard in one; a password's box marked; nothing while
// locked.
func TestPanel(t *testing.T) {
	d := boardAt(t, 53, 14, []flash.Port{xiaoPort("ttyACM0")}, nil, nil)
	d.settle()
	d.view()
	typing, password, hint := d.m.Panel()
	if typing || password || !strings.Contains(hint, "? help") {
		t.Errorf("the Board: typing %v, password %v, hint %q", typing, password, hint)
	}

	c := chooseAt(t, 53, 14, xiaoPort("ttyACM0"), nil, nil)
	c.keys("f")
	c.view()
	if typing, password, _ := c.m.Panel(); !typing || password {
		t.Errorf("Choose's find box: typing %v, password %v", typing, password)
	}
	d.keys("?")
	d.view()
	if typing, _, hint := d.m.Panel(); typing || !strings.Contains(hint, "back") {
		t.Errorf("Help: typing %v, hint %q", typing, hint)
	}

	s, _ := setupDriver(t, 53, 14)
	setupFocus(s, setupAdmin)
	s.keys("enter")
	s.view()
	if typing, password, _ := s.m.Panel(); !typing || !password {
		t.Errorf("the admin password's box: typing %v, password %v", typing, password)
	}
	s.keys("esc")
	s.send(LockMsg{})
	s.view()
	if typing, password, hint := s.m.Panel(); typing || password || hint != "" {
		t.Errorf("locked: %v %v %q", typing, password, hint)
	}
}
