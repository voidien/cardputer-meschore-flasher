package screen

import (
	"bytes"
	_ "embed"
)

// terminus is Terminus 6×12 as Debian 13's console-setup builds it (Uni2-Terminus12x6.psf.gz, from Terminus's
// ter-u12n.bdf: "Copyright (C) 2019 Dimitar Toshkov Zhekov", "Licensed under the SIL Open Font License, Version
// 1.1"; THIRD_PARTY_NOTICES). It is the CardputerZero's own system font, copied off the device in Phase 3 (27 Nov
// 2026; sha256 7786a720a0da0ca33222a6ac97f035a044cb42c60debd5fd4b798e745b6f448e), so both devices draw the same letters.
//
//go:embed fonts/Uni2-Terminus12x6.psf.gz
var terminus []byte

// BuiltinFont is meshflash's own copy of Terminus 6×12, for a device with no console font: the RG DS Plus's stock
// firmware has none (research D27, DS-0's C14). SPEC.md 11 (8.1.3) chose to build it in: a few kilobytes, one fewer
// file to copy, and it can't go missing.
func BuiltinFont() (*Font, error) { return LoadFont(bytes.NewReader(terminus)) }
