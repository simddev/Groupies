// Browser-side helpers for run.py. Each test script runs in the browser's
// privileged (chrome) context with this file in front of it.

const win = Services.wm.getMostRecentWindow('navigator:browser');
const gBrowser = win.gBrowser;
const ext = WebExtensionPolicy.getByID('groupies@localhost').extension;
const SessionStore = win.SessionStore;
const sleep = ms => new Promise(r => win.setTimeout(r, ms));

async function until(check, what, ms = 5000) {
  const start = Date.now();
  while (Date.now() - start < ms) {
    const value = check();
    if (value) return value;
    await sleep(20);
  }
  throw new Error('timed out waiting for ' + what + '; strip is ' + strip());
}

const nameOf = t => t.getAttribute('test-name') || '+';

// Tab strip in the notation the tests use: A B* G{C D} H~{E}
function strip(w = win) {
  const parts = [];
  let group = null, buf = null;
  const flush = () => { if (buf) parts.push(buf.head + '{' + buf.tabs.join(' ') + '}'); buf = null; };
  for (const t of w.gBrowser.tabs) {
    const label = nameOf(t) + (t.selected ? '*' : '') + (t.pinned ? '^' : '');
    if (t.group !== group) {
      flush();
      group = t.group;
      if (group) buf = { head: (group.label || '') + (group.collapsed ? '~' : ''), tabs: [] };
    }
    if (buf) buf.tabs.push(label); else parts.push(label);
  }
  flush();
  return parts.join(' ');
}

function closePopups() {
  for (const panel of win.document.querySelectorAll('panel')) {
    if (panel.state === 'open' || panel.state === 'showing') panel.hidePopup();
  }
}

function popupOpen() {
  return [...ext.views].some(v => v.viewType === 'popup');
}

// Headless mode never positions panels, so Firefox never runs the step where
// a new popup takes the keyboard focus, and key events sent to the browser
// window do not reach it. The popup is driven from inside its own process
// instead: a frame script types with a TextInputProcessor there, which gives
// the page the same trusted key events a real keyboard would.
const POPUP_FRAME_SCRIPT = `
const tip = Components.classes['@mozilla.org/text-input-processor;1']
  .createInstance(Components.interfaces.nsITextInputProcessor);
addMessageListener('test:dump', () => {
  const d = content.document;
  const text = id => { const n = d.getElementById(id); return n && !n.hidden ? n.textContent : null; };
  sendAsyncMessage('test:dumped', {
    title: text('title'),
    list: d.getElementById('list').hidden ? null : [...d.querySelectorAll('#list > li')]
      .map(li => (li.classList.contains('selected') ? '>' : '') + li.textContent),
    message: text('message'),
    hint: text('hint'),
    nameForm: !d.getElementById('swatches').hidden,
    input: d.getElementById('input-row').hidden ? null : d.getElementById('input').value,
    active: d.activeElement && (d.activeElement.id || d.activeElement.className || d.activeElement.localName),
    focused: d.hasFocus(),
  });
});
// The input box loses the focus, then the window is told it has the focus.
addMessageListener('test:refocus', () => {
  const d = content.document;
  const name = () => d.activeElement && (d.activeElement.id || d.activeElement.localName);
  d.activeElement?.blur();
  const left = name();
  content.dispatchEvent(new content.FocusEvent('focus'));
  sendAsyncMessage('test:refocused', { left, after: name() });
});
addMessageListener('test:keys', ({ data }) => {
  tip.beginInputTransactionForTests(content);
  const log = [];
  for (const [init, modifiers] of data) {
    const ev = i => new content.KeyboardEvent('', i);
    const d = content.document;
    log.push({ key: init.key, loading: d.body.classList.contains('loading'), before: d.getElementById('input').value });
    for (const m of modifiers) tip.keydown(ev(m));
    tip.keydown(ev(init));
    tip.keyup(ev(init));
    for (const m of [...modifiers].reverse()) tip.keyup(ev(m));
  }
  sendAsyncMessage('test:keys-done', log);
});
`;


