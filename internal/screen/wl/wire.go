// Package wl is a small Wayland client: the wire protocol over a unix socket, and the few interfaces meshflash
// needs to show two fullscreen pictures on the RG DS Plus's stock Weston, one per panel (docs/rgdsplus-research.md
// 6.2; DS-0 listed Weston 14.0.2's globals, 30 Nov 2026). It uses only the standard library and golang.org/x/sys
// (CLAUDE.md's dependency list): no libwayland, no cgo.
//
// The subset: wl_display, wl_registry, wl_callback, wl_compositor, wl_shm, wl_shm_pool, wl_buffer, wl_surface,
// wl_output, zxdg_output_manager_v1 and zxdg_output_v1 (the outputs' names: Weston 14's wl_output is version 3,
// which has none), xdg_wm_base, xdg_surface and xdg_toplevel. No input: meshflash reads the gamepad and the touch
// panel from evdev, as the stock apps do (research I10). Message layouts follow wayland.xml and xdg-shell.xml.
package wl

import (
	"encoding/binary"
	"errors"
	"fmt"
	"math"
)

// Message is one Wayland message: to or from Object, its Opcode, its arguments' bytes, and the file descriptors
// sent beside it (SCM_RIGHTS), in the order its fd arguments come.
type Message struct {
	Object uint32
	Opcode uint16
	Body   []byte
	FDs    []int
}

// headerSize is a message's object id and its size-and-opcode word.
const headerSize = 8

// maxMessage is the largest message libwayland sends or takes (WL_MAX_MESSAGE_SIZE).
const maxMessage = 4096

// Bytes is the message on the wire: the object, then the size (header included) in the high 16 bits and the
// opcode in the low 16, then the body.
func (m Message) Bytes() []byte {
	b := make([]byte, headerSize, headerSize+len(m.Body))
	binary.LittleEndian.PutUint32(b, m.Object)
	binary.LittleEndian.PutUint32(b[4:], uint32(headerSize+len(m.Body))<<16|uint32(m.Opcode))
	return append(b, m.Body...)
}

// Split takes the whole messages at the start of b and gives what is left (a message not yet whole).
func Split(b []byte) (msgs []Message, rest []byte, err error) {
	for len(b) >= headerSize {
		word := binary.LittleEndian.Uint32(b[4:])
		size := int(word >> 16)
		if size < headerSize || size%4 != 0 || size > maxMessage {
			return msgs, b, fmt.Errorf("wl: a message of %d bytes", size)
		}
		if len(b) < size {
			break
		}
		msgs = append(msgs, Message{Object: binary.LittleEndian.Uint32(b), Opcode: uint16(word),
			Body: append([]byte(nil), b[headerSize:size]...)})
		b = b[size:]
	}
	return msgs, b, nil
}

// Args builds a message's arguments.
type Args struct{ b []byte }

// Uint appends a uint, an object id or a new_id.
func (a *Args) Uint(v uint32) *Args {
	a.b = binary.LittleEndian.AppendUint32(a.b, v)
	return a
}

// Int appends an int.
func (a *Args) Int(v int32) *Args { return a.Uint(uint32(v)) }

// String appends a string: its length with the NUL, the bytes and the NUL, padded to 4 bytes.
func (a *Args) String(s string) *Args {
	a.Uint(uint32(len(s) + 1))
	a.b = append(a.b, s...)
	a.b = append(a.b, 0)
	for len(a.b)%4 != 0 {
		a.b = append(a.b, 0)
	}
	return a
}

// Array appends an array: its length, then its bytes padded to 4.
func (a *Args) Array(v []byte) *Args {
	a.Uint(uint32(len(v)))
	a.b = append(a.b, v...)
	for len(a.b)%4 != 0 {
		a.b = append(a.b, 0)
	}
	return a
}

// Bytes is the arguments so far.
func (a *Args) Bytes() []byte { return a.b }

// Reader reads a message's arguments in order. A short or malformed body sets Err and gives zero values.
type Reader struct {
	b   []byte
	Err error
}

// NewReader reads body.
func NewReader(body []byte) *Reader { return &Reader{b: body} }

var errShort = errors.New("wl: a message's arguments end early")

// Uint reads a uint, an object id or a new_id.
func (r *Reader) Uint() uint32 {
	if len(r.b) < 4 {
		r.Err = errShort
		r.b = nil
		return 0
	}
	v := binary.LittleEndian.Uint32(r.b)
	r.b = r.b[4:]
	return v
}

// Int reads an int.
func (r *Reader) Int() int32 { return int32(r.Uint()) }

// String reads a string ("" for a null one).
func (r *Reader) String() string {
	b := r.Array()
	if len(b) == 0 {
		return ""
	}
	if b[len(b)-1] != 0 {
		r.Err = errors.New("wl: a string without its NUL")
		return ""
	}
	return string(b[:len(b)-1])
}

// Array reads an array's bytes.
func (r *Reader) Array() []byte {
	n := r.Uint()
	if r.Err != nil {
		return nil
	}
	padded := (uint64(n) + 3) &^ 3
	if n > math.MaxInt32 || uint64(len(r.b)) < padded {
		r.Err = errShort
		r.b = nil
		return nil
	}
	v := r.b[:n]
	r.b = r.b[padded:]
	return v
}
