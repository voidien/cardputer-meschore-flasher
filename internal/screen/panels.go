package screen

import (
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"

	tea "github.com/charmbracelet/bubbletea"

	"meshflash/internal/screen/wl"
)

// The RG DS Plus's defaults (DS-0, 30 Nov 2026): Weston's socket, the Swap Screens switch, and its two backlights,
// backlight on the bottom panel and backlight1 on the top (research D23, C10).
const (
	DefaultWayland     = "/var/run/wayland-0"
	DefaultSwapFile    = "/sys/class/anbernic_misc/lcdswap"
	DefaultTopLight    = "/sys/class/backlight/backlight1"
	DefaultBottomLight = "/sys/class/backlight/backlight"
	// TopScale is the top panel's glyph scale: Terminus 6×12 at 3 gives 56×21 cells (SPEC.md 11, 8.1.2).
	TopScale = 3
)

// PanelOptions say where the RG DS Plus's compositor, input devices and lights are. The zero value is the DS+'s
// own, found as DS-0 read them.
type PanelOptions struct {
	// Wayland is the compositor's socket; "" is $XDG_RUNTIME_DIR/$WAYLAND_DISPLAY when both are set, else
	// DefaultWayland.
	Wayland string
	// Gamepad, Touch, PowerKey and Return (adc-keys) are event devices (FIFOs of events, for testing); "" finds each
	// by name under InputClass, never by number. A device not found is logged and the rest go on.
	Gamepad, Touch, PowerKey, Return string
	Log                              io.Writer
	// Lock is sent once Select has been held HoldToLock, and on a press of Power: the screen lock (internal/ui's
	// LockMsg). nil: neither locks.
	Lock       tea.Msg
	HoldToQuit time.Duration // B held this long quits; default 3 s
	HoldToLock time.Duration // Select held this long sends Lock; default 3 s
	// SwapFile is Swap Screens' switch: "1" puts the top picture on the second output and the keys on the first,
	// as rgds-terminal does (research D9). "" is DefaultSwapFile.
	SwapFile string
	// TopLight and BottomLight are the panels' backlight folders, switched off while the screens are dark (the lock,
	// the lid shut) and on again before RunPanels returns. A folder under /sys is used only when Real is set, so a
	// run against a fake compositor never touches a real light. "" is the DS+'s own when Real, else none.
	TopLight, BottomLight string
	// Real says the compositor is the DS+'s own: internal/app sets it only on a detected RG DS Plus with the
	// default socket.
	Real bool
	// Rumble, when set, is a short buzz on each key tapped on the bottom panel (8.3.4).
	Rumble func()
	// Slept, when set, is the message sent to the model after the DS+ has been asleep, with how long (watchSleep):
	// internal/ui's SleptMsg. The sleep is logged either way.
	Slept func(time.Duration) tea.Msg

	// For this package's tests: a connection to a fake compositor, readers in place of the devices, fake lights,
	// and a virtual clock for the holds and repeats.
	conn   *wl.Conn
	inputs map[string]io.ReadCloser // "gamepad", "touch", "power"
	lights [2]Backlight
	after  afterFunc
	clocks func() (boot, mono time.Duration)
}

// WaylandSocket is the compositor's socket a PanelOptions with no Wayland connects to:
// $XDG_RUNTIME_DIR/$WAYLAND_DISPLAY when both are set (an Apps program has them, DS-0's C15), else DefaultWayland.
func WaylandSocket() string {
	if d, n := os.Getenv("XDG_RUNTIME_DIR"), os.Getenv("WAYLAND_DISPLAY"); d != "" && n != "" {
		return filepath.Join(d, n)
	}
	return DefaultWayland
}

func (o *PanelOptions) defaults() {
	if o.Wayland == "" {
		o.Wayland = WaylandSocket()
	}
	if o.Log == nil {
		o.Log = io.Discard
	}
	if o.HoldToQuit <= 0 {
		o.HoldToQuit = 3 * time.Second
	}
	if o.HoldToLock <= 0 {
		o.HoldToLock = 3 * time.Second
	}
	if o.SwapFile == "" {
		o.SwapFile = DefaultSwapFile
	}
	if o.Real {
		if o.TopLight == "" {
			o.TopLight = DefaultTopLight
		}
		if o.BottomLight == "" {
			o.BottomLight = DefaultBottomLight
		}
	}
}

