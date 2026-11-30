package ui

import (
	"fmt"
	"strings"
	"time"

	"meshflash/internal/flash"
)

// SleptMsg says the device was asleep For that long. internal/screen sends it on the RG DS Plus, which may sleep while
// meshflash runs (PanelOptions.Slept), and a sleep resets a board on its OTG port (research U22): SPEC.md 11 keeps a
// message after one. Only when a flash or setup was under way is it shown, on that Job's screens (Flashing or Setup,
// then its Result), and written to screen.log; the Result's own advice is the way back. A sleep while nothing ran is
// left to internal/screen's line in screen.log. (The owner was away when this was built: docs/handoff.md 8, item 7.)
type SleptMsg struct{ For time.Duration }

// sleepNote is the last sleep during a flash or setup: the Job's ID and how long.
type sleepNote struct {
	job uint64
	d   time.Duration
}

func (m *Model) gotSleep(d time.Duration) {
	if m.job == nil {
		return
	}
	what := map[flash.JobKind]string{flash.JobFlash: "flash", flash.JobSetup: "setup"}[m.job.Kind()]
	if what == "" {
		return
	}
	m.sleep = sleepNote{job: m.job.ID(), d: d}
	m.logf("sleep: %s slept for %s during the %s: the board may have lost power", m.words().host, sleptFor(d), what)
}

// sleepLine is the note for the screen shown, when it shows the Job a sleep came during.
func (m *Model) sleepLine() string {
	n := m.sleep
	if n.job == 0 || m.help {
		return ""
	}
	switch m.screen {
	case scrFlashing, scrResult:
		if m.fl.p.Job != n.job {
			return ""
		}
	case scrSetup:
		if m.setup.jobID != n.job {
			return ""
		}
	default:
		return ""
	}
	return m.words().hostStart() + " slept for " + sleptFor(n.d) + ": the board may have lost power and restarted."
}

// sleptFor words a sleep's length: "40 s", "2 min 10 s", "3 min", "1 h 5 min".
func sleptFor(d time.Duration) string {
	d = d.Round(time.Second)
	switch {
	case d < time.Minute:
		return fmt.Sprintf("%d s", int(d/time.Second))
	case d < time.Hour:
		s := fmt.Sprintf("%d min", int(d/time.Minute))
		if sec := int(d%time.Minute) / int(time.Second); sec > 0 {
			s += fmt.Sprintf(" %d s", sec)
		}
		return s
	}
	return fmt.Sprintf("%d h %d min", int(d/time.Hour), int(d%time.Hour/time.Minute))
}

// hostStart is host at the start of a sentence: "The DS+".
func (wd *words) hostStart() string { return "The" + strings.TrimPrefix(wd.host, "the") }
