'use strict';

// Firefox's order, as in its own group editor.
const COLORS = ['blue', 'purple', 'cyan', 'orange', 'yellow', 'pink', 'green', 'grey', 'red'];

const PICKERS = {
    newTab:   { title: 'Open a new tab in a group',       empty: 'There are no groups in this window.' },
    rename:   { title: 'Rename a group',                  empty: 'There are no groups in this window.' },
    move:     { title: 'Move to group',                   empty: '' },
    collapse: { title: 'Collapse a group',                empty: 'There are no expanded groups in this window.' },
    expand:   { title: 'Expand a group',                  empty: 'There are no collapsed groups in this window.' },
    ungroup:  { title: 'Close a group but keep its tabs', empty: 'There are no groups in this window.' },
    close:    { title: 'Close a group and its tabs',      empty: 'There are no groups in this window.' },
    go:       { title: 'Go to a group',                   empty: 'There are no groups in this window.' },
    place:    { title: 'Move a group',                    empty: 'There are no groups in this window.' },
    unload:   { title: 'Unload a group to free memory',   empty: 'No group in this window has tabs to unload.' },
};

// The sections of the menu: each has a color of the icon, and its commands an
// icon and a label that goes with the title of the section. The shortcuts for
// groups by number are in the section with the groups themselves.
const TAB_ACTIONS = {
    'new-group':         ['new-group', 'New group'],
    'move-to-group':     ['move',      'Move to a group'],
    'remove-from-group': ['take-out',  'Take out of its group'],
};
const GROUP_ACTIONS = {
    'new-tab':           ['new-tab',   'New tab'],
    'rename-group':      ['rename',    'Rename or recolor'],
    'move-group':        ['place',     'Move'],
    'collapse-group':    ['collapse',  'Collapse'],
    'expand-group':      ['expand',    'Expand'],
    'ungroup':           ['ungroup',   'Ungroup, keep tabs'],
    'close-group':       ['close',     'Close with its tabs'],
};
const GO_ACTIONS = {
    'go-to-group':       ['list',         'Choose from a list'],
    'next-group':        ['next',         'Next group'],
    'previous-group':    ['previous',     'Previous group'],
    'next-tab':          ['next-tab',     'Next tab in group'],
    'previous-tab':      ['previous-tab', 'Previous tab in group'],
};
const WINDOW_ACTIONS = {
    'unload-group':      ['unload',    'Unload a group'],
};
// Found by typing only. The view of move-group has them as well.
const HIDDEN_ACTIONS = {
    'move-group-left':   ['previous',  'Move to the left'],
    'move-group-right':  ['next',      'Move to the right'],
};
// What these two are when the current tab is in no group.
const LABELS_OUTSIDE = {
    'next-tab':          'Next ungrouped tab',
    'previous-tab':      'Previous ungrouped tab',
};

// Where a group can go in its window, and the command that does the same.
const PLACES = {
    left:  ['previous', 'One place to the left', 'move-group-left'],
    right: ['next',     'One place to the right', 'move-group-right'],
    start: ['start',    'Start of the tab strip'],
    end:   ['end',      'End of the tab strip'],
};

// The lists that show each group's shortcut by number, and how its name starts.
const NUMBER_PREFIX = { go: '', collapse: 'toggle-', expand: 'toggle-' };

const $ = id => document.getElementById(id);
const input = $('input');

let os = 'linux';
let commands = new Map();  // name -> { description, shortcut }
let ctx = null;      // the view and what it shows, see describe()
let items = [];      // entries of the visible list
let nodes = [];      // and their elements
let selected = -1;   // index into both
let onEnter = null;  // what Enter does when there is no list
let onUndo = null;   // what Ctrl+Z does, or Command+Z on macOS
let busy = false;

// The popup is on screen a moment before the background has said what it is
// for. Keys typed in that moment land in the (still invisible) input box and
// are used once the view is known. An Enter is remembered too, and replayed
// if something was typed before it.
let loading = true;
let enterWhileLoading = false;

// What only the background knows: the view that a shortcut asked for, when tabs
// were last used, and which group was ungrouped last. In a private window, and
// while Groupies is starting, a message has to do.
const background = browser.extension.getBackgroundPage();
let told = background?.popupOpened?.(window);

// Firefox opens the popup as big as its page is by then. The menu is far
// bigger than the other views, so it takes its size before anything else.
if (told && !told.view) document.body.classList.add('menu');