// light is a panel's backlight: a test's, else the folder named, a real one under /sys only when Real.
func (o *PanelOptions) light(i int, dir string) Backlight {
	switch {
	case o.lights[i] != nil:
		return o.lights[i]
	case dir == "":
		return &noBacklight{why: "no backlight given", log: o.Log}
	case underSys(dir) && !o.Real:
		return &noBacklight{why: dir + " is a real backlight and this isn't the DS+'s own compositor", log: o.Log}
	}
	return NewSysBacklight(dir, o.Log)
}

// pickPanels says which output shows the screens and which the keys: the first is the top panel on the stock DS+
// (research D6, D8: DSI-1 at 0,0; DS-3 confirms it on the panels), unless Swap Screens is on.
func pickPanels(outs []*wl.Output, swapped bool) (top, bottom *wl.Output) {
	if swapped {
		return outs[1], outs[0]
	}
	return outs[0], outs[1]
}

// RunPanels runs a Bubble Tea model on the RG DS Plus until it quits, B is held, the compositor closes its windows,
// or the program gets SIGTERM: the model's screens on the top panel at TopScale, the keypad on the bottom one, each a
// fullscreen window on the stock Weston (SPEC.md 11, 8.1.1). It reads the gamepad (Pad), the touch panel (Touch, into
// the Keypad) and the power key (PowerKey): Power locks, and while the lid is shut both panels are dark, a flash or
// setup carrying on. While the model is Dark (the lock) both panels are drawn black and their lights are off;
// however RunPanels ends, both lights are on again before it returns, and closing the windows shows the menu again.
// It returns the final model, unwrapped.
func RunPanels(m tea.Model, o PanelOptions) (tea.Model, error) {
	o.defaults()
	font, err := BuiltinFont()
	if err != nil {
		return m, fmt.Errorf("loading the font: %w", err)
	}
	font.AddStandIns()
	conn := o.conn
	if conn == nil {
		if conn, err = wl.Dial(o.Wayland); err != nil {
			return m, fmt.Errorf("connecting to the compositor at %s: %w", o.Wayland, err)
		}
	}
	defer conn.Close()
	outs := conn.Outputs()
	if len(outs) < 2 {
		return m, fmt.Errorf("the compositor shows %d screens; meshflash needs the DS+'s two", len(outs))
	}
	swap, _ := os.ReadFile(o.SwapFile)
	topOut, botOut := pickPanels(outs, strings.TrimSpace(string(swap)) == "1")
	fmt.Fprintf(o.Log, "screens: %s on %s (%d×%d), the keys on %s\n", "meshflash", topOut.Name, topOut.Width,
		topOut.Height, botOut.Name)
	top, err := conn.NewWindow(topOut, "MeshFlash")
	if err != nil {
		return m, err
	}
	defer top.Close()
	bottom, err := conn.NewWindow(botOut, "MeshFlash keys")
	if err != nil {
		return m, err
	}
	defer bottom.Close()
	geo := func(w *wl.Window) Geometry {
		return Geometry{Width: w.Width, Height: w.Height, Stride: w.Stride, Format: XRGB8888}
	}
	sTop, err := NewScaledScreen(top, geo(top), font, TopScale)
	if err != nil {
		return m, err
	}
	sBot, err := NewScaledScreen(bottom, geo(bottom), font, KeypadScale)
	if err != nil {
		return m, err
	}
	pn := &panels{top: sTop, bottom: sBot, topWin: top, botWin: bottom, keypad: NewKeypad(sBot.Cols, sBot.Rows),
		lights: [2]Backlight{o.light(0, o.TopLight), o.light(1, o.BottomLight)}, log: o.Log, rumble: o.Rumble,
		events: make(chan struct{}, 1)}

	frames := make(chan frame, 1)
	p := tea.NewProgram(tap{Model: m, frames: frames}, tea.WithInput(nil), tea.WithOutput(io.Discard),
		tea.WithoutSignalHandler())
	defer onSignals(p.Quit)()
	defer quietTerminal(int(os.Stdin.Fd()))()
	pn.send, pn.quit = p.Send, p.Quit

	drawn := make(chan struct{})
	go func() {
		defer close(drawn)
		pn.run(frames)
	}()
	go p.Send(tea.WindowSizeMsg{Width: sTop.Cols, Height: sTop.Rows})

	pad := &Pad{Send: p.Send, Quit: p.Quit, Lock: o.Lock, QuitHold: o.HoldToQuit, LockHold: o.HoldToLock,
		after: o.after}
	clocks, after := o.clocks, o.after
	if clocks == nil {
		clocks = systemClocks
	}
	if after == nil {
		after = realAfter
	}
	defer watchSleep(clocks, after, func(d time.Duration) {
		fmt.Fprintf(o.Log, "sleep: the DS+ was asleep for %v\n", d.Round(time.Second))
		if o.Slept != nil {
			p.Send(o.Slept(d))
		}
	})()
	power := PowerKey{Lid: pn.lid, Power: func() {
		if o.Lock != nil {
			p.Send(o.Lock)
		}
	}}
	touch := &Touch{Width: bottom.Width, Height: bottom.Height, MaxX: int32(bottom.Width), MaxY: int32(bottom.Height),
		OnTap: pn.tap}
	var inputs []io.Closer
	open := func(name, path string, match func(string) bool) io.ReadCloser {
		if r := o.inputs[name]; r != nil {
			return r
		}
		if o.inputs != nil {
			return nil // a test gives each input it means to use
		}
		if path == "" {
			if path = FindInput(InputClass, "/dev/input", match); path == "" {
				fmt.Fprintf(o.Log, "input: no %s found\n", name)
				return nil
			}
		}
		f, err := os.Open(path)
		if err != nil {
			fmt.Fprintf(o.Log, "input: %s: %v\n", name, err)
			return nil
		}
		if name == "touch" {
			if lo, hi, err := AbsRange(f, absMTPositionX); err == nil && hi > lo {
				touch.MinX, touch.MaxX = lo, hi
			}
			if lo, hi, err := AbsRange(f, absMTPositionY); err == nil && hi > lo {
				touch.MinY, touch.MaxY = lo, hi
			}
		}
		return f
	}
	for _, in := range []struct {
		name, path string
		match      func(string) bool
		fn         func(Event)
	}{
		{"gamepad", o.Gamepad, GamepadName, pad.Event},
		{"touch", o.Touch, TouchName, touch.Event},
		{"power", o.PowerKey, PowerKeyName, power.Event},
		{"return", o.Return, ADCKeysName, pad.ReturnEvent},
	} {
		r := open(in.name, in.path, in.match)
		if r == nil {
			continue
		}
		inputs = append(inputs, r)
		go func(name string, r io.Reader, fn func(Event)) {
			defer func() {
				if rec := recover(); rec != nil {
					fmt.Fprintf(o.Log, "input: %s stopped: %v\n", name, rec)
				}
			}()
			if err := ReadEvents(r, fn); err != nil {
				fmt.Fprintf(o.Log, "input: %s: %v\n", name, err)
			}
		}(in.name, r, in.fn)
	}

	final, err := p.Run()
	for _, c := range inputs {
		c.Close()
	}
	close(frames)
	<-drawn
	pn.leave()
	return Unwrap(final), err
}

