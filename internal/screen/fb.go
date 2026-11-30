package screen

import (
	"fmt"
	"io"
	"os"
	"strconv"
	"strings"
)

// Geometry is a picture's size and layout: Width×Height pixels, Stride bytes a row, each pixel in Format.
type Geometry struct {
	Width, Height, Stride int
	Format                PixelFormat // the zero value is RGB565, the CardputerZero's
}

// PixelFormat is how one pixel is laid out in memory.
type PixelFormat int

const (
	// RGB565 is 16 bits a pixel, little-endian: the CardputerZero's /dev/fb0.
	RGB565 PixelFormat = iota
	// XRGB8888 is 32 bits a pixel, little-endian (blue, green, red, then a byte unused): Wayland's wl_shm format 1,
	// which every compositor offers (the RG DS Plus's Weston among them, DS-0's C9).
	XRGB8888
)

// Bytes is the size of one pixel.
func (f PixelFormat) Bytes() int {
	if f == XRGB8888 {
		return 4
	}
	return 2
}

// encode is c's bytes in this format.
func (f PixelFormat) encode(c color) []byte {
	if f == XRGB8888 {
		return []byte{c.b, c.g, c.r, 0}
	}
	v := rgb(c.r, c.g, c.b)
	return []byte{byte(v), byte(v >> 8)}
}

// FramebufferGeometry reads fb0's size from sysfs (the device's is 320×170, 640 bytes a row).
func FramebufferGeometry(sys string) (Geometry, error) {
	read := func(name string) (string, error) {
		b, err := os.ReadFile(sys + "/" + name)
		return strings.TrimSpace(string(b)), err
	}
	size, err := read("virtual_size")
	if err != nil {
		return Geometry{}, err
	}
	w, h, ok := strings.Cut(size, ",")
	if !ok {
		return Geometry{}, fmt.Errorf("odd framebuffer size %q", size)
	}
	var g Geometry
	if g.Width, err = strconv.Atoi(w); err != nil {
		return Geometry{}, err
	}
	if g.Height, err = strconv.Atoi(h); err != nil {
		return Geometry{}, err
	}
	bpp, err := read("bits_per_pixel")
	if err != nil {
		return Geometry{}, err
	}
	if bpp != "16" {
		return Geometry{}, fmt.Errorf("the framebuffer has %s bits a pixel; only 16 is supported", bpp)
	}
	g.Stride = g.Width * 2
	if s, err := read("stride"); err == nil {
		if n, err := strconv.Atoi(s); err == nil && n >= g.Width*2 {
			g.Stride = n
		}
	}
	return g, nil
}

// color is 8 bits each of red, green and blue.
type color struct{ r, g, b uint8 }

// colors are the 16 basic colors plus the default foreground and background. Close to what the CLI app shows: grey
// (8) is a mid grey, white (7) a light grey, and the default text a near white on black.
var colors = [18]color{
	{0, 0, 0}, {205, 49, 49}, {13, 188, 121}, {229, 229, 16},
	{36, 114, 200}, {188, 63, 188}, {17, 168, 205}, {204, 204, 204},
	{128, 128, 128}, {241, 76, 76}, {35, 209, 139}, {245, 245, 67},
	{59, 142, 234}, {214, 112, 214}, {41, 184, 219}, {255, 255, 255},
	DefaultFG: {230, 230, 230},
	DefaultBG: {0, 0, 0},
}

// palette is colors as RGB565, the Zero's.
var palette = func() (p [18]uint16) {
	for i, c := range colors {
		p[i] = rgb(c.r, c.g, c.b)
	}
	return p
}()

func rgb(r, g, b uint8) uint16 {
	return uint16(r>>3)<<11 | uint16(g>>2)<<5 | uint16(b>>3)
}

// Screen draws grids of cells to the whole framebuffer, centred. Only the text rows that changed since the last draw
// are written. The launcher's bar isn't kept: it stops drawing while an app it started runs, so the bar would only be
// a frozen picture (docs/device.md, "Apps started from the home screen").
type Screen struct {
	out        io.WriterAt
	geo        Geometry
	font       *Font
	scale      int // each font pixel drawn as a scale×scale block
	cw, ch     int // a cell's size in pixels: the font's times scale
	Cols, Rows int
	left, top  int
	prev       Grid
	band       []byte     // one text row's pixels, Stride × cell height
	pix        [18][]byte // colors in geo.Format
	bpp        int        // bytes a pixel
}

// NewScreen fits as many cells as the font allows into the framebuffer (53×14 in Terminus 6×12 on the device).
func NewScreen(out io.WriterAt, geo Geometry, font *Font) (*Screen, error) {
	return NewScaledScreen(out, geo, font, 1)
}

