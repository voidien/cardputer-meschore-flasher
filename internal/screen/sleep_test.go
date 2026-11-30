package screen

import (
	"sync"
	"testing"
	"time"
)

// fakeClocks are a boot and a monotonic clock that a test moves: awake both run, asleep only the boot clock does.
type fakeClocks struct {
	mu         sync.Mutex
	boot, mono time.Duration
}

func (c *fakeClocks) read() (time.Duration, time.Duration) {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.boot, c.mono
}

func (c *fakeClocks) sleep(d time.Duration) { c.mu.Lock(); c.boot += d; c.mu.Unlock() }

// awake moves both clocks and the timers on together.
func (c *fakeClocks) awake(vt *virtualTimers, d time.Duration) {
	c.mu.Lock()
	c.boot += d
	c.mono += d
	c.mu.Unlock()
	vt.advance(d)
}

// A sleep is told once, with its length, at the next look; time awake, or a gap under sleepGap, tells nothing; once
// stopped nothing more is looked at.
func TestWatchSleep(t *testing.T) {
	vt := &virtualTimers{}
	c := &fakeClocks{boot: time.Hour, mono: time.Minute}
	var got []time.Duration
	stop := watchSleep(c.read, vt.after, func(d time.Duration) { got = append(got, d) })
	c.awake(vt, time.Minute)
	if len(got) != 0 {
		t.Fatalf("a minute awake told %v", got)
	}
	c.sleep(2*time.Minute + 10*time.Second)
	c.awake(vt, sleepEvery)
	if len(got) != 1 || got[0] != 2*time.Minute+10*time.Second {
		t.Fatalf("a sleep of 2 min 10 s told %v", got)
	}
	c.sleep(sleepGap) // not more than the gap: the clocks' own drift, not a sleep
	c.awake(vt, sleepEvery)
	c.awake(vt, time.Minute)
	if len(got) != 1 {
		t.Errorf("after the sleep, told %v", got)
	}
	stop()
	c.sleep(time.Hour)
	c.awake(vt, time.Minute)
	if len(got) != 1 {
		t.Errorf("stopped, told %v", got)
	}
}

// The device's clocks read: the boot clock never behind the monotonic one.
func TestSystemClocks(t *testing.T) {
	boot, mono := systemClocks()
	if mono <= 0 || boot < mono {
		t.Errorf("boot %v, monotonic %v", boot, mono)
	}
}