// panels is what the drawing goroutine keeps: the two screens, the keypad, the lights, and whether the lid is shut.
// Taps and the lid come from the input goroutines; everything else from the frames, on the drawing goroutine alone.
type panels struct {
	top, bottom    *Screen
	topWin, botWin *wl.Window
	keypad         *Keypad
	lights         [2]Backlight
	log            io.Writer
	rumble         func()
	send           func(tea.Msg)
	quit           func()

	mu      sync.Mutex
	events  chan struct{} // something for run to look at: a tap or the lid
	taps    []Tap
	lidShut bool
	// dark says the panels are dark now (the model's lock, or the lid), as run last drew them: a tap that comes
	// meanwhile is dropped as it comes, so one made with the lid shut never types once it opens.
	dark bool
}

// tap and lid are called from the input goroutines: they hand over and wake the drawing goroutine.
func (pn *panels) tap(t Tap) {
	pn.mu.Lock()
	if pn.dark || pn.lidShut {
		pn.mu.Unlock()
		return // a tap on a dark panel does nothing
	}
	pn.taps = append(pn.taps, t)
	pn.mu.Unlock()
	pn.wake()
}

// setDark keeps what run drew for tap to see.
func (pn *panels) setDark(d bool) {
	pn.mu.Lock()
	pn.dark = d
	pn.mu.Unlock()
}

func (pn *panels) lid(closed bool) {
	pn.mu.Lock()
	pn.lidShut = closed
	pn.mu.Unlock()
	fmt.Fprintf(pn.log, "lid: %s\n", map[bool]string{true: "closed: both screens dark, what runs carries on",
		false: "opened"}[closed])
	pn.wake()
}

