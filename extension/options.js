'use strict';

// The keys Firefox accepts in an extension shortcut. Same list and same
// lookup order as Firefox's own editor in about:addons, so a key press
// records the same shortcut here as it would there.
const VALID_KEYS = new Set([
    ...'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789',
    ...Array.from({ length: 19 }, (_, i) => `F${i + 1}`),
    'Home', 'End', 'PageUp', 'PageDown', 'Insert', 'Delete',
    'Up', 'Down', 'Left', 'Right', 'Comma', 'Period', 'Space',
]);
const REMAP = { ',': 'Comma', '.': 'Period', ' ': 'Space' };
const MODIFIER_KEYS = ['Control', 'Alt', 'AltGraph', 'Shift', 'Meta', 'OS'];

// How long to wait for the test press before suggesting the shortcut is taken.
const TEST_PRESS_WAIT = 10000;

// The box each row goes in.
function boxFor(name) {
    if (/^toggle-(group-\d|last-group)$/.test(name)) return 'toggle-shortcuts';
    if (/^(go-to-group|(next|previous|last)-(group|tab)|group-[1-8])$/.test(name)) return 'group-shortcuts';
    return 'shortcuts';
}

let os = 'linux';
let defaults = {};
let commands = [];
const rows = new Map();
let recording = null;
let testing = null;

// ─── Rows ─────────────────────────────────────────────────────────────────────

async function refresh() {
    commands = await browser.commands.getAll();
    // The menu shortcut matters least, so it goes last.
    commands.sort((a, b) => a.name.startsWith('_') - b.name.startsWith('_'));
    for (const command of commands) {
        if (!rows.has(command.name)) {
            const row = buildRow(command);
            rows.set(command.name, row);
            document.getElementById(boxFor(command.name)).append(row.el);
        }
        if (recording?.name !== command.name) showShortcut(command.name);
    }
}

function buildRow(command) {
    const el = document.createElement('div');
    el.className = 'row';

    const label = document.createElement('span');
    label.id = `label-${command.name}`;
    label.textContent = command.description;

    // Not a <button>: a button clicks itself on Space or Enter keyup, which
    // would restart recording right after a shortcut that uses those keys.
    const button = document.createElement('div');
    button.className = 'shortcut';
    button.id = `shortcut-${command.name}`;
    button.tabIndex = 0;
    button.setAttribute('role', 'button');
    button.setAttribute('aria-labelledby', `${label.id} ${button.id}`);
    button.addEventListener('click', () => startRecording(command.name));
    button.addEventListener('keydown', e => {
        if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            startRecording(command.name);
        }
    });

    const reset = document.createElement('button');
    reset.type = 'button';
    reset.className = 'reset';
    reset.id = `reset-${command.name}`;
    reset.textContent = 'Reset';
    reset.setAttribute('aria-labelledby', `${reset.id} ${label.id}`);
    reset.addEventListener('click', () => resetShortcut(command.name));

    const status = document.createElement('div');
    status.className = 'status';
    status.setAttribute('role', 'status');

    el.append(label, button, reset, status);
    return { el, button, reset, status };
}

function currentShortcut(name) {
    return commands.find(c => c.name === name)?.shortcut || '';
}

function showShortcut(name) {
    const { button, reset } = rows.get(name);
    const shortcut = currentShortcut(name);
    button.textContent = shortcut ? formatShortcut(shortcut, os) : 'Not set';
    button.classList.toggle('unset', !shortcut);
    button.classList.remove('recording');
    reset.hidden = shortcut === defaults[name];
    reset.title = defaults[name]
        ? `Back to ${formatShortcut(defaults[name], os)}`
        : 'Remove the shortcut';
}

function setStatus(name, text, kind = '') {
    const { status } = rows.get(name);
    status.textContent = text;
    status.className = `status ${kind}`;
}

// ─── Recording ────────────────────────────────────────────────────────────────

