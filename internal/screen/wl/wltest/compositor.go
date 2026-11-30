// Package wltest is a fake Wayland compositor for tests: it plays the RG DS Plus's Weston 14.0.2 as DS-0 listed it
// (research C9, 30 Nov 2026) on one end of a socket pair, records every request, and keeps a copy of each picture
// a client commits, read from the client's own shared-memory buffers, so a test sees what the panels would show.
// Nothing here reaches a real compositor: the client is given the socket pair's other end.
package wltest

import (
	"errors"
	"fmt"
	"net"
	"os"
	"sync"
	"syscall"
	"testing"

	"golang.org/x/sys/unix"

	"meshflash/internal/screen/wl"
)

// Output is a fake output: the DS+'s are DSI-1 at 0,0 and DSI-2 at 1024,0, each 1024×768, wl_output version 3,
// named only through zxdg_output_v1.
type Output struct {
	Name          string
	X, Y          int
	Width, Height int
}

// DSPlus is the owner's DS+ as DS-0's weston step listed it.
var DSPlus = []Output{{"DSI-1", 0, 0, 1024, 768}, {"DSI-2", 1024, 0, 1024, 768}}

// Frame is one commit with a buffer: which surface, the output its window is fullscreen on, the rows damaged, and
// the picture (XRGB8888, Stride bytes a row).
type Frame struct {
	Surface       uint32
	Output        string
	Width, Height int
	Stride        int
	Pixels        []byte
	Damage        [][4]int32 // x, y, width, height, in buffer pixels
	Buffer        uint32
}

// Compositor is the fake.
type Compositor struct {
	t       testing.TB
	sock    *net.UnixConn
	outputs []Output
	// HoldBuffers, when set before a commit, keeps the compositor from releasing buffers, as a busy one might.
	HoldBuffers bool

	mu       sync.Mutex
	requests []string
	frames   []Frame
	objects  map[uint32]string // id: interface
	outputOf map[uint32]int    // wl_output id: index in outputs
	pools    map[uint32][]byte
	buffers  map[uint32]buffer
	surfaces map[uint32]*surface
	xdgSurf  map[uint32]uint32 // xdg_surface id: wl_surface id
	toplevel map[uint32]uint32 // xdg_toplevel id: xdg_surface id
	fds      []int
	serial   uint32
	pongs    []uint32
	done     chan struct{}
}

type buffer struct {
	pool                          uint32
	offset, width, height, stride int32
	format                        uint32
}

type surface struct {
	xdg, toplevel uint32
	fullscreen    int // index in outputs, or -1
	configured    bool
	attached      uint32
	damage        [][4]int32
	shown         uint32 // the buffer last committed
}

// globals are Weston 14.0.2's, as DS-0 listed them, less those no client here binds.
var globals = []struct {
	iface   string
	version uint32
}{{"wl_compositor", 5}, {"wl_subcompositor", 1}, {"wp_viewporter", 1}, {"zxdg_output_manager_v1", 2},
	{"wl_shm", 2}, {"wl_seat", 7}, {"xdg_wm_base", 5}}

// New starts a fake compositor with outputs and gives the client's end of its socket; both end with the test.
func New(t testing.TB, outputs []Output) (*Compositor, *net.UnixConn) {
	t.Helper()
	fds, err := unix.Socketpair(unix.AF_UNIX, unix.SOCK_STREAM|unix.SOCK_CLOEXEC, 0)
	if err != nil {
		t.Fatal(err)
	}
	conn := func(fd int, name string) *net.UnixConn {
		f := os.NewFile(uintptr(fd), name)
		defer f.Close()
		c, err := net.FileConn(f)
		if err != nil {
			t.Fatal(err)
		}
		return c.(*net.UnixConn)
	}
	c := &Compositor{t: t, sock: conn(fds[0], "compositor"), outputs: outputs, objects: map[uint32]string{1: "wl_display"},
		outputOf: map[uint32]int{}, pools: map[uint32][]byte{}, buffers: map[uint32]buffer{},
		surfaces: map[uint32]*surface{}, xdgSurf: map[uint32]uint32{}, toplevel: map[uint32]uint32{},
		done: make(chan struct{})}
	client := conn(fds[1], "client")
	go c.serve()
	t.Cleanup(func() {
		c.sock.Close()
		<-c.done
		c.mu.Lock()
		for _, m := range c.pools {
			unix.Munmap(m)
		}
		for _, fd := range c.fds {
			unix.Close(fd)
		}
		c.mu.Unlock()
	})
	return c, client
}

