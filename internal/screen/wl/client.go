package wl

import (
	"errors"
	"fmt"
	"net"
	"sync"
	"time"

	"golang.org/x/sys/unix"
)

// The interfaces' versions meshflash binds, at most: wl_compositor 4 for wl_surface.damage_buffer, wl_output 4
// (its name event; Weston 14 offers 3, so the names come from zxdg_output_v1), zxdg_output_manager_v1 2 (its outputs'
// names), the rest their first.
const (
	maxCompositor = 4
	maxOutput     = 4
	maxXDGOutput  = 2
)

// shmXRGB8888 is wl_shm's format for 32-bit pixels, blue, green, red and a byte unused, little-endian: one of the two
// formats every compositor must offer.
const shmXRGB8888 = 1

// roundTrip is how long a request's answer is waited for before the compositor is taken to be gone.
const roundTrip = 5 * time.Second

// Output is one of the compositor's outputs: a panel, on the DS+.
type Output struct {
	id        uint32
	version   uint32
	Name      string // "DSI-1", from wl_output.name (version 4) or zxdg_output_v1.name
	X, Y      int    // where the compositor places it
	Width     int    // its current mode, in pixels
	Height    int
	Transform int32 // wl_output.transform: 0 is none
}

// Conn is a connection to a Wayland compositor.
type Conn struct {
	sock *net.UnixConn
	wmu  sync.Mutex // one message written at a time

	mu       sync.Mutex
	cond     *sync.Cond
	next     uint32
	handlers map[uint32]func(Message)
	err      error // the compositor's protocol error, or how reading ended
	globals  []global
	formats  map[uint32]bool
	outputs  []*Output
	syncs    map[uint32]bool // callbacks of sync requests answered

	compositor, compositorVersion, shm, wmBase, xdgOutputs uint32
	done                                                   chan struct{}
}

type global struct {
	name    uint32
	iface   string
	version uint32
}

// Dial connects to the compositor's socket at path ($XDG_RUNTIME_DIR/$WAYLAND_DISPLAY: /var/run/wayland-0 on the
// DS+, DS-0's C8) and reads its globals and outputs.
func Dial(path string) (*Conn, error) {
	sock, err := net.DialUnix("unix", nil, &net.UnixAddr{Name: path, Net: "unix"})
	if err != nil {
		return nil, err
	}
	return NewConn(sock)
}

// NewConn starts the protocol on an open socket (a fake compositor's, in tests): the registry, then binding what
// meshflash uses, then each output's description. It closes sock if that fails.
func NewConn(sock *net.UnixConn) (*Conn, error) {
	c := &Conn{sock: sock, next: 2, handlers: map[uint32]func(Message){}, formats: map[uint32]bool{},
		syncs: map[uint32]bool{}, done: make(chan struct{})}
	c.cond = sync.NewCond(&c.mu)
	c.handlers[1] = c.display
	go c.read()
	if err := c.start(); err != nil {
		c.Close()
		return nil, err
	}
	return c, nil
}

func (c *Conn) start() error {
	registry := c.newID(c.registryEvent)
	if err := c.send(Message{Object: 1, Opcode: 1, Body: (&Args{}).Uint(registry).Bytes()}); err != nil {
		return err
	}
	if err := c.roundTrip(); err != nil {
		return err
	}
	c.mu.Lock()
	globals := append([]global(nil), c.globals...)
	c.mu.Unlock()
	bind := func(g global, version uint32, h func(Message)) (uint32, error) {
		id := c.newID(h)
		return id, c.send(Message{Object: registry, Opcode: 0,
			Body: (&Args{}).Uint(g.name).String(g.iface).Uint(version).Uint(id).Bytes()})
	}
	var err error
	for _, g := range globals {
		switch g.iface {
		case "wl_compositor":
			c.compositorVersion = min(g.version, maxCompositor)
			c.compositor, err = bind(g, c.compositorVersion, nil)
		case "wl_shm":
			c.shm, err = bind(g, 1, c.shmEvent)
		case "xdg_wm_base":
			c.wmBase, err = bind(g, 1, nil)
			c.mu.Lock()
			c.handlers[c.wmBase] = c.wmBaseEvent
			c.mu.Unlock()
		case "zxdg_output_manager_v1":
			c.xdgOutputs, err = bind(g, min(g.version, maxXDGOutput), nil)
		case "wl_output":
			o := &Output{version: min(g.version, maxOutput)}
			o.id, err = bind(g, o.version, func(m Message) { c.outputEvent(o, m) })
			c.mu.Lock()
			c.outputs = append(c.outputs, o)
			c.mu.Unlock()
		}
		if err != nil {
			return err
		}
	}
	switch {
	case c.compositor == 0:
		return errors.New("wl: the compositor offers no wl_compositor")
	case c.shm == 0:
		return errors.New("wl: the compositor offers no wl_shm")
	case c.wmBase == 0:
		return errors.New("wl: the compositor offers no xdg_wm_base")
	}
	if c.xdgOutputs != 0 {
		for _, o := range c.Outputs() {
			o := o
			id := c.newID(func(m Message) { c.xdgOutputEvent(o, m) })
			err := c.send(Message{Object: c.xdgOutputs, Opcode: 1, Body: (&Args{}).Uint(id).Uint(o.id).Bytes()})
			if err != nil {
				return err
			}
		}
	}
	if err := c.roundTrip(); err != nil {
		return err
	}
	if !c.hasFormat(shmXRGB8888) {
		return errors.New("wl: the compositor's wl_shm offers no XRGB8888")
	}
	return nil
}

