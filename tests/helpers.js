// Browser-side helpers for run.py. Each test script runs in the browser's
// privileged (chrome) context with this file in front of it.

const win = Services.wm.getMostRecentWindow('navigator:browser');
const gBrowser = win.gBrowser;
const ext = WebExtensionPolicy.getByID('groupies@localhost').extension;
const SessionStore = win.SessionStore;
const sleep = ms => new Promise(r => win.setTimeout(r, ms));

// The tests are written with the keys of Windows and Linux. On macOS, Groupies
// has Control+Command in place of Alt+Shift and Control in place of Ctrl, with
// four exceptions. The helpers press those and read them back as the others.
const ON_MAC = Services.appinfo.OS === 'Darwin';
const MAC_EXCEPTIONS = [
  ['Alt+Shift+Insert', 'MacCtrl+Command+O'],
  ['Alt+Shift+Delete', 'MacCtrl+Command+U'],
  ['Alt+Shift+End', 'MacCtrl+Shift+9'],
  ['Alt+Shift+Home', 'MacCtrl+Command+A'],
];

function toMac(keys) {
  return MAC_EXCEPTIONS.find(([pc]) => pc === keys)?.[1]
    ?? keys.replace('Alt+Shift+', 'MacCtrl+Command+').replace(/^Ctrl\+/, 'MacCtrl+');
}

function fromMac(keys) {
  return MAC_EXCEPTIONS.find(([, mac]) => mac === keys)?.[0]
    ?? keys.replace('MacCtrl+Command+', 'Alt+Shift+').replace('MacCtrl+', 'Ctrl+');
}

// The same in a text that the popup or the settings page shows on macOS, like
// ⌃⌘N, or ⌃ ⌘ N where each key has its own box.
const MAC_NAMES = { '⌃': 'MacCtrl', '⌥': 'Alt', '⇧': 'Shift', '⌘': 'Command', '↑': 'Up', '↓': 'Down', '←': 'Left', '→': 'Right', '⇞': 'PageUp', '⇟': 'PageDown', '⌦': 'Delete' };

function readKeys(value) {
  if (!ON_MAC || value == null) return value;
  if (Array.isArray(value)) return value.map(readKeys);
  if (typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, readKeys(v)]));
  if (typeof value !== 'string') return value;
  return value.replace(/([⌃⌥⇧⌘] ?){1,2}([↑↓←→⇞⇟⌦]|\w)(?!\w)/gu, text => {
    const keys = fromMac([...text.replaceAll(' ', '')].map(k => MAC_NAMES[k] ?? k).join('+'));
    return text.includes(' ') ? keys.replaceAll('+', ' ') : keys;
  });
}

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

// What every test starts with: the settings and shortcuts as they are at first,
// and no popup, which would take the Esc key from the window.
async function startClean() {
  // A popup that the last test did not wait for may still be on its way on a
  // slow computer, and would open in the middle of this one.
  const start = Date.now();
  while (popupOpen() || await inBackground('return w.isPending();')) {
    if (Date.now() - start > 10000) throw new Error('a popup of the last test does not close');
    closePopups();
    await sleep(20);
  }
  // The same command again within a second counts as a key held down. With
  // another one in between, even one that does not exist, it does not.
  command('none');
  const settings = { askName: true, collapseOthers: false, collapseAlways: false, leaveCollapsed: false };
  for (const [name, value] of Object.entries(settings)) {
    if ((await getOption(name) ?? value) !== value) await setOption(name, value);
  }
  for (const { name, shortcut } of await ext.shortcuts.allCommands()) {
    if (shortcut !== manifestKey(name)) await ext.shortcuts.resetCommand(name);
  }
}

// Runs code in the background page of Groupies, with w for its window.
async function inBackground(code) {
  const { browsingContext } = [...ext.views].find(v => v.viewType === 'background').xulBrowser;
  const mm = browsingContext.top.embedderElement.messageManager;
  const answer = new Promise(resolve => {
    const l = m => { mm.removeMessageListener('test:ran', l); resolve(m.data); };
    mm.addMessageListener('test:ran', l);
  });
  mm.loadFrameScript('data:,' + encodeURIComponent(
    `sendAsyncMessage('test:ran', (w => { ${code} })(content.wrappedJSObject));`), false);
  return answer;
}

// The default of a command here, as Firefox has it.
function manifestKey(name) {
  const keys = ext.manifest.commands[name].suggested_key;
  return ON_MAC ? keys.mac : keys.default;
}

// The tabs that are not loaded.
const unloaded = () => gBrowser.tabs.filter(t => !t.linkedPanel).map(nameOf).join(' ');

