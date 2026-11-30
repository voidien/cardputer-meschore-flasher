package wl

import (
	"bytes"
	"testing"
)

// A wl_registry.bind as libwayland lays it out: name, then the new_id's interface string, version and id.
func TestMessageBytes(t *testing.T) {
	m := Message{Object: 2, Opcode: 0, Body: (&Args{}).Uint(4).String("wl_shm").Uint(1).Uint(5).Bytes()}
	want := []byte{
		2, 0, 0, 0, 0, 0, 32, 0, // object 2; size 32, opcode 0
		4, 0, 0, 0,
		7, 0, 0, 0, 'w', 'l', '_', 's', 'h', 'm', 0, 0, // "wl_shm" with its NUL, padded to 8
		1, 0, 0, 0, 5, 0, 0, 0,
	}
	if got := m.Bytes(); !bytes.Equal(got, want) {
		t.Errorf("\n got %v\nwant %v", got, want)
	}
}

func TestSplitAndRead(t *testing.T) {
	a := Message{Object: 3, Opcode: 0, Body: (&Args{}).Uint(9).String("wl_output").Uint(3).Bytes()}
	b := Message{Object: 1, Opcode: 1, Body: (&Args{}).Uint(12).Bytes()}
	wire := append(a.Bytes(), b.Bytes()...)
	msgs, rest, err := Split(wire[:len(wire)-2])
	if err != nil || len(msgs) != 1 || len(rest) != len(b.Bytes())-2 {
		t.Fatalf("a message and part of the next: %d whole, %d left, %v", len(msgs), len(rest), err)
	}
	msgs, rest, err = Split(wire)
	if err != nil || len(msgs) != 2 || len(rest) != 0 {
		t.Fatalf("both whole: %d, %d left, %v", len(msgs), len(rest), err)
	}
	r := NewReader(msgs[0].Body)
	if name, iface, ver := r.Uint(), r.String(), r.Uint(); r.Err != nil || name != 9 || iface != "wl_output" || ver != 3 {
		t.Errorf("global: %d %q %d %v", name, iface, ver, r.Err)
	}
	if r.Uint(); r.Err == nil {
		t.Error("reading past the end gave no error")
	}
	if _, _, err := Split([]byte{1, 0, 0, 0, 0, 0, 4, 0}); err == nil {
		t.Error("a 4-byte message (shorter than its header) was taken")
	}
	r = NewReader([]byte{200, 0, 0, 0, 'x'})
	if _ = r.String(); r.Err == nil {
		t.Error("a string longer than its message was taken")
	}
	r = NewReader((&Args{}).Array([]byte("abc")).Bytes())
	if s := r.String(); r.Err == nil || s != "" {
		t.Error("a string without its NUL was taken")
	}
}