function startRecording(name) {
    if (recording?.name === name) return;
    recording?.cancel();
    stopTest();

    const { button } = rows.get(name);
    button.textContent = 'Press keys';
    button.classList.add('recording');
    button.classList.remove('unset');
    setStatus(name, '');

    function onKey(e) {
        if (e.key === 'Tab') {
            // Let focus move on.
            cancel();
            return;
        }
        e.preventDefault();
        e.stopPropagation();

        const plain = !e.ctrlKey && !e.altKey && !e.shiftKey && !e.metaKey;
        if (plain && e.key === 'Escape') {
            cancel();
            return;
        }
        if (plain && (e.key === 'Backspace' || e.key === 'Delete')) {
            stop();
            apply(name, '');
            return;
        }
        if (MODIFIER_KEYS.includes(e.key)) {
            const held = modifiersOf(e);
            button.textContent = held.length ? `${formatShortcut(held.join('+') + '+', os)}` : 'Press keys';
            return;
        }

        const result = shortcutFor(e);
        if (result.error) {
            button.textContent = 'Press keys';
            setStatus(name, result.error, 'error');
            return;
        }
        if (usedElsewhere(name, result.shortcut)) {
            button.textContent = 'Press keys';
            return;
        }
        stop();
        apply(name, result.shortcut);
    }

    function stop() {
        document.removeEventListener('keydown', onKey, true);
        button.removeEventListener('blur', cancel);
        recording = null;
    }

    function cancel() {
        stop();
        showShortcut(name);
        setStatus(name, '');
    }

    document.addEventListener('keydown', onKey, true);
    button.addEventListener('blur', cancel);
    button.focus();
    recording = { name, cancel };
}

// Says so when another command has the shortcut already.
function usedElsewhere(name, shortcut) {
    const other = commands.find(c => c.name !== name && c.shortcut === shortcut);
    if (!other) return false;
    setStatus(name, `${formatShortcut(shortcut, os)} is already used for "${other.description}".`, 'error');
    return true;
}

function modifiersOf(e) {
    if (os === 'mac') {
        return [e.ctrlKey && 'MacCtrl', e.altKey && 'Alt', e.metaKey && 'Command', e.shiftKey && 'Shift']
            .filter(Boolean);
    }
    return [e.ctrlKey && 'Ctrl', e.altKey && 'Alt', e.shiftKey && 'Shift'].filter(Boolean);
}

function keyOf(e) {
    const trim = s => s.replace(/^(?:Digit|Numpad|Arrow)/, '');
    const candidates = [
        String.fromCharCode(e.keyCode), // a letter or digit, as the layout types it
        e.code.toUpperCase(),           // a letter, by position: KEYA is not one, F5 is
        trim(e.code),                   // Digit3, ArrowUp, Numpad9, Home, Space
        trim(e.key),
        REMAP[e.key] ?? e.key,          // Comma, Period, Space
    ];
    return candidates.find(k => VALID_KEYS.has(k)) ?? null;
}

// The rules Firefox applies when a shortcut is saved.
function shortcutFor(e) {
    if (e.metaKey && os !== 'mac') {
        return { error: 'Firefox does not support the Super (Windows) key in shortcuts.' };
    }
    const key = keyOf(e);
    if (!key) return { error: 'That key cannot be used in a shortcut.' };

    const modifiers = modifiersOf(e);
    const functionKey = /^F\d+$/.test(key);
    if (modifiers.length > 2) {
        return { error: 'Use at most two modifier keys.' };
    }
    if (!functionKey && (modifiers.length === 0 || (modifiers.length === 1 && modifiers[0] === 'Shift'))) {
        return { error: os === 'mac' ? 'Include ⌘, ⌃ or ⌥.' : 'Include Ctrl or Alt.' };
    }
    return { shortcut: [...modifiers, key].join('+') };
}