// Firefox may load a popup in one <browser> and then move the page into the
// panel's own, so look the element up fresh every time.
function popupBrowser() {
  const all = [...win.document.querySelectorAll('.webextension-popup-browser')];
  return all.reverse().find(b => b.messageManager) || null;
}

function popupRequest(name, reply, data, timeout = 0) {
  const mm = popupBrowser()?.messageManager;
  if (!mm) return Promise.reject(new Error('no popup'));
  const answer = new Promise(resolve => {
    const l = m => { mm.removeMessageListener(reply, l); resolve(m.data); };
    mm.addMessageListener(reply, l);
    mm.sendAsyncMessage(name, data);
  });
  return timeout ? Promise.race([answer, sleep(timeout).then(() => null)]) : answer;
}

function popupState() {
  return popupRequest('test:dump', 'test:dumped');
}

// The frame script moves with the page when Firefox swaps browsers, so ask
// the page whether it already has one rather than marking the element. A
// second copy would type every key twice.
async function scriptPopup() {
  if (await popupRequest('test:dump', 'test:dumped', null, 300)) return;
  popupBrowser().messageManager.loadFrameScript('data:,' + encodeURIComponent(POPUP_FRAME_SCRIPT), false);
}

// Waits for the popup to open and render, and gives it the focus the way
// Firefox does once a popup panel is positioned.
async function waitForPopup(ready = s => s.list || s.message || s.nameForm) {
  await until(popupOpen, 'the popup to open');
  await until(popupBrowser, 'the popup browser');
  await scriptPopup();
  const start = Date.now();
  let state;
  while (Date.now() - start < 5000) {
    state = await popupRequest('test:dump', 'test:dumped', null, 500);
    if (state && ready(state)) break;
    await sleep(25);
  }
  if (!state || !ready(state)) throw new Error('popup did not render: ' + JSON.stringify(state));
  popupBrowser().messageManager.sendAsyncMessage('Extension:GrabFocus', {});
  await sleep(150);
  return state;
}

// Keys typed inside the popup: popupKeys('Work', 'Enter'). A key that closes
// the popup takes the frame script with it, so stop waiting once it is gone.
async function popupKeys(...keys) {
  const seq = [];
  for (const k of keys) {
    if (k.length > 1 && (k in NAMED)) seq.push([keyInit(k), []]);
    else for (const ch of k) seq.push([keyInit(ch), /[A-Z]/.test(ch) ? ['Shift'] : []]);
  }
  return Promise.race([
    popupRequest('test:keys', 'test:keys-done', seq.map(([init, mods]) => [init, mods.map(keyInit)])),
    until(() => !popupOpen(), 'the popup to close', 30000).then(() => null, () => null),
  ]);
}

// Opens the popup's input to keys the way Firefox does, without waiting for
// it to render: the state a fast typist meets.
async function focusPopupEarly() {
  await until(popupOpen, 'popup');
  await until(popupBrowser, 'popup browser');
  popupBrowser().messageManager.loadFrameScript('data:,' + encodeURIComponent(POPUP_FRAME_SCRIPT), false);
  popupBrowser().messageManager.sendAsyncMessage('Extension:GrabFocus', {});
  const start = Date.now();
  while (Date.now() - start < 3000) {
    const state = await popupRequest('test:dump', 'test:dumped', null, 500);
    if (state && state.focused) return state;
    await sleep(10);
  }
  throw new Error('popup never got the focus');
}

async function waitForPopupClosed() {
  await until(() => !popupOpen(), 'the popup to close');
}

