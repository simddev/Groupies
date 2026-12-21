"""End-to-end tests for Groupies in a headless LibreWolf or Firefox.

    python3 tests/run.py                 every test
    python3 tests/run.py picker options  tests whose names contain a word

Each run starts the browser with a fresh profile and the extension installed
as a temporary add-on. GROUPIES_BROWSER picks the browser binary; by default
it is librewolf, or firefox, from PATH.

Tab strips are written as  A B* G{C D} H~{E} F^  where * is the selected tab,
G{...} a group labelled G, ~ a collapsed group, ^ a pinned tab, {..} an
unnamed group and + a tab the extension opened itself.
"""

import os
import re
import shutil
import sys
import time

from marionette import Browser

HERE = os.path.dirname(os.path.abspath(__file__))
EXT = os.path.join(os.path.dirname(HERE), 'extension')
HELPERS = open(os.path.join(HERE, 'helpers.js')).read()


def find_browser():
    path = os.environ.get('GROUPIES_BROWSER')
    if path:
        return path
    for name in ('librewolf', 'firefox'):
        path = shutil.which(name)
        if path:
            return path
    sys.exit('No librewolf or firefox on PATH. Set GROUPIES_BROWSER to the browser binary.')


BINARY = find_browser()


def parse(spec):
    items = []
    for m in re.finditer(r'(\w*)(~?)\{([^}]*)\}|(\S+)', spec):
        if m.group(4):
            items.append(tab_item(m.group(4)))
        else:
            items.append({'group': m.group(1), 'collapsed': bool(m.group(2)),
                          'tabs': [tab_item(t) for t in m.group(3).split()]})
    return items


def tab_item(token):
    return {'tab': token.rstrip('*^'), 'selected': '*' in token, 'pinned': '^' in token}


class Session:
    def __init__(self, browser):
        self.b = browser

    def js(self, body, *args):
        return self.b.execute(HELPERS + '\n' + body, list(args))

    def setup(self, spec):
        self.js('await setup(args[0]);', parse(spec))

    def strip(self):
        return self.js('return strip();')

    def expect(self, spec, what=''):
        actual = self.strip()
        if actual != spec:
            raise AssertionError(f'{what}\n  expected: {spec}\n  actual:   {actual}')


TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


# ── Direct actions ──────────────────────────────────────────────────────────

@test
def new_group_keeps_the_tab_in_place(s):
    s.js("await setOption('askName', false);")
    s.setup('A B* C')
    s.js("command('new-group'); await until(() => gBrowser.tabGroups.length === 1, 'a group');")
    s.expect('A {B*} C')


@test
def new_group_takes_all_selected_tabs(s):
    s.setup('A B* C D')
    s.js("gBrowser.addToMultiSelectedTabs(tab('C')); command('new-group');"
         "await until(() => gBrowser.tabGroups.length === 1, 'a group');")
    s.expect('A {B* C} D')


@test
def new_group_from_a_grouped_tab_moves_it_out(s):
    s.setup('A G{B C*} D')
    s.js("command('new-group'); await until(() => gBrowser.tabGroups.length === 2, 'two groups');")
    s.expect('A G{B} {C*} D')


@test
def new_group_from_a_pinned_tab_unpins_it(s):
    s.setup('A*^ B')
    s.js("command('new-group'); await until(() => gBrowser.tabGroups.length === 1, 'a group');")
    s.expect('{A*} B')


@test
def collapse_the_current_group(s):
    s.setup('A G{B* C} D')
    s.js("command('collapse-group'); await until(() => gBrowser.tabGroups[0].collapsed, 'collapse');")
    s.expect('A G~{B* C} D', 'the active tab stays active inside the collapsed group')


@test
def expand_the_current_group(s):
    s.setup('A G~{B* C} D')
    s.js("command('expand-group'); await until(() => !gBrowser.tabGroups[0].collapsed, 'expand');")
    s.expect('A G{B* C} D')


@test
def ungroup_keeps_tabs_and_order(s):
    s.setup('A G{B C* D} E')
    s.js("command('ungroup'); await until(() => gBrowser.tabGroups.length === 0, 'ungroup');")
    s.expect('A B C* D E')


@test
def close_group_closes_its_tabs(s):
    s.setup('A G{B C*} D')
    s.js("command('close-group'); await until(() => gBrowser.tabGroups.length === 0, 'close');")
    actual = s.strip()
    if actual not in ('A D*', 'A* D'):
        raise AssertionError(f'expected A D with one selected, got {actual}')


@test
def close_group_holding_every_tab_keeps_the_window(s):
    s.setup('G{A* B}')
    s.js("command('close-group'); await until(() => gBrowser.tabGroups.length === 0, 'close');"
         "await sleep(300);")
    alive = s.js('return !win.closed && Services.wm.getEnumerator("navigator:browser").hasMoreElements();')
    if not alive:
        raise AssertionError('the window was closed')
    s.expect('+*')