// Firefox lets a popup get 600 px high, and on a low screen cuts off whatever
// does not fit below the toolbar.
const maxHeight = Math.max(400, Math.min(600, screen.availHeight - 72));
document.body.style.setProperty('--max-height', `${maxHeight}px`);

function send(message) {
    return browser.runtime.sendMessage(message);
}

function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
}

function icon(name) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
    svg.setAttribute('class', 'icon');
    svg.setAttribute('aria-hidden', 'true');
    use.setAttribute('href', `#icon-${name}`);
    svg.append(use);
    return svg;
}

function keycaps(shortcut) {
    const keys = el('span', 'keys');
    keys.append(...shortcutKeys(shortcut, os).map(key => el('kbd', '', key)));
    return keys;
}

// ─── Views ────────────────────────────────────────────────────────────────────

async function init() {
    input.focus();
    try {
        // All at once: each trip to Firefox takes a moment while it opens the popup.
        const [seen, all] = await Promise.all([look(), browser.commands.getAll()]);
        os = await platform;
        commands = new Map(all.map(command => [command.name, command]));
        told ??= await send({ type: 'popup-opened', windowId: seen.windowId });
        await show(told.view ?? { mode: 'menu' }, seen);
    } catch (error) {
        showError(error);
    }
    loading = false;
    document.body.classList.remove('loading');
    // Only after typing: an Enter on its own would pick whatever happened to
    // be first in a list the user has not seen yet.
    if (enterWhileLoading && input.value.trim()) enter();
}

// The next view, after something was chosen in this one.
async function load(view) {
    input.value = '';
    await show(view, await look());
}

// A shortcut pressed while this popup is open: Firefox opens no second popup,
// so this one shows what the shortcut asked for.
async function takeNewView() {
    try {
        const view = background ? background.takeView(window) : await send({ type: 'take-view', windowId: ctx.windowId });
        if (view) await load(view);
    } catch (error) {
        showError(error);
    }
}

async function show(view, seen) {
    const { mode } = view;
    // The group that a shortcut has just created may still be on its way.
    const groupId = await view.groupId;
    ctx = describe(seen);
    if (mode === 'menu') showMenu();
    else if (groupId === undefined) showPicker(mode);
    else if (mode === 'place') showPlaces(groupId, await send({ type: 'destinations', groupId }));
    else await showName(groupId, mode === 'rename');
}

// The window with all of its tabs, and the groups of every window.
async function look() {
    const [tabs, groups] = await Promise.all([browser.tabs.query({ currentWindow: true }), browser.tabGroups.query({})]);
    return { windowId: tabs[0].windowId, tabs, groups };
}

// What the views show of that: the groups of the window in tab strip order, and
// what there is to do for them and the selected tabs.
function describe({ windowId, tabs, groups }) {
    const byId = new Map(groups.filter(g => g.windowId === windowId)
        .map(g => [g.id, { ...g, tabCount: 0, unloadableCount: 0, index: Infinity, usedAt: 0 }]));
    for (const tab of tabs) {
        const group = byId.get(tab.groupId);
        if (!group) continue;
        group.tabCount++;
        group.index = Math.min(group.index, tab.index);
        group.usedAt = Math.max(group.usedAt, lastUsed(tab, told.tabUse));
    }
    for (const { groupId } of unloadable(tabs)) {
        if (byId.has(groupId)) byId.get(groupId).unloadableCount++;
    }

    const shown = tabs.filter(t => !t.hidden);
    const chosen = shown.filter(t => t.highlighted);
    const groupId = chosen.find(t => t.active)?.groupId ?? NO_GROUP;
    const ungroupedIds = new Set(told.ungrouped?.tabIds);
    const freed = shown.filter(t => ungroupedIds.has(t.id) && !t.pinned);  // Firefox would unpin it
    return {
        windowId,
        groups: [...byId.values()].sort((a, b) => a.index - b.index),
        groupId,
        tabs: shown,
        // Other tabs in the same group, or outside the groups like this one.
        siblingCount: shown.filter(t => t.groupId === groupId && !t.active).length,
        selectedCount: chosen.length,
        selectedInGroup: chosen.every(t => t.groupId === groupId),
        groupedCount: chosen.filter(t => t.groupId !== NO_GROUP).length,
        // The last group that was ungrouped, until one of its tabs is in another.
        // The tabs may have gone to this window since.
        ungrouped: freed.length && freed.every(t => t.groupId === NO_GROUP)
            ? { ...told.ungrouped, windowId, tabIds: freed.map(t => t.id), isHere: freed.some(t => t.active) }
            : null,
    };
}

