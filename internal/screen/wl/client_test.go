package wl_test

import (
	"bytes"
	"slices"
	"strings"
	"testing"

	"meshflash/internal/screen/wl"
	"meshflash/internal/screen/wl/wltest"
)

func connect(t *testing.T) (*wltest.Compositor, *wl.Conn) {
	t.Helper()
	fake, sock := wltest.New(t, wltest.DSPlus)
	c, err := wl.NewConn(sock)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { c.Close() })
	return fake, c
}

// The DS+'s two panels as Weston 14 lists them: wl_output version 3 with no name, the names through zxdg_output_v1.
func TestOutputs(t *testing.T) {
	_, c := connect(t)
	outs := c.Outputs()
	if len(outs) != 2 {
		t.Fatalf("%d outputs", len(outs))
	}
	for i, want := range wltest.DSPlus {
		o := outs[i]
		if o.Name != want.Name || o.X != want.X || o.Y != want.Y || o.Width != 1024 || o.Height != 768 {
			t.Errorf("output %d: %+v, want %+v", i, *o, want)
		}
	}
}

func TestWindowDrawsAndFlushes(t *testing.T) {
	fake, c := connect(t)
	w, err := c.NewWindow(c.Outputs()[1], "MeshFlash")
	if err != nil {
		t.Fatal(err)
	}
	if w.Width != 1024 || w.Height != 768 || w.Stride != 4096 {
		t.Fatalf("window %d×%d, stride %d", w.Width, w.Height, w.Stride)
	}
	reqs := strings.Join(fake.Requests(), " ")
	for _, want := range []string{"xdg_toplevel@", ".set_fullscreen", ".set_app_id", ".ack_configure"} {
		if !strings.Contains(reqs, want) {
			t.Errorf("no %s in %s", want, reqs)
		}
	}
	row := func(y int, b byte) {
		t.Helper()
		if _, err := w.WriteAt(bytes.Repeat([]byte{b}, w.Stride), int64(y*w.Stride)); err != nil {
			t.Fatal(err)
		}
	}
	row(5, 0x11)
	row(6, 0x11)
	if err := w.Flush(); err != nil {
		t.Fatal(err)
	}
	row(10, 0x22)
	if err := w.Flush(); err != nil {
		t.Fatal(err)
	}
	if err := w.Flush(); err != nil { // nothing written: nothing sent
		t.Fatal(err)
	}
	if err := c.Sync(); err != nil {
		t.Fatal(err)
	}
	frames := fake.Frames()
	if len(frames) != 2 {
		t.Fatalf("%d frames, want 2", len(frames))
	}
	f1, f2 := frames[0], frames[1]
	if f1.Output != "DSI-2" || f1.Width != 1024 || f1.Height != 768 {
		t.Errorf("frame 1 on %q, %d×%d", f1.Output, f1.Width, f1.Height)
	}
	if !slices.Equal(f1.Damage, [][4]int32{{0, 5, 1024, 2}}) || !slices.Equal(f2.Damage, [][4]int32{{0, 10, 1024, 1}}) {
		t.Errorf("damage %v then %v", f1.Damage, f2.Damage)
	}
	if f1.Buffer == f2.Buffer {
		t.Error("both frames in one buffer: the second was written while the compositor held the first")
	}
	at := func(f wltest.Frame, y int) byte { return f.Pixels[y*f.Stride] }
	if at(f1, 5) != 0x11 || at(f1, 10) != 0 || at(f2, 5) != 0x11 || at(f2, 6) != 0x11 || at(f2, 10) != 0x22 {
		t.Errorf("frame 2 lacks frame 1's rows, or frame 1 has frame 2's: %x %x | %x %x %x",
			at(f1, 5), at(f1, 10), at(f2, 5), at(f2, 6), at(f2, 10))
	}
	if _, err := w.WriteAt(make([]byte, 8), int64(w.Stride*w.Height-4)); err == nil {
		t.Error("a write past the window's end was taken")
	}
	if err := w.Close(); err != nil {
		t.Fatal(err)
	}
}

// An unanswered ping makes Weston mark the window unresponsive: the client answers each with its serial.
func TestPingIsAnswered(t *testing.T) {
	fake, c := connect(t)
	fake.Ping(41)
	fake.Ping(42)
	// The first sync passes the pings, so the pongs were sent before its answer; the second, after them.
	for i := 0; i < 2; i++ {
		if err := c.Sync(); err != nil {
			t.Fatal(err)
		}
	}
	if got := fake.Pongs(); !slices.Equal(got, []uint32{41, 42}) {
		t.Errorf("pongs %v", got)
	}
}

// The compositor's close request is kept for the run loop to see.
func TestCloseRequest(t *testing.T) {
	fake, c := connect(t)
	w, err := c.NewWindow(c.Outputs()[0], "MeshFlash")
	if err != nil {
		t.Fatal(err)
	}
	fake.Close()
	if err := c.Sync(); err != nil {
		t.Fatal(err)
	}
	if !w.Closed() {
		t.Error("the close request wasn't seen")
	}
}