@test
def closed_group_comes_back_whole_with_undo(s):
    # Real pages: Firefox does not keep blank tabs it closes.
    s.setup('A*')
    s.js("const tabs = ['about:robots', 'about:license'].map(u => gBrowser.addTrustedTab(u));"
         "await sleep(1500);"
         "gBrowser.addTabGroup(tabs, { label: 'Keep', insertBefore: tabs[0] });"
         "gBrowser.selectedTab = tabs[0]; await sleep(300);"
         "command('close-group'); await until(() => !gBrowser.tabGroups.length, 'close');"
         "await sleep(500);"
         "win.document.getElementById('History:UndoCloseTab').doCommand();"
         "await until(() => gBrowser.tabGroups[0]?.label === 'Keep', 'the group to come back');"
         "await until(() => gBrowser.tabGroups[0].tabs.length === 2, 'both tabs');")


@test
def close_group_in_a_private_window(s):
    # Firefox refuses to save a group from a private window, and closing a
    # whole group at once then fails without closing anything.
    result = s.js("""
        const pw = win.OpenBrowserWindow({ private: true });
        await until(() => pw.gBrowser && pw.document.readyState === 'complete', 'private window');
        await sleep(1500);
        const pg = pw.gBrowser;
        const tabs = ['about:robots', 'about:license', 'about:robots'].map(u => pg.addTrustedTab(u));
        await sleep(1200);
        pg.addTabGroup(tabs.slice(1), { label: 'Priv', insertBefore: tabs[1] });
        pg.selectedTab = tabs[1];
        Services.focus.activeWindow = pw;
        await sleep(400);
        command('close-group');
        await until(() => !pg.tabGroups.length, 'the private group to close');
        const left = pg.tabs.length;
        pw.close();
        Services.focus.activeWindow = win;
        await sleep(400);
        return left;
    """)
    if result != 2:
        raise AssertionError(f'expected 2 tabs left in the private window, got {result}')


@test
def remove_from_group_middle_tab_goes_after_the_group(s):
    s.setup('A G{B C* D} E')
    s.js("command('remove-from-group'); await until(() => !tab('C').group, 'ungroup');")
    s.expect('A G{B D} C* E')


@test
def remove_from_group_first_tab_goes_before_the_group(s):
    s.setup('A G{B* C} D')
    s.js("command('remove-from-group'); await until(() => !tab('B').group, 'ungroup');")
    s.expect('A B* G{C} D')


@test
def remove_from_group_outside_a_group_does_nothing(s):
    s.setup('A* G{B}')
    s.js("command('remove-from-group'); await sleep(300);")
    s.expect('A* G{B}')


# ── Pickers ─────────────────────────────────────────────────────────────────

@test
def move_picker_moves_into_the_chosen_group(s):
    s.setup('A* G{B} H{C}')
    s.js("command('move-to-group'); await waitForPopup(); await popupKeys('H', 'Enter');"
         "await until(() => tab('A').group, 'move'); await waitForPopupClosed();")
    s.expect('G{B} H{A* C}')


@test
def move_picker_arrow_keys(s):
    s.setup('A* G{B} H{C}')
    s.js("command('move-to-group'); await waitForPopup(); await popupKeys('ArrowDown', 'Enter');"
         "await until(() => tab('A').group, 'move'); await waitForPopupClosed();")
    s.expect('G{B} H{A* C}')


@test
def shortcut_pressed_in_the_open_popup(s):
    # Keys go to the popup first, as they would with a real keyboard. Alt+
    # Shift+Down is the Expand shortcut there too, not a step down the list.
    s.setup('A* G{B} H~{C}')
    state = s.js("command('move-to-group'); await waitForPopup();"
                 "popupBrowser().focus(); await sleep(200);"
                 "press('ArrowDown', ['Alt', 'Shift']);"
                 "const state = await waitForPopup(s => s.title === 'Expand a group');"
                 "await popupKeys('Escape'); await waitForPopupClosed(); return state;")
    assert state['list'] == ['>H1 tabAlt+Shift+2'], state


@test
def move_picker_moves_a_tab_between_groups(s):
    s.setup('G{A B*} H{C}')
    s.js("command('move-to-group'); await waitForPopup(); await popupKeys('Enter');"
         "await until(() => tab('B').group?.label === 'H', 'move');")
    s.expect('G{A} H{B* C}', 'a tab coming from the left joins at the front')


@test
def move_picker_creates_a_named_group(s):
    s.setup('A* B')
    s.js("command('move-to-group'); await waitForPopup(); await popupKeys('Work', 'Enter');"
         "await until(() => gBrowser.tabGroups.length === 1, 'group');"
         "await until(() => gBrowser.tabGroups[0].label === 'Work', 'title');")
    s.expect('Work{A*} B')