// Clears the view, except for the input box: each view decides about that
// itself, because hiding it would drop whatever is being typed into it.
function reset(layout, title) {
    document.body.className = layout;
    document.body.style.removeProperty('--list-height');
    $('title').textContent = title;
    for (const id of ['groups', 'list', 'swatches', 'message']) {
        $(id).hidden = true;
    }
    $('list').replaceChildren();
    $('hint').replaceChildren();
    $('input-row').className = '';
    for (const name of ['role', 'aria-expanded', 'aria-activedescendant']) input.removeAttribute(name);
    input.oninput = null;
    items = [];
    nodes = [];
    selected = -1;
    onEnter = null;
    onUndo = null;
}

function showInput(placeholder, onInput) {
    input.placeholder = placeholder;
    input.oninput = onInput;
    $('input-row').hidden = false;
    input.focus();
}

// What the keys do here: showHint(['Enter', 'run'], ['Esc', 'close']).
function showHint(...hints) {
    $('hint').replaceChildren(...hints.map(([key, text]) => explained(el('kbd', '', key), text)));
}

function explained(keys, text) {
    const node = el('span', 'explained');
    node.append(keys, text);
    return node;
}

// ─── Menu ─────────────────────────────────────────────────────────────────────

function showMenu() {
    reset('menu', 'Groupies');
    showGroups();
    showInput('Find an action or a group', fillMenu);
    showHint(['↑ ↓ ← →', 'move'], ['Enter', 'run'], ['Esc', 'close']);
    renderList(menuColumns());
    if (input.value) fillMenu();
}

function fillMenu() {
    // The popup keeps its height while the list shrinks to what was typed.
    const { style } = document.body;
    if (!style.getPropertyValue('--list-height')) style.setProperty('--list-height', `${$('list').offsetHeight}px`);

    if (!input.value.trim()) {
        renderList(menuColumns());
        return;
    }
    const actions = [
        ...menuItems(TAB_ACTIONS, 'orange'),
        ...menuItems(GROUP_ACTIONS, 'violet'),
        ...menuItems(HIDDEN_ACTIONS, 'violet'),
        allGroupsItem('Collapse all groups', true),
        allGroupsItem('Expand all groups', false),
        ...(ctx.ungrouped ? [bringBackItem()] : []),
        ...menuItems(GO_ACTIONS, 'cyan'),
        ...menuItems(WINDOW_ACTIONS, 'violet'),
    ];
    const groups = ctx.groups.map(group => {
        const item = groupItem('go', group);
        return { ...item, unnamed: false, label: `Go to ${group.title || 'the unnamed group'}` };
    });
    // Without the title of a section, a short label can be ambiguous.
    const entries = [...actions, ...groups, settingsItem()]
        .map(item => ({ ...item, label: item.description ?? item.label, short: item.short ?? item.label }));
    renderList([[{ items: matching(entries, input.value) }]], 'No action or group matches.');
}

function menuColumns() {
    const { groups, groupId, selectedCount, ungrouped } = ctx;
    const current = groups.find(g => g.id === groupId);
    const groupItems = menuItems(GROUP_ACTIONS, 'violet');
    if (ungrouped?.isHere) {
        // In a tab it has just ungrouped, the way back is more useful.
        const index = Object.keys(GROUP_ACTIONS).indexOf('ungroup');
        const { shortcut } = groupItems[index];
        const item = bringBackItem();
        groupItems[index] = { ...item, label: item.short, content: null, meta: '', shortcut };
    }
    return [[
        { title: [selectedCount > 1 ? `${selectedCount} selected tabs` : 'This tab'], items: menuItems(TAB_ACTIONS, 'orange') },
        { title: ['Go to'], items: menuItems(GO_ACTIONS, 'cyan') },
    ], [
        { title: current ? ['This group', groupChip(current)] : ['Group'], items: groupItems },
        { items: [...menuItems(WINDOW_ACTIONS, 'violet'), settingsItem()] },
    ]];
}

function menuItems(actions, tone) {
    const inGroup = ctx.groups.some(g => g.id === ctx.groupId);
    return Object.entries(actions).map(([name, [iconName, label]]) => {
        const outside = !inGroup && LABELS_OUTSIDE[name];
        return {
            icon: iconName,
            tone,
            label: outside || label,
            description: outside ? `Go to the ${outside.toLowerCase()}` : commands.get(name).description,
            shortcut: commands.get(name).shortcut,
            choose: isPossible(name) ? () => chooseCommand(name) : null,
        };
    });
}

