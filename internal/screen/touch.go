package screen

import (
	"fmt"
	"image"
	"os"
	"time"
	"unsafe"

	"golang.org/x/sys/unix"
)

// The touch panel's codes (linux/input-event-codes.h).
const (
	btnTouch          = 330
	absX              = 0
	absY              = 1
	absMTSlot         = 47
	absMTPositionX    = 53
	absMTPositionY    = 54
	absMTTrackingID   = 57
	synMTReport       = 2
	defaultTouchDwell = 20 * time.Millisecond
)

// Tap is one contact, from where it went down to where it lifted, and how long it was down.
type Tap struct {
	From, To image.Point
	Held     time.Duration
}

// Touch follows the bottom panel's touch controller and reports each contact when it lifts, in the panel's pixels.
// It follows one contact at a time; another finger down meanwhile is ignored. A contact down for less than MinHeld
// (20 ms by default) is not reported: the Goodix panel sends brief ghost contacts (research I13), and under
// protocol B a still stylus sends no frames, so it is judged by the events' own times, not by counting frames.
// Multitouch protocol B (slots and tracking IDs: the DS+'s, C24), protocol A (SYN_MT_REPORT) and single touch
// (BTN_TOUCH with ABS_X and ABS_Y) are all read, each told by the first events it sends. The panel lies unrotated on
// the DS+ (DS-0's three taps): raw x is the panel's x.
type Touch struct {
	MinX, MaxX, MinY, MaxY int32 // the raw ranges (EVIOCGABS)
	Width, Height          int   // the panel's pixels
	MinHeld                time.Duration
	OnTap                  func(Tap)

	proto    touchProtocol
	slot     int32 // protocol B: the slot the next values are for
	followed int32 // protocol B: the slot of the contact followed
	inFrame  int   // protocol A: contacts reported so far in this frame
	rawX     int32
	rawY     int32
	down     bool
	start    time.Time
	placed   bool // the contact has had a whole frame, so from is where it went down
	from     image.Point
	last     image.Point
}

type touchProtocol int

const (
	protoUnknown touchProtocol = iota
	protoSingle
	protoA
	protoB
)

// Event takes one event from the touch panel.
func (t *Touch) Event(e Event) {
	switch e.Type {
	case evAbs:
		t.abs(e)
	case evKey:
		if e.Code != btnTouch || t.proto == protoA || t.proto == protoB {
			return // a multitouch panel's BTN_TOUCH only repeats what its contacts say
		}
		t.proto = protoSingle
		if e.Value == 1 {
			t.begin(e.Time)
		} else if e.Value == 0 {
			t.end(e.Time)
		}
	case evSyn:
		switch e.Code {
		case synMTReport:
			t.inFrame++
		case synReport:
			if t.proto == protoA {
				if t.inFrame > 0 && !t.down {
					t.begin(e.Time)
				} else if t.inFrame == 0 && t.down {
					t.end(e.Time)
				}
				t.inFrame = 0
			}
			if t.down {
				t.place()
			}
		case synDropped: // events lost: what is down can't be trusted, so it never taps
			t.down = false
			t.followed = -1
		}
	}
}

func (t *Touch) abs(e Event) {
	switch e.Code {
	case absMTSlot:
		t.slot = e.Value
	case absMTTrackingID:
		if t.proto != protoB {
			t.proto, t.followed = protoB, -1
		}
		switch {
		case e.Value >= 0 && !t.down:
			t.followed = t.slot
			t.begin(e.Time)
		case e.Value < 0 && t.slot == t.followed:
			t.end(e.Time)
			t.followed = -1
		}
	case absMTPositionX, absMTPositionY:
		switch t.proto {
		case protoUnknown, protoSingle:
			t.proto = protoA
		case protoB:
			if t.slot != t.followed {
				return
			}
		}
		if t.proto == protoA && t.inFrame > 0 {
			return // protocol A: a second contact in this frame
		}
		if e.Code == absMTPositionX {
			t.rawX = e.Value
		} else {
			t.rawY = e.Value
		}
	case absX, absY:
		if t.proto == protoA || t.proto == protoB {
			return
		}
		if e.Code == absX {
			t.rawX = e.Value
		} else {
			t.rawY = e.Value
		}
	}
}

func (t *Touch) begin(at time.Time) { t.down, t.start, t.placed = true, at, false }

// place takes the position at the end of a frame: the first is where the contact went down.
func (t *Touch) place() {
	p := image.Point{scaleAxis(t.rawX, t.MinX, t.MaxX, t.Width), scaleAxis(t.rawY, t.MinY, t.MaxY, t.Height)}
	if !t.placed {
		t.from, t.placed = p, true
	}
	t.last = p
}

func (t *Touch) end(at time.Time) {
	if !t.down {
		return
	}
	t.down = false
	if !t.placed { // lifted within its first frame: where it lifted is where it was
		t.place()
	}
	min := t.MinHeld
	if min <= 0 {
		min = defaultTouchDwell
	}
	if held := at.Sub(t.start); held >= min && t.OnTap != nil {
		t.OnTap(Tap{From: t.from, To: t.last, Held: held})
	}
}

func scaleAxis(v, min, max int32, size int) int {
	if max <= min || size <= 0 {
		return 0
	}
	p := int(int64(v-min) * int64(size-1) / int64(max-min))
	if p < 0 {
		return 0
	}
	if p >= size {
		return size - 1
	}
	return p
}

// AbsRange is an absolute axis's minimum and maximum on an open input device (EVIOCGABS), as the touch panel
// reports them (0..1024 and 0..768 on the DS+, research I12). It only asks; it changes nothing.
func AbsRange(f *os.File, code uint16) (min, max int32, err error) {
	var info [6]int32 // struct input_absinfo: value, minimum, maximum, fuzz, flat, resolution
	req := uintptr(2<<30 | uint(unsafe.Sizeof(info))<<16 | uint('E')<<8 | uint(0x40+code))
	if _, _, errno := unix.Syscall(unix.SYS_IOCTL, f.Fd(), req, uintptr(unsafe.Pointer(&info))); errno != 0 {
		return 0, 0, fmt.Errorf("EVIOCGABS %d: %w", code, errno)
	}
	return info[1], info[2], nil
}