@test
def move_picker_takes_the_tab_out(s):
    s.setup('G{A* B} C')
    # Only entries here: New group, then Take the tab out.
    s.js("command('move-to-group'); await waitForPopup(); await popupKeys('ArrowDown', 'Enter');"
         "await until(() => !tab('A').group, 'ungroup');")
    s.expect('A* G{B} C')


@test
def collapse_picker_when_not_in_a_group(s):
    s.setup('A* G{B} H~{C} I{D}')
    # Expanded groups only: G, I. Pick I.
    s.js("command('collapse-group'); await waitForPopup(); await popupKeys('ArrowDown', 'Enter');"
         "await until(() => gBrowser.tabGroups.find(g => g.label === 'I').collapsed, 'collapse');")
    s.expect('A* G{B} H~{C} I~{D}')


@test
def expand_picker_with_filter(s):
    s.setup('A* G~{B} H~{C}')
    s.js("command('expand-group'); await waitForPopup(); await popupKeys('h', 'Enter');"
         "await until(() => !gBrowser.tabGroups.find(g => g.label === 'H').collapsed, 'expand');")
    s.expect('A* G~{B} H{C}')


@test
def expand_from_an_expanded_group_offers_the_collapsed_ones(s):
    s.setup('G{A*} H~{B}')
    s.js("command('expand-group'); await waitForPopup(); await popupKeys('Enter');"
         "await until(() => !gBrowser.tabGroups.find(g => g.label === 'H').collapsed, 'expand');")
    s.expect('G{A*} H{B}')


@test
def close_picker_when_not_in_a_group(s):
    s.setup('A* G{B} H{C}')
    s.js("command('close-group'); await waitForPopup(); await popupKeys('ArrowDown', 'Enter');"
         "await until(() => gBrowser.tabGroups.length === 1, 'close');")
    s.expect('A* G{B}')


@test
def ungroup_picker_when_not_in_a_group(s):
    s.setup('A* G{B C}')
    s.js("command('ungroup'); await waitForPopup(); await popupKeys('Enter');"
         "await until(() => gBrowser.tabGroups.length === 0, 'ungroup');")
    s.expect('A* B C')


@test
def picker_escape_changes_nothing(s):
    s.setup('A* G{B}')
    s.js("command('close-group'); await waitForPopup(); await popupKeys('Escape'); await waitForPopupClosed();")
    s.expect('A* G{B}')


@test
def typing_before_the_popup_has_loaded(s):
    s.setup('A* G{B} H{C}')
    # Keys go in as soon as the page exists, without waiting for it to render.
    state = s.js("command('move-to-group'); const state = await focusPopupEarly();"
                 "await popupKeys('H', 'Enter');"
                 "await until(() => tab('A').group, 'move');"
                 "return state;")
    s.expect('G{B} H{A* C}')
    print(f"      popup when the keys went in: {state['title']!r}, list {state['list']}")


@test
def typing_a_name_before_the_popup_has_loaded(s):
    s.js("await setOption('askName', true);")
    s.setup('A*')
    s.js("command('new-group'); await focusPopupEarly();"
         "await popupKeys('Fast', 'Enter'); await waitForPopupClosed();"
         "await until(() => gBrowser.tabGroups[0]?.label === 'Fast', 'title');")
    s.expect('Fast{A*}')


@test
def enter_alone_before_the_popup_has_loaded_does_nothing(s):
    # Only meaningful if the Enter lands while the popup is still loading,
    # which is a matter of timing, so try a few times. The page itself says
    # whether it was loading when the key arrived.
    for attempt in range(10):
        s.setup('A* G{B} H{C}')
        log = s.js("command('move-to-group'); await focusPopupEarly();"
                   "const log = await popupKeys('Enter'); await waitForPopup(); await sleep(300); return log;")
        if log and log[0]['loading']:
            s.expect('A* G{B} H{C}', 'a blind Enter must not move the tab')
            s.js("await popupKeys('Escape'); await waitForPopupClosed();")
            print(f'      Enter landed while loading on attempt {attempt + 1}')
            return
        s.js("closePopups(); await sleep(200);")
    print('      never caught the popup while loading; nothing checked')


@test
def popup_input_takes_the_focus_back(s):
    # As the panel opens, Firefox can move the popup's page into another
    # <browser>, and the input box loses the focus if it is mid-move then.
    # The page only finds out when its window gets the focus, with nothing
    # focused in it, and has to give the input box the focus again.
    s.setup('A* G{B} H{C}')
    focus = s.js("command('move-to-group'); await waitForPopup();"
                 "return popupRequest('test:refocus', 'test:refocused');")
    assert focus == {'left': 'body', 'after': 'input'}, focus
    s.js("await popupKeys('H', 'Enter'); await until(() => tab('A').group, 'move');")
    s.expect('G{B} H{A* C}', 'the H went into the input box')


