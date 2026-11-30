package screen

import (
	"strings"
	"unicode"
	"unicode/utf8"

	tea "github.com/charmbracelet/bubbletea"
)

// KeypadScale is the bottom panel's glyph scale: Terminus 6×12 at 4 gives 42×16 cells of 24×48 pixels on its
// 1024×768, so a key of 3×2 cells is 72×96 pixels with a cell's gap around it, bigger than rgds-terminal's 68-pixel
// unit (research D28).
const KeypadScale = 4

// Keypad is the RG DS Plus's bottom panel (SPEC.md 11, 8.3.1 to 8.3.3): outside a text box, a tap button for each
// action of the screen's key hint, plus Enter, Esc and ? wherever the hint lacks them; while a text box is open, a
// QWERTY keyboard with a number row and a page of symbols, Enter, Esc, Tab and Backspace always on it. Every key
// sends the message the Cardputer's key would, so internal/ui sees no difference. A key acts on a tap that went down
// and lifted inside it (Tap), and no key lights up when pressed, so nothing on this panel shows what is typed: a
// password's text appears only as dots, on the top panel.
type Keypad struct {
	Cols, Rows int

	typing   bool
	password bool
	hint     string
	symbols  bool // the keyboard's second page
	shift    bool // the next letter in capitals
	keys     []padKey
}

// padKey is one key: its cells, its two lines of label, and what it sends or changes.
type padKey struct {
	x, y, w, h  int
	top, bottom string
	msg         tea.KeyMsg
	toggle      func(*Keypad) // a key that changes the keypad instead of sending
}

// NewKeypad is a keypad of cols×rows cells (42×16 on the DS+).
func NewKeypad(cols, rows int) *Keypad {
	k := &Keypad{Cols: cols, Rows: rows}
	k.layout()
	return k
}

// Show sets what the panel shows, from the model's Panel: a text box open (the keyboard), a password in it, and the
// key hint. It says whether that changed what is drawn.
func (k *Keypad) Show(typing, password bool, hint string) bool {
	if typing == k.typing && password == k.password && (typing || hint == k.hint) {
		return false
	}
	if typing != k.typing {
		k.symbols, k.shift = false, false // each text box starts on letters
	}
	k.typing, k.password, k.hint = typing, password, hint
	k.layout()
	return true
}

// Tap is the message for a tap that went down in cell (fromX, fromY) and lifted in (toX, toY): the key's, when
// both are inside one key. A key that changes the keypad (Shift, the symbols page) changes it and sends nothing;
// redraw then.
func (k *Keypad) Tap(fromX, fromY, toX, toY int) (tea.Msg, bool) {
	a, b := k.at(fromX, fromY), k.at(toX, toY)
	if a == nil || a != b {
		return nil, false
	}
	if a.toggle != nil {
		a.toggle(k)
		k.layout()
		return nil, false
	}
	msg := a.msg
	if k.shift && msg.Type == tea.KeyRunes {
		k.shift = false
		k.layout()
	}
	return msg, true
}

func (k *Keypad) at(x, y int) *padKey {
	for i := range k.keys {
		c := &k.keys[i]
		if x >= c.x && x < c.x+c.w && y >= c.y && y < c.y+c.h {
			return c
		}
	}
	return nil
}

// Grid draws the keys: each a block in reverse video with its label, a cell's gap between keys.
func (k *Keypad) Grid() Grid {
	g := NewGrid(k.Cols, k.Rows)
	for _, c := range k.keys {
		for y := c.y; y < c.y+c.h && y < k.Rows; y++ {
			for x := c.x; x < c.x+c.w && x < k.Cols; x++ {
				g[y][x] = Cell{R: ' ', FG: DefaultFG, BG: DefaultBG, Reverse: true}
			}
		}
		label := func(y int, s string) {
			if y >= k.Rows || s == "" {
				return
			}
			n := utf8.RuneCountInString(s)
			if n > c.w {
				s, n = string([]rune(s)[:c.w]), c.w
			}
			x := c.x + (c.w-n)/2
			for _, r := range s {
				if x < k.Cols {
					g[y][x].R = r
				}
				x++
			}
		}
		label(c.y, c.top)
		label(c.y+1, c.bottom)
	}
	return g
}

// The layout's measures: a key is keyH rows tall with a row's gap, starting at padTop; the keyboard's keys are a
// unit of kbW cells with a cell's gap, the tap buttons btnW cells; both start at padLeft.
const (
	padTop  = 1
	padLeft = 1
	keyH    = 2
	kbW     = 3
	btnW    = 13
	btnCols = 3
)

func (k *Keypad) layout() {
	if k.typing {
		k.keys = k.keyboard()
	} else {
		k.keys = k.buttons()
	}
}