async function apply(name, shortcut) {
    try {
        await browser.commands.update({ name, shortcut });
    } catch (error) {
        await refresh();
        setStatus(name, `Firefox refused it: ${error.message}`, 'error');
        return;
    }
    await refresh();
    if (currentShortcut(name) !== shortcut) {
        setStatus(name, 'Firefox did not accept that shortcut.', 'error');
    } else if (shortcut) {
        askForTestPress(name, shortcut);
    } else {
        setStatus(name, 'Removed.');
    }
}

async function resetShortcut(name) {
    recording?.cancel();
    stopTest();
    if (defaults[name] && usedElsewhere(name, defaults[name])) return;
    await browser.commands.reset(name);
    await refresh();
    if (currentShortcut(name) !== defaults[name]) {
        // The default on this computer is another one than in the manifest.
        await browser.commands.update({ name, shortcut: defaults[name] });
        await refresh();
    }
    const shortcut = currentShortcut(name);
    if (shortcut) askForTestPress(name, shortcut);
    else setStatus(name, '');
}

// ─── Test press ───────────────────────────────────────────────────────────────
//
// Firefox saves any well-formed shortcut, even one it or the desktop already
// uses, and then the key never reaches the extension. The background reports
// the next press of the command on this page instead of running it. It stops
// waiting for one when the page closes, as the port closes with it.

const port = browser.runtime.connect({ name: 'options' });

function askForTestPress(name, shortcut) {
    stopTest();
    const keys = formatShortcut(shortcut, os);
    setStatus(name, `Saved. Press ${keys} once to check that it works.`);
    const timer = setTimeout(() => {
        if (testing?.name !== name) return;
        setStatus(name, `Nothing arrived yet. If you did press ${keys}, another add-on, Firefox or your `
            + 'desktop is probably using it, so pick another one.', 'error');
    }, TEST_PRESS_WAIT);
    testing = { name, timer };
    port.postMessage({ type: 'verify', command: name });
}

function stopTest() {
    if (!testing) return;
    const { name, timer } = testing;
    clearTimeout(timer);
    testing = null;
    // From now on, a press does its job. The warning that none arrived stays.
    if (!rows.get(name).status.classList.contains('error')) setStatus(name, 'Saved.');
    port.postMessage({ type: 'verify', command: null });
}

port.onMessage.addListener(message => {
    if (message.type !== 'verified' || testing?.name !== message.command) return;
    clearTimeout(testing.timer);
    testing = null;
    // A click on the toolbar button opens the menu as well.
    const works = message.command === '_execute_browser_action' ? 'The menu opened.' : 'Works.';
    // On macOS, Option types a character wherever there is a cursor.
    const types = os === 'mac' && /^Alt\+(Shift\+)?([A-Z0-9]|Comma|Period|Space)$/.test(currentShortcut(message.command));
    setStatus(message.command, types ? `${works} In a text field, ⌥ types a character instead.` : works, 'ok');
});

// ─── Page ─────────────────────────────────────────────────────────────────────

async function init() {
    document.getElementById('version').textContent = `Groupies ${browser.runtime.getManifest().version}`;
    os = await platform;
    defaults = await defaultShortcuts();
    if (os === 'mac') {
        for (const kbd of document.querySelectorAll('kbd')) {
            if (kbd.textContent === 'Ctrl') kbd.textContent = '⌘';
        }
    }
    await refresh();
    browser.commands.onChanged.addListener(() => refresh());

    // Each checkbox has the name of its setting.
    for (const [name, value] of Object.entries(await browser.storage.local.get(DEFAULT_SETTINGS))) {
        const box = document.getElementById(name);
        box.checked = value;
        box.addEventListener('change', () => browser.storage.local.set({ [name]: box.checked }));
    }
    // The second of these goes further than the first, and is nothing without it.
    const [others, always] = ['collapseOthers', 'collapseAlways'].map(id => document.getElementById(id));
    const showAlways = () => { always.disabled = !others.checked; };
    others.addEventListener('change', showAlways);
    showAlways();

    document.getElementById('firefox-editor').addEventListener('click', () => {
        browser.commands.openShortcutSettings();
    });
}

init();
