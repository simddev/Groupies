'use strict';

// Value of tab.groupId for a tab that is not in a group.
const NO_GROUP = -1;

const DEFAULT_SETTINGS = { askName: true };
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
//
// When each tab was last the active one. Firefox's own lastAccessed cannot
// tell: it is set when a tab opens too, even in the background, so a tab
// nobody has looked at would count as used. For tabs from before Groupies
// started, as a rule restored from an earlier session, it is all there is.

const started = Date.now();
const activeAt = new Map();

browser.tabs.onActivated.addListener(({ tabId, previousTabId }) => {
    const now = Date.now();
    activeAt.set(tabId, now);
    if (previousTabId !== undefined) activeAt.set(previousTabId, now);
});
browser.tabs.onRemoved.addListener(tabId => activeAt.delete(tabId));

function lastUsed(tab) {
    return activeAt.get(tab.id) ?? (tab.lastAccessed < started ? tab.lastAccessed : 0);
}

// ─── Tabs and groups ──────────────────────────────────────────────────────────

// The active tab plus any others the user has Ctrl+clicked in the tab strip.
function selectedTabs(windowId) {
    return browser.tabs.query({ windowId, highlighted: true });
}

async function groupWithTabs(groupId) {
    const group = await browser.tabGroups.get(groupId);
    const windowTabs = await browser.tabs.query({ windowId: group.windowId });
    return { group, windowTabs, tabs: windowTabs.filter(t => t.groupId === groupId) };
}

// Groups of a window in tab strip order, with their tab counts.
async function listGroups(windowId) {
    const [groups, tabs] = await Promise.all([
        browser.tabGroups.query({ windowId }),
        browser.tabs.query({ windowId }),
    ]);
    const byId = new Map(groups.map(g => [g.id, {
        id: g.id,
        title: g.title,
        color: g.color,
        collapsed: g.collapsed,
        tabCount: 0,
        index: Infinity,
    }]));
    for (const tab of tabs) {
        const group = byId.get(tab.groupId);
        if (group) {
            group.tabCount++;
            group.index = Math.min(group.index, tab.index);
        }
    }
    return [...byId.values()].sort((a, b) => a.index - b.index);
}

// The group at a place, counted from the left. Undefined when there are fewer.
async function groupAt(windowId, position) {
    const groups = await listGroups(windowId);
    return position === 'last' ? groups.at(-1) : groups[position - 1];
}

let lastToggle = Promise.resolve();

const actions = {
    collapse({ groupId }) {
        return browser.tabGroups.update(groupId, { collapsed: true });
    },

    expand({ groupId }) {
        return browser.tabGroups.update(groupId, { collapsed: false });
    },

    async ungroup({ groupId }) {
        const { tabs } = await groupWithTabs(groupId);
        await browser.tabs.ungroup(tabs.map(t => t.id));
    },

    async close({ groupId }) {
        const { group, tabs, windowTabs } = await groupWithTabs(groupId);
        if (tabs.length === windowTabs.length) {
            // Closing every tab in a window closes the window as well. Firefox's
            // own Delete Group leaves a new tab behind instead, so do the same.
            const tab = await browser.tabs.create({ windowId: group.windowId });
            if (tab.groupId !== NO_GROUP) await browser.tabs.ungroup(tab.id);
        }
        const ids = tabs.map(t => t.id);
        if (tabs[0].incognito && ids.length > 1) {
            // When all tabs of a group close at once, Firefox saves the group
            // so it can be reopened. It refuses to do that in a private window,
            // and then nothing closes at all. Close all but one tab first, so
            // the group is never closed whole.
            await browser.tabs.remove(ids.slice(0, -1));
            await browser.tabs.remove(ids.at(-1));
        } else {
            // Closed together, the tabs of a group of two or more are saved
            // as a group, and Ctrl+Shift+T brings the whole group back.
            await browser.tabs.remove(ids);
        }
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
        const tabs = await selectedTabs(windowId);
        await browser.tabs.group({ groupId, tabIds: tabs.map(t => t.id) });
    },

    async remove({ windowId }) {
        const tabs = (await selectedTabs(windowId)).filter(t => t.groupId !== NO_GROUP);
        if (tabs.length) await browser.tabs.ungroup(tabs.map(t => t.id));
    },

    // Collapses or expands a group without leaving the current tab.
    // One at a time: two quick presses would otherwise both see the group as
    // it was before the first, and count as one.
    toggle({ windowId, position }) {
        const done = lastToggle.then(async () => {
            const group = await groupAt(windowId, position);
            if (group) await browser.tabGroups.update(group.id, { collapsed: !group.collapsed });
        });
        lastToggle = done.catch(() => {});
        return done;
    },

    // Coming from elsewhere, go to the tab used last in the group; from inside
    // it, to its first tab. A collapsed group expands.
    async go({ windowId, position, groupId }) {
        if (groupId === undefined) {
            groupId = (await groupAt(windowId, position))?.id;
            if (groupId === undefined) return;  // fewer groups than that
        }
        const { group, windowTabs, tabs } = await groupWithTabs(groupId);
        if (!tabs.length) return;  // closed in the meantime
        tabs.sort((a, b) => a.index - b.index);
        const current = windowTabs.find(t => t.active);
        const target = current?.groupId === groupId
            ? tabs[0]
            : tabs.reduce((last, t) => (lastUsed(t) > lastUsed(last) ? t : last));
        if (group.collapsed) await browser.tabGroups.update(groupId, { collapsed: false });
        await browser.tabs.update(target.id, { active: true });
    },
};

