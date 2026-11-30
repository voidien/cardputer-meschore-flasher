package screen

import (
	"fmt"
	"image"
	"testing"
	"time"
)

// touchTaps runs frames through a Touch on the DS+'s ranges (0..1024 by 0..768 onto 1024×768) and gives its taps.
// Each frame is its events, at ms milliseconds, ended by SYN_REPORT.
func touchTaps(frames ...touchFrame) []Tap {
	var taps []Tap
	tc := &Touch{MaxX: 1024, MaxY: 768, Width: 1024, Height: 768, OnTap: func(t Tap) { taps = append(taps, t) }}
	t0 := time.Unix(1796008200, 0)
	for _, f := range frames {
		at := t0.Add(time.Duration(f.ms) * time.Millisecond)
		for _, e := range f.evs {
			e.Time = at
			tc.Event(e)
		}
		tc.Event(Event{Time: at, Type: evSyn, Code: synReport})
	}
	return taps
}

type touchFrame struct {
	ms  int
	evs []Event
}

func abs(code uint16, v int32) Event { return Event{Type: evAbs, Code: code, Value: v} }
func key(code uint16, v int32) Event { return Event{Type: evKey, Code: code, Value: v} }

func tapString(taps []Tap) string { return fmt.Sprint(taps) }

// Protocol B as the DS+ sends it (DS-0's touch step): a tracking ID, positions, BTN_TOUCH and ABS_X/Y; a still
// stylus sends nothing more until it lifts.
func TestTouchProtocolB(t *testing.T) {
	down := func(ms int, id, x, y int32) touchFrame {
		return touchFrame{ms, []Event{abs(absMTSlot, 0), abs(absMTTrackingID, id), abs(absMTPositionX, x),
			abs(absMTPositionY, y), key(btnTouch, 1), abs(absX, x), abs(absY, y)}}
	}
	up := func(ms int) touchFrame {
		return touchFrame{ms, []Event{abs(absMTSlot, 0), abs(absMTTrackingID, -1), key(btnTouch, 0)}}
	}
	got := touchTaps(down(0, 7, 1023, 766), up(140))
	want := []Tap{{From: image.Pt(1022, 765), To: image.Pt(1022, 765), Held: 140 * time.Millisecond}}
	if tapString(got) != tapString(want) {
		t.Errorf("a still tap at the bottom-right corner: %v, want %v", got, want)
	}
	moved := touchTaps(down(0, 8, 100, 100), touchFrame{30, []Event{abs(absMTPositionX, 300)}}, up(60))
	if len(moved) != 1 || moved[0].From != image.Pt(99, 99) || moved[0].To != image.Pt(299, 99) {
		t.Errorf("a contact that moved: %v", moved)
	}
	if ghost := touchTaps(down(0, 9, 500, 500), up(12)); len(ghost) != 0 {
		t.Errorf("a 12 ms ghost tapped: %v", ghost)
	}
	// A second finger (slot 1) while the first is down is ignored, and its lift ends nothing.
	two := touchTaps(down(0, 10, 100, 100),
		touchFrame{50, []Event{abs(absMTSlot, 1), abs(absMTTrackingID, 11), abs(absMTPositionX, 900),
			abs(absMTPositionY, 700)}},
		touchFrame{80, []Event{abs(absMTSlot, 1), abs(absMTTrackingID, -1)}},
		touchFrame{100, []Event{abs(absMTSlot, 0), abs(absMTPositionY, 120)}}, up(150))
	if len(two) != 1 || two[0].From != image.Pt(99, 99) || two[0].To != image.Pt(99, 119) {
		t.Errorf("two fingers: %v, want the first alone", two)
	}
}

// Protocol A: each contact's values ended by SYN_MT_REPORT; a frame with none is the lift.
func TestTouchProtocolA(t *testing.T) {
	contact := func(ms int, x, y int32) touchFrame {
		return touchFrame{ms, []Event{abs(absMTPositionX, x), abs(absMTPositionY, y),
			{Type: evSyn, Code: synMTReport}, key(btnTouch, 1)}}
	}
	got := touchTaps(contact(0, 200, 300), contact(16, 210, 300), contact(33, 220, 300),
		touchFrame{50, []Event{key(btnTouch, 0)}})
	if len(got) != 1 || got[0].From != image.Pt(199, 299) || got[0].To != image.Pt(219, 299) ||
		got[0].Held != 50*time.Millisecond {
		t.Errorf("protocol A: %v", got)
	}
	if ghost := touchTaps(contact(0, 200, 300), touchFrame{16, nil}); len(ghost) != 0 {
		t.Errorf("a one-frame contact under protocol A (16 ms) tapped: %v", ghost)
	}
}

func TestTouchSingle(t *testing.T) {
	got := touchTaps(touchFrame{0, []Event{key(btnTouch, 1), abs(absX, 512), abs(absY, 384)}},
		touchFrame{40, []Event{key(btnTouch, 0)}})
	if len(got) != 1 || got[0].From != image.Pt(511, 383) {
		t.Errorf("single touch: %v", got)
	}
}

func TestTouchEventsDropped(t *testing.T) {
	var taps []Tap
	tc := &Touch{MaxX: 1024, MaxY: 768, Width: 1024, Height: 768, OnTap: func(t Tap) { taps = append(taps, t) }}
	t0 := time.Unix(0, 0)
	for _, e := range []Event{abs(absMTSlot, 0), abs(absMTTrackingID, 1), abs(absMTPositionX, 10),
		abs(absMTPositionY, 10), {Type: evSyn}, {Type: evSyn, Code: synDropped},
		{Time: t0.Add(time.Second), Type: evAbs, Code: absMTTrackingID, Value: -1}, {Type: evSyn}} {
		if e.Time.IsZero() {
			e.Time = t0
		}
		tc.Event(e)
	}
	if len(taps) != 0 {
		t.Errorf("a contact across a SYN_DROPPED tapped: %v", taps)
	}
}

func TestScaleAxis(t *testing.T) {
	for _, c := range []struct {
		v, min, max int32
		size, want  int
	}{{0, 0, 1024, 1024, 0}, {1024, 0, 1024, 1024, 1023}, {-5, 0, 1024, 1024, 0}, {2000, 0, 1024, 1024, 1023},
		{384, 0, 768, 768, 383}, {5, 5, 5, 100, 0}} {
		if got := scaleAxis(c.v, c.min, c.max, c.size); got != c.want {
			t.Errorf("scaleAxis(%d, %d..%d, %d) = %d, want %d", c.v, c.min, c.max, c.size, got, c.want)
		}
	}
}
