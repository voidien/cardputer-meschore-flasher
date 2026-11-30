// Package device tells which device meshflash runs on: the CardputerZero, the Anbernic RG DS Plus on its stock
// firmware, or another (a PC), from files Linux gives under /proc and /sys and one file of the DS+'s vendor
// partition. It reads only those files: it opens no device and writes nothing.
//
// One function, Detect, so how each device is told is in one place (docs/rgdsplus-research.md 6.5).
package device

import (
	"os"
	"path/filepath"
	"strings"
)

// Kind is a device meshflash knows.
type Kind int

const (
	// Other is anything else: a PC, or an RG DS (the DS+'s smaller sibling, which meshflash doesn't support).
	Other Kind = iota
	// CardputerZero is M5Stack's CardputerZero (a Raspberry Pi CM0).
	CardputerZero
	// RGDSPlus is Anbernic's RG DS Plus on its stock Linux.
	RGDSPlus
)

func (k Kind) String() string {
	switch k {
	case CardputerZero:
		return "CardputerZero"
	case RGDSPlus:
		return "RG DS Plus"
	}
	return "other"
}

// Detect tells the device from the files under root ("/" on the device itself; a fake tree in tests):
//
//   - the CardputerZero by its device tree's model, "Raspberry Pi Compute Module 0 Rev 1.0" and a NUL (docs/device.md
//     in the kit, and so it read on the device in Phase 3, 27 Nov 2026);
//   - the RG DS Plus by Anbernic's vendor class, /sys/class/anbernic_misc, with rockchip,rk3568 among the device
//     tree's compatible strings, and then by what only a DS+ has (research U24, read in DS-0, 30 Nov 2026): the
//     first line of /mnt/vendor/oem/board.ini, "RGdsplus" ("RGds" on the RG DS), as cbepx-me's toolkit reads it;
//     or, with no board.ini, two DSI connectors whose first mode is 1024x768 (the RG DS's panels are 640×480). Its
//     device tree's model names a Rockchip reference board, as the RG DS's does, so it can't tell them apart.
func Detect(root string) Kind {
	p := func(path string) string { return filepath.Join(root, path) }
	if b, err := os.ReadFile(p("/proc/device-tree/model")); err == nil &&
		strings.Contains(string(b), "Raspberry Pi Compute Module 0") {
		return CardputerZero
	}
	if fi, err := os.Stat(p("/sys/class/anbernic_misc")); err != nil || !fi.IsDir() {
		return Other
	}
	b, err := os.ReadFile(p("/proc/device-tree/compatible"))
	if err != nil || !contains(strings.Split(string(b), "\x00"), "rockchip,rk3568") {
		return Other
	}
	if b, err := os.ReadFile(p("/mnt/vendor/oem/board.ini")); err == nil {
		// A byte-order mark, as a Windows editor may leave, is not part of the name.
		first, _, _ := strings.Cut(strings.TrimPrefix(string(b), "\xef\xbb\xbf"), "\n")
		switch strings.TrimSpace(first) {
		case "RGdsplus":
			return RGDSPlus
		case "":
		default:
			return Other // another model named, such as "RGds"
		}
	}
	dsi, _ := filepath.Glob(p("/sys/class/drm/card*-DSI-*"))
	n := 0
	for _, d := range dsi {
		modes, err := os.ReadFile(filepath.Join(d, "modes"))
		first, _, _ := strings.Cut(string(modes), "\n")
		if err == nil && strings.TrimSpace(first) == "1024x768" {
			n++
		}
	}
	if n == 2 {
		return RGDSPlus
	}
	return Other
}

func contains(list []string, s string) bool {
	for _, x := range list {
		if x == s {
			return true
		}
	}
	return false
}