// Collapses or expands all groups of the window.
function allGroupsItem(label, collapsed) {
    const { groups, windowId } = ctx;
    // The shortcut expands them only when none is left to collapse.
    const isNext = collapsed === groups.some(g => !g.collapsed);
    return {
        icon: 'all',
        tone: 'violet',
        label,
        shortcut: isNext ? commands.get('toggle-all-groups').shortcut : '',
        choose: groups.some(g => g.collapsed !== collapsed) ? () => act({ action: 'all', windowId, collapsed }) : null,
    };
}

// Undoes the last ungroup.
function bringBackItem() {
    const { ungrouped } = ctx;
    return {
        icon: 'undo',
        tone: 'violet',
        label: `Bring back ${ungrouped.title || 'the unnamed group'}`,
        content: ungrouped.title ? ['Bring back ', groupChip(ungrouped)] : null,
        short: 'Undo ungrouping',
        meta: tabCount({ tabCount: ungrouped.tabIds.length }),
        choose: () => act({ ...ungrouped, action: 'regroup' }),
    };
}

function settingsItem() {
    return {
        icon: 'settings',
        label: 'Settings',
        description: 'Open the settings to change shortcuts',
        choose: openSettings,
    };
}

// Whether there is a tab or a group that the command could do something with.
function isPossible(name) {
    const { groups, groupId, siblingCount, selectedCount, groupedCount } = ctx;
    switch (name) {
        case 'new-group':
        case 'move-to-group':     return selectedCount > 0;  // none in Firefox View
        case 'remove-from-group': return groupedCount > 0;
        case 'ungroup':           return groups.length > 0 || !!ctx.ungrouped;
        case 'collapse-group':    return groups.some(g => !g.collapsed);
        case 'expand-group':      return groups.some(g => g.collapsed);
        case 'next-group':
        case 'previous-group':    return groups.some(g => g.id !== groupId);
        case 'next-tab':
        case 'previous-tab':      return siblingCount > 0;
        case 'unload-group':      return groups.some(g => g.unloadableCount > 0);
        default:                  return groups.length > 0;
    }
}

async function openSettings() {
    await browser.runtime.openOptionsPage();
    window.close();
}

async function chooseCommand(command) {
    const result = await send({ type: 'command', command, windowId: ctx.windowId });
    if (result.done) window.close();
    else await load(result.view);
}

// The groups of the window with their numbers, and the shortcuts for those.
function showGroups() {
    const { groups } = ctx;
    const title = el('h2', 'heading');
    title.append(el('span', '', groups.length ? 'Groups in this window' : 'There are no groups in this window yet.'));
    title.firstChild.id = 'groups-title';

    for (const [prefix, text] of [['toggle-', 'collapse or expand'], ['', 'go to']]) {
        const range = numberRange(prefix);
        if (range && groups.length) title.append(explained(keycaps(range), text));
    }

    const chips = el('div');
    chips.id = 'chips';
    chips.hidden = !groups.length;
    chips.append(...groups.map(group => {
        const chip = groupChip(group, 'button');
        chip.type = 'button';
        chip.tabIndex = -1;  // Enter runs what is selected in the list
        chip.title = [`Go to ${groupLabel(group)}`, tabCount(group), group.collapsed && 'collapsed'].filter(Boolean).join(', ');
        chip.addEventListener('mousedown', e => e.preventDefault());  // the input box keeps the focus
        chip.addEventListener('click', () => run(() => act({ action: 'go', groupId: group.id })));
        return chip;
    }));

    $('groups').replaceChildren(title, chips);
    $('groups').hidden = false;
}

// A group as in the tab strip, with its number.
function groupChip(group, tag = 'span') {
    const chip = el(tag, `chip color-${group.color}`);
    chip.classList.toggle('collapsed', group.collapsed);
    const number = groupNumber(group);
    if (number) chip.append(el('b', '', number));
    if (group.title) chip.append(el('span', '', group.title));
    return chip;
}

// "Alt+Shift+1" to "Alt+Shift+9" as "Alt+Shift+1-9". Empty when the user has
// changed some, as they do not go together any more then.
function numberRange(prefix) {
    const keys = name => commands.get(prefix + name).shortcut;
    const start = keys('group-1').slice(0, -1);
    if (![1, 2, 3, 4, 5, 6, 7, 8].every(n => keys(`group-${n}`) === start + n)) return '';
    return `${start}1-${keys('last-group') === `${start}9` ? 9 : 8}`;
}

// ─── Lists of groups ──────────────────────────────────────────────────────────

