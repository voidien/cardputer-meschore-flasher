package screen

import (
	"bytes"
	"io"
	"strings"
	"sync"
	"testing"
	"time"

	tea "github.com/charmbracelet/bubbletea"

	"meshflash/internal/screen/wl"
	"meshflash/internal/screen/wl/wltest"
)

// panelModel shows what it was sent, says a text box is open once u is sent, goes dark when locked, and quits on ?.
type panelModel struct {
	got    []string
	typing bool
	dark   bool
}

func (m *panelModel) Init() tea.Cmd { return nil }

func (m *panelModel) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.KeyMsg:
		m.got = append(m.got, msg.String())
		switch {
		case m.dark:
			m.dark = false // any key wakes it, in this model
		case msg.String() == "u":
			m.typing = true // a text box opens
		case msg.String() == "?":
			return m, tea.Quit
		}
	case lockTestMsg:
		m.got = append(m.got, "LOCK")
		m.dark = true
	case sleptTestMsg:
		m.got = append(m.got, "SLEPT-"+time.Duration(msg).String())
	}
	return m, nil
}

func (m *panelModel) View() string { return "got: " + strings.Join(m.got, " ") }
func (m *panelModel) Dark() bool   { return m.dark }
func (m *panelModel) Panel() (bool, bool, string) {
	return m.typing, false, "enter ok  u update  ? help"
}

type panelLight struct {
	mu  sync.Mutex
	off bool
	log []string
}

func (l *panelLight) Off() { l.mu.Lock(); l.off = true; l.log = append(l.log, "off"); l.mu.Unlock() }
func (l *panelLight) On()  { l.mu.Lock(); l.off = false; l.log = append(l.log, "on"); l.mu.Unlock() }
func (l *panelLight) isOff() bool {
	l.mu.Lock()
	defer l.mu.Unlock()
	return l.off
}

// panelRig is RunPanels against the fake compositor with three pipes for the inputs.
type panelRig struct {
	t                     *testing.T
	fake                  *wltest.Compositor
	conn                  *wl.Conn
	gamepad, touch, power *io.PipeWriter
	lights                [2]*panelLight
	model                 *panelModel
	done                  chan error
	log                   *bytes.Buffer
	logMu                 sync.Mutex
}

// sleptTestMsg is what the rig's PanelOptions.Slept sends.
type sleptTestMsg time.Duration

// newPanelRig starts RunPanels; opts change its options first. Its clocks never sleep unless a test's opts give
// clocks that do, so a real suspend of the machine running the tests tells the model nothing.
func newPanelRig(t *testing.T, opts ...func(*PanelOptions)) *panelRig {
	t.Helper()
	fake, sock := wltest.New(t, wltest.DSPlus)
	conn, err := wl.NewConn(sock)
	if err != nil {
		t.Fatal(err)
	}
	r := &panelRig{t: t, fake: fake, conn: conn, model: &panelModel{}, done: make(chan error, 1),
		lights: [2]*panelLight{{}, {}}, log: &bytes.Buffer{}}
	inputs := map[string]io.ReadCloser{}
	for name, w := range map[string]**io.PipeWriter{"gamepad": &r.gamepad, "touch": &r.touch, "power": &r.power} {
		pr, pw := io.Pipe()
		inputs[name], *w = pr, pw
	}
	o := PanelOptions{Log: lockedWriter{r}, Lock: lockTestMsg{}, SwapFile: "/nonexistent", conn: conn,
		inputs: inputs, lights: [2]Backlight{r.lights[0], r.lights[1]},
		clocks: func() (time.Duration, time.Duration) { return time.Hour, time.Hour }}
	for _, f := range opts {
		f(&o)
	}
	go func() {
		_, err := RunPanels(r.model, o)
		r.done <- err
	}()
	return r
}

type lockedWriter struct{ r *panelRig }

func (w lockedWriter) Write(p []byte) (int, error) {
	w.r.logMu.Lock()
	defer w.r.logMu.Unlock()
	return w.r.log.Write(p)
}

// until waits, a compositor round trip at a time, for ok; it fails the test after a guard that a passing test never
// waits out.
func (r *panelRig) until(what string, ok func() bool) {
	r.t.Helper()
	deadline := time.Now().Add(10 * time.Second)
	for !ok() {
		if time.Now().After(deadline) {
			r.t.Fatalf("waited 10 s for %s", what)
		}
		r.conn.Sync()
	}
}