func (pn *panels) wake() {
	select {
	case pn.events <- struct{}{}:
	default:
	}
}

// run draws until frames is closed: each frame on the top panel and, when it changes, the keypad on the bottom;
// both black and their lights off while the model is dark or the lid shut; a tap on the keypad sent to the model.
func (pn *panels) run(frames <-chan frame) {
	defer func() {
		if r := recover(); r != nil {
			pn.lightsOn()
			fmt.Fprintln(pn.log, "screen: drawing stopped:", r)
			for range frames {
			}
		}
	}()
	pn.clear()
	pn.drawKeypad()
	var last frame
	dark := false
	show := func() {
		pn.mu.Lock()
		shut := pn.lidShut
		pn.mu.Unlock()
		if last.dark || shut {
			if !dark {
				dark = true
				pn.setDark(true)
				pn.blank()
				pn.lightsOff()
			}
			return
		}
		pn.draw(pn.top, Parse(last.view, pn.top.Cols, pn.top.Rows), pn.topWin)
		if pn.keypad.Show(last.typing, last.password, last.hint) || dark {
			pn.drawKeypad()
		}
		if dark {
			dark = false
			pn.setDark(false)
			pn.lightsOn()
		}
	}
	for {
		select {
		case f, ok := <-frames:
			if !ok {
				return
			}
			last = f
			show()
			if pn.topWin.Closed() || pn.botWin.Closed() {
				pn.quit() // the compositor closed a window: Weston itself is going
			}
		case <-pn.events:
			pn.mu.Lock()
			taps := pn.taps
			pn.taps = nil
			pn.mu.Unlock()
			show()
			if dark {
				continue // a tap on a dark panel does nothing
			}
			for _, t := range taps {
				pn.tapKey(t)
			}
		}
	}
}

// tapKey sends what the keypad key under a tap sends, with a buzz for a key hit, and redraws the keypad: Shift or
// the symbols page may have changed its labels (Draw writes only the rows that changed, and nothing when none did).
func (pn *panels) tapKey(t Tap) {
	b := pn.bottom
	if t.From.X < b.left || t.From.Y < b.top || t.To.X < b.left || t.To.Y < b.top {
		return
	}
	fx, fy := (t.From.X-b.left)/b.cw, (t.From.Y-b.top)/b.ch
	tx, ty := (t.To.X-b.left)/b.cw, (t.To.Y-b.top)/b.ch
	hit := pn.keypad.at(fx, fy)
	if hit == nil || hit != pn.keypad.at(tx, ty) {
		return
	}
	if pn.rumble != nil {
		pn.rumble()
	}
	if msg, ok := pn.keypad.Tap(fx, fy, tx, ty); ok {
		pn.send(msg)
	}
	pn.drawKeypad()
}

func (pn *panels) draw(s *Screen, g Grid, w *wl.Window) {
	if err := s.Draw(g); err != nil {
		fmt.Fprintln(pn.log, "screen:", err)
	}
	if err := w.Flush(); err != nil {
		fmt.Fprintln(pn.log, "screen:", err)
	}
}

func (pn *panels) drawKeypad() { pn.draw(pn.bottom, pn.keypad.Grid(), pn.botWin) }

func (pn *panels) clear() {
	for _, s := range []struct {
		s *Screen
		w *wl.Window
	}{{pn.top, pn.topWin}, {pn.bottom, pn.botWin}} {
		if err := s.s.Clear(); err != nil {
			fmt.Fprintln(pn.log, "screen:", err)
		}
		if err := s.w.Flush(); err != nil {
			fmt.Fprintln(pn.log, "screen:", err)
		}
	}
}

// blank draws both panels black: what the lights going off leaves, and all there is if they can't.
func (pn *panels) blank() {
	pn.draw(pn.top, NewGrid(pn.top.Cols, pn.top.Rows), pn.topWin)
	pn.draw(pn.bottom, NewGrid(pn.bottom.Cols, pn.bottom.Rows), pn.botWin)
}

func (pn *panels) lightsOff() {
	for _, l := range pn.lights {
		l.Off()
	}
}

func (pn *panels) lightsOn() {
	for _, l := range pn.lights {
		l.On()
	}
}

// leave ends a run: both lights on first, then the windows go (RunPanels closes them), showing the menu again.
func (pn *panels) leave() { pn.lightsOn() }
