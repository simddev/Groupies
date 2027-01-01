'use strict';

const settings = { ...DEFAULT_SETTINGS };

browser.storage.local.get(DEFAULT_SETTINGS).then(stored => Object.assign(settings, stored));

browser.storage.onChanged.addListener((changes, area) => {
    if (area !== 'local') return;
    for (const [key, { newValue }] of Object.entries(changes)) {
        if (key in DEFAULT_SETTINGS) settings[key] = newValue ?? DEFAULT_SETTINGS[key];
    }
});

// ─── Group state ──────────────────────────────────────────────────────────────
//
// A shortcut that needs the picker must call openPopup() before its handler
// returns. Firefox only allows that while the key press is being handled, and
// a single await is enough to lose it. So the handler cannot ask the API
// whether the current group is collapsed; it reads the answer from here, kept
// current by the tabGroups events.

const collapsedById = new Map();

browser.tabGroups.onCreated.addListener(g => collapsedById.set(g.id, g.collapsed));
browser.tabGroups.onUpdated.addListener(g => collapsedById.set(g.id, g.collapsed));
// Also fired for a group that moved in from another window.
browser.tabGroups.onMoved.addListener(g => collapsedById.set(g.id, g.collapsed));
browser.tabGroups.onRemoved.addListener(g => collapsedById.delete(g.id));

browser.tabGroups.query({}).then(groups => {
    for (const g of groups) {
        // An event that arrived while the query was running is newer.
        if (!collapsedById.has(g.id)) collapsedById.set(g.id, g.collapsed);
    }
});

// ─── Tab use ──────────────────────────────────────────────────────────────────

// The time of an event, never the same twice: while Firefox is busy, several can
// arrive together, and their order still counts.
let lastEvent = 0;

function eventTime() {
    lastEvent = Math.max(Date.now(), lastEvent + 1);
    return lastEvent;
}

// When each tab was last the active one, see lastUsed().
const tabUse = { started: Date.now(), activeAt: new Map() };

browser.tabs.onActivated.addListener(({ tabId, previousTabId }) => {
    const now = eventTime();
    tabUse.activeAt.set(tabId, now);
    if (previousTabId !== undefined) tabUse.activeAt.set(previousTabId, now);
});
browser.tabs.onRemoved.addListener(tabId => tabUse.activeAt.delete(tabId));

function usedLast(tabs) {
    return tabs.reduce((last, t) => (lastUsed(t, tabUse) > lastUsed(last, tabUse) ? t : last));
}

// When each window last got the focus. Firefox does not tell: it says about the
// current tab of every window that it is in use right now.
const focusedAt = new Map();

browser.windows.onFocusChanged.addListener(windowId => focusedAt.set(windowId, eventTime()));
browser.windows.onRemoved.addListener(windowId => focusedAt.delete(windowId));

// ─── Tabs and groups ──────────────────────────────────────────────────────────
//
// Firefox takes a while to list all tabs of a window that has hundreds, but not
// to find the active one, the groups, or the tabs of one group. So ask for all
// of them only where they matter.

// The active tab plus any others the user has Ctrl+clicked in the tab strip.
// Firefox View counts as a tab, a hidden one, but has no place in a group.
async function selectedTabs(windowId) {
    const tabs = await browser.tabs.query({ windowId, highlighted: true });
    return tabs.filter(t => !t.hidden);
}

async function activeTab(windowId) {
    const [tab] = await browser.tabs.query({ windowId, active: true });
    return tab;
}

async function groupWithTabs(groupId) {
    const [group, tabs] = await Promise.all([browser.tabGroups.get(groupId), browser.tabs.query({ groupId })]);
    return { group, tabs };
}

// The groups of a window in tab strip order, which is how Firefox lists them.
function groupsOf(windowId) {
    return browser.tabGroups.query({ windowId });
}

// The group at a place, counted from the left. Undefined when there are fewer.
async function groupAt(windowId, position) {
    const groups = await groupsOf(windowId);
    return position === 'last' ? groups.at(-1) : groups[position - 1];
}

// Collapses or expands every group of a window, except for one if given.
async function setCollapsed(windowId, collapsed, except) {
    const groups = await browser.tabGroups.query({ windowId, collapsed: !collapsed });
    await Promise.all(groups.filter(g => g.id !== except).map(g => browser.tabGroups.update(g.id, { collapsed })));
}

