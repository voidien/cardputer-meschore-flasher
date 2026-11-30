package device

import (
	"os"
	"path/filepath"
	"testing"
)

// tree writes files under a fresh folder: each path to its contents.
func tree(t *testing.T, files map[string]string) string {
	t.Helper()
	root := t.TempDir()
	for path, body := range files {
		full := filepath.Join(root, path)
		if err := os.MkdirAll(filepath.Dir(full), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(full, []byte(body), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	return root
}

// The owner's DS+ as DS-0 read it (30 Nov 2026), less what Detect doesn't read.
func dsPlus() map[string]string {
	return map[string]string{
		"/proc/device-tree/model":                "Rockchip RK3568 DEEP LP3 V10 Board\x00",
		"/proc/device-tree/compatible":           "rockchip,rk3568-deep-lp3-v10\x00rockchip,rk3568\x00",
		"/sys/class/anbernic_misc/tpctrl":        "0\n",
		"/mnt/vendor/oem/board.ini":              "RGdsplus\n",
		"/sys/class/drm/card0-DSI-1/modes":       "1024x768\n",
		"/sys/class/drm/card0-DSI-2/modes":       "1024x768\n",
		"/sys/class/drm/card0-Writeback-1/modes": "1920x1080\n1280x720\n",
	}
}

// with is base with some files changed and some dropped.
func with(base, change map[string]string, drop ...string) map[string]string {
	m := map[string]string{}
	for k, v := range base {
		m[k] = v
	}
	for k, v := range change {
		m[k] = v
	}
	for _, k := range drop {
		delete(m, k)
	}
	return m
}

func TestDetect(t *testing.T) {
	const ini, dsi2 = "/mnt/vendor/oem/board.ini", "/sys/class/drm/card0-DSI-2/modes"
	for _, c := range []struct {
		name  string
		files map[string]string
		want  Kind
	}{
		{"a PC", map[string]string{"/etc/hostname": "t14\n"}, Other},
		{"the CardputerZero", map[string]string{
			"/proc/device-tree/model": "Raspberry Pi Compute Module 0 Rev 1.0\x00"}, CardputerZero},
		{"another Raspberry Pi", map[string]string{"/proc/device-tree/model": "Raspberry Pi 4 Model B Rev 1.4\x00"},
			Other},
		{"the owner's DS+", dsPlus(), RGDSPlus},
		{"a DS+ with no board.ini: its two 1024x768 panels", with(dsPlus(), nil, ini), RGDSPlus},
		{"a DS+ with an empty board.ini", with(dsPlus(), map[string]string{ini: ""}), RGDSPlus},
		{"board.ini with a byte-order mark and CRLF", with(dsPlus(), map[string]string{ini: "\xef\xbb\xbfRGdsplus\r\n"}),
			RGDSPlus},
		{"an RG DS by board.ini", with(dsPlus(), map[string]string{ini: "RGds\n"}), Other},
		{"an RG DS by its panels", with(dsPlus(), map[string]string{
			"/sys/class/drm/card0-DSI-1/modes": "640x480\n", dsi2: "640x480\n"}, ini), Other},
		{"one panel only", with(dsPlus(), nil, ini, dsi2), Other},
		{"no anbernic_misc", with(dsPlus(), nil, "/sys/class/anbernic_misc/tpctrl"), Other},
		{"another Rockchip", with(dsPlus(), map[string]string{
			"/proc/device-tree/compatible": "rockchip,rk3566-evb\x00rockchip,rk3566\x00"}), Other},
		{"rk3568 only inside another string", with(dsPlus(), map[string]string{
			"/proc/device-tree/compatible": "vendor,not-rockchip,rk3568x\x00"}), Other},
	} {
		if got := Detect(tree(t, c.files)); got != c.want {
			t.Errorf("%s: %v, want %v", c.name, got, c.want)
		}
	}
}

func TestKindString(t *testing.T) {
	for k, want := range map[Kind]string{Other: "other", CardputerZero: "CardputerZero", RGDSPlus: "RG DS Plus"} {
		if k.String() != want {
			t.Errorf("%d: %q", int(k), k.String())
		}
	}
}