// Requests are the requests seen so far, each as "interface.request" with its object id ("wl_surface@7.commit").
func (c *Compositor) Requests() []string {
	c.mu.Lock()
	defer c.mu.Unlock()
	return append([]string(nil), c.requests...)
}

// Frames are the pictures committed so far, oldest first.
func (c *Compositor) Frames() []Frame {
	c.mu.Lock()
	defer c.mu.Unlock()
	return append([]Frame(nil), c.frames...)
}

// Pongs are the serials the client answered pings with.
func (c *Compositor) Pongs() []uint32 {
	c.mu.Lock()
	defer c.mu.Unlock()
	return append([]uint32(nil), c.pongs...)
}

// Ping sends xdg_wm_base.ping with serial, to the client's xdg_wm_base (bound first).
func (c *Compositor) Ping(serial uint32) {
	c.mu.Lock()
	var wm uint32
	for id, iface := range c.objects {
		if iface == "xdg_wm_base" {
			wm = id
		}
	}
	c.mu.Unlock()
	c.send(wl.Message{Object: wm, Opcode: 0, Body: (&wl.Args{}).Uint(serial).Bytes()})
}

// Close asks every toplevel to close (xdg_toplevel.close), as Weston does when its window is closed.
func (c *Compositor) Close() {
	c.mu.Lock()
	var ids []uint32
	for id := range c.toplevel {
		ids = append(ids, id)
	}
	c.mu.Unlock()
	for _, id := range ids {
		c.send(wl.Message{Object: id, Opcode: 1})
	}
}

// Wait waits until the client has closed its end and every request it sent has been handled.
func (c *Compositor) Wait() { <-c.done }

func (c *Compositor) send(m wl.Message) {
	if _, err := c.sock.Write(m.Bytes()); err != nil && !errors.Is(err, syscall.EPIPE) {
		c.log("send: %v", err) // a client gone (EPIPE) is how every run ends
	}
}

func (c *Compositor) log(format string, args ...any) { c.t.Logf("wltest: "+format, args...) }

func (c *Compositor) serve() {
	defer close(c.done)
	var buf []byte
	chunk := make([]byte, 4096)
	oob := make([]byte, unix.CmsgSpace(4*28))
	for {
		n, oobn, _, _, err := c.sock.ReadMsgUnix(chunk, oob)
		n, oobn = max(n, 0), max(oobn, 0)
		if oobn > 0 {
			cmsgs, _ := unix.ParseSocketControlMessage(oob[:oobn])
			for _, cm := range cmsgs {
				if fds, err := unix.ParseUnixRights(&cm); err == nil {
					c.mu.Lock()
					c.fds = append(c.fds, fds...)
					c.mu.Unlock()
				}
			}
		}
		buf = append(buf, chunk[:n]...)
		msgs, rest, perr := wl.Split(buf)
		for _, m := range msgs {
			c.handle(m)
		}
		buf = append([]byte(nil), rest...)
		if err != nil || perr != nil {
			return
		}
	}
}

