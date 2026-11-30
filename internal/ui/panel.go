package ui

// Panel is what the RG DS Plus's bottom panel shows, asked after each View as Dark is (internal/screen's Run asks
// both, by type assertion, since ui can't import screen): whether a text box has the keys, so the keyboard shows;
// whether it holds a password, so no key lights up as it is tapped (the panel never shows what is typed either:
// SPEC.md 11, 8.3.3); and the key hint View drew last, whose actions become the panel's tap buttons when no text
// box is open (8.3.1). While locked, or quitting, nothing: the panel is then dark or gone. It does no I/O.
func (m *Model) Panel() (typing, password bool, hint string) {
	if m.lock.on || m.quit {
		return false, false, ""
	}
	typing = !m.help && m.confirm == noConfirm && m.textBoxOpen()
	password = typing && m.screen == scrSetup && m.setup.box.mask
	return typing, password, m.panelHint
}