// Outputs are the compositor's outputs, in the order it listed them.
func (c *Conn) Outputs() []*Output {
	c.mu.Lock()
	defer c.mu.Unlock()
	return append([]*Output(nil), c.outputs...)
}

// Err is the compositor's protocol error, or how the connection ended; nil while it is up.
func (c *Conn) Err() error {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.err
}

// Close ends the connection: the compositor then drops every object of this client, so what was beneath its
// windows shows again (on the DS+, the stock menu's last picture until it redraws).
func (c *Conn) Close() error {
	err := c.sock.Close()
	<-c.done
	return err
}

func (c *Conn) hasFormat(f uint32) bool {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.formats[f]
}

// newID allocates the next client object id, with h for its events (nil: its events are ignored).
func (c *Conn) newID(h func(Message)) uint32 {
	c.mu.Lock()
	defer c.mu.Unlock()
	id := c.next
	c.next++
	if h != nil {
		c.handlers[id] = h
	}
	return id
}

// send writes one message, with its file descriptors beside it.
func (c *Conn) send(m Message) error {
	if err := c.Err(); err != nil {
		return err
	}
	c.wmu.Lock()
	defer c.wmu.Unlock()
	var oob []byte
	if len(m.FDs) > 0 {
		oob = unix.UnixRights(m.FDs...)
	}
	_, _, err := c.sock.WriteMsgUnix(m.Bytes(), oob, nil)
	return err
}

// Sync waits until the compositor has handled every request sent before it, and this client every event the
// compositor sent before answering.
func (c *Conn) Sync() error { return c.roundTrip() }

// roundTrip sends wl_display.sync and waits for its answer, so every event the requests before it caused has
// been handled.
func (c *Conn) roundTrip() error {
	var id uint32
	id = c.newID(func(m Message) {
		c.mu.Lock()
		c.syncs[id] = true
		c.cond.Broadcast()
		c.mu.Unlock()
	})
	if err := c.send(Message{Object: 1, Opcode: 0, Body: (&Args{}).Uint(id).Bytes()}); err != nil {
		return err
	}
	err := c.wait(func() bool { return c.syncs[id] }, "the compositor's answer", roundTrip)
	c.mu.Lock()
	delete(c.syncs, id) // its delete_id may come first: the answer is kept until read here
	c.mu.Unlock()
	return err
}

// wait waits until ok (called with c.mu held) or the connection ends, for at most d.
func (c *Conn) wait(ok func() bool, what string, d time.Duration) error {
	timer := time.AfterFunc(d, func() {
		c.mu.Lock()
		c.cond.Broadcast()
		c.mu.Unlock()
	})
	defer timer.Stop()
	deadline := time.Now().Add(d)
	c.mu.Lock()
	defer c.mu.Unlock()
	for !ok() {
		if c.err != nil {
			return c.err
		}
		if !time.Now().Before(deadline) {
			return fmt.Errorf("wl: no %s in %v", what, d)
		}
		c.cond.Wait()
	}
	return nil
}

