package screen

import (
	"sync"
	"time"

	"golang.org/x/sys/unix"
)

// How often the RG DS Plus's run looks for a sleep, and how far the boot clock must run ahead of the monotonic one
// between two looks to count as one: far above the microseconds two reads differ by, far below a sleep anyone would
// notice.
const (
	sleepEvery = 5 * time.Second
	sleepGap   = 5 * time.Second
)

// watchSleep calls slept with how long the device was asleep, each time it has been: Linux stops CLOCK_MONOTONIC while
// suspended and keeps CLOCK_BOOTTIME running (clock_gettime(2)), so the boot clock running ahead of the monotonic one
// between two looks is a sleep of that long. The DS+ may sleep while meshflash runs (Auto Lock, or as DS-0 once saw
// after a charger was unplugged: research C20, C39) though the lid doesn't sleep it, and a sleep resets a board on its
// OTG port (U22): SPEC.md 11 asks for a message after one. clocks reads both (systemClocks on the device); after is
// the timer (a test's virtual one). It returns what stops it.
func watchSleep(clocks func() (boot, mono time.Duration), after afterFunc, slept func(time.Duration)) (stop func()) {
	var (
		mu      sync.Mutex
		cancel  func() bool
		stopped bool
	)
	boot0, mono0 := clocks()
	var look func()
	look = func() {
		boot, mono := clocks()
		if gap := (boot - boot0) - (mono - mono0); gap > sleepGap {
			slept(gap)
		}
		boot0, mono0 = boot, mono
		mu.Lock()
		defer mu.Unlock()
		if !stopped {
			cancel = after(sleepEvery, look)
		}
	}
	mu.Lock()
	cancel = after(sleepEvery, look)
	mu.Unlock()
	return func() {
		mu.Lock()
		defer mu.Unlock()
		stopped = true
		cancel()
	}
}

// systemClocks are the device's boot and monotonic clocks.
func systemClocks() (boot, mono time.Duration) {
	var b, m unix.Timespec
	_ = unix.ClockGettime(unix.CLOCK_BOOTTIME, &b)
	_ = unix.ClockGettime(unix.CLOCK_MONOTONIC, &m)
	return time.Duration(b.Nano()), time.Duration(m.Nano())
}