// items: [{tab, selected, pinned}] or [{group, collapsed, tabs: [...]}]
async function setup(items) {
  closePopups();
  await sleep(50);
  const old = [...gBrowser.tabs];
  const groups = [];
  let selected = null;
  const add = item => {
    const t = gBrowser.addTrustedTab('about:blank', { skipAnimation: true });
    t.setAttribute('test-name', item.tab);
    if (item.selected) selected = t;
    return t;
  };
  for (const item of items) {
    if (item.tabs) groups.push({ item, tabs: item.tabs.map(add) });
    else {
      const t = add(item);
      if (item.pinned) gBrowser.pinTab(t);
    }
  }
  gBrowser.selectedTab = selected || gBrowser.tabs.find(t => !old.includes(t));
  gBrowser.removeTabs(old, { animate: false, skipSessionStore: true });
  for (const { item, tabs } of groups) {
    // A group's id is the time in ms and a random number up to 100, so two
    // groups made in the same millisecond can end up with the same id.
    await sleep(2);
    const g = gBrowser.addTabGroup(tabs, { label: item.group, insertBefore: tabs[0] });
    if (item.collapsed) g.collapsed = true;
  }
  gBrowser.clearMultiSelectedTabs();
  for (const g of SessionStore.getSavedTabGroups()) SessionStore.forgetSavedTabGroup(g.id);
  await sleep(250); // tabGroups events reach the extension
}

function tab(name) {
  return gBrowser.tabs.find(t => t.getAttribute('test-name') === name);
}

function command(name) {
  ext.shortcuts.onCommand(name);
}

// storage.local as the extension sees it: the IndexedDB backend, with the
// change event that storage.local.set() fires.
async function storageDB() {
  const { ExtensionStorageIDB } = ChromeUtils.importESModule('resource://gre/modules/ExtensionStorageIDB.sys.mjs');
  return [ExtensionStorageIDB, await ExtensionStorageIDB.open(ExtensionStorageIDB.getStoragePrincipal(ext))];
}

async function setOption(key, value) {
  const { ExtensionStorage } = ChromeUtils.importESModule('resource://gre/modules/ExtensionStorage.sys.mjs');
  const [idb, db] = await storageDB();
  const changes = await db.set({ [key]: value }, { serialize: ExtensionStorage.serialize });
  if (changes) idb.notifyListeners(ext.id, changes);
  await sleep(150);
}

async function getOption(key) {
  const [, db] = await storageDB();
  return (await db.get([key]))[key];
}

// ── Keys, sent the way real key presses arrive ──

const tip = Components.classes['@mozilla.org/text-input-processor;1']
  .createInstance(Components.interfaces.nsITextInputProcessor);

const NAMED = {
  Enter: 13, Escape: 27, Tab: 9, Backspace: 8, Delete: 46, Home: 36, End: 35,
  ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40,
  Shift: 16, Control: 17, Alt: 18,
};
const CODES = { Shift: 'ShiftLeft', Control: 'ControlLeft', Alt: 'AltLeft' };
// What the digit keys type with Shift held, on a US keyboard.
const SHIFTED_DIGITS = ')!@#$%^&*(';

function keyInit(k) {
  if (k in NAMED) return { key: k, code: CODES[k] || k, keyCode: NAMED[k] };
  if (/^[a-z]$/i.test(k)) return { key: k, code: 'Key' + k.toUpperCase(), keyCode: k.toUpperCase().charCodeAt(0) };
  if (/^[0-9]$/.test(k)) return { key: k, code: 'Digit' + k, keyCode: k.charCodeAt(0) };
  const digit = SHIFTED_DIGITS.indexOf(k);
  if (digit >= 0) return { key: k, code: 'Digit' + digit, keyCode: 48 + digit };
  if (k === ' ') return { key: ' ', code: 'Space', keyCode: 32 };
  if (k === '"') return { key: '"', code: 'Quote', keyCode: 222 };
  throw new Error('no key for ' + k);
}

function press(key, modifiers = []) {
  if (!tip.beginInputTransactionForTests(win)) throw new Error('input transaction busy');
  const ev = k => new win.KeyboardEvent('', keyInit(k));
  for (const m of modifiers) tip.keydown(ev(m));
  tip.keydown(ev(key));
  tip.keyup(ev(key));
  for (const m of [...modifiers].reverse()) tip.keyup(ev(m));
}