// Coming from elsewhere, go to the tab used last in the group; from inside
// it, to its first tab.
async function goToGroup(groupId, { expand }) {
    const { group, tabs } = await groupWithTabs(groupId);
    if (!tabs.length) return;  // closed in the meantime
    const target = tabs.some(t => t.active) ? tabs[0] : usedLast(tabs);
    if ((expand || settings.collapseOthers) && group.collapsed) {
        await browser.tabGroups.update(groupId, { collapsed: false });
    }
    await browser.tabs.update(target.id, { active: true });
    if (settings.collapseOthers) await setCollapsed(group.windowId, true, groupId);
}

// With both options for it, switching to a tab of a group in any other way does
// the same: the group expands and all others collapse. Not right away, as Firefox
// switches tabs while the mouse button is still down, and the tab would slip away
// from under it. And only once for several quick switches.
const ARRIVE_WAIT = 300;
const arriving = new Map();  // window id -> timer

browser.tabs.onActivated.addListener(({ windowId }) => {
    clearTimeout(arriving.get(windowId));
    if (!settings.collapseOthers || !settings.collapseAlways) return;
    const before = new Map(collapsedById);
    arriving.set(windowId, setTimeout(() => {
        arriving.delete(windowId);
        arrive(windowId, before).catch(error => console.error('Groupies: could not collapse the other groups.', error));
    }, ARRIVE_WAIT));
});

// A group that was collapsed or expanded since the switch stays that way.
async function arrive(windowId, before) {
    const [tab, groups] = await Promise.all([activeTab(windowId), groupsOf(windowId)]);
    if (!tab || tab.groupId === NO_GROUP) return;  // no tab: the window has closed
    const isCurrent = g => g.id === tab.groupId;
    const wrong = groups.filter(g => g.collapsed === isCurrent(g) && g.collapsed === before.get(g.id));
    await Promise.all(wrong.map(g => browser.tabGroups.update(g.id, { collapsed: !g.collapsed })));
}

// Opens a new tab that is in no group, whatever Firefox does with new tabs.
async function newTabOutside(windowId) {
    const tab = await browser.tabs.create({ windowId });
    if (tab.groupId !== NO_GROUP) await browser.tabs.ungroup(tab.id);
    return tab;
}

// With the option for it, leaves the current tab when its group is about to
// collapse. Otherwise Firefox keeps that tab in sight next to the name of the
// group. Goes to the tab used last of those that stay in sight or, like Firefox
// before 142, to a new one when there are none.
async function leaveGroup(windowId, collapses) {
    if (!settings.leaveCollapsed || !collapses((await activeTab(windowId)).groupId)) return;
    const [tabs, closed] = await Promise.all([
        browser.tabs.query({ windowId, hidden: false }),
        browser.tabGroups.query({ windowId, collapsed: true }),
    ]);
    const inSight = tabs.filter(t => !collapses(t.groupId) && !closed.some(g => g.id === t.groupId));
    if (!inSight.length) {
        await newTabOutside(windowId);
        return;
    }
    const { id, groupId } = usedLast(inSight);
    await browser.tabs.update(id, { active: true });
    if (settings.collapseOthers && groupId !== NO_GROUP) await setCollapsed(windowId, true, groupId);
}

// Where a group can go in its tab strip, as the index its first tab gets. One
// place is a tab, a split view or a whole group. Hidden tabs do not count: a
// group that moves past one seems not to move at all.
async function placesFor(groupId) {
    const { group, tabs } = await groupWithTabs(groupId);
    const windowTabs = await browser.tabs.query({ windowId: group.windowId });
    const others = windowTabs.filter(t => t.groupId !== groupId);
    const here = others.filter(t => t.index < tabs[0].index).length;
    const isPlace = t => !t.hidden && !t.pinned;
    const before = others.slice(0, here).filter(isPlace);
    const after = others.slice(here).filter(isPlace);
    const isWith = tab => t => t === tab || shareSplitView(t, tab)
        || (t.groupId === tab.groupId && t.groupId !== NO_GROUP);
    const places = {};
    if (before.length) {
        places.left = others.findIndex(isWith(before.at(-1)));
        places.start = others.findIndex(isWith(before[0]));
    }
    if (after.length) {
        places.right = others.findLastIndex(isWith(after[0])) + 1;
        places.end = others.length;
    }
    return places;
}

