package wl

import (
	"errors"
	"fmt"
	"sync"
	"time"

	"golang.org/x/sys/unix"
)

// Window is one fullscreen surface on an output, drawn through two shared-memory buffers: an io.WriterAt into the
// one the compositor isn't holding, and Flush to show what was written. meshflash never writes a buffer the
// compositor may still be reading: the rows the other buffer was given since are copied forward first.
type Window struct {
	c                             *Conn
	surface, xdgSurface, toplevel uint32
	pool                          uint32
	fd                            int
	mem                           []byte
	Width, Height, Stride         int
	size                          int // one buffer's bytes

	mu        sync.Mutex
	buffers   [2]uint32
	busy      [2]bool
	back      int       // the buffer written next
	dirty     []bool    // rows of the back buffer written since its last flush
	behind    [2][]bool // rows each buffer lacks: written into the other since
	writing   bool      // the back buffer has been made ready since the last flush
	configure uint32    // the last configure's serial, 0 once acked
	sizeW     int32
	sizeH     int32
	closed    bool // the compositor asked the window to close
}

// NewWindow makes a fullscreen window on out, titled title, and waits for the compositor's first configure: its
// size is then the window's (the output's mode, if the compositor leaves it to the client).
func (c *Conn) NewWindow(out *Output, title string) (*Window, error) {
	w := &Window{c: c, fd: -1}
	w.surface = c.newID(nil)
	w.xdgSurface = c.newID(w.xdgSurfaceEvent)
	w.toplevel = c.newID(w.toplevelEvent)
	for _, m := range []Message{
		{Object: c.compositor, Opcode: 0, Body: (&Args{}).Uint(w.surface).Bytes()},                // create_surface
		{Object: c.wmBase, Opcode: 2, Body: (&Args{}).Uint(w.xdgSurface).Uint(w.surface).Bytes()}, // get_xdg_surface
		{Object: w.xdgSurface, Opcode: 1, Body: (&Args{}).Uint(w.toplevel).Bytes()},               // get_toplevel
		{Object: w.toplevel, Opcode: 3, Body: (&Args{}).String("meshflash").Bytes()},              // set_app_id
		{Object: w.toplevel, Opcode: 2, Body: (&Args{}).String(title).Bytes()},                    // set_title
		{Object: w.toplevel, Opcode: 11, Body: (&Args{}).Uint(out.id).Bytes()},                    // set_fullscreen
		{Object: w.surface, Opcode: 6}, // commit, no buffer
	} {
		if err := c.send(m); err != nil {
			return nil, err
		}
	}
	if err := c.wait(func() bool {
		w.mu.Lock()
		defer w.mu.Unlock()
		return w.configure != 0
	}, "first configure", roundTrip); err != nil {
		return nil, err
	}
	w.mu.Lock()
	width, height := int(w.sizeW), int(w.sizeH)
	w.mu.Unlock()
	if width <= 0 || height <= 0 {
		width, height = out.Width, out.Height
	}
	if width <= 0 || height <= 0 {
		return nil, fmt.Errorf("wl: no size for the window on %s", out.Name)
	}
	if err := w.ack(); err != nil {
		return nil, err
	}
	if err := w.buffersFor(width, height); err != nil {
		w.Close()
		return nil, err
	}
	return w, nil
}

// buffersFor makes the two buffers, in one memfd shared with the compositor.
func (w *Window) buffersFor(width, height int) error {
	w.Width, w.Height, w.Stride = width, height, width*4
	w.size = w.Stride * height
	fd, err := unix.MemfdCreate("meshflash", unix.MFD_CLOEXEC)
	if err != nil {
		return fmt.Errorf("wl: memfd: %w", err)
	}
	w.fd = fd
	if err := unix.Ftruncate(fd, int64(2*w.size)); err != nil {
		return fmt.Errorf("wl: sizing the buffers: %w", err)
	}
	if w.mem, err = unix.Mmap(fd, 0, 2*w.size, unix.PROT_READ|unix.PROT_WRITE, unix.MAP_SHARED); err != nil {
		return fmt.Errorf("wl: mapping the buffers: %w", err)
	}
	c := w.c
	w.pool = c.newID(nil)
	if err := c.send(Message{Object: c.shm, Opcode: 0, Body: (&Args{}).Uint(w.pool).Int(int32(2 * w.size)).Bytes(),
		FDs: []int{fd}}); err != nil {
		return err
	}
	for i := range w.buffers {
		i := i
		w.buffers[i] = c.newID(func(m Message) {
			if m.Opcode == 0 { // release: the compositor is done reading it
				w.mu.Lock()
				w.busy[i] = false
				w.mu.Unlock()
				c.mu.Lock()
				c.cond.Broadcast()
				c.mu.Unlock()
			}
		})
		err := c.send(Message{Object: w.pool, Opcode: 0, Body: (&Args{}).Uint(w.buffers[i]).Int(int32(i * w.size)).
			Int(int32(width)).Int(int32(height)).Int(int32(w.Stride)).Uint(shmXRGB8888).Bytes()})
		if err != nil {
			return err
		}
		w.behind[i] = make([]bool, height)
	}
	w.dirty = make([]bool, height)
	return nil
}