// NewScaledScreen is NewScreen with each font pixel drawn as a scale×scale block: on the RG DS Plus's 1024×768
// panels, Terminus 6×12 at 3 gives the top panel 56×21 cells, letters about 3 mm tall (SPEC.md 11, 8.1.2).
func NewScaledScreen(out io.WriterAt, geo Geometry, font *Font, scale int) (*Screen, error) {
	if scale < 1 {
		return nil, fmt.Errorf("a glyph scale of %d", scale)
	}
	cw, ch := font.W*scale, font.H*scale
	cols, rows := geo.Width/cw, geo.Height/ch
	if cols < 20 || rows < 5 {
		return nil, fmt.Errorf("a %d×%d font at %d× gives only %d×%d on this screen", font.W, font.H, scale, cols, rows)
	}
	bpp := geo.Format.Bytes()
	if geo.Stride < geo.Width*bpp {
		return nil, fmt.Errorf("a stride of %d bytes is less than %d pixels of %d bytes", geo.Stride, geo.Width, bpp)
	}
	s := &Screen{
		out: out, geo: geo, font: font, scale: scale, cw: cw, ch: ch, Cols: cols, Rows: rows,
		left: (geo.Width - cols*cw) / 2,
		top:  (geo.Height - rows*ch) / 2,
		band: make([]byte, geo.Stride*ch),
		bpp:  bpp,
	}
	for i, c := range colors {
		s.pix[i] = geo.Format.encode(c)
	}
	return s, nil
}

// fill paints b's first n pixels in color c.
func (s *Screen) fill(b []byte, n int, c int) {
	px := s.pix[c]
	for i := 0; i+s.bpp <= len(b) && i < n*s.bpp; i += s.bpp {
		copy(b[i:], px)
	}
}

// Clear paints the whole screen, margins too, in the default background and forgets what was drawn. Whatever was
// there before (the launcher's "loading" picture) goes.
func (s *Screen) Clear() error {
	s.prev = nil
	line := make([]byte, s.geo.Stride)
	s.fill(line, s.geo.Width, DefaultBG)
	for y := 0; y < s.geo.Height; y++ {
		if _, err := s.out.WriteAt(line, int64(y*s.geo.Stride)); err != nil {
			return err
		}
	}
	return nil
}

// Draw writes the rows of g that differ from the last grid drawn.
func (s *Screen) Draw(g Grid) error {
	for y := 0; y < s.Rows && y < len(g); y++ {
		if s.prev != nil && y < len(s.prev) && sameRow(s.prev[y], g[y]) {
			continue
		}
		if err := s.drawRow(y, g[y]); err != nil {
			return err
		}
	}
	s.prev = cloneGrid(g)
	return nil
}

func (s *Screen) drawRow(y int, row []Cell) error {
	fw, fh, k, bpp, stride := s.font.W, s.font.H, s.scale, s.bpp, s.geo.Stride
	// The band covers the full width; the margins either side are background.
	for line := 0; line < s.ch; line++ {
		s.fill(s.band[line*stride:(line+1)*stride], s.geo.Width, DefaultBG)
	}
	for x := 0; x < s.Cols; x++ {
		c := blank
		if x < len(row) {
			c = row[x]
		}
		fg, bgc := s.pix[c.FG%18], s.pix[c.BG%18]
		if c.Reverse {
			fg, bgc = bgc, fg
		}
		glyph := s.font.Glyph(c.R)
		for gy := 0; gy < fh; gy++ {
			rowBits := glyph[gy*s.font.RowBytes : (gy+1)*s.font.RowBytes]
			// One font row is k lines of the band, each font pixel k pixels across.
			first := gy * k * stride
			base := first + (s.left+x*s.cw)*bpp
			for gx := 0; gx < fw; gx++ {
				px := bgc
				if rowBits[gx/8]&(0x80>>(gx%8)) != 0 {
					px = fg
				}
				for i := 0; i < k; i++ {
					copy(s.band[base+(gx*k+i)*bpp:], px)
				}
			}
			for i := 1; i < k; i++ {
				copy(s.band[first+i*stride+(s.left+x*s.cw)*bpp:first+i*stride+(s.left+(x+1)*s.cw)*bpp],
					s.band[base:base+s.cw*bpp])
			}
		}
	}
	_, err := s.out.WriteAt(s.band, int64((s.top+y*s.ch)*stride))
	return err
}

func sameRow(a, b []Cell) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if a[i] != b[i] {
			return false
		}
	}
	return true
}

func cloneGrid(g Grid) Grid {
	out := make(Grid, len(g))
	for y := range g {
		out[y] = append([]Cell(nil), g[y]...)
	}
	return out
}
