'use strict';

// Shared by the popup and the options page.

const platform = browser.runtime.getPlatformInfo().then(info => info.os);

// Firefox stores shortcuts as e.g. "Alt+Shift+N". On macOS, Ctrl in that
// string means Command and MacCtrl means Control; show them the way the
// rest of macOS does.
const MAC_SYMBOLS = { MacCtrl: '⌃', Alt: '⌥', Shift: '⇧', Command: '⌘', Ctrl: '⌘' };
const ARROWS = { Up: '↑', Down: '↓', Left: '←', Right: '→' };

// The keys of a shortcut one by one, as they are on a keyboard.
function shortcutKeys(shortcut, os) {
    const symbols = os === 'mac' ? { ...MAC_SYMBOLS, ...ARROWS } : ARROWS;
    return shortcut.split('+').map(key => symbols[key] ?? key);
}

function formatShortcut(shortcut, os) {
    if (!shortcut) return '';
    return os === 'mac' ? shortcutKeys(shortcut, os).join('') : shortcut;
}