// Shortcut string, e.g. "Alt+Shift+N" or "Alt+Shift+Up", pressed as keys.
function shortcut(s) {
  const parts = s.split('+');
  const key = parts.pop();
  const mods = parts.map(p => ({ Ctrl: 'Control', Alt: 'Alt', Shift: 'Shift' }[p]));
  const arrow = { Up: 'ArrowUp', Down: 'ArrowDown', Left: 'ArrowLeft', Right: 'ArrowRight' }[key];
  if (arrow) press(arrow, mods);
  else if (/^[0-9]$/.test(key)) press(mods.includes('Shift') ? SHIFTED_DIGITS[key] : key, mods);
  else press(mods.includes('Shift') ? key.toUpperCase() : key.toLowerCase(), mods);
}

// Menus of the menu bar that are open: Alt with a letter opens the one that
// has the letter as its access key, before any shortcut sees the key.
function openMenus() {
  return [...win.document.querySelectorAll('#main-menubar > menu')]
    .filter(m => m.open).map(m => m.id);
}

// ── Options page ──

const OPTIONS_FRAME_SCRIPT = `
addMessageListener('opt:dump', () => {
  const rows = [...content.document.querySelectorAll('.row')].map(r => ({
    label: r.children[0].textContent,
    shortcut: r.querySelector('.shortcut').textContent,
    recording: r.querySelector('.shortcut').classList.contains('recording'),
    status: r.querySelector('.status').textContent,
    kind: r.querySelector('.status').className.replace('status', '').trim(),
    reset: !r.querySelector('.reset').hidden,
    box: r.parentElement.id,
  }));
  sendAsyncMessage('opt:dumped', { rows, askName: content.document.getElementById('askName').checked });
});
addMessageListener('opt:click', ({ data }) => {
  const el = content.document.querySelectorAll(data.selector)[data.index];
  if (el) el.click();
  sendAsyncMessage('opt:clicked', el ? null : 'nothing matches ' + data.selector + ' #' + data.index);
});
`;

function optRequest(name, reply, data) {
  const mm = gBrowser.selectedBrowser.messageManager;
  return new Promise((resolve, reject) => {
    const timer = win.setTimeout(() => {
      mm.removeMessageListener(reply, l);
      reject(new Error('the options page did not answer ' + name));
    }, 5000);
    const l = m => { win.clearTimeout(timer); mm.removeMessageListener(reply, l); resolve(m.data); };
    mm.addMessageListener(reply, l);
    mm.sendAsyncMessage(name, data);
  });
}

async function openOptions() {
  const url = `moz-extension://${ext.uuid}/options.html`;
  const t = gBrowser.addTrustedTab(url);
  t.setAttribute('test-name', 'Options');
  gBrowser.selectedTab = t;
  await until(() => t.linkedBrowser.currentURI.spec === url, 'the options page');
  await sleep(800);
  t.linkedBrowser.messageManager.loadFrameScript('data:,' + encodeURIComponent(OPTIONS_FRAME_SCRIPT), false);
  t.linkedBrowser.focus();
  // The rows are drawn once the page has asked Firefox for the commands.
  const start = Date.now();
  const total = (await ext.shortcuts.allCommands()).length;
  while ((await optState()).rows.length < total) {
    if (Date.now() - start > 10000) throw new Error('the options page never drew its rows');
    await sleep(50);
  }
  return t;
}

const optState = () => optRequest('opt:dump', 'opt:dumped');
const optRow = async label => (await optState()).rows.find(r => r.label.startsWith(label));
async function optClick(selector, index) {
  const error = await optRequest('opt:click', 'opt:clicked', { selector, index });
  if (error) throw new Error(error);
}

async function optWait(label, check, what) {
  const start = Date.now();
  let row;
  while (Date.now() - start < 15000) {
    row = await optRow(label);
    if (check(row)) return row;
    await sleep(50);
  }
  throw new Error('options: timed out waiting for ' + what + '; row is ' + JSON.stringify(row));
}

async function currentShortcut(name) {
  return (await ext.shortcuts.allCommands()).find(c => c.name === name).shortcut;
}