// last is the latest picture committed on output.
func (r *panelRig) last(output string) (wltest.Frame, bool) {
	fs := r.fake.Frames()
	for i := len(fs) - 1; i >= 0; i-- {
		if fs[i].Output == output {
			return fs[i], true
		}
	}
	return wltest.Frame{}, false
}

// picture is what a panel at scale shows for g, drawn the way RunPanels draws it.
func picture(t *testing.T, scale int, g func(cols, rows int) Grid) []byte {
	t.Helper()
	geo := Geometry{Width: 1024, Height: 768, Stride: 4096, Format: XRGB8888}
	fb := &memFB{b: make([]byte, 4096*768)}
	f, err := BuiltinFont()
	if err != nil {
		t.Fatal(err)
	}
	f.AddStandIns()
	s, err := NewScaledScreen(fb, geo, f, scale)
	if err != nil {
		t.Fatal(err)
	}
	s.Clear()
	s.Draw(g(s.Cols, s.Rows))
	return fb.b
}

func (r *panelRig) shows(output string, want []byte) bool {
	f, ok := r.last(output)
	return ok && bytes.Equal(f.Pixels, want)
}

func topView(view string) func(cols, rows int) Grid {
	return func(cols, rows int) Grid { return Parse(view, cols, rows) }
}

func keypadFor(typing bool, hint string) func(cols, rows int) Grid {
	return func(cols, rows int) Grid {
		k := NewKeypad(cols, rows)
		k.Show(typing, false, hint)
		return k.Grid()
	}
}

func blackGrid(cols, rows int) Grid { return NewGrid(cols, rows) }

func (r *panelRig) send(w *io.PipeWriter, evs ...Event) {
	r.t.Helper()
	if _, err := w.Write(events(evs...)); err != nil {
		r.t.Fatal(err)
	}
}

func syn() Event { return Event{Type: evSyn} }

// tapAt taps the bottom panel at a cell (42×16 at 4×: cells of 24×48 px, from 0,0), as the DS+'s panel sends it.
func (r *panelRig) tapAt(col, row int) {
	x, y := int32(col*24+12), int32(row*48+24)
	t0 := time.Unix(1796010000, 0)
	at := func(ms int, e Event) Event { e.Time = t0.Add(time.Duration(ms) * time.Millisecond); return e }
	r.send(r.touch, at(0, abs(absMTSlot, 0)), at(0, abs(absMTTrackingID, 1)), at(0, abs(absMTPositionX, x)),
		at(0, abs(absMTPositionY, y)), at(0, Event{Type: evSyn}), at(80, abs(absMTTrackingID, -1)),
		at(80, Event{Type: evSyn}))
}