// The other windows a group can go to, the one used last first. Groups cannot
// go from a private window to one that is not, or back.
async function windowsFor(groupId) {
    const { group, tabs: [{ incognito }] } = await groupWithTabs(groupId);
    const all = await browser.windows.getAll({ windowTypes: ['normal'] });
    const windows = await Promise.all(all.filter(w => w.id !== group.windowId && w.incognito === incognito)
        .map(async ({ id }) => {
            const [shown, groups] = await Promise.all([browser.tabs.query({ windowId: id, hidden: false }), groupsOf(id)]);
            return { id, groups, tabCount: shown.length };
        }));
    const usedAt = w => focusedAt.get(w.id) ?? 0;
    return windows.sort((a, b) => usedAt(b) - usedAt(a));
}

// The group that ungroup has closed last. Nothing in Firefox brings one back, so
// the list of groups to ungroup offers that.
let ungrouped = null;  // { title, color, collapsed, tabIds }

// For actions that depend on where the last one left off. They run one at a
// time: two quick presses would otherwise both find the tabs as they were
// before the first, and count as one. A key held down can repeat faster than
// Firefox keeps up, so the line has an end: whatever is in it still runs after
// the key is up.
const LONGEST_LINE = 5;
let lastInLine = Promise.resolve();
let inLine = 0;

function inTurn(action) {
    return step => {
        if (inLine >= LONGEST_LINE) return lastInLine;
        inLine++;
        const done = lastInLine.then(() => action(step)).finally(() => { inLine--; });
        lastInLine = done.catch(() => {});
        return done;
    };
}