@test
def popup_opens_quickly(s):
    s.setup('A* G{B} H{C}')
    times = s.js("const out = [];"
                 "for (let i = 0; i < 5; i++) {"
                 "  const t0 = Date.now(); command('move-to-group'); await waitForPopup(); out.push(Date.now() - t0);"
                 "  await popupKeys('Escape'); await waitForPopupClosed(); await sleep(200);"
                 "}"
                 "return out;")
    print(f'      from shortcut to a drawn list (ms): {times}')
    if max(times) > 3000:
        raise AssertionError('the popup took more than 3 s to show its list')


@test
def picker_shortcut_while_the_popup_is_open(s):
    # Firefox opens no second popup, so the open one switches over.
    s.setup('A* G{B} H~{C}')
    s.js("command('move-to-group'); await waitForPopup();"
         "command('expand-group');"
         "await waitForPopup(s => s.title === 'Expand a group');"
         "await popupKeys('Enter');"
         "await until(() => !gBrowser.tabGroups.find(g => g.label === 'H').collapsed, 'expand');"
         "await waitForPopupClosed();")
    s.expect('A* G{B} H{C}')


@test
def new_group_shortcut_while_the_menu_is_open(s):
    s.js("await setOption('askName', true);")
    s.setup('A B*')
    s.js("const { ExtensionParent } = ChromeUtils.importESModule('resource://gre/modules/ExtensionParent.sys.mjs');"
         "ExtensionParent.apiManager.global.browserActionFor(ext).triggerAction(win);"
         "await waitForPopup(s => s.title === 'Groupies');"
         "command('new-group');"
         "await waitForPopup(s => s.title === 'Name the new group');"
         "await popupKeys('Later', 'Enter'); await waitForPopupClosed();"
         "await until(() => gBrowser.tabGroups[0]?.label === 'Later', 'title');")
    s.expect('A Later{B*}')


@test
def direct_shortcut_closes_an_open_popup(s):
    # The list in the popup would be out of date.
    s.setup('G{A* B} H{C}')
    s.js("command('move-to-group'); await waitForPopup();"
         "command('collapse-group');"
         "await until(() => gBrowser.tabGroups[0].collapsed, 'collapse');"
         "await waitForPopupClosed();")
    s.expect('G~{A* B} H{C}')


# ── Naming a new group ──────────────────────────────────────────────────────

@test
def new_group_asks_for_a_name(s):
    s.js("await setOption('askName', true);")
    s.setup('A B*')
    s.js("command('new-group'); await waitForPopup(); await popupKeys('Research', 'Enter');"
         "await waitForPopupClosed();")
    s.expect('A Research{B*}')


@test
def new_group_color_from_the_keyboard(s):
    s.setup('A*')
    color = s.js("command('new-group'); await waitForPopup();"
                 "const before = gBrowser.tabGroups[0].color;"
                 "await popupKeys('Tab', 'ArrowRight'); await sleep(200); await popupKeys('Enter');"
                 "await waitForPopupClosed();"
                 "return [before, gBrowser.tabGroups[0].color];")
    order = ['blue', 'purple', 'cyan', 'orange', 'yellow', 'pink', 'green', 'gray', 'red']
    before, after = color
    expected = order[(order.index(before) + 1) % len(order)]
    if after != expected:
        raise AssertionError(f'color went {before} -> {after}, expected {expected}')


# ── Going to a group ────────────────────────────────────────────────────────

@test
def go_to_group_by_number(s):
    s.setup('A G{B C} H{D E*}')
    s.js("command('group-1'); await until(() => tab('B').selected, 'group 1');")
    s.expect('A G{B* C} H{D E}', 'a group not visited yet opens at its first tab')


@test
def go_to_group_returns_to_the_tab_used_last(s):
    s.setup('A G{B C} H{D*}')
    s.js("gBrowser.selectedTab = tab('C'); await sleep(50); gBrowser.selectedTab = tab('D'); await sleep(50);"
         "command('group-1'); await until(() => tab('C').selected, 'the tab used last');")
    s.expect('A G{B C*} H{D}')
    s.js("command('group-1'); await until(() => tab('B').selected, 'the first tab');")
    s.expect('A G{B* C} H{D}', 'pressed again inside the group: its first tab')


@test
def go_to_group_ignores_tabs_opened_in_the_background(s):
    # Firefox stamps a tab's lastAccessed when it opens, looked at or not.
    s.setup('A G{B C} H{D*}')
    s.js("gBrowser.selectedTab = tab('C'); await sleep(50); gBrowser.selectedTab = tab('D'); await sleep(50);"
         "const t = gBrowser.addTrustedTab('about:blank', { skipAnimation: true }); t.setAttribute('test-name', 'E');"
         "gBrowser.tabGroups[0].addTabs([t]); await sleep(250);"
         "command('group-1'); await until(() => tab('C').selected, 'the tab used last');")
    s.expect('A G{B C* E} H{D}')


