'use strict';

// Shared by the popup and the options page.

const platform = browser.runtime.getPlatformInfo().then(info => info.os);

// Firefox stores shortcuts as e.g. "Alt+Shift+N". On macOS, Ctrl in that
// string means Command and MacCtrl means Control; show them the way the
// rest of macOS does.
const MAC_SYMBOLS = { MacCtrl: '⌃', Alt: '⌥', Shift: '⇧', Command: '⌘', Ctrl: '⌘' };
const MAC_KEYS = { Up: '↑', Down: '↓', Left: '←', Right: '→' };

function formatShortcut(shortcut, os) {
    if (!shortcut) return '';
    if (os !== 'mac') return shortcut;
    const parts = shortcut.split('+');
    const key = parts.pop();
    return parts.map(p => MAC_SYMBOLS[p] ?? p).join('') + (MAC_KEYS[key] ?? key);
}