// buttons are the tap buttons for the hint's actions, three to a row, then Enter, Esc and ? if the hint has none.
// No hint is no buttons: every screen draws one, so none means the lock's page, where nothing but the unlock's
// buttons does anything (or no model yet).
func (k *Keypad) buttons() []padKey {
	if strings.TrimSpace(k.hint) == "" {
		return nil
	}
	type action struct {
		top, bottom string
		msg         tea.KeyMsg
	}
	var acts []action
	var enter, esc, help bool // the three every screen's panel has
	add := func(top, bottom string, msg tea.KeyMsg) {
		switch {
		case msg.Type == tea.KeyEnter:
			enter = true
		case msg.Type == tea.KeyEsc:
			esc = true
		case msg.Type == tea.KeyRunes && msg.String() == "?":
			help = true
		}
		acts = append(acts, action{top, bottom, msg})
	}
	for _, item := range hintItems(k.hint) {
		key, word := item[0], item[1]
		switch key {
		case "j/k":
			add("▲", word, tea.KeyMsg{Type: tea.KeyUp})
			add("▼", word, tea.KeyMsg{Type: tea.KeyDown})
		default:
			if msg, ok := hintKey(key); ok {
				add(key, word, msg)
			}
		}
	}
	if !enter {
		add("enter", "", tea.KeyMsg{Type: tea.KeyEnter})
	}
	if !esc {
		add("esc", "", tea.KeyMsg{Type: tea.KeyEsc}) // what Esc does here is the screen's: on Board it quits
	}
	if !help {
		add("?", "help", runes('?'))
	}
	var keys []padKey
	for i, a := range acts {
		row, col := i/btnCols, i%btnCols
		y := padTop + row*(keyH+1)
		if y+keyH > k.Rows {
			break
		}
		keys = append(keys, padKey{x: padLeft + col*(btnW+1), y: y, w: btnW, h: keyH, top: a.top, bottom: a.bottom,
			msg: a.msg})
	}
	return keys
}

// hintItems splits a key hint into its "key word" pairs: "enter choose  s set up  ? help" is enter/choose, s/set up
// and ?/help; "any other key no" is esc/no (any key but the one asked says no, and Esc is never a yes).
func hintItems(hint string) [][2]string {
	var out [][2]string
	for _, part := range strings.Split(hint, "  ") {
		part = strings.TrimSpace(part)
		if part == "" {
			continue
		}
		if rest, ok := strings.CutPrefix(part, "any other key "); ok {
			out = append(out, [2]string{"esc", rest})
			continue
		}
		if rest, ok := strings.CutPrefix(part, "other keys "); ok {
			out = append(out, [2]string{"esc", rest})
			continue
		}
		key, word, _ := strings.Cut(part, " ")
		out = append(out, [2]string{key, word})
	}
	return out
}

// hintKey is the message a hint's key name stands for.
func hintKey(name string) (tea.KeyMsg, bool) {
	switch name {
	case "enter":
		return tea.KeyMsg{Type: tea.KeyEnter}, true
	case "esc":
		return tea.KeyMsg{Type: tea.KeyEsc}, true
	case "tab":
		return tea.KeyMsg{Type: tea.KeyTab}, true
	case "space":
		return tea.KeyMsg{Type: tea.KeySpace, Runes: []rune{' '}}, true
	}
	if r, size := utf8.DecodeRuneInString(name); size == len(name) && r != utf8.RuneError && unicode.IsPrint(r) {
		return runes(r), true
	}
	return tea.KeyMsg{}, false
}

// The keyboard's pages: four rows of ten keys, then Shift or the page key, Space, Tab, Esc and Enter.
var (
	kbLetters = [4]string{"1234567890", "qwertyuiop", "asdfghjkl\b", "\x0ezxcvbnm.-"}
	kbSymbols = [4]string{"!@#$%^&*()", "~`_-+=[]{}", ";:'\"<>\\|/\b", ",.?/:;-_+="}
)

func (k *Keypad) keyboard() []padKey {
	var keys []padKey
	rows := kbLetters
	if k.symbols {
		rows = kbSymbols
	}
	for r, row := range rows {
		for c, ch := range []rune(row) {
			key := padKey{x: padLeft + c*(kbW+1), y: padTop + r*(keyH+1), w: kbW, h: keyH}
			switch ch {
			case '\b': // Terminus has no ⌫
				key.top, key.msg = "←", tea.KeyMsg{Type: tea.KeyBackspace}
			case 0x0e: // Shift: the next letter in capitals, shown on the keys while it is on
				key.top, key.toggle = "aA", func(k *Keypad) { k.shift = !k.shift }
			default:
				if k.shift && unicode.IsLetter(ch) {
					ch = unicode.ToUpper(ch)
				}
				key.top, key.msg = string(ch), runes(ch)
			}
			keys = append(keys, key)
		}
	}
	y := padTop + 4*(keyH+1)
	unit := func(n int) int { return n*(kbW+1) - 1 } // n keys' width, their gaps inside
	x := padLeft
	place := func(n int, top string, msg tea.KeyMsg, toggle func(*Keypad)) {
		keys = append(keys, padKey{x: x, y: y, w: unit(n), h: keyH, top: top, msg: msg, toggle: toggle})
		x += n * (kbW + 1)
	}
	page := "#+="
	if k.symbols {
		page = "abc"
	}
	place(2, page, tea.KeyMsg{}, func(k *Keypad) { k.symbols, k.shift = !k.symbols, false })
	place(4, "space", tea.KeyMsg{Type: tea.KeySpace, Runes: []rune{' '}}, nil)
	place(1, "tab", tea.KeyMsg{Type: tea.KeyTab}, nil)
	place(1, "esc", tea.KeyMsg{Type: tea.KeyEsc}, nil)
	place(2, "enter", tea.KeyMsg{Type: tea.KeyEnter}, nil)
	return keys
}