// read handles the compositor's events until the socket closes.
func (c *Conn) read() {
	defer close(c.done)
	buf := make([]byte, 0, 2*maxMessage)
	chunk := make([]byte, maxMessage)
	oob := make([]byte, unix.CmsgSpace(4*28))
	for {
		n, oobn, _, _, err := c.sock.ReadMsgUnix(chunk, oob)
		n, oobn = max(n, 0), max(oobn, 0)
		if oobn > 0 { // meshflash binds nothing that sends a file descriptor; close any that come
			if cmsgs, e := unix.ParseSocketControlMessage(oob[:oobn]); e == nil {
				for _, cm := range cmsgs {
					if fds, e := unix.ParseUnixRights(&cm); e == nil {
						for _, fd := range fds {
							unix.Close(fd)
						}
					}
				}
			}
		}
		buf = append(buf, chunk[:n]...)
		msgs, rest, perr := Split(buf)
		for _, m := range msgs {
			c.mu.Lock()
			h := c.handlers[m.Object]
			c.mu.Unlock()
			if h != nil {
				h(m)
			}
		}
		buf = append(buf[:0], rest...)
		if perr != nil && err == nil {
			err = perr
		}
		if err != nil {
			c.mu.Lock()
			if c.err == nil {
				c.err = fmt.Errorf("wl: the connection ended: %w", err)
			}
			c.cond.Broadcast()
			c.mu.Unlock()
			return
		}
	}
}

// display takes wl_display's events: error (the compositor ends the connection after it) and delete_id.
func (c *Conn) display(m Message) {
	r := NewReader(m.Body)
	switch m.Opcode {
	case 0:
		obj, code, msg := r.Uint(), r.Uint(), r.String()
		c.mu.Lock()
		c.err = fmt.Errorf("wl: the compositor's error %d on object %d: %s", code, obj, msg)
		c.cond.Broadcast()
		c.mu.Unlock()
	case 1:
		id := r.Uint()
		c.mu.Lock()
		delete(c.handlers, id)
		c.mu.Unlock()
	}
}

func (c *Conn) registryEvent(m Message) {
	if m.Opcode != 0 { // global_remove: an output unplugged; the DS+'s panels never are
		return
	}
	r := NewReader(m.Body)
	g := global{name: r.Uint(), iface: r.String(), version: r.Uint()}
	if r.Err == nil {
		c.mu.Lock()
		c.globals = append(c.globals, g)
		c.mu.Unlock()
	}
}

func (c *Conn) shmEvent(m Message) {
	if m.Opcode == 0 {
		f := NewReader(m.Body).Uint()
		c.mu.Lock()
		c.formats[f] = true
		c.mu.Unlock()
	}
}

// wmBaseEvent answers xdg_wm_base.ping at once: an unanswered ping makes Weston mark the window unresponsive.
func (c *Conn) wmBaseEvent(m Message) {
	if m.Opcode == 0 {
		serial := NewReader(m.Body).Uint()
		c.send(Message{Object: c.wmBase, Opcode: 3, Body: (&Args{}).Uint(serial).Bytes()})
	}
}

func (c *Conn) outputEvent(o *Output, m Message) {
	r := NewReader(m.Body)
	c.mu.Lock()
	defer c.mu.Unlock()
	switch m.Opcode {
	case 0: // geometry: x, y, physical size, subpixel, make, model, transform
		x, y := r.Int(), r.Int()
		r.Int() // physical width and height, in mm, and the subpixel layout
		r.Int()
		r.Int()
		_ = r.String() // make and model
		_ = r.String()
		t := r.Int()
		if r.Err == nil {
			o.X, o.Y, o.Transform = int(x), int(y), t
		}
	case 1: // mode: flags, width, height, refresh; the current one (flag 1) is the size
		flags, w, h := r.Uint(), r.Int(), r.Int()
		if r.Err == nil && flags&1 != 0 {
			o.Width, o.Height = int(w), int(h)
		}
	case 4: // name, version 4
		if s := r.String(); r.Err == nil {
			o.Name = s
		}
	}
}

func (c *Conn) xdgOutputEvent(o *Output, m Message) {
	if m.Opcode != 3 { // name, version 2; the logical position is wl_output's geometry's at scale 1
		return
	}
	s := NewReader(m.Body).String()
	c.mu.Lock()
	if o.Name == "" {
		o.Name = s
	}
	c.mu.Unlock()
}
