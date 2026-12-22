'use strict';

// Shared by the background, the popup and the options page.

const DEFAULT_SETTINGS = { askName: true, collapseOthers: false };

const platform = browser.runtime.getPlatformInfo().then(info => info.os);

// Firefox stores shortcuts as e.g. "Alt+Shift+N". On macOS, Ctrl in that
// string means Command and MacCtrl means Control; show them the way the
// rest of macOS does.
const ARROWS = { Up: '↑', Down: '↓', Left: '←', Right: '→' };
const MAC_SYMBOLS = {
    ...ARROWS, MacCtrl: '⌃', Alt: '⌥', Shift: '⇧', Command: '⌘', Ctrl: '⌘', PageUp: '⇞', PageDown: '⇟', Delete: '⌦',
};
const PC_KEYS = { ...ARROWS, PageUp: 'PgUp', PageDown: 'PgDn', Insert: 'Ins', Delete: 'Del' };

// The keys of a shortcut one by one, as they are on a keyboard.
function shortcutKeys(shortcut, os) {
    const names = os === 'mac' ? MAC_SYMBOLS : PC_KEYS;
    return shortcut.split('+').map(key => names[key] ?? key);
}

function formatShortcut(shortcut, os) {
    if (!shortcut) return '';
    return os === 'mac' ? shortcutKeys(shortcut, os).join('') : shortcut;
}