function runAction(step) {
    if (!Object.hasOwn(actions, step.action)) {
        return Promise.reject(new Error(`Unknown action "${step.action}"`));
    }
    return actions[step.action](step);
}

// What a command does with the given active tab: run an action straight away,
// or open a picker so the user can choose the group. Must stay synchronous,
// see the note on collapsedById.
function plan(command, tab) {
    const { windowId } = tab;
    const groupId = tab.groupId ?? NO_GROUP;
    const inGroup = groupId !== NO_GROUP;
    const collapsed = collapsedById.get(groupId);

    switch (command) {
        case 'new-group':
            return { action: 'create', windowId };
        case 'move-to-group':
            return { picker: 'move' };
        case 'remove-from-group':
            return { action: 'remove', windowId };
        case 'collapse-group':
            return inGroup && collapsed === false ? { action: 'collapse', groupId } : { picker: 'collapse' };
        case 'expand-group':
            return inGroup && collapsed === true ? { action: 'expand', groupId } : { picker: 'expand' };
        case 'ungroup':
            return inGroup ? { action: 'ungroup', groupId } : { picker: 'ungroup' };
        case 'close-group':
            return inGroup ? { action: 'close', groupId } : { picker: 'close' };
        case 'go-to-group':
            return { picker: 'go' };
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

function openPopup(view, windowId) {
    pendingView = { ...view, windowId, time: Date.now() };
    browser.browserAction.openPopup({ windowId }).catch(error => {
        if (popupsIn(windowId).length) {
            // Firefox opens no popup while another one is open. When that is
            // the Groupies popup, it switches to the new view instead.
            browser.runtime.sendMessage({ type: 'new-view', windowId }).catch(() => {});
            return;
        }
        pendingView = null;
        console.error('Groupies: could not open the popup.', error);
    });
}

function popupsIn(windowId) {
    return browser.extension.getViews({ type: 'popup', windowId });
}

function takePendingView(windowId) {
    const view = pendingView;
    pendingView = null;
    if (view && view.windowId === windowId && Date.now() - view.time < 5000) return view;
    return null;
}

async function popupContext(windowId, view) {
    view = { ...view };
    if (view.created) {
        // The group behind a 'name' view may still be on its way.
        view.groupId = await view.created;
        delete view.created;
    }
    const [selected, groups] = await Promise.all([selectedTabs(windowId), listGroups(windowId)]);
    const active = selected.find(t => t.active);
    return {
        windowId,
        view,
        groups,
        groupId: active ? active.groupId : NO_GROUP,
        selectedCount: selected.length,
        groupedCount: selected.filter(t => t.groupId !== NO_GROUP).length,
        askName: settings.askName,
    };
}

// A command chosen from the popup menu. Same as the shortcut, except that a
// picker is shown in the popup that is already open.
async function commandFromMenu(command, windowId) {
    const [tab] = await browser.tabs.query({ windowId, active: true });
    const step = tab && plan(command, tab);
    if (!step) return { done: true };
    if (step.picker) return { view: { mode: step.picker } };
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

// ─── Wiring ───────────────────────────────────────────────────────────────────

browser.commands.onCommand.addListener((command, tab) => {
    if (verified(command, tab) || !tab) return;

    const step = plan(command, tab);
    if (!step) return;

    if (step.picker) {
        openPopup({ mode: step.picker }, tab.windowId);
        return;
    }

    const done = runAction(step);
    done.catch(error => console.error(`Groupies: ${command} failed.`, error));

    if (step.action === 'create' && settings.askName) {
        openPopup({ mode: 'name', created: done }, tab.windowId);
    } else {
        // A popup left open would show the groups as they were before.
        for (const popup of popupsIn(tab.windowId)) popup.close();
    }
});

browser.runtime.onMessage.addListener(message => {
    switch (message.type) {
        case 'popup-opened': {
            // The menu's own shortcut is handled by Firefox and never reaches
            // onCommand, so this is the only place to confirm it.
            verified('_execute_browser_action');
            const view = takePendingView(message.windowId) ?? { mode: 'menu' };
            return popupContext(message.windowId, view);
        }
        case 'take-view': {
            const view = takePendingView(message.windowId);
            return view ? popupContext(message.windowId, view) : Promise.resolve(null);
        }
        case 'context':
            return popupContext(message.windowId, message.view);
        case 'command':
            return commandFromMenu(message.command, message.windowId);
        case 'action':
            return runAction(message.step).then(result => result ?? null);
    }
    return undefined;
});