// The window to look for the popup in.
let popupWindow = win;

function closePopups() {
  for (const panel of popupWindow.document.querySelectorAll('panel')) {
    if (panel.state === 'open' || panel.state === 'showing') panel.hidePopup();
  }
}

function popupOpen() {
  return [...ext.views].some(v => v.viewType === 'popup');
}

// The page of the popup is in a process of its own, where this script tells what
// it shows and clicks in it.
const POPUP_FRAME_SCRIPT = `if (!this.isScripted) {
this.isScripted = true;
let released = 0;
addEventListener('keyup', e => { if (e.key !== 'Shift') released++; }, true);
addMessageListener('test:dump', () => {
  const d = content.document;
  const text = id => { const n = d.getElementById(id); return n && !n.hidden ? n.textContent : null; };
  const all = (from, selector, map) => [...from.querySelectorAll(selector)].map(map);
  const visible = id => !d.getElementById(id).hidden;
  // Each entry as a screen reader says it, with > for the selected one and x
  // for one that cannot be chosen.
  const entry = n => (n.classList.contains('selected') ? '>' : n.ariaDisabled === 'true' ? 'x' : '') + n.ariaLabel;
  sendAsyncMessage('test:dumped', {
    title: text('title'),
    list: visible('list') ? all(d, '.item', entry) : null,
    // What an entry shows: number or icon, label, keys.
    shown: all(d, '.item', n => [
      n.querySelector('.badge')?.textContent ?? n.querySelector('use').getAttribute('href').replace('#icon-', ''),
      n.querySelector('.label').textContent,
      all(n, 'kbd', k => k.textContent).join(' '),
    ]),
    cutOff: all(d, '.item .label', n => (n.scrollWidth > n.clientWidth ? n.textContent : '')).filter(Boolean),
    sections: all(d, '#list .heading', n => n.textContent),
    chips: visible('groups') ? all(d, '#chips > .chip', n => n.textContent + (n.classList.contains('collapsed') ? '~' : '')) : null,
    legend: all(d, '#groups .explained', n => all(n, 'kbd', k => k.textContent).join(' ') + ': ' + n.lastChild.textContent),
    message: text('message'),
    hint: text('hint'),
    nameForm: visible('swatches'),
    input: visible('input-row') ? d.getElementById('input').value : null,
    // The entry a screen reader is told about.
    pointsAt: d.getElementById(d.getElementById('input').getAttribute('aria-activedescendant'))?.ariaLabel ?? null,
    active: d.activeElement && (d.activeElement.id || d.activeElement.className || d.activeElement.localName),
    loading: d.body.classList.contains('loading'),
    // How many keys have gone down and up again.
    released,
    height: d.body.offsetHeight,
  });
});
// The mouse is on the screen, whatever the popup shows there by the next click.
const middleOf = el => {
  const box = el.getBoundingClientRect();
  return [content.mozInnerScreenX + box.left + box.width / 2, content.mozInnerScreenY + box.top + box.height / 2];
};
const mouse = (type, [x, y], clickCount) => {
  const at = [x - content.mozInnerScreenX, y - content.mozInnerScreenY];
  if (content.synthesizeMouseEvent) content.synthesizeMouseEvent(type, ...at, { button: 0, clickCount });
  else content.windowUtils.sendMouseEvent(type, ...at, 0, clickCount, 0);
};
const click = (at, clickCount) => {
  mouse('mousedown', at, clickCount);
  mouse('mouseup', at, clickCount);
};
// Points at an element and clicks it that many times.
addMessageListener('test:click', ({ data: { selector, index, times } }) => {
  const el = content.document.querySelectorAll(selector)[index];
  if (el) {
    const at = middleOf(el);
    mouse('mousemove', at, 0);
    for (let i = 1; i <= times; i++) click(at, i);
  }
  sendAsyncMessage('test:clicked', !!el);
});
// A double click on the entry with a label.
addMessageListener('test:double-click', ({ data: label }) => {
  const nodes = [...content.document.querySelectorAll('.item')];
  const at = middleOf(nodes.find(n => n.querySelector('.label').textContent === label));
  click(at, 1);
  content.setTimeout(() => { click(at, 2); sendAsyncMessage('test:double-clicked'); }, 150);
});
// The height the popup takes before it knows what is in the menu.
addMessageListener('test:first-height', () => {
  const { classList } = content.document.body;
  classList.add('loading');
  sendAsyncMessage('test:first-height-is', content.getComputedStyle(content.document.body).minHeight);
  classList.remove('loading');
});
// The input box loses the focus. With tell set, the window then hears that it
// has the focus.
addMessageListener('test:blur', ({ data: tell }) => {
  const d = content.document;
  const name = () => d.activeElement && (d.activeElement.id || d.activeElement.localName);
  d.activeElement?.blur();
  const left = name();
  if (tell) content.dispatchEvent(new content.FocusEvent('focus'));
  sendAsyncMessage('test:blurred', { left, after: name() });
});
}`;