const actions = {
    async collapse({ windowId, groupId }) {
        await leaveGroup(windowId, id => id === groupId);
        await browser.tabGroups.update(groupId, { collapsed: true });
    },

    expand({ groupId }) {
        return browser.tabGroups.update(groupId, { collapsed: false });
    },

    async all({ windowId, collapsed }) {
        if (collapsed) await leaveGroup(windowId, id => id !== NO_GROUP);
        await setCollapsed(windowId, collapsed);
    },

    async ungroup({ groupId }) {
        const { group, tabs } = await groupWithTabs(groupId);
        const tabIds = tabs.map(t => t.id);
        await browser.tabs.ungroup(tabIds);
        ungrouped = { ...group, tabIds };
    },

    // Undoes that, with the tabs that are left.
    async regroup({ windowId, tabIds, title, color, collapsed }) {
        const groupId = await browser.tabs.group({ tabIds, createProperties: { windowId } });
        await browser.tabGroups.update(groupId, { title, color, collapsed });
    },

    async close({ groupId }) {
        const { group: { windowId }, tabs } = await groupWithTabs(groupId);
        const windowTabs = await browser.tabs.query({ windowId });
        const ids = tabs.map(t => t.id);
        const tabsLeft = async () => (await browser.tabs.query({ groupId })).length;

        // Closing the last tab of a window closes the window as well. Firefox's
        // own Delete Group leaves a new tab behind instead, so do the same.
        // Hidden tabs, such as Firefox View, do not keep a window open.
        let spare = null;
        if (!windowTabs.some(t => t.groupId !== groupId && !t.hidden)) spare = await newTabOutside(windowId);

        if (!tabs[0].incognito) {
            // Closed together, the tabs of a group are saved as a group, and
            // Ctrl+Shift+T brings the whole group back. For a single tab
            // Firefox does that only when it is listed more than once. It
            // takes a list as long as the window has tabs for all of them and
            // closes the window, so make the list much longer than that.
            const list = ids.length > 1 ? ids : Array(windowTabs.length + 100).fill(ids[0]);
            await browser.tabs.remove(list);
        } else {
            // Firefox does not save groups from private windows, and closing
            // one whole fails without closing anything. So close all but one
            // tab first. When more than one is left, a page asked whether to
            // leave it and the answer was no: keep the rest of the group too.
            await browser.tabs.remove(ids.slice(0, -1));
            if (await tabsLeft() === 1) await browser.tabs.remove(ids.at(-1));
        }

        // The group is still there when a page did not want to be left.
        if (spare && await tabsLeft()) await browser.tabs.remove(spare.id);
    },

    async create({ windowId, title }) {
        const tabs = await selectedTabs(windowId);
        const groupId = await browser.tabs.group({
            tabIds: tabs.map(t => t.id),
            createProperties: { windowId },
        });
        if (title) await browser.tabGroups.update(groupId, { title });
        return groupId;
    },

    async move({ windowId, groupId }) {
        const tabs = (await selectedTabs(windowId)).filter(t => t.groupId !== groupId);
        if (tabs.length) await browser.tabs.group({ groupId, tabIds: tabs.map(t => t.id) });
    },

    async remove({ windowId }) {
        const tabs = (await selectedTabs(windowId)).filter(t => t.groupId !== NO_GROUP);
        if (tabs.length) await browser.tabs.ungroup(tabs.map(t => t.id));
    },

    // Opens a new tab at the end of the group, like Firefox's own New Tab in
    // Group. With an opener from the group, Firefox puts the tab in the group
    // right away, and goes back to the opener when the tab closes.
    newTab: inTurn(async ({ groupId }) => {
        const { group, tabs } = await groupWithTabs(groupId);
        const end = Math.max(...tabs.map(t => t.index)) + 1;
        const opener = tabs.find(t => t.active) ?? tabs.at(-1);
        const tab = await browser.tabs.create({ windowId: group.windowId, index: end, openerTabId: opener.id });
        if (tab.groupId !== groupId) await browser.tabs.group({ groupId, tabIds: tab.id });
        if (group.collapsed) await browser.tabGroups.update(groupId, { collapsed: false });
        if (settings.collapseOthers && !opener.active) await setCollapsed(group.windowId, true, groupId);
    }),

    // Frees the memory of the tabs, which load again when they are used. Firefox
    // itself leaves out pages that ask before they close.
    async unload({ windowId, groupIds }) {
        const tabs = unloadable(await browser.tabs.query({ windowId }));
        await browser.tabs.discard(tabs.filter(t => groupIds.includes(t.groupId)).map(t => t.id));
    },

    // Moves a group in the tab strip: left, right, start or end.
    place: inTurn(async ({ groupId, to }) => {
        const index = (await placesFor(groupId))[to];
        if (index !== undefined) await browser.tabGroups.move(groupId, { index });
    }),

    // Moves a group to another window, or to a new one when none is given. If
    // the current tab goes with it, so does the user.
    async toWindow({ groupId, windowId }) {
        const { group, tabs } = await groupWithTabs(groupId);
        const current = tabs.find(t => t.active);
        let blank = null;
        if (windowId === undefined) {
            // A window cannot open with a group in it, only with a tab.
            const { incognito } = tabs[0];
            ({ id: windowId, tabs: [blank] } = await browser.windows.create({ url: 'about:blank', incognito }));
        }
        await browser.tabGroups.move(groupId, { windowId, index: -1 });
        // On the way, Firefox expands it.
        if (group.collapsed) await browser.tabGroups.update(groupId, { collapsed: true });
        if (current || blank) await browser.tabs.update((current ?? usedLast(tabs)).id, { active: true });
        if (blank) await browser.tabs.remove(blank.id);
        if (current) await browser.windows.update(windowId, { focused: true });
    },

    // Collapses or expands a group without going to it.
    toggle: inTurn(async ({ windowId, position }) => {
        const group = await groupAt(windowId, position);
        if (group) await actions[group.collapsed ? 'expand' : 'collapse']({ windowId, groupId: group.id });
    }),

    // Collapses all groups, or expands them when none is left to collapse.
    toggleAll: inTurn(async ({ windowId }) => {
        const groups = await groupsOf(windowId);
        await actions.all({ windowId, collapsed: groups.some(g => !g.collapsed) });
    }),

    // A collapsed group expands.
    go: inTurn(async ({ windowId, position, groupId }) => {
        groupId ??= (await groupAt(windowId, position))?.id;
        if (groupId !== undefined) await goToGroup(groupId, { expand: true });
    }),

    // The nearest group to the right of the current tab, or with by: -1 to the
    // left, around the end of the tab strip. A collapsed group stays collapsed
    // and shows only the tab arrived at: going through the groups should not
    // leave them all expanded.
    step: inTurn(async ({ windowId, by }) => {
        const [current, groups] = await Promise.all([activeTab(windowId), groupsOf(windowId)]);
        let next = groups.findIndex(g => g.id === current.groupId) + by;
        if (current.groupId === NO_GROUP) {
            // Between two groups, or outside of them all.
            const tabs = await browser.tabs.query({ windowId });
            const before = new Set(tabs.filter(t => t.index < current.index).map(t => t.groupId));
            before.delete(NO_GROUP);
            next = by > 0 ? before.size : before.size - 1;
        }
        const group = groups.at(next % groups.length);
        if (group && group.id !== current.groupId) await goToGroup(group.id, { expand: false });
    }),

    // The next or previous tab of the same group, around its ends. Outside the
    // groups, of the tabs that are in none.
    stepTab: inTurn(async ({ windowId, by }) => {
        const { groupId } = await activeTab(windowId);
        const tabs = await browser.tabs.query({ windowId, groupId });
        const same = tabs.filter(t => t.active || !t.hidden);
        const next = same.at((same.findIndex(t => t.active) + by) % same.length);
        if (!next.active) await browser.tabs.update(next.id, { active: true });
    }),
};

