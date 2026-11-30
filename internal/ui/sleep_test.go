package ui

import (
	"strings"
	"testing"
	"time"

	"meshflash/internal/flash"
)

// A sleep during a flash: the note on Flashing, then on its Result, and a line in screen.log; gone once the Result is
// left. The golden is the DS+'s Result after it (56×21).
func TestSleepDuringFlash(t *testing.T) {
	t.Run("56x21", func(t *testing.T) {
		writing := stepNow("Writing", 38*time.Second)
		writing.Done, writing.Total = 212_000, 361_000
		d, j, _ := flashingAt(t, 56, 21, xiaoFlow(t, false), pictureOf(flash.RiskErased,
			stepDone("Into the bootloader (1200-baud touch)", time.Second), stepDone("Erased", 10*time.Second), writing))
		d.send(SleptMsg{For: 2*time.Minute + 10*time.Second})
		const note = "The DS+ slept for 2 min 10 s: the board may have lost"
		bodyHas(d, note)
		if l := d.logText(); !strings.Contains(l, "sleep: the DS+ slept for 2 min 10 s during the flash: the board may "+
			"have lost power") {
			t.Errorf("screen.log: %s", l)
		}
		j.Finish(flash.Outcome{Title: "Flashing stopped", Retry: true,
			Summary:  []string{"The board stopped answering while writing (212 of 361 KB)."},
			State:    "Its app is erased.",
			Recovery: "Press r; meshflash then asks you to press reset twice quickly."})
		d.settle()
		if d.m.screen != scrResult {
			t.Fatalf("at the flash's end: screen %d", d.m.screen)
		}
		bodyHas(d, note)
		d.check(56, 21)
		d.keys("?")
		bodyLacks(d, "slept")
		d.keys("esc", "esc")
		if d.m.screen == scrResult {
			t.Fatal("still on Result")
		}
		bodyLacks(d, "slept")
	})
}

// A sleep while nothing runs shows nothing and leaves the log to internal/screen.
func TestSleepWhileIdle(t *testing.T) {
	d := newDriver(t, 56, 21, screensBackend(t, xiaoPort("ttyACM0")))
	d.settle()
	d.send(SleptMsg{For: time.Hour})
	bodyLacks(d, "slept")
	if strings.Contains(d.logText(), "sleep:") {
		t.Errorf("screen.log: %s", d.logText())
	}
}

// A sleep during a setup: the note on its screen.
func TestSleepDuringSetup(t *testing.T) {
	d, _, j, _ := setupSendingDriver(t, 56, 21)
	j.Set(d.setupAt(4, flash.RiskRadioSent))
	d.settle()
	d.send(SleptMsg{For: 40 * time.Second})
	bodyHas(d, "The DS+ slept for 40 s: the board may have lost power")
	if l := d.logText(); !strings.Contains(l, "during the setup") {
		t.Errorf("screen.log: %s", l)
	}
	d.releaseAll()
}

func TestSleptFor(t *testing.T) {
	for d, want := range map[time.Duration]string{
		40 * time.Second:                          "40 s",
		2*time.Minute + 10*time.Second:            "2 min 10 s",
		3 * time.Minute:                           "3 min",
		time.Hour + 5*time.Minute + 9*time.Second: "1 h 5 min",
		59*time.Second + 600*time.Millisecond:     "1 min",
	} {
		if got := sleptFor(d); got != want {
			t.Errorf("sleptFor(%v) = %q, want %q", d, got, want)
		}
	}
}