func TestRunPanels(t *testing.T) {
	r := newPanelRig(t)
	const hint = "enter ok  u update  ? help"
	r.until("the first pictures", func() bool {
		return r.shows("DSI-1", picture(t, TopScale, topView("got: "))) &&
			r.shows("DSI-2", picture(t, KeypadScale, keypadFor(false, hint)))
	})

	// A on the gamepad is Enter.
	r.send(r.gamepad, Event{Type: evKey, Code: padA, Value: 1}, syn(), Event{Type: evKey, Code: padA, Value: 0}, syn())
	r.until("Enter from A", func() bool { return r.shows("DSI-1", picture(t, TopScale, topView("got: enter"))) })

	// A tap on the keypad's second button (u: cells 15 to 27 of rows 1 and 2) is u, and opens a text box: the
	// keyboard shows. Its q is the second row's first key (cells 1 to 3 of rows 4 and 5).
	r.tapAt(16, 1)
	r.until("u from the keypad, and the keyboard", func() bool {
		return r.shows("DSI-1", picture(t, TopScale, topView("got: enter u"))) &&
			r.shows("DSI-2", picture(t, KeypadScale, keypadFor(true, "")))
	})
	r.tapAt(2, 4)
	r.until("q typed", func() bool { return r.shows("DSI-1", picture(t, TopScale, topView("got: enter u q"))) })

	// The lid shut: both panels black, both lights off; a tap meanwhile does nothing; open: the pictures and the
	// lights back.
	r.send(r.power, Event{Type: evKey, Code: keyLidClosed, Value: 1}, syn())
	r.until("both panels dark", func() bool {
		return r.shows("DSI-1", picture(t, TopScale, blackGrid)) && r.shows("DSI-2", picture(t, KeypadScale, blackGrid)) &&
			r.lights[0].isOff() && r.lights[1].isOff()
	})
	r.tapAt(2, 4)
	// A second write returns only once the touch reader has read again, so the tap has been handled (dropped)
	// before the lid opens.
	r.send(r.touch, syn())
	r.send(r.power, Event{Type: evKey, Code: keyLidOpened, Value: 1}, syn())
	r.until("the pictures back", func() bool {
		return r.shows("DSI-1", picture(t, TopScale, topView("got: enter u q"))) &&
			r.shows("DSI-2", picture(t, KeypadScale, keypadFor(true, ""))) && !r.lights[0].isOff() &&
			!r.lights[1].isOff()
	})

	// Power locks: the model goes dark, and so do both panels; B wakes it, in this model.
	r.send(r.power, Event{Type: evKey, Code: keyPower, Value: 1}, syn())
	r.until("dark after Power", func() bool { return r.lights[0].isOff() && r.lights[1].isOff() })
	r.send(r.gamepad, Event{Type: evKey, Code: padB, Value: 1}, syn(), Event{Type: evKey, Code: padB, Value: 0}, syn())
	r.until("lit after B", func() bool {
		return !r.lights[0].isOff() && r.shows("DSI-1", picture(t, TopScale, topView("got: enter u q LOCK esc")))
	})

	// X is ?, which this model quits on: RunPanels returns, the windows gone and both lights on.
	r.send(r.gamepad, Event{Type: evKey, Code: padX, Value: 1}, syn())
	select {
	case err := <-r.done:
		if err != nil {
			t.Fatal(err)
		}
	case <-time.After(10 * time.Second):
		t.Fatal("RunPanels didn't end on the model's quit")
	}
	r.fake.Wait()
	var destroyed []string
	for _, req := range r.fake.Requests() {
		if strings.HasSuffix(req, ".destroy") {
			destroyed = append(destroyed, req[:strings.Index(req, "@")])
		}
	}
	if got := strings.Join(destroyed, " "); got != "xdg_toplevel xdg_surface wl_buffer wl_buffer wl_shm_pool "+
		"wl_surface xdg_toplevel xdg_surface wl_buffer wl_buffer wl_shm_pool wl_surface" {
		t.Errorf("the windows' objects destroyed: %s", got)
	}
	for i, l := range r.lights {
		if l.isOff() {
			t.Errorf("light %d left off", i)
		}
	}
	r.logMu.Lock()
	defer r.logMu.Unlock()
	if s := r.log.String(); !strings.Contains(s, "lid: closed") || !strings.Contains(s, "on DSI-1") {
		t.Errorf("the log: %s", s)
	}
}

// Swap Screens on: the screens on the second output, the keys on the first (research D9).
func TestPickPanels(t *testing.T) {
	a, b := &wl.Output{Name: "DSI-1"}, &wl.Output{Name: "DSI-2"}
	if top, bot := pickPanels([]*wl.Output{a, b}, false); top != a || bot != b {
		t.Error("not swapped: the first output should be the top")
	}
	if top, bot := pickPanels([]*wl.Output{a, b}, true); top != b || bot != a {
		t.Error("swapped: the second output should be the top")
	}
}

// After a sleep the model is told how long it was (PanelOptions.Slept), and screen.log says so.
func TestRunPanelsSleep(t *testing.T) {
	vt := &virtualTimers{}
	c := &fakeClocks{boot: time.Hour, mono: time.Minute}
	r := newPanelRig(t, func(o *PanelOptions) {
		o.after, o.clocks = vt.after, c.read
		o.Slept = func(d time.Duration) tea.Msg { return sleptTestMsg(d) }
	})
	r.until("the first picture", func() bool { return r.shows("DSI-1", picture(t, TopScale, topView("got: "))) })
	c.sleep(2*time.Minute + 10*time.Second)
	c.awake(vt, sleepEvery)
	r.until("the sleep told", func() bool {
		return r.shows("DSI-1", picture(t, TopScale, topView("got: SLEPT-2m10s")))
	})
	r.send(r.gamepad, Event{Type: evKey, Code: padX, Value: 1}, syn())
	select {
	case err := <-r.done:
		if err != nil {
			t.Fatal(err)
		}
	case <-time.After(10 * time.Second):
		t.Fatal("RunPanels didn't end on the model's quit")
	}
	r.logMu.Lock()
	defer r.logMu.Unlock()
	if s := r.log.String(); !strings.Contains(s, "sleep: the DS+ was asleep for 2m10s") {
		t.Errorf("the log: %s", s)
	}
}