function runAction(step) {
    if (!Object.hasOwn(actions, step.action)) {
        return Promise.reject(new Error(`Unknown action "${step.action}"`));
    }
    return actions[step.action](step);
}

// What a command does with the given active tab: run an action straight away,
// or show a view of the popup, as a rule a list to choose the group from. Must
// stay synchronous, see the note on collapsedById.
function plan(command, tab) {
    const { windowId } = tab;
    const list = mode => ({ view: { mode } });
    const groupId = tab.groupId ?? NO_GROUP;
    const inGroup = groupId !== NO_GROUP;
    const collapsed = collapsedById.get(groupId);

    switch (command) {
        // Firefox View is an active but hidden tab that cannot go in a group.
        case 'new-group':
            return tab.hidden ? null : { action: 'create', windowId };
        case 'move-to-group':
            return tab.hidden ? null : list('move');
        case 'remove-from-group':
            return { action: 'remove', windowId };
        case 'new-tab':
            return inGroup ? { action: 'newTab', groupId } : list('newTab');
        case 'rename-group':
            return inGroup ? { view: { mode: 'rename', groupId } } : list('rename');
        case 'collapse-group':
            return inGroup && collapsed === false ? { action: 'collapse', windowId, groupId } : list('collapse');
        case 'expand-group':
            return inGroup && collapsed === true ? { action: 'expand', groupId } : list('expand');
        case 'toggle-all-groups':
            return { action: 'toggleAll', windowId };
        case 'ungroup':
            return inGroup ? { action: 'ungroup', groupId } : list('ungroup');
        case 'close-group':
            return inGroup ? { action: 'close', groupId } : list('close');
        case 'unload-group':
            return list('unload');
        case 'move-group':
            return inGroup ? { view: { mode: 'place', groupId } } : list('place');
        case 'move-group-left':
            return inGroup ? { action: 'place', groupId, to: 'left' } : list('place');
        case 'move-group-right':
            return inGroup ? { action: 'place', groupId, to: 'right' } : list('place');
        case 'go-to-group':
            return list('go');
        case 'next-group':
            return { action: 'step', windowId, by: 1 };
        case 'previous-group':
            return { action: 'step', windowId, by: -1 };
        case 'next-tab':
            return { action: 'stepTab', windowId, by: 1 };
        case 'previous-tab':
            return { action: 'stepTab', windowId, by: -1 };
        case 'last-group':
            return { action: 'go', windowId, position: 'last' };
        case 'toggle-last-group':
            return { action: 'toggle', windowId, position: 'last' };
    }
    const number = /^(toggle-)?group-([1-8])$/.exec(command);
    if (number) return { action: number[1] ? 'toggle' : 'go', windowId, position: Number(number[2]) };
    return null;
}

// ─── Popup ────────────────────────────────────────────────────────────────────
//
// A shortcut that needs the popup leaves the view it wants here and opens the
// popup, which picks the view up as soon as it loads. A popup opened from the
// toolbar button finds nothing and shows the menu.

let pendingView = null;

function isPending() {
    return !!pendingView && Date.now() - pendingView.time < 5000;
}