// handle takes one request. A request on an object it doesn't know is a client bug: the test fails.
func (c *Compositor) handle(m wl.Message) {
	c.mu.Lock()
	iface := c.objects[m.Object]
	c.mu.Unlock()
	if iface == "" {
		c.t.Errorf("wltest: a request (opcode %d) on object %d, which doesn't exist", m.Opcode, m.Object)
		return
	}
	r := wl.NewReader(m.Body)
	name := fmt.Sprintf("%s@%d.%s", iface, m.Object, requestName(iface, m.Opcode))
	c.mu.Lock()
	c.requests = append(c.requests, name)
	c.mu.Unlock()
	switch iface + "." + requestName(iface, m.Opcode) {
	case "wl_display.sync":
		id := r.Uint()
		c.serial++
		c.send(wl.Message{Object: id, Opcode: 0, Body: (&wl.Args{}).Uint(c.serial).Bytes()})
		c.send(wl.Message{Object: 1, Opcode: 1, Body: (&wl.Args{}).Uint(id).Bytes()}) // delete_id
	case "wl_display.get_registry":
		id := r.Uint()
		c.define(id, "wl_registry")
		for i, g := range globals {
			c.send(wl.Message{Object: id, Opcode: 0,
				Body: (&wl.Args{}).Uint(uint32(i + 1)).String(g.iface).Uint(g.version).Bytes()})
		}
		for i := range c.outputs {
			c.send(wl.Message{Object: id, Opcode: 0,
				Body: (&wl.Args{}).Uint(uint32(100 + i)).String("wl_output").Uint(3).Bytes()})
		}
	case "wl_registry.bind":
		gname, giface, version, id := r.Uint(), r.String(), r.Uint(), r.Uint()
		c.define(id, giface)
		switch giface {
		case "wl_shm":
			for _, f := range []uint32{0, 1} { // ARGB8888, XRGB8888
				c.send(wl.Message{Object: id, Opcode: 0, Body: (&wl.Args{}).Uint(f).Bytes()})
			}
		case "wl_output":
			i := int(gname) - 100
			c.mu.Lock()
			c.outputOf[id] = i
			c.mu.Unlock()
			o := c.outputs[i]
			c.send(wl.Message{Object: id, Opcode: 0, Body: (&wl.Args{}).Int(int32(o.X)).Int(int32(o.Y)).Int(229).
				Int(143).Int(0).String("unknown").String("unknown").Int(0).Bytes()})
			c.send(wl.Message{Object: id, Opcode: 1, Body: (&wl.Args{}).Uint(3).Int(int32(o.Width)).
				Int(int32(o.Height)).Int(60199).Bytes()})
			if version >= 2 {
				c.send(wl.Message{Object: id, Opcode: 2}) // done
			}
		}
	case "zxdg_output_manager_v1.get_xdg_output":
		id, out := r.Uint(), r.Uint()
		c.define(id, "zxdg_output_v1")
		c.mu.Lock()
		o := c.outputs[c.outputOf[out]]
		c.mu.Unlock()
		c.send(wl.Message{Object: id, Opcode: 0, Body: (&wl.Args{}).Int(int32(o.X)).Int(int32(o.Y)).Bytes()})
		c.send(wl.Message{Object: id, Opcode: 1, Body: (&wl.Args{}).Int(int32(o.Width)).Int(int32(o.Height)).Bytes()})
		c.send(wl.Message{Object: id, Opcode: 3, Body: (&wl.Args{}).String(o.Name).Bytes()})
		c.send(wl.Message{Object: id, Opcode: 2})
	case "wl_compositor.create_surface":
		id := r.Uint()
		c.define(id, "wl_surface")
		c.mu.Lock()
		c.surfaces[id] = &surface{fullscreen: -1}
		c.mu.Unlock()
	case "xdg_wm_base.get_xdg_surface":
		id, surf := r.Uint(), r.Uint()
		c.define(id, "xdg_surface")
		c.mu.Lock()
		c.xdgSurf[id] = surf
		c.surfaces[surf].xdg = id
		c.mu.Unlock()
	case "xdg_wm_base.pong":
		s := r.Uint()
		c.mu.Lock()
		c.pongs = append(c.pongs, s)
		c.mu.Unlock()
	case "xdg_surface.get_toplevel":
		id := r.Uint()
		c.define(id, "xdg_toplevel")
		c.mu.Lock()
		c.toplevel[id] = m.Object
		c.surfaces[c.xdgSurf[m.Object]].toplevel = id
		c.mu.Unlock()
	case "xdg_toplevel.set_fullscreen":
		out := r.Uint()
		c.mu.Lock()
		if i, ok := c.outputOf[out]; ok {
			c.surfaces[c.xdgSurf[c.toplevel[m.Object]]].fullscreen = i
		}
		c.mu.Unlock()
	case "wl_shm.create_pool":
		id, size := r.Uint(), r.Int()
		c.define(id, "wl_shm_pool")
		c.mu.Lock()
		if len(c.fds) == 0 {
			c.mu.Unlock()
			c.t.Errorf("wltest: create_pool without its file descriptor")
			return
		}
		fd := c.fds[0]
		c.fds = c.fds[1:]
		mem, err := unix.Mmap(fd, 0, int(size), unix.PROT_READ, unix.MAP_SHARED)
		unix.Close(fd)
		if err != nil {
			c.mu.Unlock()
			c.t.Errorf("wltest: mapping the pool: %v", err)
			return
		}
		c.pools[id] = mem
		c.mu.Unlock()
	case "wl_shm_pool.create_buffer":
		id := r.Uint()
		b := buffer{pool: m.Object, offset: r.Int(), width: r.Int(), height: r.Int(), stride: r.Int(), format: r.Uint()}
		c.define(id, "wl_buffer")
		c.mu.Lock()
		if int(b.offset+b.stride*b.height) > len(c.pools[m.Object]) {
			c.t.Errorf("wltest: buffer %d runs past its pool", id)
		}
		c.buffers[id] = b
		c.mu.Unlock()
	case "wl_surface.attach":
		buf := r.Uint()
		c.mu.Lock()
		c.surfaces[m.Object].attached = buf
		c.mu.Unlock()
	case "wl_surface.damage_buffer", "wl_surface.damage":
		d := [4]int32{r.Int(), r.Int(), r.Int(), r.Int()}
		c.mu.Lock()
		c.surfaces[m.Object].damage = append(c.surfaces[m.Object].damage, d)
		c.mu.Unlock()
	case "wl_surface.commit":
		c.commit(m.Object)
	}
	if r.Err != nil {
		c.t.Errorf("wltest: %s: %v", name, r.Err)
	}
	if isDestroy(iface, m.Opcode) {
		c.mu.Lock()
		delete(c.objects, m.Object)
		c.mu.Unlock()
		c.send(wl.Message{Object: 1, Opcode: 1, Body: (&wl.Args{}).Uint(m.Object).Bytes()})
	}
}