@test
def go_to_a_collapsed_group_expands_it(s):
    s.setup('A* G~{B C}')
    s.js("command('group-1');"
         "await until(() => tab('B').selected && !gBrowser.tabGroups[0].collapsed, 'expand');")
    s.expect('A G{B* C}')


@test
def go_to_the_last_group(s):
    s.setup('A* G{B} H{C} I{D}')
    s.js("command('last-group'); await until(() => tab('D').selected, 'the last group');")
    s.expect('A G{B} H{C} I{D*}')


@test
def go_to_a_group_that_is_not_there_does_nothing(s):
    s.setup('A* G{B}')
    s.js("command('group-3'); await sleep(400);")
    s.expect('A* G{B}')


@test
def go_to_group_counts_from_the_left(s):
    # F is made last but sits first, so it is group 1.
    s.setup('A B* G{C} H{D}')
    s.js("gBrowser.addTabGroup([tab('A')], { label: 'F', insertBefore: tab('A') }); await sleep(250);"
         "command('group-1'); await until(() => tab('A').selected, 'group 1');")
    s.expect('F{A*} B G{C} H{D}')


@test
def go_picker_shows_each_groups_shortcut(s):
    s.setup('A* G{B} H~{C}')
    state = s.js("command('go-to-group'); return await waitForPopup();")
    assert state['title'] == 'Go to a group', state
    assert state['list'] == ['>G1 tabCtrl+Shift+1', 'H1 tabCtrl+Shift+2'], state
    s.js("await popupKeys('ArrowDown', 'Enter'); await until(() => tab('C').selected, 'go to H');"
         "await waitForPopupClosed();")
    s.expect('A G{B} H{C*}')


@test
def go_picker_numbers_eight_groups_and_the_last(s):
    s.setup('A* ' + ' '.join(f'{g}{{{t}}}' for g, t in zip('PQRSTUVWXY', 'bcdefghijk')))
    state = s.js("command('go-to-group'); const st = await waitForPopup();"
                 "await popupKeys('Escape'); await waitForPopupClosed(); return st;")
    keys = [item.split('1 tab')[1] for item in state['list']]
    assert keys == [f'Ctrl+Shift+{n}' for n in range(1, 9)] + ['', 'Ctrl+Shift+9'], state


@test
def toggle_group_by_number_from_another_tab(s):
    s.setup('G~{A} H~{B} I~{C D} E*')
    s.js("command('toggle-group-2'); await until(() => !gBrowser.tabGroups[1].collapsed, 'expand H');")
    s.expect('G~{A} H{B} I~{C D} E*')
    s.js("command('toggle-group-3'); await until(() => !gBrowser.tabGroups[2].collapsed, 'expand I');"
         "command('toggle-group-2'); await until(() => gBrowser.tabGroups[1].collapsed, 'collapse H');")
    s.expect('G~{A} H~{B} I{C D} E*')
    s.js("command('toggle-last-group'); await until(() => gBrowser.tabGroups[2].collapsed, 'collapse I');")
    s.expect('G~{A} H~{B} I~{C D} E*')


@test
def toggle_the_group_of_the_current_tab(s):
    s.setup('A G{B* C}')
    s.js("command('toggle-group-1'); await until(() => gBrowser.tabGroups[0].collapsed, 'collapse');")
    s.expect('A G~{B* C}', 'the current tab stays current')
    s.js("command('toggle-group-1'); await until(() => !gBrowser.tabGroups[0].collapsed, 'expand');")
    s.expect('A G{B* C}')


@test
def toggle_twice_quickly_ends_where_it_began(s):
    s.setup('A* G~{B} H{C}')
    s.js("gBrowser.selectedBrowser.focus(); await sleep(150);"
         "for (let i = 0; i < 2; i++) { shortcut('Alt+Shift+1'); shortcut('Alt+Shift+2'); }"
         "await sleep(600);")
    s.expect('A* G~{B} H{C}')


@test
def toggle_a_group_that_is_not_there_does_nothing(s):
    s.setup('A* G{B}')
    s.js("command('toggle-group-3'); await sleep(400);")
    s.expect('A* G{B}')


@test
def expand_picker_shows_the_toggle_shortcuts(s):
    # H is second in the window, though first in the list.
    s.setup('A* G{B} H~{C}')
    state = s.js("command('expand-group'); return await waitForPopup();")
    assert state['list'] == ['>H1 tabAlt+Shift+2'], state
    s.js("closePopups();")


# ── Real key presses ────────────────────────────────────────────────────────

NINE_GROUPS = list(zip('PQRSTUVWX', 'BCDEFGHIJ'))