function showPicker(mode) {
    const picker = PICKERS[mode];
    const count = ctx.selectedCount;
    reset('picker', mode === 'move' && count > 1 ? `Move ${count} tabs to group` : picker.title);

    const groups = candidates(mode);
    if (!groups.length && mode !== 'move' && !(mode === 'ungroup' && ctx.ungrouped)) {
        showNothing(picker.empty);
        return;
    }

    const fill = () => fillPicker(mode, groups, input.value);
    showInput(mode === 'move' ? 'Type a name or number, or a new name' : 'Type a name or number', fill);
    fill();
    showHint(['↑ ↓', 'move'], ['Enter', 'choose'], ['Esc', 'close']);
}

// In place of a list that would be empty.
function showNothing(text) {
    $('input-row').hidden = true;
    input.value = '';
    showMessage(text);
    showHint(['Esc', 'close']);
}

function candidates(mode) {
    const { groups, groupId, selectedInGroup } = ctx;
    switch (mode) {
        case 'collapse': return groups.filter(g => !g.collapsed);
        case 'expand':   return groups.filter(g => g.collapsed);
        case 'move':     return groups.filter(g => g.id !== groupId || !selectedInGroup);
        case 'unload':   return groups.filter(g => g.unloadableCount > 0);
        default:         return groups;
    }
}

function fillPicker(mode, groups, text) {
    const name = text.trim();
    const list = matching(groups.map(g => groupItem(mode, g)), text);
    const more = [];
    if (mode === 'move') {
        more.push({
            icon: 'new-group',
            tone: 'orange',
            label: name ? `New group "${name}"` : 'New group',
            choose: () => newGroup(name),
        });
        if (ctx.groupedCount > 0) {
            more.push({
                icon: 'take-out',
                tone: 'orange',
                label: ctx.selectedCount > 1 ? 'Take the tabs out of their groups' : 'Take the tab out of its group',
                choose: () => act({ action: 'remove', windowId: ctx.windowId }),
            });
        }
    } else if ((mode === 'collapse' || mode === 'expand') && groups.length > 1) {
        more.push(...matching([{
            ...allGroupsItem('All groups', mode === 'collapse'),
            meta: `${groups.length} groups`,
        }], text));
    } else if (mode === 'ungroup' && ctx.ungrouped) {
        more.push(...matching([bringBackItem()], text));
    } else if (mode === 'unload') {
        const others = groups.filter(g => g.id !== ctx.groupId);
        if (others.length > 1) {
            more.push(...matching([{
                icon: 'all',
                tone: 'violet',
                label: others.length < groups.length ? 'All other groups' : 'All groups',
                meta: toUnload(others.reduce((sum, g) => sum + g.unloadableCount, 0)),
                choose: () => act({ action: 'unload', windowId: ctx.windowId, groupIds: others.map(g => g.id) }),
            }], text));
        }
    }
    renderList([[{ items: list }, { items: more }]], 'No group matches.');
    // Enter straight away goes back to the group used before this one, and
    // unloads the one not used for the longest time.
    if (mode === 'go' && !name) selectGroup(list, (a, b) => a > b);
    if (mode === 'unload' && !name) selectGroup(list, (a, b) => a < b);
    // From a tab it has just ungrouped, the shortcut is most likely there to undo that.
    if (mode === 'ungroup' && !name && ctx.ungrouped?.isHere) select(items.length - 1);
}

// Of the groups other than the current tab's, the first with the best time of
// last use.
function selectGroup(list, isBetter) {
    const others = list.filter(item => item.group.id !== ctx.groupId);
    const best = others.reduce((a, b) => (isBetter(b.group.usedAt, a.group.usedAt) ? b : a), others[0] ?? list[0]);
    select(items.indexOf(best));
}

// The entries with the text in them: first the group with that number, then those
// where a word starts with it.
function matching(entries, text) {
    const query = text.trim().toLowerCase();
    const isNumber = ({ group }) => group && hasNumber(group, Number(query));
    const has = part => ({ label, short = '' }) => ` ${label}\n ${short}`.toLowerCase().includes(part);
    return [...new Set([isNumber, has(` ${query}`), has(query)].flatMap(fits => entries.filter(fits)))];
}

