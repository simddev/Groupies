'use strict';

// Shared by the background, the popup and the settings page.

// Each has a checkbox on the settings page. collapseAlways does nothing without
// collapseOthers.
const DEFAULT_SETTINGS = { askName: true, collapseOthers: false, collapseAlways: false, leaveCollapsed: false };

const platform = browser.runtime.getPlatformInfo().then(info => info.os);

// ─── Shortcuts ────────────────────────────────────────────────────────────────

// Firefox stores shortcuts as e.g. "Alt+Shift+N". On macOS, Ctrl in that
// string means Command and MacCtrl means Control; show them the way the
// rest of macOS does.
const ARROWS = { Up: '↑', Down: '↓', Left: '←', Right: '→' };
const MAC_SYMBOLS = {
    ...ARROWS, MacCtrl: '⌃', Alt: '⌥', Shift: '⇧', Command: '⌘', Ctrl: '⌘',
    PageUp: '⇞', PageDown: '⇟', Home: '↖', End: '↘', Delete: '⌦', Comma: ',', Period: '.',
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

// ─── Tabs ─────────────────────────────────────────────────────────────────────

// Value of tab.groupId for a tab that is not in a group.
const NO_GROUP = -1;

// When a tab was last the active one, as the background has noted it since it
// started. Firefox's own lastAccessed cannot tell: it is set when a tab opens
// too, even in the background, so a tab nobody has looked at would count as
// used. For tabs from before that, as a rule restored from an earlier session,
// it is all there is.
function lastUsed(tab, { started, activeAt }) {
    return activeAt.get(tab.id) ?? (tab.lastAccessed < started ? tab.lastAccessed : 0);
}

// Two tabs next to each other on the screen, which Firefox has since 149.
function shareSplitView(a, b) {
    return a.splitViewId >= 0 && a.splitViewId === b.splitViewId;
}

// Of all tabs of a window, those that nobody would miss right now: not on the
// screen, playing sound or in a call.
function unloadable(tabs) {
    const active = tabs.filter(t => t.active);
    const onScreen = t => active.some(a => a === t || shareSplitView(a, t));
    const inCall = t => Object.values(t.sharingState ?? {}).some(Boolean);
    return tabs.filter(t => !t.discarded && !t.audible && !onScreen(t) && !inCall(t));
}