// commit takes a surface's commit: the first, with no buffer, is answered with a fullscreen configure; one with a
// buffer is a frame, and the buffer shown before it is released.
func (c *Compositor) commit(id uint32) {
	c.mu.Lock()
	s := c.surfaces[id]
	if !s.configured {
		s.configured = true
		w, h := int32(0), int32(0)
		if s.fullscreen >= 0 {
			w, h = int32(c.outputs[s.fullscreen].Width), int32(c.outputs[s.fullscreen].Height)
		}
		c.serial++
		serial, top, xdg := c.serial, s.toplevel, s.xdg
		c.mu.Unlock()
		states := (&wl.Args{}).Uint(2).Uint(4).Bytes() // fullscreen, activated
		c.send(wl.Message{Object: top, Opcode: 0, Body: (&wl.Args{}).Int(w).Int(h).Array(states).Bytes()})
		c.send(wl.Message{Object: xdg, Opcode: 0, Body: (&wl.Args{}).Uint(serial).Bytes()})
		return
	}
	if s.attached == 0 {
		c.mu.Unlock()
		return
	}
	b := c.buffers[s.attached]
	mem := c.pools[b.pool]
	pix := append([]byte(nil), mem[b.offset:b.offset+b.stride*b.height]...)
	out := ""
	if s.fullscreen >= 0 {
		out = c.outputs[s.fullscreen].Name
	}
	c.frames = append(c.frames, Frame{Surface: id, Output: out, Width: int(b.width), Height: int(b.height),
		Stride: int(b.stride), Pixels: pix, Damage: s.damage, Buffer: s.attached})
	prev := s.shown
	s.shown, s.attached, s.damage = s.attached, 0, nil
	hold := c.HoldBuffers
	c.mu.Unlock()
	if prev != 0 && prev != s.shown && !hold {
		c.send(wl.Message{Object: prev, Opcode: 0}) // release
	}
}

func (c *Compositor) define(id uint32, iface string) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.objects[id] != "" {
		c.t.Errorf("wltest: object %d made twice", id)
	}
	c.objects[id] = iface
}

// requestName names the requests a client here sends, by interface and opcode (wayland.xml, xdg-shell.xml).
func requestName(iface string, op uint16) string {
	names := map[string][]string{
		"wl_display":             {"sync", "get_registry"},
		"wl_registry":            {"bind"},
		"wl_compositor":          {"create_surface", "create_region"},
		"wl_shm":                 {"create_pool", "release"},
		"wl_shm_pool":            {"create_buffer", "destroy", "resize"},
		"wl_buffer":              {"destroy"},
		"wl_surface":             {"destroy", "attach", "damage", "frame", "set_opaque_region", "set_input_region", "commit", "set_buffer_transform", "set_buffer_scale", "damage_buffer", "offset"},
		"wl_output":              {"release"},
		"zxdg_output_manager_v1": {"destroy", "get_xdg_output"},
		"zxdg_output_v1":         {"destroy"},
		"xdg_wm_base":            {"destroy", "create_positioner", "get_xdg_surface", "pong"},
		"xdg_surface":            {"destroy", "get_toplevel", "get_popup", "set_window_geometry", "ack_configure"},
		"xdg_toplevel": {"destroy", "set_parent", "set_title", "set_app_id", "show_window_menu", "move", "resize",
			"set_max_size", "set_min_size", "set_maximized", "unset_maximized", "set_fullscreen", "unset_fullscreen",
			"set_minimized"},
	}
	if ns := names[iface]; int(op) < len(ns) {
		return ns[op]
	}
	return fmt.Sprintf("op%d", op)
}

func isDestroy(iface string, op uint16) bool {
	n := requestName(iface, op)
	return n == "destroy" || n == "release" && iface != "wl_shm"
}