function groupItem(mode, group) {
    const { windowId } = ctx;
    const step = mode === 'unload'
        ? { action: 'unload', windowId, groupIds: [group.id] }
        : { action: mode, windowId, groupId: group.id };
    // These two go on to a view for the group.
    const hasView = mode === 'rename' || mode === 'place';
    return {
        group,
        label: groupLabel(group),
        unnamed: !group.title,
        meta: mode === 'unload' ? toUnload(group.unloadableCount) : tabCount(group),
        shortcut: mode in NUMBER_PREFIX ? groupShortcut(group, NUMBER_PREFIX[mode]) : '',
        choose: () => (hasView ? load({ mode, groupId: group.id }) : act(step)),
    };
}

function groupLabel(group) {
    return group.title || 'Unnamed group';
}

function tabCount(group) {
    return group.tabCount === 1 ? '1 tab' : `${group.tabCount} tabs`;
}

function toUnload(count) {
    return count === 1 ? '1 tab to unload' : `${count} tabs to unload`;
}

// The number to press for a group: its place up to 8, and 9 for the last one.
// Groups of other windows have none.
function groupNumber(group) {
    const place = ctx.groups.findIndex(g => g.id === group.id) + 1;
    if (place <= 8) return place;
    return place === ctx.groups.length ? 9 : null;
}

// As with the shortcuts, 9 is the last group however many there are.
function hasNumber(group, number) {
    return groupNumber(group) === number || (number === 9 && ctx.groups.at(-1).id === group.id);
}

function groupShortcut(group, prefix) {
    const number = groupNumber(group);
    const own = number && number <= 8 ? commands.get(`${prefix}group-${number}`).shortcut : '';
    const isLast = ctx.groups.at(-1).id === group.id;
    return own || (isLast ? commands.get(`${prefix}last-group`).shortcut : '');
}

async function act(step) {
    await send({ type: 'action', step });
    window.close();
}

async function newGroup(title) {
    const groupId = await send({
        type: 'action',
        step: { action: 'create', windowId: ctx.windowId, title },
    });
    if (title || !told.askName) window.close();
    else await load({ mode: 'name', groupId });
}

// ─── Moving a group ───────────────────────────────────────────────────────────

function showPlaces(groupId, { places, windows }) {
    const group = ctx.groups.find(g => g.id === groupId);
    reset('picker', 'Move the group ');
    $('title').append(groupChip(group));

    const windowItem = (iconName, label, target) => ({
        icon: iconName,
        tone: 'cyan',
        label,
        choose: () => act({ action: 'toWindow', groupId, windowId: target }),
    });
    // Firefox does not tell the titles of windows, so their groups have to do.
    const toWindow = windows.map(w => ({
        ...windowItem('window', w.groups.length ? `Window with ${w.groups.map(groupLabel).join(', ')}` : 'Window without groups', w.id),
        content: w.groups.length ? ['Window with ', ...w.groups.map(g => groupChip(g))] : null,
        meta: tabCount(w),
    }));
    // Not for a group that has its window for itself.
    if (ctx.tabs.some(t => t.groupId !== groupId)) toWindow.push(windowItem('new-window', 'New window'));

    const inWindow = Object.entries(PLACES)
        // With a single place on one side, its start or end is the same.
        .filter(([to]) => to in places && !(to === 'start' && places.left === places.start)
            && !(to === 'end' && places.right === places.end))
        .map(([to, [iconName, label, command]]) => ({
            icon: iconName,
            tone: 'violet',
            label,
            shortcut: command && commands.get(command).shortcut,
            choose: () => act({ action: 'place', groupId, to }),
        }));

    if (!toWindow.length && !inWindow.length) {
        showNothing('There is no other place for this group.');
        return;
    }

    const fill = () => {
        const sections = input.value.trim()
            ? [{ items: matching([...toWindow, ...inWindow], input.value) }]
            : [{ title: ['To another window'], items: toWindow }, { title: ['In this window'], items: inWindow }];
        renderList([sections], 'No window or place matches.');
    };
    showInput('Filter windows and places', fill);
    fill();
    showHint(['↑ ↓', 'move'], ['Enter', 'choose'], ['Esc', 'close']);
}

// ─── Name and color ───────────────────────────────────────────────────────────

// The group as it was when its form opened. The shortcut pressed again shows
// the form again, and undoing still goes back to that. It takes a key of its
// own: Firefox closes a popup on Esc without telling it about the key.
let original = null;