// Firefox may load a popup in one <browser> and then move the page into the
// panel's own, so look the element up fresh every time.
function popupBrowser() {
  const all = [...popupWindow.document.querySelectorAll('.webextension-popup-browser')];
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

async function popupState(timeout) {
  return readKeys(await popupRequest('test:dump', 'test:dumped', null, timeout));
}

// Does nothing when the page of the popup has the script already.
function scriptPopup() {
  popupBrowser()?.messageManager.loadFrameScript('data:,' + encodeURIComponent(POPUP_FRAME_SCRIPT), false);
}

// Waits for the popup to open, render and have the focus.
async function waitForPopup(ready = s => s.list || s.message || s.nameForm) {
  await until(popupOpen, 'the popup to open');
  await until(popupBrowser, 'the popup browser');
  const start = Date.now();
  let state = null;
  while (Date.now() - start < 5000) {
    // The script moves with the page when Firefox puts it into another
    // <browser>, but it is gone when it was in the one that got replaced.
    if (!state) scriptPopup();
    state = await popupState(100);
    if (state && !state.loading && ready(state)) break;
    await sleep(25);
  }
  if (!state || state.loading || !ready(state)) throw new Error('popup did not render: ' + JSON.stringify(state));
  await untilPopupHasFocus();
  await sleep(50);
  return state;
}

// Firefox gives a popup the focus once it is on screen. From then on, keys
// that are pressed go there.
function popupHasFocus() {
  const browser = popupBrowser();
  return !!browser && Services.focus.focusedElement === browser
    && Services.focus.focusedContentBrowsingContext === browser.browsingContext;
}

// Firefox 142 leaves about one popup in 25 without the focus, and only a click
// helps then (bug 1877410). Firefox 162 does not do that any more.
async function untilPopupHasFocus() {
  if (parseInt(Services.appinfo.version) < 162) {
    await until(popupHasFocus, 'the focus', 1000).catch(() => popupBrowser()?.focus());
  }
  await until(popupHasFocus, 'the popup to get the focus');
}

// Keys go to the page of the current tab. Right after a tab switch, that page
// may not be there yet, and Firefox drops what is pressed or holds it back.
async function focusPage() {
  const b = gBrowser.selectedBrowser;
  b.focus();
  await until(() => !gBrowser._switcher
    && Services.focus.focusedContentBrowsingContext === b.browsingContext, 'the page to get the focus');
  await new Promise(resolve => {
    const l = () => { b.messageManager.removeMessageListener('test:there', l); resolve(); };
    b.messageManager.addMessageListener('test:there', l);
    b.messageManager.loadFrameScript("data:,sendAsyncMessage('test:there')", false);
  });
}

// Keys typed while the popup has the focus: popupKeys('Work', 'Enter').
async function popupKeys(...keys) {
  const all = keys.flatMap(k => k in NAMED ? k : [...k]);
  const { released } = await popupState();
  for (const k of all) press(k, /^[A-Z]$/.test(k) ? ['Shift'] : [], popupWindow);
  // Until the popup has seen them all, or they have closed it. That it answers
  // is not enough: Firefox 163 can pass on a message before earlier keys.
  const closed = until(() => !popupOpen(), 'the popup to get ' + keys.join(' ')).then(() => null);
  closed.catch(() => {});
  let state;
  do state = await Promise.race([popupState().catch(() => null), closed]);
  while (state && state.released < released + all.length);
}

// A click in the popup, which may close it before it can answer. With times set
// to 0, the mouse only points there.
async function popupClick(selector, index = 0, times = 1) {
  const found = await popupRequest('test:click', 'test:clicked', { selector, index, times }, 500);
  if (found === false) throw new Error('nothing matches ' + selector + ' #' + index);
}

// Over early when the popup closes.
async function popupDoubleClick(label) {
  await popupRequest('test:double-click', 'test:double-clicked', label, 1000);
  await sleep(300);
}

// Waits for the first moment keys arrive in the popup: what a fast typist meets.
async function popupFocused() {
  await untilPopupHasFocus();
  scriptPopup();
}

// A popup that has the focus and does not know yet what to show, because
// Firefox takes its time to answer it. It gets the answer after the keys.
async function keysWhileLoading(name, ...keys) {
  let answer;
  const wait = new Promise(resolve => { answer = resolve; });
  const { shortcuts } = ext;
  shortcuts.allCommands = async (...args) => { await wait; return Object.getPrototypeOf(shortcuts).allCommands.apply(shortcuts, args); };
  try {
    command(name);
    await popupFocused();
    await popupKeys(...keys);
    return await popupState();
  } finally {
    delete shortcuts.allCommands;
    answer();
  }
}

// The menu, from a click on the toolbar button.
async function openMenu() {
  const { ExtensionParent } = ChromeUtils.importESModule('resource://gre/modules/ExtensionParent.sys.mjs');
  ExtensionParent.apiManager.global.browserActionFor(ext).triggerAction(popupWindow);
  return waitForPopup(s => s.title === 'Groupies');
}

async function waitForPopupClosed() {
  await until(() => !popupOpen(), 'the popup to close');
}

// items: [{tab, selected, pinned}] or [{group, collapsed, tabs: [...]}]
async function setup(items) {
  closePopups();
  command('-');  // or the same shortcut as in the last test would count as held down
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

// Clicks a tab in the tab strip with the mouse. It does not stay there, as Firefox
// would show a preview of the tab, which takes the next Esc key.
function clickTab(name) {
  const box = tab(name).getBoundingClientRect();
  const at = [box.left + box.width / 2, box.top + box.height / 2];
  const mouse = (type, ...where) => {
    if (win.synthesizeMouseEvent) win.synthesizeMouseEvent(type, ...where, { button: 0, clickCount: 1 });
    else win.windowUtils.sendMouseEvent(type, ...where, 0, 1, 0);
  };
  mouse('mousedown', ...at);
  mouse('mouseup', ...at);
  mouse('mousemove', win.innerWidth / 2, win.innerHeight / 2);
}

// Counts how often each group collapses or expands while fn runs, and how long
// it takes until the first one does.
async function countFlips(fn) {
  const start = Date.now();
  const flips = Object.fromEntries(gBrowser.tabGroups.map(g => [g.label, 0]));
  let first = null;
  const observer = new win.MutationObserver(list => {
    first ??= Date.now() - start;
    for (const { target } of list) flips[target.label]++;
  });
  for (const g of gBrowser.tabGroups) observer.observe(g, { attributes: true, attributeFilter: ['collapsed'] });
  try {
    await fn();
  } finally {
    observer.disconnect();
  }
  return { flips, first };
}

// Firefox View, a hidden tab that can be the current one.
async function openFirefoxView(w = win) {
  w.FirefoxViewHandler.openTab();
  const t = w.FirefoxViewHandler.tab;
  t.setAttribute('test-name', 'View');
  await until(() => t.selected && t.hidden, 'Firefox View');
  await sleep(300);
  return t;
}

// Without a desktop, it takes both to make a window the current one, with the
// events that go with it.
async function bringToFront(w) {
  Services.focus.activeWindow = w;
  w.focus();
  await until(() => Services.focus.activeWindow === w
    && Services.wm.getMostRecentWindow('navigator:browser') === w, 'the window to be in front');
  await sleep(300);
}

// Opens a second window and makes it the current one while fn runs, or with
// behind set, leaves it behind the first.
async function inNewWindow({ behind, ...options }, fn) {
  const w = win.OpenBrowserWindow(options);
  await until(() => w.gBrowserInit?.delayedStartupFinished, 'the new window', 15000);
  await bringToFront(w);
  if (behind) await bringToFront(win);
  try {
    return await fn(w);
  } finally {
    if (!w.closed) w.close();
    await bringToFront(win);
  }
}

// A page that asks before it closes.
const ASKS = 'data:text/html,<script>onbeforeunload = e => e.preventDefault()</script>';

// Runs fn and answers every such question with 'leave' or 'stay'. Returns how
// many there were.
async function answerPages(w, answer, fn) {
  const pref = 'dom.require_user_interaction_for_beforeunload';
  Services.prefs.setBoolPref(pref, false);
  let asked = 0;
  const timer = w.setInterval(() => {
    for (const t of w.gBrowser.tabs) {
      const box = w.gBrowser.getTabDialogBox(t.linkedBrowser);
      for (const d of [...box.getTabDialogManager().dialogs, ...box.getContentDialogManager().dialogs]) {
        const button = d._frame?.contentDocument?.getElementById('commonDialog')
          ?.getButton(answer === 'leave' ? 'accept' : 'cancel');
        if (button && !d.answered) {
          d.answered = true;
          asked++;
          button.click();
        }
      }
    }
  }, 50);
  try {
    await fn();
    await until(() => asked, 'the question whether to leave the page');
    await sleep(600);
  } finally {
    w.clearInterval(timer);
    Services.prefs.clearUserPref(pref);
  }
  return asked;
}

// Closes tabs without asking, so that no question is left open at the end.
function dropTabs(w, tabs) {
  for (const t of tabs) if (t.parentNode && !t.closing) w.gBrowser.removeTab(t, { skipPermitUnload: true, animate: false });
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

// Groupies listens to its shortcuts by the time it has looked at the defaults.
async function waitForStart() {
  const start = Date.now();
  while (!await getOption('settled')) {
    if (Date.now() - start > 15000) throw new Error('Groupies did not start');
    await sleep(100);
  }
}

// ── Keys, sent the way real key presses arrive ──

const tip = Components.classes['@mozilla.org/text-input-processor;1']
  .createInstance(Components.interfaces.nsITextInputProcessor);

const NAMED = {
  Enter: 13, Escape: 27, Tab: 9, Backspace: 8, Insert: 45, Delete: 46,
  Home: 36, End: 35, PageUp: 33, PageDown: 34,
  ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40,
  Shift: 16, Control: 17, Alt: 18, Meta: 224,
};
const CODES = { Shift: 'ShiftLeft', Control: 'ControlLeft', Alt: 'AltLeft', Meta: 'MetaLeft' };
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

function press(key, modifiers = [], w = win) {
  if (!tip.beginInputTransactionForTests(w)) throw new Error('input transaction busy');
  const ev = k => new w.KeyboardEvent('', keyInit(k));
  for (const m of modifiers) tip.keydown(ev(m));
  tip.keydown(ev(key));
  tip.keyup(ev(key));
  for (const m of [...modifiers].reverse()) tip.keyup(ev(m));
}

// The keys of a shortcut string, e.g. "Alt+Shift+N" or "Alt+Shift+Up".
function keysOf(s) {
  const parts = (ON_MAC ? toMac(s) : s).split('+');
  const key = parts.pop();
  const mods = parts.map(p => ({ Ctrl: 'Control', MacCtrl: 'Control', Command: 'Meta', Alt: 'Alt', Shift: 'Shift' }[p]));
  const arrow = { Up: 'ArrowUp', Down: 'ArrowDown', Left: 'ArrowLeft', Right: 'ArrowRight' }[key];
  if (arrow) return [arrow, mods];
  if (key in NAMED) return [key, mods];
  if (/^[0-9]$/.test(key)) return [mods.includes('Shift') ? SHIFTED_DIGITS[key] : key, mods];
  return [mods.includes('Shift') ? key.toUpperCase() : key.toLowerCase(), mods];
}

function shortcut(s) {
  press(...keysOf(s));
}

// Ctrl+Z, or Command+Z on macOS, in the popup.
function undo() {
  press('z', [ON_MAC ? 'Meta' : 'Control'], popupWindow);
}

// A shortcut or key held down: after a moment it repeats, 25 times a second.
async function hold(s, every = 40) {
  const [key, mods] = keysOf(s);
  if (!tip.beginInputTransactionForTests(win)) throw new Error('input transaction busy');
  const ev = (k, repeat = false) => new win.KeyboardEvent('', { ...keyInit(k), repeat });
  for (const m of mods) tip.keydown(ev(m));
  tip.keydown(ev(key));
  await sleep(600);
  for (let i = 0; i < 5; i++) {
    tip.keydown(ev(key, true));
    await sleep(every);
  }
  tip.keyup(ev(key));
  for (const m of mods.reverse()) tip.keyup(ev(m));
  await sleep(300);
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
  const boxes = [...content.document.querySelectorAll('[type=checkbox]')];
  const checks = Object.fromEntries(boxes.map(c => [c.id, c.checked]));
  const greyedOut = boxes.filter(c => c.disabled).map(c => c.id);
  const footer = [...content.document.querySelectorAll('footer > *')].map(n => [n.textContent, n.getAttribute('href')]);
  sendAsyncMessage('opt:dumped', { rows, checks, greyedOut, footer });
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

const optState = async () => readKeys(await optRequest('opt:dump', 'opt:dumped'));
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

// The shortcuts of the commands, and changing one.
async function currentShortcuts() {
  const now = await WebExtensionPolicy.getByID(ext.id).extension.shortcuts.allCommands();
  return Object.fromEntries(now.map(c => [c.name, ON_MAC ? fromMac(c.shortcut) : c.shortcut]));
}

async function setShortcut(name, keys) {
  const { shortcuts } = WebExtensionPolicy.getByID(ext.id).extension;
  await shortcuts.updateCommand({ name, shortcut: ON_MAC ? toMac(keys) : keys });
}
