package screen

import (
	"strings"
	"testing"
)

// As DS-0's lid step read it: closing sends 110 down and up, opening 111 down and up; Power is 116.
func TestPowerKey(t *testing.T) {
	var got []string
	k := PowerKey{Power: func() { got = append(got, "power") }, Lid: func(closed bool) {
		got = append(got, map[bool]string{true: "closed", false: "opened"}[closed])
	}}
	for _, e := range []Event{
		{Type: evKey, Code: 110, Value: 1}, {Type: evSyn}, {Type: evKey, Code: 110, Value: 0}, {Type: evSyn},
		{Type: evKey, Code: 111, Value: 1}, {Type: evKey, Code: 111, Value: 0},
		{Type: evKey, Code: 116, Value: 1}, {Type: evKey, Code: 116, Value: 2}, {Type: evKey, Code: 116, Value: 0},
		{Type: evKey, Code: 28, Value: 1}, // anything else: nothing
	} {
		k.Event(e)
	}
	if s := strings.Join(got, " "); s != "closed opened power" {
		t.Errorf("%q", s)
	}
	PowerKey{}.Event(Event{Type: evKey, Code: 116, Value: 1}) // no callbacks: nothing, no panic
}