function openPopup(view, windowId) {
    // After two quick presses, the popup of the first one is still on its way
    // and will pick up the view of the second.
    const onItsWay = isPending() && pendingView.windowId === windowId;
    const wanted = { ...view, windowId, time: Date.now() };
    pendingView = wanted;
    browser.browserAction.openPopup({ windowId }).catch(async error => {
        // Firefox opens no popup while another one is open. When that is the
        // Groupies popup, it switches to the new view instead.
        if (await tellPopup('new-view', windowId) || onItsWay) return;
        if (pendingView === wanted) pendingView = null;
        console.error('Groupies: could not open the popup.', error);
    });
}

// The popup and the background page call each other directly, as messages would
// take too long. In a private window they are out of each other's reach, and
// messages have to do.
function popupsIn(windowId) {
    return browser.extension.getViews({ type: 'popup', windowId });
}

// Resolves to true when the popup is open in that window.
function tellPopup(type, windowId) {
    return browser.runtime.sendMessage({ type, windowId }).catch(() => false);
}

// A popup left open would show the groups as they were before.
function closePopup({ windowId, incognito }) {
    for (const popup of popupsIn(windowId)) popup.close();
    if (incognito) tellPopup('close', windowId);
}

// The view that is waiting for a popup, if it is for this one: the window object
// of the popup, or in a message, the id of the browser window it is in.
function takeView(popup) {
    if (!isPending()) return null;
    const { windowId } = pendingView;
    if (popup !== windowId && !popupsIn(windowId).includes(popup)) return null;
    const view = pendingView;
    pendingView = null;
    return view;
}

// What a popup needs to know when it opens. Called like takeView().
function popupOpened(popup) {
    const view = takeView(popup);
    // The menu's own shortcut is handled by Firefox and never reaches
    // onCommand, so this is the only place to confirm it.
    if (!view && verifying) {
        browser.tabs.query({ active: true, lastFocusedWindow: true })
            .then(([tab]) => verified('_execute_browser_action', tab));
    }
    return { view, tabUse, ungrouped, askName: settings.askName };
}

// A command chosen from the popup menu. Same as the shortcut, except that a
// view is shown in the popup that is already open.
async function commandFromMenu(command, windowId) {
    const tab = await activeTab(windowId);
    const step = tab && plan(command, tab);
    if (!step) return { done: true };
    if (step.view) return { view: step.view };
    const result = await runAction(step);
    if (step.action === 'create' && settings.askName) {
        return { view: { mode: 'name', groupId: result } };
    }
    return { done: true };
}

// ─── Shortcut check ───────────────────────────────────────────────────────────
//
// commands.update() accepts any well-formed shortcut, including ones Firefox or
// the desktop already uses, and then the key never reaches the extension. After
// a change the options page asks for one test press. That press is reported
// back to the page instead of running the command, but only a press on the
// page itself, and only while it is open: anywhere else the shortcut works.

let verifying = null;  // { command, port, tabId }

browser.runtime.onConnect.addListener(port => {
    if (port.name !== 'options') return;
    port.onMessage.addListener(message => {
        if (message.type !== 'verify') return;
        verifying = message.command
            ? { command: message.command, port, tabId: port.sender.tab?.id }
            : null;
    });
    port.onDisconnect.addListener(() => {
        if (verifying?.port === port) verifying = null;
    });
});

function verified(command, tab) {
    if (verifying?.command !== command) return false;
    if (tab && tab.id !== verifying.tabId) return false;
    const { port } = verifying;
    verifying = null;
    port.postMessage({ type: 'verified', command });
    return true;
}

// ─── Default shortcuts ────────────────────────────────────────────────────────
//
// Firefox gives commands the shortcuts from the manifest. Some of those may not
// work here, see defaults.js, so replace them. Each default is looked at only
// once per language: after that the user may have chosen the same one again.
// In another language, the replacements are open to change like the defaults.
// So is one that opens a menu, which an earlier version did not know about.

