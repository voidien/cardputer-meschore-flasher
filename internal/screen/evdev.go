package screen

import (
	"encoding/binary"
	"errors"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"
)

// Input event types and codes the RG DS Plus's devices send (linux/input-event-codes.h).
const (
	evSyn = 0
	evKey = 1
	evAbs = 3

	synReport  = 0
	synDropped = 3 // the kernel's buffer overflowed: events were lost, so what is held must be read afresh
)

// Event is one input_event: when the kernel stamped it, its type, code and value. The Cardputer's keyboard needs
// only its keys (KeyEvent); the DS+'s D-pad and touch panel are EV_ABS, framed by EV_SYN.
type Event struct {
	Time  time.Time
	Type  uint16
	Code  uint16
	Value int32
}

// ReadEvents reads input events from r until it fails, calling fn for each. The end of the events, or the device
// closed because the program is quitting, is a nil error.
func ReadEvents(r io.Reader, fn func(Event)) error {
	buf := make([]byte, eventSize*64)
	pending := 0
	for {
		n, err := r.Read(buf[pending:])
		pending += n
		whole := pending / eventSize * eventSize
		for i := 0; i < whole; i += eventSize {
			e := buf[i : i+eventSize]
			sec, usec := int64(binary.LittleEndian.Uint64(e)), int64(binary.LittleEndian.Uint64(e[8:]))
			fn(Event{
				Time: time.Unix(sec, usec*1000), Type: binary.LittleEndian.Uint16(e[16:]),
				Code: binary.LittleEndian.Uint16(e[18:]), Value: int32(binary.LittleEndian.Uint32(e[20:])),
			})
		}
		pending = copy(buf, buf[whole:pending])
		if err != nil {
			if errors.Is(err, io.EOF) || errors.Is(err, os.ErrClosed) {
				return nil
			}
			return err
		}
	}
}

// InputClass is where Linux lists the input devices, each eventN with its device's name.
const InputClass = "/sys/class/input"

// The RG DS Plus's input devices, by the names its stock kernel gives them (research I1, I11; read in DS-0, 30 Nov
// 2026). A device is found by name, never by its event number, which is one boot's. The headset's two devices are
// never opened.
var (
	// GamepadName is the buttons, the D-pad (a hat) and the stick.
	GamepadName = exact("ANBERNIC-rk3568-keys")
	// TouchName is the bottom panel's touch controller: "gt9xx-0" on stock; any name with gt9 or goodix, as other
	// kernels name it (I11).
	TouchName = func(name string) bool {
		n := strings.ToLower(name)
		return strings.Contains(n, "gt9") || strings.Contains(n, "goodix")
	}
	// ADCKeysName carries Return (KEY_BACK, I7).
	ADCKeysName = exact("adc-keys")
	// PowerKeyName is the PMIC's power key, which also sends the lid (I6).
	PowerKeyName = exact("rk805 pwrkey")
)

func exact(want string) func(string) bool { return func(name string) bool { return name == want } }

// FindInput is the event device (devDir/eventN, devDir being /dev/input on the device) of the first input device
// listed in class whose name matches, in event-number order; "" when none does. It reads only the names under
// class: no device is opened.
func FindInput(class, devDir string, match func(name string) bool) string {
	entries, _ := os.ReadDir(class)
	type ev struct {
		n    int
		name string
	}
	var evs []ev
	for _, e := range entries {
		n, err := strconv.Atoi(strings.TrimPrefix(e.Name(), "event"))
		if err != nil || !strings.HasPrefix(e.Name(), "event") {
			continue
		}
		evs = append(evs, ev{n, e.Name()})
	}
	sort.Slice(evs, func(i, j int) bool { return evs[i].n < evs[j].n })
	for _, e := range evs {
		b, err := os.ReadFile(filepath.Join(class, e.name, "device", "name"))
		if err == nil && match(strings.TrimSpace(string(b))) {
			return filepath.Join(devDir, e.name)
		}
	}
	return ""
}