async function showName(groupId, renaming) {
    const { title, color } = ctx.groups.find(g => g.id === groupId) ?? await browser.tabGroups.get(groupId);
    if (renaming && original?.groupId !== groupId) original = { groupId, title, color };
    reset('form', renaming ? 'Rename the group' : 'Name the new group');
    const update = props => browser.tabGroups.update(groupId, props).catch(showError);

    showInput('Group name', () => update({ title: input.value }));
    // Anything typed while the popup was loading is the start of the name.
    if (input.value) {
        update({ title: input.value });
    } else {
        input.value = title;
        input.select();
    }

    const pick = picked => update({ color: picked });
    renderSwatches(color, pick);
    onEnter = () => window.close();
    if (renaming) {
        onUndo = () => {
            input.value = original.title;
            input.focus();
            input.select();
            renderSwatches(original.color, pick);
            update({ title: original.title, color: original.color });
        };
    }
    showHint(['Tab', 'colors'], ['Enter', 'done'], renaming ? [formatShortcut('Ctrl+Z', os), 'undo'] : ['Esc', 'close']);
}

function renderSwatches(current, onPick) {
    const box = $('swatches');
    const buttons = COLORS.map(color => {
        const button = el('button', `swatch color-${color}`);
        button.type = 'button';
        button.title = color[0].toUpperCase() + color.slice(1);
        button.dataset.color = color;
        button.setAttribute('role', 'radio');
        button.addEventListener('mousedown', e => e.preventDefault());  // the input box keeps the focus
        button.addEventListener('click', () => pick(color));
        return button;
    });
    box.replaceChildren(...buttons);
    box.hidden = false;
    mark(current);

    function mark(color) {
        current = color;
        $('input-row').className = `color-${color}`;
        for (const button of buttons) {
            const on = button.dataset.color === color;
            button.setAttribute('aria-checked', String(on));
            button.tabIndex = on ? 0 : -1;
        }
    }

    function pick(color) {
        mark(color);
        onPick(color);
    }

    box.onkeydown = e => {
        const step = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 }[e.key];
        if (!step || withModifier(e)) return;
        e.preventDefault();
        e.stopPropagation();
        const next = COLORS[(COLORS.indexOf(current) + step + COLORS.length) % COLORS.length];
        pick(next);
        buttons[COLORS.indexOf(next)].focus();
    };
}

// ─── Messages ─────────────────────────────────────────────────────────────────

function showMessage(text, isError = false) {
    const box = $('message');
    box.textContent = text;
    box.classList.toggle('error', isError);
    box.hidden = false;
}

function showError(error) {
    console.error(error);
    showMessage(error?.message || String(error), true);
}

// ─── List ─────────────────────────────────────────────────────────────────────

// A list has columns, a column has sections, and a section has entries and
// maybe a title.
function renderList(columns, nothing) {
    const list = $('list');
    items = [];
    nodes = [];
    list.replaceChildren(...columns.map(sections => {
        const column = el('div', 'column');
        column.append(...sections.filter(s => s.items.length).map(buildSection));
        return column;
    }));
    list.hidden = !items.length;
    if (items.length) $('message').hidden = true;
    else showMessage(nothing);

    // The input box keeps the focus. For screen readers it is a combo box, and
    // points out the selected entry of the list.
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-expanded', String(!list.hidden));
    input.removeAttribute('aria-activedescendant');
    selected = -1;
    select(items.findIndex(isChoosable));
}

function buildSection({ title, items: entries }) {
    const section = el('div', 'card');
    section.setAttribute('role', 'group');
    if (title) {
        // Not an <h2>: a list has only groups and entries in it.
        const heading = el('div', 'heading');
        heading.id = `section-${items.length}`;
        heading.append(...title);
        section.append(heading);
        section.setAttribute('aria-labelledby', heading.id);
    }
    section.append(...entries.map(buildItem));
    return section;
}

function buildItem(item) {
    const index = items.push(item) - 1;
    const { group } = item;
    const node = el('div', 'item');
    nodes.push(node);
    node.id = `item-${index}`;
    node.setAttribute('role', 'option');
    node.setAttribute('aria-label', [
        item.description ?? item.label,
        group?.collapsed && 'collapsed',
        item.meta,
        formatShortcut(item.shortcut, os),
    ].filter(Boolean).join(', '));
    if (group) {
        const badge = el('span', 'badge', groupNumber(group));
        node.classList.add(`color-${group.color}`);
        node.classList.toggle('collapsed', group.collapsed);
        node.append(badge);
        if (group.collapsed) node.title = 'Collapsed';
    } else {
        const tile = el('span', 'tile');
        if (item.tone) tile.classList.add(`tone-${item.tone}`);
        tile.append(icon(item.icon));
        node.append(tile);
    }
    const label = el('span', item.unnamed ? 'label unnamed' : 'label');
    label.append(...(item.content ?? [item.label]));
    node.append(label);
    if (item.meta) node.append(el('span', 'meta', item.meta));
    if (item.shortcut) node.append(keycaps(item.shortcut));
    if (isChoosable(item)) {
        // The second click of a double click may land in the next view.
        node.addEventListener('click', e => { if (e.detail < 2) choose(index); });
        node.addEventListener('mousemove', () => select(index));
    } else {
        node.classList.add('off');
        node.setAttribute('aria-disabled', 'true');
    }
    return node;
}

