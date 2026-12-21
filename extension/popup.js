'use strict';

// Firefox's order, as in its own group editor.
const COLORS = ['blue', 'purple', 'cyan', 'orange', 'yellow', 'pink', 'green', 'grey', 'red'];

const PICKERS = {
    move:     { title: 'Move to group',                   empty: '' },
    collapse: { title: 'Collapse a group',                empty: 'There are no expanded groups in this window.' },
    expand:   { title: 'Expand a group',                  empty: 'There are no collapsed groups in this window.' },
    ungroup:  { title: 'Close a group but keep its tabs', empty: 'There are no groups in this window.' },
    close:    { title: 'Close a group and its tabs',      empty: 'There are no groups in this window.' },
    go:       { title: 'Go to a group',                   empty: 'There are no groups in this window.' },
};

// The shortcuts for a group by its place. The menu leaves them out; the lists
// that do the same show each next to its group.
const NUMBERED = /^(toggle-)?(group-[1-8]|last-group)$/;
const NUMBER_PREFIX = { go: '', collapse: 'toggle-', expand: 'toggle-' };

const $ = id => document.getElementById(id);
const input = $('input');

let ctx = null;      // what the background reported about this window
let items = [];      // entries of the visible list
let selected = -1;   // index into items
let onEnter = null;  // what Enter does when there is no list
let busy = false;

// The popup is on screen a moment before the background has said what it is
// for. Keys typed in that moment land in the (still invisible) input box and
// are used once the view is known. An Enter is remembered too, and replayed
// if something was typed before it.
let loading = true;
let enterWhileLoading = false;

function send(message) {
    return browser.runtime.sendMessage(message);
}

function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
}

// ─── Views ────────────────────────────────────────────────────────────────────

async function init() {
    input.focus();
    try {
        const win = await browser.windows.getCurrent();
        ctx = await send({ type: 'popup-opened', windowId: win.id });
        await show();
    } catch (error) {
        showError(error);
    }
    loading = false;
    document.body.classList.remove('loading');
    // Only after typing: an Enter on its own would pick whatever happened to
    // be first in a list the user has not seen yet. Never in the menu.
    if (enterWhileLoading && input.value.trim() && ctx?.view.mode !== 'menu') enter();
}

async function load(view) {
    ctx = await send({ type: 'context', windowId: ctx.windowId, view });
    await show();
}

// A shortcut pressed while this popup is open: Firefox opens no second popup,
// so this one shows what the shortcut asked for.
async function takeNewView(windowId) {
    if (ctx?.windowId !== windowId) return;
    try {
        const next = await send({ type: 'take-view', windowId });
        if (!next) return;
        ctx = next;
        input.value = '';
        await show();
    } catch (error) {
        showError(error);
    }
}

function show() {
    const { mode } = ctx.view;
    if (mode === 'menu') return showMenu();
    if (mode === 'name') return showName(ctx.view.groupId);
    return showPicker(mode);
}

// Clears the view, except for the input box: each view decides about that
// itself, because hiding it would drop whatever is being typed into it.
function reset(title) {
    $('title').textContent = title;
    for (const id of ['list', 'swatches', 'message']) {
        $(id).hidden = true;
    }
    $('list').replaceChildren();
    $('hint').textContent = '';
    input.oninput = null;
    items = [];
    selected = -1;
    onEnter = null;
}

function showInput(placeholder, onInput) {
    input.placeholder = placeholder;
    input.oninput = onInput;
    $('input-row').hidden = false;
    input.focus();
}

async function showMenu() {
    const [commands, os] = await Promise.all([browser.commands.getAll(), platform]);
    reset('Groupies');
    $('input-row').hidden = true;
    input.value = '';
    items = commands
        .filter(c => !c.name.startsWith('_') && !NUMBERED.test(c.name))
        .map(c => ({
            label: c.description,
            shortcut: formatShortcut(c.shortcut, os),
            choose: () => chooseCommand(c.name),
        }));
    items.push({ separator: true }, { label: 'Settings', choose: openSettings });
    renderList();
    $('hint').textContent = 'Arrows to choose, Enter to run';
}

async function openSettings() {
    await browser.runtime.openOptionsPage();
    window.close();
}

async function chooseCommand(command) {
    const result = await send({ type: 'command', command, windowId: ctx.windowId });
    if (result.done) {
        window.close();
        return;
    }
    await load(result.view);
}

async function showPicker(mode) {
    const numbers = mode in NUMBER_PREFIX ? await groupNumbers(NUMBER_PREFIX[mode]) : null;
    const picker = PICKERS[mode];
    const count = ctx.selectedCount;
    reset(mode === 'move' && count > 1 ? `Move ${count} tabs to group` : picker.title);

    const groups = candidates(mode);
    if (!groups.length && mode !== 'move') {
        $('input-row').hidden = true;
        input.value = '';
        showMessage(picker.empty);
        $('hint').textContent = 'Esc to close';
        return;
    }

    showInput(mode === 'move' ? 'Filter, or name a new group' : 'Filter groups',
        () => fillPicker(mode, groups, input.value, numbers));
    fillPicker(mode, groups, input.value, numbers);
    $('hint').textContent = 'Type to filter, Enter to choose';
}

function candidates(mode) {
    const { groups, groupId } = ctx;
    switch (mode) {
        case 'collapse': return groups.filter(g => !g.collapsed);
        case 'expand':   return groups.filter(g => g.collapsed);
        case 'move':     return groups.filter(g => g.id !== groupId);
        default:         return groups;
    }
}