// Closed says the compositor asked the window to close (xdg_toplevel.close).
func (w *Window) Closed() bool {
	w.mu.Lock()
	defer w.mu.Unlock()
	return w.closed
}

func (w *Window) xdgSurfaceEvent(m Message) {
	if m.Opcode == 0 { // configure
		serial := NewReader(m.Body).Uint()
		w.mu.Lock()
		w.configure = serial
		w.mu.Unlock()
		w.c.mu.Lock()
		w.c.cond.Broadcast()
		w.c.mu.Unlock()
	}
}

func (w *Window) toplevelEvent(m Message) {
	r := NewReader(m.Body)
	w.mu.Lock()
	defer w.mu.Unlock()
	switch m.Opcode {
	case 0: // configure: width, height, states
		w.sizeW, w.sizeH = r.Int(), r.Int()
	case 1: // close
		w.closed = true
	}
}

// ack acknowledges the last configure, before the next commit as xdg-shell asks. A later configure (Weston sends
// one when the window gains focus) keeps the size: meshflash's windows are fullscreen and never resized.
func (w *Window) ack() error {
	w.mu.Lock()
	serial := w.configure
	w.configure = 0
	w.mu.Unlock()
	if serial == 0 {
		return nil
	}
	return w.c.send(Message{Object: w.xdgSurface, Opcode: 4, Body: (&Args{}).Uint(serial).Bytes()})
}

// releaseWait is how long a write waits for the compositor to let go of the buffer it needs, before writing it
// anyway: a compositor that holds both buffers would otherwise stop meshflash drawing, which is worse than a frame
// that tears.
const releaseWait = 200 * time.Millisecond

// ready makes the back buffer ready to write: released by the compositor, and given the rows it lacks.
func (w *Window) ready() {
	w.mu.Lock()
	writing := w.writing
	w.mu.Unlock()
	if writing {
		return
	}
	w.c.wait(func() bool {
		w.mu.Lock()
		defer w.mu.Unlock()
		return !w.busy[w.back]
	}, "buffer release", releaseWait)
	w.mu.Lock()
	defer w.mu.Unlock()
	b, f := w.back, 1-w.back
	for y, lacks := range w.behind[b] {
		if lacks {
			copy(w.mem[b*w.size+y*w.Stride:b*w.size+(y+1)*w.Stride], w.mem[f*w.size+y*w.Stride:f*w.size+(y+1)*w.Stride])
			w.behind[b][y] = false
		}
	}
	w.writing = true
}

// WriteAt writes p into the back buffer at off, as a framebuffer's would: rows of Stride bytes.
func (w *Window) WriteAt(p []byte, off int64) (int, error) {
	if off < 0 || off+int64(len(p)) > int64(w.size) {
		return 0, errors.New("wl: a write outside the window")
	}
	w.ready()
	w.mu.Lock()
	defer w.mu.Unlock()
	n := copy(w.mem[w.back*w.size+int(off):], p)
	for y := int(off) / w.Stride; y <= (int(off)+n-1)/w.Stride && y < w.Height; y++ {
		w.dirty[y] = true
	}
	return n, nil
}

// Flush shows what was written since the last Flush: the back buffer attached, its written rows damaged, and the
// surface committed. Nothing written, nothing sent.
func (w *Window) Flush() error {
	w.mu.Lock()
	var msgs []Message
	b := w.back
	for y := 0; y < w.Height; y++ {
		if !w.dirty[y] {
			continue
		}
		end := y
		for end < w.Height && w.dirty[end] {
			w.dirty[end] = false
			w.behind[1-b][end] = true
			end++
		}
		op, args := uint16(9), (&Args{}).Int(0).Int(int32(y)).Int(int32(w.Width)).Int(int32(end-y)) // damage_buffer
		if w.c.compositorVersion < 4 {
			op = 2 // damage, in surface coordinates: the same at scale 1
		}
		msgs = append(msgs, Message{Object: w.surface, Opcode: op, Body: args.Bytes()})
		y = end
	}
	if len(msgs) == 0 {
		w.mu.Unlock()
		return nil
	}
	w.busy[b] = true
	w.back, w.writing = 1-b, false
	w.mu.Unlock()
	if err := w.ack(); err != nil {
		return err
	}
	attach := Message{Object: w.surface, Opcode: 1, Body: (&Args{}).Uint(w.buffers[b]).Int(0).Int(0).Bytes()}
	for _, m := range append(append([]Message{attach}, msgs...), Message{Object: w.surface, Opcode: 6}) {
		if err := w.c.send(m); err != nil {
			return err
		}
	}
	return nil
}

// Close destroys the window and its buffers; what was beneath it shows again.
func (w *Window) Close() error {
	c := w.c
	for _, m := range []Message{
		{Object: w.toplevel, Opcode: 0}, {Object: w.xdgSurface, Opcode: 0},
		{Object: w.buffers[0], Opcode: 0}, {Object: w.buffers[1], Opcode: 0}, {Object: w.pool, Opcode: 1},
		{Object: w.surface, Opcode: 0},
	} {
		if m.Object != 0 {
			c.send(m)
		}
	}
	var err error
	if w.mem != nil {
		err = unix.Munmap(w.mem)
		w.mem = nil
	}
	if w.fd >= 0 {
		unix.Close(w.fd)
		w.fd = -1
	}
	return err
}