function isChoosable(item) {
    return !!item.choose;
}

function select(index) {
    if (index === selected) return;
    nodes[selected]?.classList.remove('selected');
    nodes[selected]?.removeAttribute('aria-selected');
    selected = index;
    const node = nodes[selected];
    if (node) {
        node.classList.add('selected');
        node.setAttribute('aria-selected', 'true');
        node.scrollIntoView({ block: 'nearest' });
        input.setAttribute('aria-activedescendant', node.id);
    }
}

function moveSelection(step) {
    if (!items.some(isChoosable)) return;
    let index = selected;
    do {
        index = (index + step + items.length) % items.length;
    } while (!isChoosable(items[index]));
    select(index);
}

// To the entry that is level with the selected one in the column next to it.
function moveAcross(step) {
    const columns = [...$('list').children];
    const next = columns[columns.findIndex(c => c.contains(nodes[selected])) + step];
    if (!next || selected < 0) return;
    const top = node => node.getBoundingClientRect().top;
    const distance = index => Math.abs(top(nodes[index]) - top(nodes[selected]));
    const there = [...items.keys()].filter(i => isChoosable(items[i]) && next.contains(nodes[i]));
    if (there.length) select(there.reduce((a, b) => (distance(b) < distance(a) ? b : a)));
}

function choose(index) {
    if (items[index]?.choose) run(items[index].choose);
}

// One thing at a time, so that a double click does not count twice.
async function run(action) {
    if (busy) return;
    busy = true;
    try {
        await action();
    } catch (error) {
        showError(error);
    } finally {
        busy = false;
    }
}

// ─── Keys ─────────────────────────────────────────────────────────────────────

// Arrows with Alt, Ctrl or Command are shortcuts, two of the defaults among
// them. Leave those to Firefox, so they work while the popup is open too.
function withModifier(e) {
    return e.altKey || e.ctrlKey || e.metaKey;
}

// By its code, Z is the key that undoes in every keyboard layout.
function isUndo(e) {
    const [held, other] = os === 'mac' ? [e.metaKey, e.ctrlKey] : [e.ctrlKey, e.metaKey];
    return e.keyCode === 90 && held && !other && !e.altKey && !e.shiftKey;
}

function enter() {
    if (!$('list').hidden) choose(selected);
    else onEnter?.();
}

// Whatever is typed belongs in the input box, also when nothing has the focus.
// A click next to the box takes it away. So can Firefox: as the panel opens, it
// moves the page into another <browser>, and a box caught mid-move loses it.
function keepInputFocused() {
    if (document.activeElement === document.body && !$('input-row').hidden) input.focus();
}

function isText(e) {
    return e.key.length === 1 && e.key !== ' ' && !withModifier(e);
}

window.addEventListener('focus', keepInputFocused);

document.addEventListener('keydown', e => {
    // Tab gives the focus to a color, or to a list that is long enough to scroll.
    // Their keys work there, but text still goes to the input box.
    if (isText(e)) input.focus();
    else keepInputFocused();
    if (onUndo && isUndo(e)) {
        e.preventDefault();
        onUndo();
        return;
    }
    if (e.key === 'Enter') {
        e.preventDefault();
        // Held down, it would choose something in the next view as well.
        if (e.repeat) return;
        if (loading) enterWhileLoading = true;
        else enter();
        return;
    }
    if ($('list').hidden || withModifier(e)) return;
    const across = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (e.key === 'ArrowDown') {
        e.preventDefault();
        moveSelection(1);
    } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        moveSelection(-1);
    } else if (across && !input.value) {
        // With something typed, these move the cursor in it.
        e.preventDefault();
        moveAcross(across);
    }
});

const ready = init();

// From the background, for the popup of one window.
browser.runtime.onMessage.addListener(message => {
    if (message.type !== 'new-view' && message.type !== 'close') return undefined;
    return ready.then(async () => {
        if (ctx?.windowId !== message.windowId) return false;
        if (message.type === 'close') window.close();
        else await takeNewView();
        return true;
    });
});