def nine_groups(selected):
    mark = lambda t: t + ('*' if t == selected else '')
    return ' '.join([mark('A')] + [f'{g}{{{mark(t)}}}' for g, t in NINE_GROUPS])


@test
def every_default_shortcut_arrives(s):
    # On Windows and Linux, Alt with a letter that is a menu's access key
    # opens that menu, even with Shift held, and the shortcut never arrives:
    # Alt+Shift+E opens the Edit menu.
    s.js("await setOption('askName', false);")
    cases = [
        ('Alt+Shift+N', 'A B*', 'gBrowser.tabGroups.length === 1', 'A {B*}'),
        ('Alt+Shift+M', 'A* G{B}', 'popupOpen()', 'A* G{B}'),
        ('Alt+Shift+R', 'G{A* B}', '!tab("A").group', 'A* G{B}'),
        ('Alt+Shift+Up', 'G{A* B}', 'gBrowser.tabGroups[0].collapsed', 'G~{A* B}'),
        ('Alt+Shift+Down', 'G~{A* B}', '!gBrowser.tabGroups[0].collapsed', 'G{A* B}'),
        ('Alt+Shift+U', 'G{A* B} C', '!gBrowser.tabGroups.length', 'A* B C'),
        ('Alt+Shift+W', 'G{A* B} C', '!gBrowser.tabGroups.length', 'C*'),
        ('Alt+Shift+0', 'A* G{B}', 'popupOpen()', 'A* G{B}'),
        ('Alt+Shift+G', 'A* G{B}', 'popupOpen()', 'A* G{B}'),
    ]
    # On Linux, Firefox's own Alt+1 to Alt+9 switch tabs; with Shift held,
    # the digit keys must still reach Groupies.
    for n in range(1, 10):
        target = NINE_GROUPS[n - 1][1]
        cases.append((f'Ctrl+Shift+{n}', nine_groups('A'), f'tab("{target}").selected', nine_groups(target)))
        cases.append((f'Alt+Shift+{n}', nine_groups('A'), f'gBrowser.tabGroups[{n - 1}].collapsed',
                      nine_groups('A').replace(f'{{{target}}}', f'~{{{target}}}')))
    defaults = s.js("return Object.fromEntries((await ext.shortcuts.allCommands())"
                    ".map(c => [c.name, c.shortcut]));")
    assert sorted(k for k, *_ in cases) == sorted(v for v in defaults.values() if v), defaults
    for keys, spec, check, after in cases:
        s.setup(spec)
        menus = s.js("gBrowser.selectedBrowser.focus(); await sleep(150); shortcut(args[0]);"
                     f"try {{ await until(() => {check}, args[0]); }} catch (e) {{}}"
                     "const menus = openMenus(); closePopups(); await sleep(200); return menus;", keys)
        s.expect(after, f'{keys} (open menus: {menus})')


# ── Menu ────────────────────────────────────────────────────────────────────

@test
def toolbar_menu_runs_a_command(s):
    s.setup('A G{B*}')
    # Menu order: new, move, remove, collapse, ... Third entry takes the tab out.
    s.js("const { ExtensionParent } = ChromeUtils.importESModule('resource://gre/modules/ExtensionParent.sys.mjs');"
         "ExtensionParent.apiManager.global.browserActionFor(ext).triggerAction(win);"
         "await waitForPopup(); await popupKeys('ArrowDown', 'ArrowDown', 'Enter');"
         "await until(() => !tab('B').group, 'ungroup');")
    s.expect('A B*')


@test
def toolbar_menu_opens_a_picker(s):
    s.setup('A* G~{B}')
    # Fifth entry: expand; A is not in a group, so the picker opens in place.
    s.js("const { ExtensionParent } = ChromeUtils.importESModule('resource://gre/modules/ExtensionParent.sys.mjs');"
         "ExtensionParent.apiManager.global.browserActionFor(ext).triggerAction(win);"
         "await waitForPopup(); await popupKeys('ArrowDown', 'ArrowDown', 'ArrowDown', 'ArrowDown', 'Enter');"
         "await waitForPopup(s => s.title === 'Expand a group'); await popupKeys('Enter');"
         "await until(() => !gBrowser.tabGroups[0].collapsed, 'expand');")
    s.expect('A* G{B}')


@test
def toolbar_menu_goes_to_a_group(s):
    s.setup('A* G{B} H{C}')
    state = s.js("const { ExtensionParent } = ChromeUtils.importESModule('resource://gre/modules/ExtensionParent.sys.mjs');"
                 "ExtensionParent.apiManager.global.browserActionFor(ext).triggerAction(win);"
                 "return await waitForPopup();")
    labels = [re.sub(r'Alt\+Shift\+\w+$', '', item.lstrip('>')) for item in state['list']]
    labels = [label for label in labels if label]  # the separator
    assert len(labels) == 9 and labels[-2:] == ['Go to a group', 'Settings'], labels
    s.js("await popupKeys(...Array(7).fill('ArrowDown'), 'Enter');"
         "await waitForPopup(s => s.title === 'Go to a group'); await popupKeys('ArrowDown', 'Enter');"
         "await until(() => tab('C').selected, 'go to H'); await waitForPopupClosed();")
    s.expect('A G{B} H{C*}')


