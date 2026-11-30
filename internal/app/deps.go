package app

import (
	"errors"
	"flag"
	"fmt"
	"os"
	"os/user"
	"path/filepath"
	"strconv"
	"strings"
	"sync/atomic"

	"golang.org/x/sys/unix"

	"meshflash/internal/catalog"
	"meshflash/internal/device"
	"meshflash/internal/flash"
	"meshflash/internal/nodecli"
	"meshflash/internal/screen"
	"meshflash/internal/serialport"
	"meshflash/internal/usbid"
)

// deps are the backend's dependencies: the Program's fake world when it has one (the demo build, and every test of
// this package), else the real boards, network, battery and clock (realDeps). A Logf left unset writes to Env.Log,
// screen.log.
func deps(p Program, env Env) (flash.Deps, error) {
	var d flash.Deps
	if p.Fake != nil {
		var err error
		if d, err = p.Fake(env); err != nil {
			return flash.Deps{}, fmt.Errorf("making the fake world: %w", err)
		}
	} else {
		d = realDeps(env)
	}
	// What flash.Deps says must be set: a world missing one would fail only when the screens first ask.
	if d.Open == nil || d.Scan == nil || d.Dialout == nil || d.Clock == nil || d.Catalog == nil {
		return flash.Deps{}, errors.New("the backend's dependencies are incomplete: Open, Scan, Dialout, Clock " +
			"and Catalog must be set")
	}
	if d.Logf == nil && env.Log != nil {
		log := env.Log
		d.Logf = func(format string, args ...any) { writeLine(log, format, args...) }
	}
	return d, nil
}

// realDeps are the real things, on the device: the serial ports (serialport, the only code that opens a tty), the
// USB list from sysfs (which opens nothing), the dialout check, the wall clock, the catalog and its files over the
// network (fetched only when a key asks, S23), the battery, the clock's NTP state, and the messenger's file (read
// only). It refuses to run in a test: a test that got here would open real ports and reach the real servers
// (CLAUDE.md), so every test of this package gives its Program a Fake.
func realDeps(env Env) flash.Deps {
	if inTest() {
		panic("app: the real boards and network in a test: give the Program a Fake")
	}
	return flash.Deps{
		Open:          serialport.Open,
		Scan:          func() ([]usbid.Port, error) { return usbid.Scan("") },
		Dialout:       usbid.DialoutStatus,
		Clock:         serialport.RealClock,
		Catalog:       catalog.NewClient(env.CacheDir, env.Version, catalog.Options{}),
		Battery:       battery(screen.PowerSupplies, device.Detect("/")),
		ClockSynced:   clockSynced,
		MessengerPath: nodecli.MessengerPath(),
	}
}

// inTest says this process is a go test binary, of any package: by the time a test runs, its main has called
// testing.Init, which puts test.v on flag.CommandLine. It is testing.Testing() without importing package testing,
// which would link testing and its flags into dist/meshflash (make test checks that nothing does).
func inTest() bool { return flag.Lookup("test.v") != nil }

// battery reads the device's charge from the power supplies in dir (screen.PowerSupplies), afresh each time it is
// asked (every 30 s for the status line, and before a flash), so a reading that failed is tried again next time:
//
//   - (percent, true): on the RG DS Plus the lowest of its two gauges' (the RK817's "battery" and the fuel gauge's
//     "cw2015-battery"), so the under-30% warning is never late (SPEC.md 11, 8.5.4: DS-0 read the RK817 7 to 9 points
//     below the fuel gauge, which the menu shows); elsewhere the first power supply of type "Battery" (the Zero's
//     bq27220-0);
//   - (-1, true) when there is a battery, or was one earlier in this run, or this is a device that has one (the
//     CardputerZero or the RG DS Plus), but no charge can be read: the screens then ask before flashing, as under
//     30% (a battery that can't be read is not "no battery", and a fuel gauge whose driver didn't load is one that
//     can't);
//   - (0, false) only when no battery has been seen at all on another device: a PC.
//
// On the DS+ a gauge that can't be read is passed over while the other can: one reading is still a reading.
// screen.Battery isn't used: its reading is kept for a minute, and its "" means both no battery and one it can't read.
func battery(dir string, kind device.Kind) func() (percent int, ok bool) {
	var seen atomic.Bool
	seen.Store(kind == device.CardputerZero || kind == device.RGDSPlus)
	return func() (int, bool) {
		paths := findBatteries(dir)
		if len(paths) == 0 {
			if seen.Load() {
				return -1, true
			}
			return 0, false
		}
		seen.Store(true)
		if kind != device.RGDSPlus {
			paths = paths[:1]
		}
		low := -1
		for _, path := range paths {
			if n, ok := capacity(path); ok && (low < 0 || n < low) {
				low = n
			}
		}
		return low, true
	}
}

// capacity is a power supply's charge in percent, if it reads as one.
func capacity(path string) (int, bool) {
	b, err := os.ReadFile(filepath.Join(path, "capacity"))
	if err != nil {
		return 0, false
	}
	n, err := strconv.Atoi(strings.TrimSpace(string(b)))
	if err != nil || n < 0 || n > 100 {
		return 0, false
	}
	return n, true
}

// findBatteries are the folders of the power supplies in dir whose type is "Battery", in name order.
func findBatteries(dir string) []string {
	var out []string
	entries, _ := os.ReadDir(dir)
	for _, e := range entries {
		kind, err := os.ReadFile(filepath.Join(dir, e.Name(), "type"))
		if err == nil && strings.TrimSpace(string(kind)) == "Battery" {
			out = append(out, filepath.Join(dir, e.Name()))
		}
	}
	return out
}

// homeFor gives meshflash on the RG DS Plus its folders when the menu starts it: the menu runs an Apps program with
// HOME=/ (DS-0, research L6), which would put them in /.config and /.cache rather than /root's, where SPEC.md 11
// (8.6.3) keeps them and where a run over SSH (HOME=/root) looks. The launch script sets XDG_CONFIG_HOME and
// XDG_CACHE_HOME (DS-2); this covers a run without it. It returns the home to set (the user's from /etc/passwd), and
// false on any other device, when either XDG folder is set, or when HOME is already a folder of its own.
func homeFor(kind device.Kind, getenv func(string) string, home func() (string, error)) (string, bool) {
	if kind != device.RGDSPlus || getenv("XDG_CONFIG_HOME") != "" || getenv("XDG_CACHE_HOME") != "" {
		return "", false
	}
	if h := getenv("HOME"); h != "" && h != "/" {
		return "", false
	}
	h, err := home()
	if err != nil || h == "" || h == "/" {
		return "", false
	}
	return h, true
}

// userHome is the home folder /etc/passwd gives this user (/root on the DS+), not $HOME.
func userHome() (string, error) {
	u, err := user.Current()
	if err != nil {
		return "", err
	}
	return u.HomeDir, nil
}

// clockSynced says the Zero's clock is synchronised (NTP), so a setup may set the node's clock (SPEC.md 7): the
// kernel's own view, from adjtimex(2) asking only (Modes 0, which needs no privilege).
func clockSynced() bool {
	var tx unix.Timex
	state, err := unix.Adjtimex(&tx)
	return err == nil && synced(state, tx.Status)
}

// synced reads adjtimex's answer: the clock state isn't TIME_ERROR and the status hasn't STA_UNSYNC, which the kernel
// sets until a time daemon has disciplined the clock.
func synced(state int, status int32) bool {
	return state != unix.TIME_ERROR && status&unix.STA_UNSYNC == 0
}
