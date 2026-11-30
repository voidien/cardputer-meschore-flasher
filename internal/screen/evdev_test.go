package screen

import (
	"bytes"
	"encoding/binary"
	"os"
	"path/filepath"
	"testing"
	"time"
)

// events are input_event bytes, each at its own time.
func events(evs ...Event) []byte {
	var b bytes.Buffer
	for _, e := range evs {
		var raw [eventSize]byte
		binary.LittleEndian.PutUint64(raw[0:], uint64(e.Time.Unix()))
		binary.LittleEndian.PutUint64(raw[8:], uint64(e.Time.Nanosecond()/1000))
		binary.LittleEndian.PutUint16(raw[16:], e.Type)
		binary.LittleEndian.PutUint16(raw[18:], e.Code)
		binary.LittleEndian.PutUint32(raw[20:], uint32(e.Value))
		b.Write(raw[:])
	}
	return b.Bytes()
}

// A hat move, framed by EV_SYN, as the DS+'s D-pad sends it, read whole across short reads.
func TestReadEvents(t *testing.T) {
	t0 := time.Unix(1796008189, 686000000)
	want := []Event{
		{t0, evAbs, 17, -1}, {t0, evSyn, synReport, 0},
		{t0.Add(120 * time.Millisecond), evAbs, 17, 0}, {t0.Add(120 * time.Millisecond), evSyn, synReport, 0},
	}
	var got []Event
	if err := ReadEvents(&oneByte{b: events(want...)}, func(e Event) { got = append(got, e) }); err != nil {
		t.Fatal(err)
	}
	if len(got) != len(want) {
		t.Fatalf("%d events, want %d", len(got), len(want))
	}
	for i := range want {
		if !got[i].Time.Equal(want[i].Time) || got[i].Type != want[i].Type || got[i].Code != want[i].Code ||
			got[i].Value != want[i].Value {
			t.Errorf("event %d: %+v, want %+v", i, got[i], want[i])
		}
	}
}

// oneByte is a reader that gives its bytes one at a time, as a slow device might.
type oneByte struct{ b []byte }

func (o *oneByte) Read(p []byte) (int, error) {
	if len(o.b) == 0 {
		return 0, os.ErrClosed
	}
	p[0] = o.b[0]
	o.b = o.b[1:]
	return 1, nil
}

// The DS+'s seven input devices as DS-0 listed them: each found by name, the headset's never.
func TestFindInput(t *testing.T) {
	class := t.TempDir()
	for n, name := range []string{"rk805 pwrkey", "gt9xx-0", "headset-keys", "rockchip-rk817 Headset", "adc-keys",
		"ANBERNIC-rk3568-keys", "dierct-keys-polled"} {
		d := filepath.Join(class, "event"+string(rune('0'+n)), "device")
		if err := os.MkdirAll(d, 0o755); err != nil {
			t.Fatal(err)
		}
		os.WriteFile(filepath.Join(d, "name"), []byte(name+"\n"), 0o644)
	}
	os.MkdirAll(filepath.Join(class, "input5"), 0o755) // not an event device
	os.MkdirAll(filepath.Join(class, "mouse0"), 0o755)
	for _, c := range []struct {
		what  string
		match func(string) bool
		want  string
	}{
		{"the gamepad", GamepadName, "/dev/input/event5"},
		{"the touch panel", TouchName, "/dev/input/event1"},
		{"adc-keys", ADCKeysName, "/dev/input/event4"},
		{"the power key", PowerKeyName, "/dev/input/event0"},
		{"nothing by that name", exact("headset"), ""},
	} {
		if got := FindInput(class, "/dev/input", c.match); got != c.want {
			t.Errorf("%s: %q, want %q", c.what, got, c.want)
		}
	}
	if !TouchName("Goodix Capacitive TouchScreen") || TouchName("headset-keys") {
		t.Error("the touch panel's other names")
	}
	// Event numbers in number order, not as the folder lists them: event10 after event9.
	for _, n := range []string{"event10", "event9"} {
		d := filepath.Join(class, n, "device")
		os.MkdirAll(d, 0o755)
		os.WriteFile(filepath.Join(d, "name"), []byte("twin\n"), 0o644)
	}
	if got := FindInput(class, "/dev/input", exact("twin")); got != "/dev/input/event9" {
		t.Errorf("two by one name: %q, want event9", got)
	}
}