@test
def menu_shortcut_opens_the_settings_with_the_keyboard(s):
    s.setup('A*')
    s.js("gBrowser.selectedBrowser.focus(); await sleep(150); shortcut('Alt+Shift+G');"
         "await waitForPopup(s => s.title === 'Groupies'); await popupKeys('ArrowUp', 'Enter');"
         "await until(() => gBrowser.selectedBrowser.currentURI.spec.endsWith('/options.html'), 'the settings');"
         "await waitForPopupClosed();")


# ── Options page ────────────────────────────────────────────────────────────

COLLAPSE_ROW = 3  # order on the page: new, move, remove, collapse, ...


@test
def options_records_and_verifies_a_shortcut(s):
    s.setup('A G{B* C}')
    s.js("await openOptions();")
    s.js(f"await optClick('.shortcut', {COLLAPSE_ROW});"
         "await optWait('Collapse', r => r.recording, 'recording');"
         "shortcut('Ctrl+Alt+K');"
         "await optWait('Collapse', r => r.status.startsWith('Saved'), 'saved');")
    got = s.js("return currentShortcut('collapse-group');")
    if got != 'Ctrl+Alt+K':
        raise AssertionError(f'shortcut is {got!r}')
    # The test press is reported, not acted on: the group must stay expanded.
    s.js("shortcut('Ctrl+Alt+K'); await optWait('Collapse', r => r.status === 'Works.', 'Works.');"
         "await sleep(300);"
         "if (gBrowser.tabGroups[0].collapsed) throw new Error('the test press ran the command');")
    # From then on it is a normal shortcut again.
    s.js("gBrowser.selectedTab = tab('C'); gBrowser.selectedBrowser.focus(); await sleep(200);"
         "shortcut('Ctrl+Alt+K'); await until(() => gBrowser.tabGroups[0].collapsed, 'collapse by the new key');")


@test
def options_rejects_bad_combinations(s):
    s.js("await openOptions();")
    row = s.js(f"await optClick('.shortcut', {COLLAPSE_ROW});"
               "await optWait('Collapse', r => r.recording, 'recording');"
               "press('k');"
               "return await optWait('Collapse', r => r.kind === 'error', 'an error');")
    assert row['status'] == 'Include Ctrl or Alt.', row
    row = s.js("press('K', ['Shift']); await sleep(200); return await optRow('Collapse');")
    assert row['status'] == 'Include Ctrl or Alt.', row
    row = s.js("press('k', ['Control', 'Alt', 'Shift']); await sleep(200); return await optRow('Collapse');")
    assert row['status'] == 'Use at most two modifier keys.', row
    row = s.js("shortcut('Alt+Shift+N'); await sleep(200); return await optRow('Collapse');")
    assert 'already used for' in row['status'], row
    assert row['recording'], 'still recording after errors'
    row = s.js("press('Escape'); await sleep(200); return await optRow('Collapse');")
    assert not row['recording'] and row['status'] == '', row


@test
def options_backspace_removes_and_reset_restores(s):
    s.js("await openOptions();")
    s.js(f"await optClick('.shortcut', {COLLAPSE_ROW});"
         "await optWait('Collapse', r => r.recording, 'recording');"
         "press('Backspace');"
         "await optWait('Collapse', r => r.shortcut === 'Not set', 'Not set');")
    assert s.js("return currentShortcut('collapse-group');") == ''
    row = s.js(f"await optClick('.reset', {COLLAPSE_ROW});"
               "return await optWait('Collapse', r => r.shortcut === 'Alt+Shift+Up', 'the default');")
    assert not row['reset'], 'Reset still offered for the default'
    assert s.js("return currentShortcut('collapse-group');") == 'Alt+Shift+Up'


@test
def options_warns_about_a_shortcut_firefox_keeps(s):
    # Ctrl+Shift+B shows or hides the bookmarks toolbar; Firefox's own key wins.
    s.js("await openOptions();")
    row = s.js(f"await optClick('.shortcut', {COLLAPSE_ROW});"
               "await optWait('Collapse', r => r.recording, 'recording');"
               "shortcut('Ctrl+Shift+B');"
               "await optWait('Collapse', r => r.status.startsWith('Saved'), 'saved');"
               "shortcut('Ctrl+Shift+B');"
               "return await optWait('Collapse', r => r.status.startsWith('Nothing arrived'), 'the warning');")
    assert row['kind'] == 'error', row
    s.js("await ext.shortcuts.resetCommand('collapse-group');")


