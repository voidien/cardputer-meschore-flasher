package ui

// The RG DS Plus's two panels, drawn as RunPanels draws them, for the owner to see before their goldens are
// committed (SPEC.md 11, 30 Nov: pictures first). Run with MESHFLASH_PICTURES set to a folder:
//
//	MESHFLASH_PICTURES=/tmp/pics go test -run TestPictures ./internal/ui
//
// Each PNG is one screen: the top panel above the bottom one, as the DS+ holds them, 1024×768 each.

import (
	"image"
	"image/color"
	"image/png"
	"os"
	"path/filepath"
	"testing"

	"meshflash/internal/flash"
	"meshflash/internal/nodecli"
	lcd "meshflash/internal/screen"
)

// pixels is a panel's memory, XRGB8888 as wl_shm's.
type pixels []byte

func (p pixels) WriteAt(b []byte, off int64) (int, error) { return copy(p[off:], b), nil }

func TestPictures(t *testing.T) {
	dir := os.Getenv("MESHFLASH_PICTURES")
	if dir == "" {
		t.Skip("MESHFLASH_PICTURES names no folder")
	}
	w, h := 56, 21
	shots := []struct {
		name string
		make func(t *testing.T) *driver
	}{
		{"01-board-no-board", func(t *testing.T) *driver { return newDriver(t, w, h, screensBackend(t), onDSPlus) }},
		{"02-board-two-boards", func(t *testing.T) *driver {
			fb := screensBackend(t, xiaoPort("ttyACM0"), cp2102Port("ttyUSB0"))
			fb.nodes["ttyACM0"] = repeaterNode(t, xiaoPort("ttyACM0"), nodecli.RoleRepeater, "v1.17.1", "", "Hilltop 2")
			return newDriver(t, w, h, fb, onDSPlus)
		}},
		{"03-help", func(t *testing.T) *driver {
			d := newDriver(t, w, h, screensBackend(t, xiaoPort("ttyACM0")), onDSPlus)
			d.settle()
			d.keys("?")
			return d
		}},
		{"04-choose-find", func(t *testing.T) *driver {
			d := chooseAt(t, w, h, xiaoPort("ttyACM0"), nil, nil, onDSPlus)
			d.keys("f")
			d.typeText("xiao")
			return d
		}},
		{"05-confirm", func(t *testing.T) *driver {
			fb := screensBackend(t)
			fb.prepare = prepareAs(true, nil)
			return confirmDriver(t, w, h, fb, heltecFlow(t, false), onDSPlus)
		}},
		{"06-setup-form", func(t *testing.T) *driver {
			d, _ := setupDriver(t, w, h, onDSPlus)
			return d
		}},
		{"07-setup-password", func(t *testing.T) *driver {
			d, _ := setupDriver(t, w, h, onDSPlus)
			setupFocus(d, setupAdmin)
			d.keys("enter")
			d.typeText("abc")
			return d
		}},
		{"08-locked", func(t *testing.T) *driver {
			d := newDriver(t, w, h, screensBackend(t, xiaoPort("ttyACM0")), onDSPlus)
			d.settle()
			d.send(LockMsg{})
			return d
		}},
	}
	font, err := lcd.BuiltinFont()
	if err != nil {
		t.Fatal(err)
	}
	font.AddStandIns()
	geo := lcd.Geometry{Width: 1024, Height: 768, Stride: 4096, Format: lcd.XRGB8888}
	for _, s := range shots {
		t.Run(s.name, func(t *testing.T) {
			d := s.make(t)
			d.settle()
			view := d.view()
			typing, password, hint := d.m.Panel()
			top, bottom := make(pixels, 4096*768), make(pixels, 4096*768)
			st, err := lcd.NewScaledScreen(top, geo, font, lcd.TopScale)
			if err != nil {
				t.Fatal(err)
			}
			if st.Cols != w || st.Rows != h {
				t.Fatalf("the top panel is %d×%d", st.Cols, st.Rows)
			}
			sb, err := lcd.NewScaledScreen(bottom, geo, font, lcd.KeypadScale)
			if err != nil {
				t.Fatal(err)
			}
			st.Clear()
			st.Draw(lcd.Parse(view, st.Cols, st.Rows))
			k := lcd.NewKeypad(sb.Cols, sb.Rows)
			k.Show(typing, password, hint)
			sb.Clear()
			sb.Draw(k.Grid())
			const gap = 24 // the hinge between the panels
			img := image.NewRGBA(image.Rect(0, 0, 1024, 768*2+gap))
			for y := 0; y < 768*2+gap; y++ {
				for x := 0; x < 1024; x++ {
					img.Set(x, y, color.RGBA{60, 60, 60, 255})
				}
			}
			put := func(p pixels, y0 int) {
				for y := 0; y < 768; y++ {
					for x := 0; x < 1024; x++ {
						i := y*4096 + x*4
						img.Set(x, y0+y, color.RGBA{p[i+2], p[i+1], p[i], 255})
					}
				}
			}
			put(top, 0)
			put(bottom, 768+gap)
			f, err := os.Create(filepath.Join(dir, s.name+".png"))
			if err != nil {
				t.Fatal(err)
			}
			defer f.Close()
			if err := png.Encode(f, img); err != nil {
				t.Fatal(err)
			}
		})
	}
	_ = flash.Port{}
}