// Group id -> its shortcut among those with the prefix: groups 1 to 8 by their number,
// the last one by its own when it has no number.
async function groupNumbers(prefix) {
    const [commands, os] = await Promise.all([browser.commands.getAll(), platform]);
    const keys = name => formatShortcut(commands.find(c => c.name === prefix + name)?.shortcut, os);
    const last = ctx.groups.length - 1;
    return new Map(ctx.groups.map((g, i) => [g.id,
        (i < 8 && keys(`group-${i + 1}`)) || (i === last && keys('last-group')) || '']));
}

function fillPicker(mode, groups, text, numbers) {
    const name = text.trim();
    const query = name.toLowerCase();
    items = groups
        .filter(g => groupLabel(g).toLowerCase().includes(query))
        .map(g => ({ ...groupItem(mode, g), shortcut: numbers?.get(g.id) }));

    if (mode === 'move') {
        if (items.length) items.push({ separator: true });
        items.push({
            glyph: '+',
            label: name ? `New group "${name}"` : 'New group',
            choose: () => newGroup(name),
        });
        if (ctx.groupedCount > 0) {
            items.push({
                glyph: '−',
                label: ctx.selectedCount > 1 ? 'Take the tabs out of their groups' : 'Take the tab out of its group',
                choose: () => act({ action: 'remove', windowId: ctx.windowId }),
            });
        }
    } else if (!items.length) {
        items.push({ note: 'No group matches' });
    }
    renderList();
}

function groupLabel(group) {
    return group.title || 'Unnamed group';
}

function groupItem(mode, group) {
    const step = mode === 'move'
        ? { action: 'move', windowId: ctx.windowId, groupId: group.id }
        : { action: mode, groupId: group.id };
    return {
        color: group.color,
        collapsed: group.collapsed,
        label: groupLabel(group),
        unnamed: !group.title,
        meta: group.tabCount === 1 ? '1 tab' : `${group.tabCount} tabs`,
        choose: () => act(step),
    };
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
    if (title || !ctx.askName) {
        window.close();
        return;
    }
    input.value = '';
    await load({ mode: 'name', groupId });
}

async function showName(groupId) {
    const group = await browser.tabGroups.get(groupId);
    reset('Name the new group');
    const update = props => browser.tabGroups.update(groupId, props).catch(showError);

    // Anything typed while the popup was loading is the start of the name.
    if (input.value) update({ title: input.value });
    else input.value = group.title;

    showInput('Group name', () => update({ title: input.value }));
    renderSwatches(group.color, color => update({ color }));
    onEnter = () => window.close();
    $('hint').textContent = 'Tab for colors, Enter when done';
}

function renderSwatches(current, onPick) {
    const box = $('swatches');
    const buttons = COLORS.map(color => {
        const button = el('button', `swatch color-${color}`);
        button.type = 'button';
        button.title = color[0].toUpperCase() + color.slice(1);
        button.dataset.color = color;
        button.setAttribute('role', 'radio');
        button.addEventListener('click', () => pick(color));
        return button;
    });
    box.replaceChildren(...buttons);
    box.hidden = false;
    mark(current);

    function mark(color) {
        current = color;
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

function renderList() {
    const list = $('list');
    list.replaceChildren(...items.map((item, index) => {
        if (item.separator) return el('li', 'separator');
        if (item.note) return el('li', 'item note', item.note);
        return buildItem(item, index);
    }));
    list.hidden = false;
    selected = -1;
    select(items.findIndex(isChoosable));
}

function buildItem(item, index) {
    const li = el('li', 'item');
    li.setAttribute('role', 'option');
    if (item.color) {
        li.classList.add(`color-${item.color}`);
        li.classList.toggle('collapsed', !!item.collapsed);
        li.append(el('span', 'dot'));
        if (item.collapsed) li.title = 'Collapsed';
    } else if (item.glyph) {
        li.append(el('span', 'glyph', item.glyph));
    }
    li.append(el('span', item.unnamed ? 'label unnamed' : 'label', item.label));
    if (item.meta) li.append(el('span', 'meta', item.meta));
    if (item.shortcut) li.append(el('kbd', '', item.shortcut));
    li.addEventListener('click', () => choose(index));
    li.addEventListener('mousemove', () => select(index));
    return li;
}

function isChoosable(item) {
    return !!item.choose;
}

function select(index) {
    if (index === selected) return;
    const nodes = $('list').children;
    nodes[selected]?.classList.remove('selected');
    selected = index;
    const node = nodes[selected];
    if (node) {
        node.classList.add('selected');
        node.scrollIntoView({ block: 'nearest' });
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

async function choose(index) {
    const item = items[index];
    if (!item?.choose || busy) return;
    busy = true;
    try {
        await item.choose();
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

function enter() {
    if (!$('list').hidden) choose(selected);
    else onEnter?.();
}

document.addEventListener('keydown', e => {
    if (e.key === 'Escape') {
        e.preventDefault();
        window.close();
        return;
    }
    if (e.key === 'Enter') {
        e.preventDefault();
        if (loading) enterWhileLoading = true;
        else enter();
        return;
    }
    if ($('list').hidden || withModifier(e)) return;
    if (e.key === 'ArrowDown') {
        e.preventDefault();
        moveSelection(1);
    } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        moveSelection(-1);
    }
});

// As the panel opens, Firefox can move the page into another <browser>, and
// the input box loses the focus if it happens to be mid-move. It only shows
// once the popup window itself gets the focus, with nothing focused in it.
window.addEventListener('focus', () => {
    if (document.activeElement === document.body && !$('input-row').hidden) input.focus();
});

const ready = init();

browser.runtime.onMessage.addListener(message => {
    if (message.type === 'new-view') ready.then(() => takeNewView(message.windowId));
});
