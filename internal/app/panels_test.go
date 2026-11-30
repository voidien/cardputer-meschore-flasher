package app

import (
	"io"
	"os"
	"path/filepath"
	"testing"
	"time"

	"meshflash/internal/device"
	"meshflash/internal/screen"
	"meshflash/internal/ui"
)

// On a detected RG DS Plus, --screen runs the screens on its two panels (screen.RunPanels), with the lock (Select
// held, or Power), the inputs and the socket as given; the screens get the DS+'s words. Anywhere else --screen is
// the LCD's, whatever DS+ flags are given.
func TestPanelsWiring(t *testing.T) {
	sock := filepath.Join(t.TempDir(), "wayland-test")
	args := []string{"--screen", "--wayland", sock, "--gamepad", "/tmp/pad", "--touch", "/tmp/touch",
		"--power-key", "/tmp/power", "--return", "/tmp/return"}
	s, _, err := startOn(t, stubProgram(t), device.RGDSPlus, args...)
	if err != nil {
		t.Fatal(err)
	}
	if s.panels == nil || s.lcd != nil || s.terminal {
		t.Fatalf("on the DS+: panels %v, LCD %v, terminal %v", s.panels != nil, s.lcd != nil, s.terminal)
	}
	o := *s.panels
	if o.Wayland != sock || o.Gamepad != "/tmp/pad" || o.Touch != "/tmp/touch" || o.PowerKey != "/tmp/power" ||
		o.Return != "/tmp/return" || o.Log == nil {
		t.Errorf("the panels' options %+v", o)
	}
	if o.Lock != (ui.LockMsg{}) || o.HoldToLock != 0 || o.HoldToQuit != 0 {
		t.Errorf("Lock %#v after %v, quit after %v; want ui.LockMsg{} and the default 3 s holds", o.Lock,
			o.HoldToLock, o.HoldToQuit)
	}
	if o.Real {
		t.Error("the demo build's panels may switch the real lights")
	}
	if o.Slept == nil || o.Slept(time.Minute) != (ui.SleptMsg{For: time.Minute}) {
		t.Error("a sleep isn't told to the screens as ui.SleptMsg")
	}
	if _, ok := s.model.(*ui.Model); !ok {
		t.Errorf("the screens are %T, not the *ui.Model the shutdown ends", s.model)
	}

	for _, kind := range []device.Kind{device.CardputerZero, device.Other} {
		fb := filepath.Join(t.TempDir(), "fb")
		if err := os.WriteFile(fb, nil, 0o600); err != nil {
			t.Fatal(err)
		}
		s, _, err := startOn(t, stubProgram(t), kind, "--screen", "--framebuffer", fb, "--wayland", sock)
		if err != nil {
			t.Fatal(err)
		}
		if s.lcd == nil || s.panels != nil {
			t.Errorf("%v: LCD %v, panels %v", kind, s.lcd != nil, s.panels != nil)
		}
	}
	// In a terminal on the DS+ (over SSH) the screens are the terminal's.
	if s, _, err := startOn(t, stubProgram(t), device.RGDSPlus); err != nil || !s.terminal || s.panels != nil {
		t.Errorf("no --screen on the DS+: terminal %v, panels %v, %v", s.terminal, s.panels != nil, err)
	}
}

// Real, which lets RunPanels switch the panels' lights, is the release build's on the DS+'s own socket only.
func TestPanelsRealOnlyOnTheDefaultSocket(t *testing.T) {
	log, _ := newLog()
	for _, c := range []struct {
		wayland string
		fake    bool
		real    bool
	}{
		{"", false, true},
		{"", true, false},
		{"/tmp/wayland-test", false, false},
		{screen.DefaultWayland, false, false}, // named: not the default, so the lights stay as they are
	} {
		f := flags{screen: true, device: device.RGDSPlus, wayland: c.wayland}
		if o := f.panelOptions(log, c.fake); o == nil || o.Real != c.real {
			t.Errorf("--wayland %q, fake %v: %+v, want Real %v", c.wayland, c.fake, o, c.real)
		}
	}
	if o := (flags{screen: true, device: device.CardputerZero}).panelOptions(log, false); o != nil {
		t.Errorf("panels on the Cardputer: %+v", o)
	}
	if o := (flags{screenTest: true, device: device.RGDSPlus}).panelOptions(log, false); o != nil {
		t.Errorf("panels for --screen-test: %+v", o)
	}
}

// The demo build on the DS+ connects only to a socket --wayland names, never the DS+'s own: not the default, not
// $XDG_RUNTIME_DIR/$WAYLAND_DISPLAY, not a link to either. The release build connects to its own.
func TestDemoNeverOnTheDSPlusCompositor(t *testing.T) {
	run := t.TempDir()
	t.Setenv("XDG_RUNTIME_DIR", run)
	t.Setenv("WAYLAND_DISPLAY", "wayland-0")
	own := filepath.Join(run, "wayland-0")
	if err := os.WriteFile(own, nil, 0o600); err != nil {
		t.Fatal(err)
	}
	link := filepath.Join(t.TempDir(), "wayland-link")
	if err := os.Symlink(own, link); err != nil {
		t.Fatal(err)
	}
	other := filepath.Join(t.TempDir(), "wayland-test")
	demo := stubProgram(t)
	release := demo
	release.Fake = nil
	for _, c := range []struct {
		p    Program
		args []string
		ok   bool
	}{
		{demo, []string{"--screen"}, false},
		{demo, []string{"--screen", "--wayland", own}, false},
		{demo, []string{"--screen", "--wayland", link}, false},
		{demo, []string{"--screen", "--wayland", screen.DefaultWayland}, false},
		{demo, []string{"--screen", "--wayland", other}, true},
		{demo, nil, true},
		{release, []string{"--screen"}, true},
	} {
		f, err := c.p.parse(c.args, io.Discard)
		if err != nil {
			t.Fatal(err)
		}
		f.device = device.RGDSPlus
		if err := c.p.check(f); (err == nil) != c.ok {
			t.Errorf("fake %v, %q: %v; want allowed %v", c.p.Fake != nil, c.args, err, c.ok)
		}
	}
}