@test
def options_test_press_only_counts_on_the_settings_page(s):
    # While the page waits for the test press, the shortcut still works in
    # every other tab.
    s.setup('A G{B* C}')
    s.js("await openOptions();"
         f"await optClick('.shortcut', {COLLAPSE_ROW});"
         "await optWait('Collapse', r => r.recording, 'recording');"
         "shortcut('Ctrl+Alt+K');"
         "await optWait('Collapse', r => r.status.startsWith('Saved'), 'saved');"
         "gBrowser.selectedTab = tab('B'); gBrowser.selectedBrowser.focus(); await sleep(200);"
         "shortcut('Ctrl+Alt+K');"
         "await until(() => gBrowser.tabGroups[0].collapsed, 'collapse in another tab');")
    s.js("await ext.shortcuts.resetCommand('collapse-group');")


@test
def options_test_press_ends_with_the_page(s):
    # Reloaded or closed, the page no longer waits for its test press, and
    # the next press does its job even in the same tab.
    s.setup('A*')
    s.js("const page = await openOptions();"
         "gBrowser.addTabGroup([page], { label: 'S' }); await sleep(300);"
         f"await optClick('.shortcut', {COLLAPSE_ROW});"
         "await optWait('Collapse', r => r.recording, 'recording');"
         "shortcut('Ctrl+Alt+K');"
         "await optWait('Collapse', r => r.status.startsWith('Saved'), 'saved');"
         "page.linkedBrowser.reload(); await sleep(800);"
         "for (let i = 0; ; i++) {"
         "  try { if ((await optState()).rows.length === (await ext.shortcuts.allCommands()).length) break; } catch (e) {}"
         "  if (i > 50) throw new Error('the page did not load again');"
         "  await sleep(100);"
         "}"
         "page.linkedBrowser.focus(); await sleep(200);"
         "shortcut('Ctrl+Alt+K');"
         "await until(() => gBrowser.tabGroups[0].collapsed, 'collapse on the reloaded page');")
    s.js("await ext.shortcuts.resetCommand('collapse-group');")


@test
def options_lists_the_group_shortcuts_in_their_own_box(s):
    s.js("await openOptions();")
    rows = s.js("return (await optState()).rows;")
    going = [(r['label'], r['shortcut']) for r in rows if r['box'] == 'group-shortcuts']
    assert going == [('Go to a group', 'Alt+Shift+0')] + [
        (f'Go to group {n}', f'Ctrl+Shift+{n}') for n in range(1, 9)] + [
        ('Go to the last group', 'Ctrl+Shift+9')], going
    toggles = [(r['label'], r['shortcut']) for r in rows if r['box'] == 'toggle-shortcuts']
    assert toggles == [(f'Collapse or expand group {n}', f'Alt+Shift+{n}') for n in range(1, 9)] + [
        ('Collapse or expand the last group', 'Alt+Shift+9')], toggles
    assert not any(r['reset'] for r in rows), 'Reset offered for a default'
    others = [r['label'] for r in rows if r['box'] == 'shortcuts']
    assert len(others) == 8 and others[-1] == 'Open the Groupies menu', others


@test
def options_ask_name_setting(s):
    s.js("await setOption('askName', true); await openOptions();")
    state = s.js("return await optState();")
    assert state['askName'] is True, state
    s.js("await optClick('#askName', 0); await sleep(300);")
    stored = s.js("return getOption('askName');")
    assert stored is False, stored
    s.setup('A*')
    s.js("command('new-group'); await until(() => gBrowser.tabGroups.length === 1, 'a group'); await sleep(800);")
    assert not s.js("return popupOpen();"), 'popup opened although asking for a name is off'
    # And back on: the setting reaches the background right away.
    s.js("await openOptions(); await optClick('#askName', 0); await sleep(300);")
    assert s.js("return getOption('askName');") is True
    s.setup('A*')
    s.js("command('new-group'); await waitForPopup(); await popupKeys('Escape'); await waitForPopupClosed();")


def main(selected=None):
    b = Browser(BINARY)
    results = []
    try:
        b.context('chrome')
        b.install_addon(EXT)
        time.sleep(1.5)
        s = Session(b)
        for fn in TESTS:
            if selected and not any(k in fn.__name__ for k in selected):
                continue
            try:
                fn(s)
                results.append((fn.__name__, None))
                print(f'PASS  {fn.__name__}')
            except Exception as e:
                results.append((fn.__name__, e))
                print(f'FAIL  {fn.__name__}\n      {str(e).strip()[:1500]}')
            sys.stdout.flush()
    finally:
        b.quit()
    failed = [n for n, e in results if e]
    print(f'\n{len(results) - len(failed)} passed, {len(failed)} failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