async function settleShortcuts() {
    const language = browser.i18n.getUILanguage();
    const [commands, manifest, letters, { settled: before }] = await Promise.all([
        browser.commands.getAll(),
        manifestShortcuts(),
        menuLetters(),
        browser.storage.local.get({ settled: {} }),
    ]);
    const isNew = c => before.language !== language || before.manifest?.[c.name] !== manifest[c.name];
    const isGiven = c => c.shortcut === before.defaults?.[c.name];
    const open = commands.filter(c => (isNew(c)
        ? isGiven(c) || c.shortcut === manifest[c.name]
        : isGiven(c) && opensMenu(c.shortcut, letters)));
    if (!open.length && !commands.some(isNew)) return;

    const defaults = await defaultShortcuts(commands.filter(c => !open.includes(c)));
    for (const { name, shortcut } of open) {
        if (shortcut !== defaults[name]) await browser.commands.update({ name, shortcut: defaults[name] });
    }
    // For each command, the last shortcut it was given.
    await browser.storage.local.set({
        settled: { language, manifest, defaults: { ...before.defaults, ...defaults } },
    });
}

settleShortcuts().catch(error => console.error('Groupies: could not set the shortcuts.', error));

// ─── Wiring ───────────────────────────────────────────────────────────────────

// Held down, a key repeats, and Firefox runs its command every time. A second
// run of these does something else: it closes the next group as well, or opens a
// list once the current group is done.
const ONCE = ['new-group', 'collapse-group', 'expand-group', 'ungroup', 'close-group'];
// So does a second run of these: it goes on to the first tab of the group, or
// undoes the first. But here, two quick presses are meant that way.
const TWICE = /^((toggle-)?(group-\d|last-group)|toggle-all-groups)$/;
// A key waits before it repeats, by default for up to 660 ms, and on a busy
// computer for a while longer.
const REPEAT_WAIT = 1000;
// From then on it repeats every 25 to 50 ms, quicker than anybody presses it.
const REPEAT_GAP = 80;
// Firefox passes keys on to the page first, and one that is not ready yet, like
// that of the next tab when a group has closed, can hold the repeats back for
// even longer. Then they arrive together, and a new press arrives alone.
const ALONE_WAIT = 150;
let last = {};       // { command, time }
let waiting = null;  // a second press that may be a repeat: { run, timer }

// The same command came again after this many ms. Returns how long it has to stay
// alone to count as a press, or null when it is a repeat for sure.
function waitFor(command, gap) {
    if (ONCE.includes(command)) return gap < REPEAT_WAIT ? null : ALONE_WAIT;
    if (!TWICE.test(command) || gap >= REPEAT_WAIT) return 0;
    return gap < REPEAT_GAP ? null : REPEAT_GAP;
}

function settle(isPress) {
    if (!waiting) return;
    const { run, timer } = waiting;
    waiting = null;
    clearTimeout(timer);
    if (isPress) run();
}

browser.commands.onCommand.addListener((command, tab) => {
    const wait = command === last.command ? waitFor(command, Date.now() - last.time) : 0;
    last = { command, time: Date.now() };
    settle(wait !== null);
    if (verified(command, tab) || !tab || wait === null) return;

    const step = plan(command, tab);
    if (!step) return;

    if (step.view) {
        openPopup(step.view, tab.windowId);
        return;
    }

    const run = () => {
        const done = runAction(step);
        done.catch(error => console.error(`Groupies: ${command} failed.`, error)).then(() => {
            // Closing a big group can take longer than the wait.
            if (last.command === command && ONCE.includes(command)) last.time = Date.now();
        });

        if (step.action === 'create' && settings.askName) {
            openPopup({ mode: 'name', groupId: done }, tab.windowId);
        } else {
            closePopup(tab);
        }
    };
    // Creating a group can open the popup, which Firefox allows only right away.
    if (wait && step.action !== 'create') {
        waiting = { run, timer: setTimeout(settle, wait, true) };
    } else {
        run();
    }
});

// The id of a group that was just created may still be on its way, and cannot
// be sent before it is there.
async function sendable(view) {
    return view && { ...view, groupId: await view.groupId };
}

async function answer(message) {
    switch (message.type) {
        case 'popup-opened': {
            const told = popupOpened(message.windowId);
            return { ...told, view: await sendable(told.view) };
        }
        case 'take-view':
            return sendable(takeView(message.windowId));
        case 'destinations': {
            const [places, windows] = await Promise.all([placesFor(message.groupId), windowsFor(message.groupId)]);
            return { places, windows };
        }
        case 'command':
            return commandFromMenu(message.command, message.windowId);
        case 'action':
            return runAction(message.step);
    }
    throw new Error(`Unknown message "${message.type}"`);
}

browser.runtime.onMessage.addListener(answer);
