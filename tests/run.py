"""End-to-end tests for Groupies in a headless LibreWolf or Firefox.

    python3 tests/run.py                 every test
    python3 tests/run.py -j 4            every test, split over four browsers
    python3 tests/run.py picker options  tests whose names contain a word

Each run starts the browser with a fresh profile and the extension installed
as a temporary add-on. GROUPIES_BROWSER picks the browser binary; by default
it is librewolf or firefox from PATH, or Firefox where Windows and macOS have it.

Tab strips are written as  A B* G{C D} H~{E} F^  where * is the selected tab,
G{...} a group labelled G, ~ a collapsed group, ^ a pinned tab, {..} an
unnamed group and + a tab the extension opened itself.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import time

from marionette import Browser

HERE = os.path.dirname(os.path.abspath(__file__))
EXT = os.path.join(os.path.dirname(HERE), 'extension')
HELPERS = open(os.path.join(HERE, 'helpers.js'), encoding='utf-8').read()
MAC = sys.platform == 'darwin'


def find_browser():
    path = os.environ.get('GROUPIES_BROWSER')
    if path:
        return path
    for name in ('librewolf', 'firefox', '/Applications/Firefox.app/Contents/MacOS/firefox',
                 r'C:\Program Files\Mozilla Firefox\firefox.exe'):
        path = shutil.which(name)
        if path:
            return path
    sys.exit('No librewolf or firefox found. Set GROUPIES_BROWSER to the browser binary.')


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
        # A slow computer gets a while to get there.
        actual = self.js('await until(() => strip() === args[0], args[0]).catch(() => {}); return strip();', spec)
        if actual != spec:
            raise AssertionError(f'{what}\n  expected: {spec}\n  actual:   {actual}')


TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def test_menu_letters(fn):
    """A test about the letters that open menus. macOS has none."""
    return fn if MAC else test(fn)


# ── Direct actions ──────────────────────────────────────────────────────────

@test
def new_group_keeps_the_tab_in_place(s):
    s.js("await setOption('askName', false);")
    s.setup('A B* C')
    s.js("command('new-group'); await until(() => gBrowser.tabGroups.length === 1, 'a group');")
    s.expect('A {B*} C')


@test
def new_group_takes_all_selected_tabs(s):
    s.js("await setOption('askName', false);")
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
def close_group_held_down_closes_one_group(s):
    s.setup('A G{B* C} H{D E} I{F} J')
    s.js("await focusPage(); await hold('Alt+Shift+W');"
         "await until(() => gBrowser.tabGroups.length < 3, 'the group to close'); await focusPage(); await sleep(1200);")
    s.expect('A H{D* E} I{F} J')
    # Pressed again later, it counts again.
    s.js("shortcut('Alt+Shift+W'); await until(() => gBrowser.tabGroups.length < 2, 'the next group to close');")
    s.expect('A I{F*} J')


@test
def close_group_held_down_while_the_next_page_loads_closes_one_group(s):
    # Its page gets the keys first, and can hold the repeats back for a while.
    s.setup('A G{B* C} H{D E} I{F} J')
    s.js("command('close-group'); await until(() => gBrowser.tabGroups.length < 3, 'the group to close'); await sleep(1200);"
         "for (let i = 0; i < 3; i++) command('close-group'); await sleep(500);")
    s.expect('A H{D* E} I{F} J')


@test
def close_group_again_and_open_a_list(s):
    # The second press waits to see whether the key is held down, but not when
    # another shortcut follows. Run after that, it would close the list.
    s.setup('A G{B* C} H{D E} I{F} J')
    title = s.js("command('close-group'); await until(() => gBrowser.tabGroups.length < 3, 'the group to close'); await sleep(1200);"
                 "command('close-group'); command('go-to-group');"
                 "const { title } = await waitForPopup(); await sleep(300); return popupOpen() && title;")
    assert title == 'Go to a group', title
    s.expect('A I{F*} J')
    s.js("await popupKeys('Escape'); await waitForPopupClosed();")


@test
def shortcut_held_down_does_not_go_on_to_a_list(s):
    # Once the current group is done, the shortcut would ask for another one.
    for keys, strip in (('Alt+Shift+Up', 'A G~{B*} H{C}'), ('Alt+Shift+K', 'A B* H{C}')):
        s.setup('A G{B*} H{C}')
        opened = s.js("await focusPage(); await hold(args[0]); return popupOpen();", keys)
        s.expect(strip, keys)
        assert not opened, keys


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
        return inNewWindow({ private: true }, async pw => {
          await sleep(1200);
          const pg = pw.gBrowser;
          const tabs = ['about:robots', 'about:license', 'about:robots'].map(u => pg.addTrustedTab(u));
          await sleep(1200);
          pg.addTabGroup(tabs.slice(1), { label: 'Priv', insertBefore: tabs[1] });
          pg.selectedTab = tabs[1];
          await sleep(400);
          command('close-group');
          await until(() => !pg.tabGroups.length, 'the private group to close');
          return pg.tabs.length;
        });
    """)
    if result != 2:
        raise AssertionError(f'expected 2 tabs left in the private window, got {result}')


@test
def close_group_asks_a_page_only_once(s):
    # The id of a group's only tab is listed many times, see the background.
    s.setup('A*')
    asked, left = s.js("""
        const t = gBrowser.addTrustedTab(ASKS);
        await until(() => t.linkedBrowser.hasBeforeUnload, 'the page that asks');
        gBrowser.addTabGroup([t], { label: 'G', insertBefore: t });
        gBrowser.selectedTab = t; await sleep(300);
        const asked = await answerPages(win, 'leave', () => command('close-group'));
        const left = strip();
        dropTabs(win, [t]);
        return [asked, left];
    """)
    assert (asked, left) == (1, 'A*'), (asked, left)


@test
def close_group_in_a_private_window_stops_at_a_page_that_stays(s):
    left = s.js("""
        return await inNewWindow({ private: true }, async pw => {
          const pg = pw.gBrowser;
          const tabs = [ASKS, 'about:robots', 'about:license'].map(u => pg.addTrustedTab(u));
          await until(() => tabs[0].linkedBrowser.hasBeforeUnload, 'the page that asks');
          pg.addTabGroup(tabs, { label: 'P', insertBefore: tabs[0] });
          pg.selectedTab = tabs[1]; await sleep(300);
          await answerPages(pw, 'stay', () => command('close-group'));
          const left = tabs.filter(t => t.parentNode && !t.closing).map(t => tabs.indexOf(t));
          dropTabs(pw, tabs);
          return left;
        });
    """)
    assert left == [0, 2], f'tabs left in the group: {left}'


@test
def close_group_holding_every_tab_when_a_page_stays(s):
    # Nothing closes, so the new tab that kept the window open goes again.
    s.setup('A*')
    after = s.js("""
        const tabs = [ASKS, 'about:robots'].map(u => gBrowser.addTrustedTab(u));
        await until(() => tabs[0].linkedBrowser.hasBeforeUnload, 'the page that asks');
        gBrowser.selectedTab = tabs[0];
        gBrowser.removeTab(tab('A'));
        gBrowser.addTabGroup(tabs, { label: 'G', insertBefore: tabs[0] }); await sleep(300);
        await answerPages(win, 'stay', () => command('close-group'));
        const after = strip();
        gBrowser.addTrustedTab('about:blank');
        dropTabs(win, tabs);
        return after;
    """)
    assert after in ('G{+* +}', 'G{+ +*}'), after


@test
def closed_one_tab_group_comes_back_as_a_group(s):
    s.setup('A*')
    s.js("const t = gBrowser.addTrustedTab('about:robots'); await sleep(1200);"
         "gBrowser.addTabGroup([t], { label: 'Solo', insertBefore: t });"
         "gBrowser.selectedTab = t; await sleep(300);"
         "command('close-group'); await until(() => !gBrowser.tabGroups.length, 'close'); await sleep(500);")
    s.expect('A*')
    s.js("win.document.getElementById('History:UndoCloseTab').doCommand();"
         "await until(() => gBrowser.tabGroups[0]?.label === 'Solo', 'the group to come back');")


@test
def firefox_view_stays_out_of_groups(s):
    s.js("await setOption('askName', false);")
    s.setup('A G{B}')
    s.js("""
        const view = await openFirefoxView();
        try {
          for (const name of ['new-group', 'move-to-group', 'remove-from-group']) {
            command(name); await sleep(400);
            if (popupOpen()) throw new Error(name + ' opened the popup');
            if (view.group || strip() !== 'A G{B} View*') throw new Error(name + ': ' + strip());
          }
          command('next-group'); await until(() => tab('B').selected, 'the group');
        } finally { gBrowser.removeTab(view); }
    """)


@test
def close_the_last_group_with_firefox_view_open(s):
    # Firefox closes a window that has only hidden tabs left.
    for tabs in (1, 2):
        after = s.js("""
            return await inNewWindow({}, async w => {
              const g = w.gBrowser, first = g.selectedTab;
              const tabs = Array.from({ length: args[0] }, () => g.addTrustedTab('about:robots'));
              await openFirefoxView(w);
              g.removeTab(first);
              g.selectedTab = tabs[0];
              g.addTabGroup(tabs, { label: 'Only' }); await sleep(400);
              command('close-group');
              await until(() => w.closed || !g.tabGroups.length, 'close'); await sleep(300);
              return w.closed ? 'closed' : g.visibleTabs.length;
            });
        """, tabs)
        assert after == 1, f'group of {tabs}: the window is {after}'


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


# ── New tabs in a group ─────────────────────────────────────────────────────

@test
def new_tab_opens_at_the_end_of_the_current_group(s):
    s.setup('A G{B* C} D')
    focused = s.js("command('new-tab'); await until(() => gBrowser.tabs.length === 5, 'a new tab');"
                   "await sleep(200); return win.gURLBar.focused;")
    s.expect('A G{B C +*} D')
    assert focused, 'the address bar should have the focus, as after Ctrl+T'
    s.js("gBrowser.removeTab(gBrowser.selectedTab); await sleep(100);")
    s.expect('A G{B* C} D', 'closing it goes back to where it was opened')


@test
def new_tab_in_a_collapsed_group_expands_it(s):
    s.setup('G~{A* B}')
    s.js("command('new-tab'); await until(() => gBrowser.tabs.length === 3, 'a new tab'); await sleep(200);")
    s.expect('G{A B +*}')


@test
def new_tab_from_outside_asks_for_the_group(s):
    s.setup('A* G{B} H~{C D} E')
    s.js("command('new-tab'); await waitForPopup(s => s.title === 'Open a new tab in a group');"
         "await popupKeys('h', 'Enter'); await waitForPopupClosed();"
         "await until(() => gBrowser.tabs.length === 6, 'a new tab'); await sleep(200);")
    s.expect('A G{B} H{C D +*} E')


# ── The tabs of a group ─────────────────────────────────────────────────────

def go_through(s, *steps):
    for name, target in steps:
        s.js(f"command('{name}-tab'); await until(() => tab('{target}').selected, '{name} is {target}');")


@test
def next_and_previous_tab_stay_in_the_group(s):
    s.setup('A G{B C* D} E')
    go_through(s, ('next', 'D'), ('next', 'B'), ('previous', 'D'), ('previous', 'C'))
    s.expect('A G{B C* D} E')


@test
def next_tab_outside_the_groups_skips_them(s):
    s.setup('A^ B* G{C} H~{D} E')
    go_through(s, ('next', 'E'), ('next', 'A'), ('previous', 'E'), ('previous', 'B'))
    s.expect('A^ B* G{C} H~{D} E')


@test
def next_tab_leaves_a_collapsed_group_collapsed(s):
    s.setup('A G~{B* C D} E')
    s.js("command('next-tab'); command('next-tab'); await until(() => tab('D').selected, 'two tabs on');")
    s.expect('A G~{B C D*} E', 'two quick presses')


@test
def next_tab_with_no_other_tab_does_nothing(s):
    for strip in ('A G{B*} C', 'A* G{B}'):
        s.setup(strip)
        s.js("command('next-tab'); command('previous-tab'); await sleep(300);")
        s.expect(strip)


@test
def next_tab_from_firefox_view(s):
    # It is hidden and in no group. Nothing goes back to it.
    s.setup('A G{B} C')
    s.js("""
        const view = await openFirefoxView();
        try {
          const outside = [tab('A'), tab('C')];
          command('next-tab');
          await until(() => outside.includes(gBrowser.selectedTab), 'a tab outside the group');
          for (let i = 0; i < 3; i++) {
            command('next-tab'); await sleep(150);
            if (!outside.includes(gBrowser.selectedTab)) throw new Error(strip());
          }
        } finally { gBrowser.removeTab(view); }
    """)


@test
def a_held_key_stops_soon_after_it_is_up(s):
    # When the presses come faster than the tabs can switch, only so many wait.
    s.setup('G{A* ' + ' '.join(f'T{n}' for n in range(1, 30)) + '}')
    steps = s.js("""
        for (let i = 0; i < 25; i++) command('next-tab');
        const place = () => gBrowser.tabs.indexOf(gBrowser.selectedTab);
        await until(() => place() >= 5, 'the first five steps');
        let at = 0;
        while (at !== place()) { at = place(); await sleep(1000); }
        return at;
    """)
    assert 5 <= steps < 25, steps


# ── Moving groups ───────────────────────────────────────────────────────────

def move_group(s, *steps):
    for name, strip in steps:
        s.js(f"command('move-group-{name}'); await until(() => strip() === args[0], args[0]).catch(() => {{}});"
             "await sleep(60);", strip)
        s.expect(strip, name)


@test
def move_group_left_and_right(s):
    # Past a tab or a whole group at a time, up to the pinned tabs and the end.
    s.setup('A^ B G{C* D} H{E F} I')
    move_group(s, ('right', 'A^ B H{E F} G{C* D} I'), ('right', 'A^ B H{E F} I G{C* D}'),
               ('right', 'A^ B H{E F} I G{C* D}'), ('left', 'A^ B H{E F} G{C* D} I'),
               ('left', 'A^ B G{C* D} H{E F} I'), ('left', 'A^ G{C* D} B H{E F} I'),
               ('left', 'A^ G{C* D} B H{E F} I'))


@test
def move_a_collapsed_group_past_collapsed_ones(s):
    s.setup('G~{A* B} H~{C D} I~{E}')
    move_group(s, ('right', 'H~{C D} G~{A* B} I~{E}'), ('right', 'H~{C D} I~{E} G~{A* B}'),
               ('left', 'H~{C D} G~{A* B} I~{E}'))


@test
def move_group_counts_every_quick_press(s):
    s.setup('G{A*} B C D E')
    s.js("for (let i = 0; i < 3; i++) command('move-group-right'); await until(() => strip() === 'B C D G{A*} E', 'three places');")
    # Held down, it goes on.
    s.js("await focusPage(); await hold('Alt+Shift+PageUp');"
         "await until(() => strip() === 'G{A*} B C D E', 'the way back');")


@test
def move_group_does_not_stop_at_hidden_tabs(s):
    # Another add-on can hide tabs, and Firefox View is one as well.
    s.setup('A B C G{D*} E')
    s.js("gBrowser.hideTab(tab('B')); gBrowser.hideTab(tab('C')); await sleep(150);")
    move_group(s, ('left', 'G{D*} A B C E'), ('left', 'G{D*} A B C E'), ('right', 'A G{D*} B C E'),
               ('right', 'A B C E G{D*}'))


@test
def move_group_from_outside_asks_which_and_where(s):
    s.setup('A* G{B} H{C} D')
    state = s.js("command('move-group-left'); await waitForPopup(s => s.title === 'Move a group');"
                 "await popupKeys('h', 'Enter'); return await waitForPopup(s => s.title.startsWith('Move the group'));")
    assert state['title'] == 'Move the group 2H' and state['input'] == '', state
    assert state['sections'] == ['To another window', 'In this window'], state
    assert state['list'] == ['>New window', 'One place to the left, Alt+Shift+PageUp',
                             'One place to the right, Alt+Shift+PageDown', 'Start of the tab strip'], state
    s.js("await popupKeys('start', 'Enter'); await waitForPopupClosed();")
    s.expect('H{C} A* G{B} D')


@test
def move_group_offers_only_places_it_can_go_to(s):
    s.setup('G{A*} B C')
    entries = "return (await waitForPopup()).list.map(e => e.split(',')[0]);"
    assert s.js("command('move-group'); " + entries) == ['>New window', 'One place to the right', 'End of the tab strip']
    s.js("await popupKeys('end', 'Enter'); await waitForPopupClosed();")
    s.expect('B C G{A*}')
    # Where the end is one place away, once is enough.
    s.setup('A G{B*} C')
    assert s.js("command('move-group'); " + entries) == ['>New window', 'One place to the left', 'One place to the right']
    # Pinned tabs always come first.
    s.setup('A^ G{B*} C')
    assert s.js("command('move-group'); " + entries) == ['>New window', 'One place to the right']
    s.setup('G{A* B}')
    state = s.js("command('move-group'); return await waitForPopup();")
    assert state['message'] == 'There is no other place for this group.' and state['input'] is None, state


@test
def move_the_current_group_to_another_window(s):
    s.setup('A G~{B C* D} E')
    listed, there = s.js("""
        return await inNewWindow({ behind: true }, async w => {
          const g = w.gBrowser, first = g.selectedTab;
          const t = g.addTrustedTab('about:blank');
          g.addTabGroup([t], { label: 'Other' }); await sleep(300);
          command('move-group');
          const { list } = await waitForPopup();
          await popupKeys('oth', 'Enter'); await waitForPopupClosed();
          await until(() => Services.focus.activeWindow === w, 'the other window to get the focus');
          await sleep(200);
          return [list, strip(w)];
        });
    """)
    assert listed[:2] == ['>Window with Other, 2 tabs', 'New window'], listed
    # Behind the others, still collapsed, and with it the tab the user is on.
    assert there == '+ Other{+} G~{+ +* +}', there
    actual = s.strip()
    assert actual in ('A* E', 'A E*'), actual


@test
def move_a_group_from_the_list_and_stay(s):
    s.setup('A* G{B C} D')
    there = s.js("""
        return await inNewWindow({ behind: true }, async w => {
          command('move-group'); await waitForPopup(); await popupKeys('Enter');
          const { list } = await waitForPopup(s => s.title.startsWith('Move the group'));
          if (list[0] !== '>Window without groups, 1 tab') throw new Error(list[0]);
          await popupKeys('Enter'); await waitForPopupClosed();
          await until(() => w.gBrowser.tabGroups.length, 'the group'); await sleep(300);
          if (Services.focus.activeWindow !== win) throw new Error('the other window got the focus');
          return strip(w);
        });
    """)
    assert there == '+* G{+ +}', there
    s.expect('A* D')


@test
def move_group_lists_the_window_used_last_first(s):
    s.setup('A* G{B}')
    s.js("""
        const named = async (w, label) => { w.gBrowser.addTabGroup([w.gBrowser.addTrustedTab('about:blank')], { label }); await sleep(200); };
        const listed = async () => {
          command('move-group'); await waitForPopup(); await popupKeys('Enter');
          const { list } = await waitForPopup(s => s.title.startsWith('Move the group'));
          closePopups(); await waitForPopupClosed();
          return list.slice(0, 2).map(e => e.replace('>', '').split(',')[0]).join();
        };
        await inNewWindow({ behind: true }, one => inNewWindow({ behind: true }, async two => {
          await named(one, 'One'); await named(two, 'Two');
          let got = await listed();
          if (got !== 'Window with Two,Window with One') throw new Error(got);
          await bringToFront(one); await bringToFront(win);
          got = await listed();
          if (got !== 'Window with One,Window with Two') throw new Error('after using One: ' + got);
        }));
    """)


@test
def move_a_group_to_a_new_window(s):
    # Tabs that are not loaded stay so, apart from the one that shows.
    s.setup('A* G~{B C D} E')
    there = s.js("""
        for (const n of ['C', 'A']) { gBrowser.selectedTab = tab(n); await sleep(60); }
        for (const n of ['B', 'C', 'D']) gBrowser.discardBrowser(tab(n), { forceDiscard: true });
        const before = [...Services.wm.getEnumerator('navigator:browser')];
        command('move-group'); await waitForPopup(); await popupKeys('Enter');
        await waitForPopup(s => s.title.startsWith('Move the group')); await popupKeys('new', 'Enter'); await waitForPopupClosed();
        const added = () => [...Services.wm.getEnumerator('navigator:browser')].find(w => !before.includes(w));
        await until(() => added()?.gBrowser?.tabGroups.length && added().gBrowser.tabs.length === 3, 'the new window', 15000);
        const w = added();
        await sleep(500);
        const there = [strip(w), w.gBrowser.tabs.map(t => !!t.linkedPanel)];
        w.close(); await bringToFront(win);
        return there;
    """)
    assert there == ['G~{+ +* +}', [False, True, False]], there
    s.expect('A* E')


@test
def move_a_group_that_is_the_whole_window(s):
    # Its window closes, and a new one would be the same again.
    s.setup('A*')
    listed, gone, here = s.js("""
        return await inNewWindow({}, async w => {
          const g = w.gBrowser, first = g.selectedTab;
          const tabs = [g.addTrustedTab('about:blank'), g.addTrustedTab('about:blank')];
          g.addTabGroup(tabs, { label: 'All' }); g.selectedTab = tabs[1]; g.removeTab(first); await sleep(300);
          popupWindow = w;
          command('move-group');
          const { list } = await waitForPopup();
          await popupKeys('Enter');
          await until(() => w.closed, 'the window to close');
          await until(() => strip().endsWith('*}'), 'the current tab of the group');
          return [list, w.closed, strip()];
        });
    """)
    assert listed == ['>Window without groups, 1 tab'] and gone, (listed, gone)
    assert here == 'A All{+ +*}', here


@test
def move_a_group_never_mixes_private_and_other_windows(s):
    s.setup('A G{B*}')
    assert s.js("""
        return await inNewWindow({ private: true, behind: true }, async () => {
          command('move-group'); return (await waitForPopup()).list[0];
        });
    """) == '>New window'
    # And a private group gets a private window.
    private = s.js("""
        return await inNewWindow({ private: true }, async w => {
          const t = w.gBrowser.addTrustedTab('about:blank');
          w.gBrowser.addTabGroup([t], { label: 'P' }); w.gBrowser.selectedTab = t; await sleep(300);
          popupWindow = w;
          const before = [...Services.wm.getEnumerator('navigator:browser')];
          command('move-group');
          const { list } = await waitForPopup();
          await popupKeys('Enter');
          const added = () => [...Services.wm.getEnumerator('navigator:browser')].find(v => !before.includes(v));
          await until(() => added()?.gBrowser?.tabGroups.length, 'the new window', 15000); await sleep(400);
          const n = added();
          const result = [list[0], strip(n), n.gBrowser.selectedBrowser.browsingContext.usePrivateBrowsing];
          n.close();
          return result;
        });
    """)
    assert private == ['>New window', 'P{+*}', True], private


# ── Unloading ───────────────────────────────────────────────────────────────

@test
def unload_a_group_keeps_its_tabs(s):
    s.setup('A* G{B C} H~{D E} I{F}')
    state = s.js("command('unload-group'); const st = await waitForPopup(); await popupKeys('h', 'Enter');"
                 "await waitForPopupClosed(); await until(() => unloaded() === 'D E', 'the tabs to unload'); return st;")
    assert state['title'] == 'Unload a group to free memory', state
    assert [e.lstrip('>') for e in state['list']] == [
        'G, 2 tabs to unload', 'H, collapsed, 2 tabs to unload', 'I, 1 tab to unload',
        'All groups, 5 tabs to unload'], state
    s.expect('A* G{B C} H~{D E} I{F}')
    # It is not in the list any more, and one of its tabs loads when it is used.
    state = s.js("command('unload-group'); const st = await waitForPopup(); closePopups(); await waitForPopupClosed();"
                 "command('group-2'); await until(() => unloaded() === 'E', 'the tab to load'); return st;")
    assert [e.lstrip('>')[0] for e in state['list']] == ['G', 'I', 'A'], state


@test
def unload_the_other_groups(s):
    s.setup('A G{B* C D} H{E} I{F}')
    state = s.js("command('unload-group'); const st = await waitForPopup(); await popupKeys('all', 'Enter');"
                 "await waitForPopupClosed(); await until(() => unloaded() === 'E F', 'the other groups'); return st;")
    assert state['list'][0].startswith('G, 2 tabs') and state['list'][-1] == 'All other groups, 2 tabs to unload', state
    # In the group of the current tab, that tab stays loaded.
    s.js("command('unload-group'); const { list } = await waitForPopup(); if (list.length !== 1) throw new Error(list);"
         "await popupKeys('Enter'); await waitForPopupClosed(); await until(() => unloaded() === 'C D E F', 'the rest of G');")
    s.expect('A G{B* C D} H{E} I{F}')
    state = s.js("command('unload-group'); return await waitForPopup();")
    assert state['message'] == 'No group in this window has tabs to unload.', state


@test
def unload_picker_starts_on_the_group_not_used_for_the_longest_time(s):
    s.setup('G{A} H{B} I{C} J{D*}')
    # Without a pause, as they can arrive while Firefox is busy.
    state = s.js("for (const n of ['A', 'C', 'B', 'D']) gBrowser.selectedTab = tab(n);"
                 "await sleep(60); command('unload-group'); return await waitForPopup();")
    assert state['pointsAt'] == 'G, 1 tab to unload', state
    s.js("closePopups(); await waitForPopupClosed(); command('group-1'); await until(() => tab('A').selected, 'G');"
         "gBrowser.selectedTab = tab('D'); await sleep(60); command('unload-group');"
         "await waitForPopup(s => s.pointsAt === 'I, 1 tab to unload');")


@test
def unload_leaves_out_pages_that_ask(s):
    s.setup('A* G{B}')
    s.js("""
        const t = gBrowser.addTrustedTab(ASKS); t.setAttribute('test-name', 'Asks');
        await until(() => t.linkedBrowser.hasBeforeUnload, 'the page that asks');
        gBrowser.tabGroups[0].addTabs([t]); await sleep(200);
        const pref = 'dom.require_user_interaction_for_beforeunload';
        Services.prefs.setBoolPref(pref, false);
        try {
          command('unload-group'); await waitForPopup(); await popupKeys('Enter'); await waitForPopupClosed();
          await until(() => unloaded(), 'the other tab to unload'); await sleep(300);
          const got = unloaded();
          if (got !== 'B') throw new Error('unloaded: ' + got);
        } finally { Services.prefs.clearUserPref(pref); dropTabs(win, [t]); }
    """)


@test
def unload_leaves_out_tabs_with_sound_and_calls(s):
    s.setup('A* G{B C D E} H{F}')
    state = s.js("""
        tab('B').toggleAttribute('soundplaying', true);
        gBrowser.updateBrowserSharing(tab('C').linkedBrowser, { webRTC: { sharing: 'microphone', microphone: true } });
        tab('F').toggleAttribute('soundplaying', true);
        command('unload-group'); const st = await waitForPopup(); await popupKeys('Enter'); await waitForPopupClosed();
        await until(() => unloaded() === 'D E', 'the quiet tabs to unload'); await sleep(200);
        for (const n of ['B', 'F']) tab(n).toggleAttribute('soundplaying', false);
        gBrowser.resetBrowserSharing(tab('C').linkedBrowser);
        if (unloaded() !== 'D E') throw new Error(unloaded());
        return st;
    """)
    assert state['list'] == ['>G, 2 tabs to unload'], state


# ── Split view ──────────────────────────────────────────────────────────────

SPLIT = """
    // Two tabs side by side. Not in Firefox before 149.
    const canSplit = !!gBrowser.addTabSplitView;
    const split = async (a, b) => { gBrowser.addTabSplitView([tab(a), tab(b)], { insertBefore: tab(a) }); await sleep(200); };
    const together = (a, b) => tab(a).splitview && tab(a).splitview === tab(b).splitview;
"""


@test
def move_group_past_a_split_view(s):
    s.setup('A B C G{D*} E')
    s.js(SPLIT + """
        if (!canSplit) return;
        await split('B', 'C');
        for (const [name, want] of [['left', 'A G{D*} B C E'], ['right', 'A B C G{D*} E'], ['left', 'A G{D*} B C E'], ['left', 'G{D*} A B C E']]) {
          command('move-group-' + name);
          await until(() => strip() === want, name + ' to ' + want);
          if (!together('B', 'C')) throw new Error('the split view is gone');
        }
        // It counts as one place, so here that is also the start.
        gBrowser.removeTab(tab('A')); command('move-group-right'); await until(() => strip() === 'B C G{D*} E', 'one to the right');
        command('move-group'); const { list } = await waitForPopup();
        if (list.some(e => e.startsWith('Start'))) throw new Error(list.join());
    """)


@test
def unload_leaves_out_both_sides_of_a_split_view(s):
    s.setup('G{A* B C} H{D E}')
    s.js(SPLIT + """
        if (!canSplit) return;
        await split('A', 'B'); await split('D', 'E');
        command('unload-group'); const { list } = await waitForPopup();
        if (list.join() !== 'G, 1 tab to unload,>H, 2 tabs to unload') throw new Error(list.join());
        await popupKeys('g', 'Enter'); await waitForPopupClosed(); await until(() => unloaded() === 'C', 'only C to unload');
        // One that is not on the screen unloads, and loads again.
        command('unload-group'); await waitForPopup(); await popupKeys('Enter'); await waitForPopupClosed();
        await until(() => unloaded() === 'C D E', 'H to unload');
        command('group-2'); await until(() => unloaded() === 'C', 'both sides of H to load');
        if (!together('A', 'B') || !together('D', 'E')) throw new Error('a split view is gone');
    """)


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
                 "shortcut('Alt+Shift+Down');"
                 "const state = await waitForPopup(s => s.title === 'Expand a group');"
                 "await popupKeys('Escape'); await waitForPopupClosed(); return state;")
    assert state['list'] == ['>H, collapsed, 1 tab, Alt+Shift+2'], state


@test
def move_picker_moves_a_tab_between_groups(s):
    s.setup('G{A B*} H{C}')
    s.js("command('move-to-group'); await waitForPopup(); await popupKeys('Enter');"
         "await until(() => tab('B').group?.label === 'H', 'move');")
    s.expect('G{A} H{B* C}', 'a tab coming from the left joins at the front')


@test
def move_picker_offers_the_current_group_for_tabs_outside_it(s):
    s.setup('A G{B* C} D H{E} F')
    state = s.js("gBrowser.addToMultiSelectedTabs(tab('F')); command('move-to-group');"
                 "const st = await waitForPopup(); await popupKeys('g', 'Enter'); await waitForPopupClosed(); return st;")
    assert state['title'] == 'Move 2 tabs to group' and state['list'][:2] == ['>G, 2 tabs', 'H, 1 tab'], state
    s.js("await until(() => tab('F').group, 'the move');")
    s.expect('A G{B* C F} D H{E}')
    # Not when there is nothing to move into it.
    s.setup('A G{B* C} H{D}')
    state = s.js("gBrowser.addToMultiSelectedTabs(tab('C')); command('move-to-group'); return waitForPopup();")
    assert state['list'][0] == '>H, 1 tab', state


@test
def move_picker_creates_a_named_group(s):
    s.setup('A* B')
    s.js("command('move-to-group'); await waitForPopup(); await popupKeys('Work', 'Enter');"
         "await until(() => gBrowser.tabGroups.length === 1, 'group');"
         "await until(() => gBrowser.tabGroups[0].label === 'Work', 'title');")
    s.expect('Work{A*} B')


@test
def move_picker_new_group_asks_for_a_name(s):
    s.setup('A* G{B}')
    # G, then New group.
    s.js("command('move-to-group'); await waitForPopup(); await popupKeys('ArrowDown', 'Enter');"
         "await waitForPopup(s => s.nameForm && s.title === 'Name the new group');"
         "await popupKeys('Next', 'Enter'); await waitForPopupClosed();")
    s.expect('Next{A*} G{B}')
    s.js("await setOption('askName', false);")
    s.setup('A* G{B}')
    s.js("command('move-to-group'); await waitForPopup(); await popupKeys('ArrowDown', 'Enter'); await waitForPopupClosed();")
    s.expect('{A*} G{B}')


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
def collapse_and_expand_all_groups(s):
    s.setup('A* G{B} H~{C} I{D}')
    state = s.js("command('collapse-group'); const st = await waitForPopup();"
                 "await popupKeys('ArrowUp', 'Enter');"
                 "await until(() => gBrowser.tabGroups.every(g => g.collapsed), 'collapse all');"
                 "await waitForPopupClosed(); return st;")
    assert state['list'][-1] == 'All groups, 2 groups, Alt+Shift+Home', state
    s.expect('A* G~{B} H~{C} I~{D}')
    s.js("command('expand-group'); await waitForPopup(); await popupKeys('all', 'Enter');"
         "await until(() => !gBrowser.tabGroups.some(g => g.collapsed), 'expand all');")
    s.expect('A* G{B} H{C} I{D}')


@test
def all_groups_is_not_offered_for_a_single_one(s):
    s.setup('A* G{B} H~{C}')
    state = s.js("command('collapse-group'); const st = await waitForPopup();"
                 "await popupKeys('Escape'); await waitForPopupClosed(); return st;")
    assert [item.lstrip('>')[0] for item in state['list']] == ['G'], state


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
def ungroup_again_offers_to_bring_the_group_back(s):
    for spec, entries in (('A Work{B C* D} E', ['>Bring back Work, 3 tabs']),
                          ('A G{B} Work~{C* D} H{E}', ['G, 1 tab', 'H, 1 tab', '>Bring back Work, 2 tabs'])):
        s.setup(spec)
        found, color = s.js('''
            const work = () => gBrowser.tabGroups.find(g => g.label === 'Work');
            work().color = 'green'; await sleep(100);
            await focusPage(); shortcut('Alt+Shift+K'); await until(() => !work(), 'ungroup');
            await sleep(1200);  // any sooner, and the key counts as held down
            shortcut('Alt+Shift+K');
            const { list } = await waitForPopup(); await popupKeys('Enter');
            await until(work, 'the group to come back'); await waitForPopupClosed();
            return [list, work().color];
        ''')
        assert found == entries and color == 'green', (found, color)
        s.expect(spec)


@test
def an_ungrouped_group_comes_back_in_the_window_of_its_tabs(s):
    s.setup('A Work{B C*}')
    there = s.js('''
        command('ungroup'); await until(() => !gBrowser.tabGroups.length, 'ungroup');
        return await inNewWindow({}, async w => {
          popupWindow = w;
          for (const name of ['B', 'C']) {
            const t = w.gBrowser.adoptTab(tab(name), { tabIndex: w.gBrowser.tabs.length, selectTab: true });
            t.setAttribute('test-name', name);
          }
          w.gBrowser.removeTab(w.gBrowser.tabs[0]); await sleep(300);
          command('-'); command('ungroup'); await waitForPopup(); await popupKeys('Enter');
          await until(() => gBrowser.tabGroups.length || w.gBrowser.tabGroups.length, 'the group to come back');
          await waitForPopupClosed();
          return strip(w);
        });
    ''')
    assert there == 'Work{B C*}', there
    s.expect('A*')


@test
def ungroup_offers_the_last_group_until_it_changes(s):
    s.setup('A* Work{B C} G{D}')
    lists = s.js('''
        const open = async () => {
          command('-'); command('ungroup');
          const { list, message } = await waitForPopup();
          await popupKeys('Escape'); await waitForPopupClosed();
          return list ?? message;
        };
        const lists = [await open()];
        command('-'); command('ungroup'); await waitForPopup(); await popupKeys('work', 'Enter');
        await until(() => gBrowser.tabGroups.length === 1, 'ungroup'); await waitForPopupClosed();
        lists.push(await open());
        // With one tab pinned or gone, the others can still go back.
        gBrowser.pinTab(tab('B')); await sleep(200);
        lists.push(await open());
        gBrowser.removeTab(tab('B')); await sleep(200);
        lists.push(await open());
        // A tab in another group is there on purpose.
        gBrowser.tabGroups[0].addTabs([tab('C')]); await sleep(200);
        lists.push(await open());
        return lists;
    ''')
    # The current tab was never in the group, so the list starts as it always does.
    assert lists == [['>Work, 2 tabs', 'G, 1 tab'], ['>G, 1 tab', 'Bring back Work, 2 tabs'],
                     ['>G, 1 tab', 'Bring back Work, 1 tab'], ['>G, 1 tab', 'Bring back Work, 1 tab'],
                     ['>G, 2 tabs']], lists


@test
def a_number_chooses_its_group_in_a_list(s):
    for number, strip in (('2', 'G{B} H{A* C} I{D}'), ('9', 'G{B} H{C} I{A* D}')):
        s.setup('A* G{B} H{C} I{D}')
        state = s.js("command('move-to-group'); await waitForPopup(); await popupKeys(args[0]);"
                     "const st = await popupState(); await popupKeys('Enter');"
                     "await until(() => tab('A').group, 'move'); await waitForPopupClosed(); return st;", number)
        assert state['list'][1:] == [f'New group "{number}"'], state
        s.expect(strip, number)


@test
def a_number_comes_before_names_that_have_it(s):
    s.setup('A* Trip2027{B} H{C} I{D}')
    state = s.js("command('go-to-group'); await waitForPopup(); await popupKeys('2');"
                 "const st = await popupState(); await popupKeys('Enter');"
                 "await until(() => tab('C').selected, 'go to H'); await waitForPopupClosed(); return st;")
    assert [e.split(',')[0] for e in state['list']] == ['>H', 'Trip2027'], state


@test
def picker_escape_changes_nothing(s):
    s.setup('A* G{B}')
    s.js("command('close-group'); await waitForPopup(); await popupKeys('Escape'); await waitForPopupClosed();")
    s.expect('A* G{B}')


@test
def typing_as_soon_as_the_popup_has_the_focus(s):
    for attempt in range(3):
        s.setup('A* G{B} H{C}')
        s.js("command('move-to-group'); await popupFocused(); await popupKeys('H', 'Enter');"
             "await until(() => tab('A').group, 'move'); await waitForPopupClosed();")
        s.expect('G{B} H{A* C}')
        s.setup('A*')
        s.js("command('new-group'); await popupFocused(); await popupKeys('Fast', 'Enter');"
             "await waitForPopupClosed(); await until(() => gBrowser.tabGroups[0]?.label === 'Fast', 'the name');")
        s.expect('Fast{A*}')


@test
def typing_before_the_popup_knows_what_to_show(s):
    s.setup('A* G{B} H{C}')
    state = s.js("const state = await keysWhileLoading('move-to-group', 'H', 'Enter');"
                 "await until(() => tab('A').group, 'the move'); await waitForPopupClosed(); return state;")
    assert state['loading'] and state['list'] is None and state['input'] == 'H', state
    s.expect('G{B} H{A* C}')


@test
def enter_alone_before_the_popup_knows_what_to_show_does_nothing(s):
    s.setup('A* G{B} H{C}')
    state = s.js("const state = await keysWhileLoading('move-to-group', 'Enter');"
                 "await waitForPopup(s => s.list); await sleep(300); return state;")
    assert state['loading'] and state['list'] is None, state
    s.expect('A* G{B} H{C}', 'a blind Enter must not move the tab')
    s.js("await popupKeys('Escape'); await waitForPopupClosed();")


@test
def popup_input_takes_the_focus_back(s):
    # As the panel opens, Firefox can move the popup's page into another
    # <browser>, and the input box loses the focus if it is mid-move then.
    # The page finds out when its window gets the focus, with nothing focused
    # in it, and has to give the input box the focus again.
    s.setup('A* G{B} H{C}')
    focus = s.js("command('move-to-group'); await waitForPopup();"
                 "return popupRequest('test:blur', 'test:blurred', true);")
    assert focus == {'left': 'body', 'after': 'input'}, focus
    s.js("await popupKeys('H', 'Enter'); await until(() => tab('A').group, 'move');")
    s.expect('G{B} H{A* C}', 'the H went into the input box')


@test
def typing_goes_to_the_input_when_nothing_has_the_focus(s):
    # As after a click on the title of the popup.
    s.setup('A* G{B} H{C}')
    focus = s.js("command('move-to-group'); await waitForPopup();"
                 "return popupRequest('test:blur', 'test:blurred', false);")
    assert focus == {'left': 'body', 'after': 'body'}, focus
    s.js("await popupKeys('H', 'Enter'); await until(() => tab('A').group, 'move');")
    s.expect('G{B} H{A* C}', 'the H went into the input box')


@test
def typing_goes_to_the_input_from_a_list_that_scrolls(s):
    # Tab gives the focus to such a list.
    s.setup('A* ' + ' '.join(f'G{n}{{T{n}}}' for n in range(18)) + ' Last{Z}')
    state = s.js("command('go-to-group'); await waitForPopup(); await popupKeys('Tab');"
                 "const state = await popupState(); await popupKeys('last', 'Enter');"
                 "await until(() => tab('Z').selected, 'go to the last one'); return state;")
    assert state['active'] == 'list', state


@test
def pointing_at_an_entry_selects_it(s):
    s.setup('A* G{B} H{C} I{D}')
    s.js("command('go-to-group'); await waitForPopup(); await popupClick('.item', 2, 0);"
         "await waitForPopup(s => s.pointsAt.startsWith('I,')); await popupKeys('Enter');"
         "await until(() => tab('D').selected, 'go to I');")


@test
def an_error_shows_and_another_group_can_be_chosen(s):
    s.setup('A* G{B} H{C}')
    message = s.js("command('close-group'); await waitForPopup();"
                   # G is gone before it is chosen.
                   "gBrowser.removeTab(tab('B')); await popupKeys('Enter');"
                   "const { message } = await waitForPopup(s => s.message);"
                   "await popupKeys('h', 'Enter'); await waitForPopupClosed(); return message;")
    assert message, 'nothing says that it did not work'
    s.expect('A*')


@test
def unnamed_groups_have_a_name_in_lists(s):
    s.setup('A* {B C} ~{D} G{E}')
    chips, found, listed, title = s.js("""
        const { chips } = await openMenu();
        await popupKeys('unnamed');
        const { list } = await waitForPopup(s => s.input === 'unnamed');
        closePopups(); await waitForPopupClosed();
        command('move-group');
        const { list: listed } = await waitForPopup();
        await popupKeys('Enter');
        const { title } = await waitForPopup(s => s.title !== 'Move a group');
        return [chips, list, listed, title];
    """)
    assert chips == ['1', '2~', '3G'], chips
    assert found == ['>Go to the unnamed group, 2 tabs, Ctrl+Shift+1',
                     'Go to the unnamed group, collapsed, 1 tab, Ctrl+Shift+2'], found
    assert listed == ['>Unnamed group, 2 tabs', 'Unnamed group, collapsed, 1 tab', 'G, 1 tab'], listed
    assert title == 'Move the group 1', title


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
def shortcuts_work_inside_a_popup(s):
    # The popup sees the keys first there, and has to leave them to Firefox.
    for popup, keys, title, strip in (
        ('Alt+Shift+G', 'Alt+Shift+M', 'Move to group', 'G{A* B} H~{C} D'),
        ('Alt+Shift+M', 'Alt+Shift+0', 'Go to a group', 'G{A* B} H~{C} D'),
        ('Alt+Shift+G', 'Alt+Shift+G', None, 'G{A* B} H~{C} D'),
        ('Alt+Shift+M', 'Alt+Shift+K', None, 'A* B H~{C} D'),
        # The arrow keys alone move through the list.
        ('Alt+Shift+0', 'Alt+Shift+Up', None, 'G~{A* B} H~{C} D'),
        ('Alt+Shift+G', 'Alt+Shift+Right', None, 'G{A B*} H~{C} D'),
        ('Alt+Shift+L', 'Alt+Shift+Left', None, 'G{A B*} H~{C} D'),
        ('Alt+Shift+0', 'Ctrl+Shift+2', None, 'G{A B} H{C*} D'),
    ):
        s.setup('G{A* B} H~{C} D')
        s.js("""
            const [popup, keys, title, after] = args;
            await focusPage(); shortcut(popup); await waitForPopup(); shortcut(keys);
            if (title) await waitForPopup(s => s.title === title);
            else await waitForPopupClosed();
            await until(() => strip() === after, `${keys} in the popup of ${popup}`);
        """, popup, keys, title, strip)


@test
def two_quick_presses_open_the_list_of_the_last_one(s):
    s.setup('A* G{B} H{C}')
    titles = s.js("""
        const titles = [];
        for (const last of ['move-to-group', 'rename-group']) {
          command('move-to-group');
          command(last);
          titles.push((await waitForPopup()).title);
          closePopups();
          await waitForPopupClosed();
        }
        return titles;
    """)
    assert titles == ['Move to group', 'Rename a group'], titles


@test
def new_group_shortcut_while_the_menu_is_open(s):
    s.js("await setOption('askName', true);")
    s.setup('A B*')
    s.js("await openMenu();"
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


@test
def popup_in_a_private_window_follows_the_shortcuts(s):
    # There, the popup and the background page can only send each other messages.
    s.setup('A* G{B}')
    lists, opened, strips = s.js("""
        return await inNewWindow({ private: true }, async w => {
          const g = w.gBrowser;
          const made = 'abc'.split('').map(name => { const t = g.addTrustedTab('about:blank'); t.setAttribute('test-name', name); return t; });
          g.addTabGroup(made.slice(0, 2), { label: 'One' }); await sleep(2); g.addTabGroup(made.slice(2), { label: 'Two' });
          g.selectedTab = made[2]; await sleep(100); g.selectedTab = made[0]; await sleep(300);
          popupWindow = w;
          const lists = [], strips = [];
          // With the popup closed, and then with the menu open.
          command('go-to-group'); lists.push((await waitForPopup()).list);
          closePopups(); await waitForPopupClosed();
          await openMenu(); command('go-to-group');
          lists.push((await waitForPopup(s => s.title === 'Go to a group')).list);
          command('collapse-group');
          await until(() => g.tabGroups[0].collapsed, 'collapse'); await sleep(300);
          const opened = popupOpen(); strips.push(strip(w));
          command('new-group'); await waitForPopup(s => s.nameForm);
          await popupKeys('Three', 'Enter'); await waitForPopupClosed(); await sleep(200); strips.push(strip(w));
          // Undoing the last ungroup.
          command('ungroup'); await until(() => g.tabGroups.length === 2, 'ungroup');
          command('-'); command('ungroup'); lists.push((await waitForPopup()).list); await popupKeys('Enter');
          await until(() => g.tabGroups.length === 3, 'the group to come back'); await waitForPopupClosed(); await sleep(200);
          strips.push(strip(w));
          return [lists, opened, strips];
        });
    """)
    # Two is the group used last, so the list starts there.
    assert lists == [['One, 2 tabs, Ctrl+Shift+1', '>Two, 1 tab, Ctrl+Shift+2']] * 2 + [
        ['One, collapsed, 1 tab', 'Two, 1 tab', '>Bring back Three, 1 tab']], lists
    assert not opened, 'the popup stayed open with the groups as they were before'
    assert strips == ['+ One~{a* b} Two{c}'] + ['+ Three{a*} One~{b} Two{c}'] * 2, strips


# ── Naming a new group ──────────────────────────────────────────────────────

@test
def new_group_asks_for_a_name(s):
    s.js("await setOption('askName', true);")
    s.setup('A B*')
    s.js("command('new-group'); await waitForPopup(); await popupKeys('Research', 'Enter');"
         "await waitForPopupClosed();")
    s.expect('A Research{B*}')


@test
def typing_before_the_popup_asks_for_the_name(s):
    s.setup('A* B')
    s.js("await keysWhileLoading('new-group', 'Fast');"
         "await until(() => gBrowser.tabGroups[0]?.label === 'Fast', 'the name');"
         "await popupKeys('er', 'Enter'); await waitForPopupClosed();")
    s.expect('Faster{A*} B')
    s.setup('A* B')
    s.js("await keysWhileLoading('new-group', 'Work', 'Enter'); await waitForPopupClosed();")
    s.expect('Work{A*} B')


@test
def typing_after_choosing_a_color(s):
    for name, choose in (('Mouse', "await popupClick('.swatch.color-red');"),
                         ('Keyboard', "await popupKeys('Tab', 'ArrowLeft');")):
        s.setup('A*')
        s.js(f"command('new-group'); await waitForPopup(); {choose}"
             "await until(() => gBrowser.tabGroups[0].color === 'red', 'the color');"
             f"await popupKeys('{name}', 'Enter'); await waitForPopupClosed();")
        s.expect(f'{name}{{A*}}')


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


# ── Renaming a group ────────────────────────────────────────────────────────

@test
def rename_the_current_group(s):
    s.setup('A G{B* C}')
    state = s.js("command('rename-group'); const st = await waitForPopup(s => s.nameForm);"
                 "await popupKeys('Work', 'Enter'); await waitForPopupClosed(); return st;")
    assert state['title'] == 'Rename the group' and state['input'] == 'G', state
    s.expect('A Work{B* C}', 'the old name is selected, so typing replaces it')


@test
def rename_after_choosing_a_color(s):
    # The old name is still selected.
    for choose in ("await popupClick('.swatch.color-red');", "await popupKeys('Tab', 'ArrowLeft');"):
        s.setup('A Work{B*}')
        s.js(f"command('rename-group'); await waitForPopup(s => s.nameForm); {choose}"
             "await popupKeys('Play', 'Enter'); await waitForPopupClosed();")
        s.expect('A Play{B*}', choose)


@test
def rename_undo_brings_the_name_and_color_back(s):
    s.setup('A G{B*}')
    state = s.js("const { color } = gBrowser.tabGroups[0], group = gBrowser.tabGroups[0];"
                 "command('rename-group'); await waitForPopup(s => s.nameForm);"
                 "await popupKeys('Oops', 'Tab', 'ArrowRight');"
                 "await until(() => group.label === 'Oops' && group.color !== color, 'the change');"
                 "undo(); await until(() => group.label === 'G' && group.color === color, 'the old name and color');"
                 "const state = await popupState();"
                 # The box is ready for another name.
                 "await popupKeys('Better', 'Enter'); await waitForPopupClosed(); return state;")
    assert state['input'] == 'G' and state['active'] == 'input', state
    s.expect('A Better{B*}')


@test
def rename_undo_after_the_shortcut_again(s):
    s.setup('A Work{B*}')
    s.js("command('rename-group'); await waitForPopup(s => s.nameForm); await popupKeys('Wrk');"
         "await until(() => gBrowser.tabGroups[0].label === 'Wrk', 'the change');"
         "command('rename-group'); await sleep(300);"
         "undo(); await until(() => gBrowser.tabGroups[0].label === 'Work', 'the old name');")


@test
def rename_escape_keeps_the_change(s):
    # Firefox closes the popup itself, which never sees the key.
    s.setup('A Work{B*}')
    s.js("command('rename-group'); await waitForPopup(s => s.nameForm); await popupKeys('Play');"
         "await until(() => gBrowser.tabGroups[0].label === 'Play', 'the change');"
         "await popupKeys('Escape'); await waitForPopupClosed(); await sleep(300);")
    s.expect('A Play{B*}')


@test
def rename_a_group_from_the_list(s):
    s.setup('A* G{B} H~{C}')
    s.js("command('rename-group'); await waitForPopup(s => s.title === 'Rename a group');"
         "await popupKeys('h', 'Enter');"
         "await waitForPopup(s => s.nameForm && s.input === 'H');"
         "await popupKeys('Later', 'Enter'); await waitForPopupClosed();")
    s.expect('A* G{B} Later~{C}')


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
    s.js("await sleep(200); command('group-1'); await until(() => tab('B').selected, 'the first tab');")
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
def go_to_group_twice_quickly_counts_twice(s):
    s.setup('A G{B C} H{D*}')
    s.js("gBrowser.selectedTab = tab('C'); await sleep(50); gBrowser.selectedTab = tab('D'); await sleep(50);"
         "command('group-1'); await sleep(200); command('group-1'); await sleep(500);")
    s.expect('A G{B* C} H{D}', 'first the tab used last, then the first tab')


@test
def go_to_group_held_down_stays_on_the_tab_used_last(s):
    # The repeats are quicker than from a keyboard, as a slow computer adds to that.
    for keys in ('Ctrl+Shift+2', 'Alt+Shift+End'):
        s.setup('A F{E} G{B C D}')
        s.js("for (const n of ['C', 'A']) { gBrowser.selectedTab = tab(n); await sleep(50); }"
             "await focusPage(); await hold(args[0], 10); await sleep(300);", keys)
        s.expect('A F{E} G{B C* D}', keys)
        # Pressed again later, it goes on to the first tab.
        s.js("await sleep(1000); await focusPage(); shortcut(args[0]); await until(() => tab('B').selected, 'the first tab');", keys)


@test
def next_and_previous_group(s):
    s.setup('A G{B} C* H{D} I{E}')
    # From between two groups, to either side; then around the ends.
    for name, target in (('next', 'D'), ('next', 'E'), ('next', 'B'), ('previous', 'E'), ('previous', 'D')):
        s.js(f"command('{name}-group'); await until(() => tab('{target}').selected, '{name} is {target}');")
    s.js("gBrowser.selectedTab = tab('C'); await sleep(50);"
         "command('previous-group'); await until(() => tab('B').selected, 'the group on the left');")


@test
def next_group_leaves_collapsed_groups_collapsed(s):
    s.setup('A* G~{B C} H{D}')
    s.js("command('next-group'); await until(() => tab('B').selected, 'G');")
    s.expect('A G~{B* C} H{D}')
    s.js("command('next-group'); command('next-group'); await sleep(400);")
    s.expect('A G~{B* C} H{D}', 'to H and around to G, two quick presses')


@test
def next_group_with_no_other_group_does_nothing(s):
    for strip in ('G{A B*} C', 'A* B'):
        s.setup(strip)
        s.js("command('next-group'); command('previous-group'); await sleep(400);")
        s.expect(strip)


@test
def going_to_a_group_can_collapse_the_others(s):
    s.js("await setOption('collapseOthers', true);")
    s.setup('A* G{B} H~{C D} I{E}')
    for do, strip in (
            ("command('group-2');", 'A G~{B} H{C* D} I~{E}'),
            # Next and previous expand the group as well then.
            ("command('next-group');", 'A G~{B} H~{C D} I{E*}'),
            ("command('go-to-group'); await waitForPopup(); await popupKeys('g', 'Enter');", 'A G{B*} H~{C D} I~{E}'),
            # These do what they say, and nothing else.
            ("command('toggle-group-2'); await sleep(150);", 'A G{B*} H{C D} I~{E}'),
            ("command('new-tab');", 'A G{B +*} H{C D} I~{E}'),
            # In the group already: this one is meant to be the only one.
            ("command('group-1');", 'A G{B* +} H~{C D} I~{E}')):
        s.js(f"{do} await until(() => strip() === args[0], args[0]).catch(() => {{}}); await sleep(150);", strip)
        s.expect(strip, do)
    # A new tab in another group goes there.
    s.setup('A* G{B} H~{C}')
    s.js("command('new-tab'); await waitForPopup(); await popupKeys('h', 'Enter'); await waitForPopupClosed();"
         "await until(() => gBrowser.tabGroups[0].collapsed, 'the other group to collapse');")
    s.expect('A G~{B} H{C +*}')


ALWAYS = "for (const name of ['collapseOthers', 'collapseAlways']) await setOption(name, true);"


@test
def switching_tabs_can_collapse_the_others(s):
    s.setup('A* G{B} H~{C D} I{E}')
    s.js(ALWAYS)
    for do, strip in (
            ("clickTab('B');", 'A G{B*} H~{C D} I~{E}'),
            # In no group: this leaves them all as they are.
            ("clickTab('A');", 'A* G{B} H~{C D} I~{E}'),
            ("await focusPage(); press('Tab', ['Control']);", 'A G{B*} H~{C D} I~{E}'),
            # From the address bar or a list, Firefox goes to tabs that do not show.
            ("gBrowser.selectedTab = tab('D');", 'A G~{B} H{C D*} I~{E}'),
            # In the group already: it still is the only one.
            ("command('toggle-group-1'); await sleep(150); clickTab('C');", 'A G~{B} H{C* D} I~{E}'),
            # Firefox goes on to a tab of the group when one closes.
            ("command('toggle-group-3'); await sleep(150); gBrowser.removeTab(tab('C'), { animate: false });", 'A G~{B} H{D*} I~{E}')):
        s.js(f"{do} await until(() => strip() === args[0], args[0]).catch(() => {{}}); await sleep(400);", strip)
        s.expect(strip, do)


@test
def switching_tabs_waits_for_the_mouse_button(s):
    # Firefox switches as soon as it goes down. The tab stays where it is until
    # the button is up again.
    s.setup('A G{B} H{C} D*')
    s.js(ALWAYS)
    count = s.js("return countFlips(async () => { clickTab('C');"
                 "await until(() => gBrowser.tabGroups[0].collapsed, 'G to collapse'); await sleep(400); });")
    assert count['flips'] == {'G': 1, 'H': 0} and count['first'] >= 250, count


@test
def switching_tabs_quickly_collapses_once(s):
    for _ in range(3):
        s.js("await setOption('collapseAlways', false);")
        s.setup('A* G{B} H{C} I{D}')
        s.js(ALWAYS)
        count = s.js("return countFlips(async () => { for (const n of 'BCDBC') { gBrowser.selectedTab = tab(n); await sleep(90); }"
                     "await until(() => gBrowser.tabGroups[2].collapsed, 'I to collapse'); await sleep(500); });")
        s.expect('A G~{B} H{C*} I~{D}')
        # A computer that gets stuck in between is not that quick, so try again.
        if count['flips'] == {'G': 1, 'H': 0, 'I': 1}:
            return
    raise AssertionError(count)


@test
def collapsing_right_after_switching_tabs_counts(s):
    for do, strip in (
            ('toggle-group-3', 'A G{B*} H~{C} I{D}'),
            ('collapse-group', 'A G~{B*} H~{C} I~{D}'),
            ('toggle-all-groups', 'A G~{B*} H~{C} I~{D}')):
        s.js("await setOption('collapseAlways', false);")
        s.setup('A* G{B} H{C} I~{D}')
        s.js(ALWAYS)
        s.js("gBrowser.selectedTab = tab('B'); command(args[0]); await sleep(800);", do)
        s.expect(strip, do)


@test
def switching_tabs_collapses_nothing_by_itself(s):
    for options in ([], ['collapseOthers'], ['collapseAlways']):
        s.js("for (const name of ['collapseOthers', 'collapseAlways']) await setOption(name, args[0].includes(name));", options)
        s.setup('A* G{B} H~{C} I{D}')
        s.js("for (const n of 'BC') { gBrowser.selectedTab = tab(n); await sleep(500); }")
        s.expect('A G{B} H~{C*} I{D}', options)


@test
def switching_tabs_in_two_windows_at_once(s):
    s.setup('A* G{B} H{C}')
    s.js(ALWAYS)
    here, there = s.js("""
        return inNewWindow({}, async w => {
          const [D, E] = ['D', 'E'].map(name => {
            const t = w.gBrowser.addTrustedTab('about:blank');
            t.setAttribute('test-name', name);
            w.gBrowser.addTabGroup([t], { label: name + '1' });
            return t;
          });
          await sleep(400);
          w.gBrowser.selectedTab = E;
          gBrowser.selectedTab = tab('B');
          await until(() => D.group.collapsed && tab('C').group.collapsed, 'one group to collapse in each window');
          await sleep(300);
          return [strip(), strip(w)];
        });
    """)
    assert here == 'A G{B*} H~{C}' and there == '+ D1~{D} E1{E*}', (here, there)


@test
def go_picker_starts_on_the_group_used_last(s):
    s.setup('G{A} H{B*} I{C}')
    state = s.js("for (const n of ['C', 'B']) { gBrowser.selectedTab = tab(n); await sleep(150); }"
                 "command('go-to-group'); const st = await waitForPopup();"
                 "await popupKeys('Enter'); await until(() => tab('C').selected, 'back to I'); return st;")
    assert state['list'][2].startswith('>I'), state
    assert state['pointsAt'] == 'I, 1 tab, Ctrl+Shift+3', state


@test
def go_picker_shows_each_groups_shortcut(s):
    s.setup('A* G{B} H~{C}')
    state = s.js("command('go-to-group'); return await waitForPopup();")
    assert state['title'] == 'Go to a group', state
    assert state['list'] == ['>G, 1 tab, Ctrl+Shift+1', 'H, collapsed, 1 tab, Ctrl+Shift+2'], state
    s.js("await popupKeys('ArrowDown', 'Enter'); await until(() => tab('C').selected, 'go to H');"
         "await waitForPopupClosed();")
    s.expect('A G{B} H{C*}')


@test
def go_picker_numbers_eight_groups_and_the_last(s):
    s.setup('A* ' + ' '.join(f'{g}{{{t}}}' for g, t in zip('PQRSTUVWXY', 'bcdefghijk')))
    state = s.js("command('go-to-group'); const st = await waitForPopup();"
                 "await popupKeys('Escape'); await waitForPopupClosed(); return st;")
    # The number is the one to press: 9 is the last group.
    assert state['shown'] == [[str(n), g, f'Ctrl Shift {n}'] for n, g in enumerate('PQRSTUVW', 1)] + [
        ['', 'X', ''], ['9', 'Y', 'Alt Shift End']], state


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
    s.js("command('toggle-group-1'); await until(() => gBrowser.tabGroups[0].collapsed, 'collapse'); await sleep(200);")
    s.expect('A G~{B* C}', 'the current tab stays current')
    s.js("command('toggle-group-1'); await until(() => !gBrowser.tabGroups[0].collapsed, 'expand');")
    s.expect('A G{B* C}')


@test
def toggle_twice_quickly_ends_where_it_began(s):
    s.setup('A* G~{B} H{C}')
    s.js("await focusPage();"
         "for (let i = 0; i < 2; i++) { shortcut('Alt+Shift+1'); shortcut('Alt+Shift+2'); }"
         "await sleep(600);")
    s.expect('A* G~{B} H{C}')
    for _ in range(3):
        s.setup('A* G~{B} H{C}')
        s.js("await focusPage();"
             "for (let i = 0; i < 3; i++) { shortcut('Alt+Shift+1'); await sleep(200); } await sleep(300);")
        # A computer that gets stuck in between hears of two presses at once, as
        # from a key that is held down, so try again.
        if s.strip() == 'A* G{B} H{C}':
            return
    s.expect('A* G{B} H{C}', 'three times the same')


@test
def toggle_held_down_counts_once(s):
    s.setup('A* G{B} H{C}')
    flips = s.js("let flips = 0; const o = new win.MutationObserver(l => { flips += l.length; });"
                 "o.observe(gBrowser.tabGroups[0], { attributes: true, attributeFilter: ['collapsed'] });"
                 "await focusPage(); await hold('Alt+Shift+1', 10); await sleep(300); o.disconnect(); return flips;")
    s.expect('A* G~{B} H{C}')
    assert flips == 1, flips


@test
def toggle_a_group_that_is_not_there_does_nothing(s):
    s.setup('A* G{B}')
    s.js("command('toggle-group-3'); await sleep(400);")
    s.expect('A* G{B}')


@test
def toggle_all_groups(s):
    s.setup('A* G{B} H~{C} I{D}')
    for strip in 'A* G~{B} H~{C} I~{D}', 'A* G{B} H{C} I{D}', 'A* G~{B} H~{C} I~{D}':
        s.js("command('toggle-all-groups'); command('-');")
        s.expect(strip)
    s.setup('G{A* B} H~{C}')
    s.js("command('toggle-all-groups');")
    s.expect('G~{A* B} H~{C}', 'the current tab stays current')
    s.setup('A* B')
    s.js("command('toggle-all-groups'); await sleep(300);")
    s.expect('A* B', 'nothing to do without groups')


@test
def toggle_all_groups_held_down_counts_once(s):
    s.setup('A* G{B} H{C}')
    count = s.js("await focusPage(); return countFlips(() => hold('Alt+Shift+Home', 10));")
    s.expect('A* G~{B} H~{C}')
    assert count['flips'] == {'G': 1, 'H': 1}, count
    # Two quick presses are two.
    s.js("command('-'); for (let i = 0; i < 2; i++) { shortcut('Alt+Shift+Home'); await sleep(200); } await sleep(300);")
    s.expect('A* G~{B} H~{C}')


@test
def collapsing_the_current_group_can_leave_it(s):
    s.js("await setOption('leaveCollapsed', true);")
    for before, used, do, after in (
            # To the tab used last, wherever it is.
            ('A B G{C* D} E', 'EBC', "command('collapse-group');", 'A B* G~{C D} E'),
            ('A B G{C* D} E', 'BEC', "command('toggle-group-1');", 'A B G~{C D} E*'),
            ('A G{B*} H{C D}', 'ADB', "command('toggle-group-1');", 'A G~{B} H{C D*}'),
            # Not to one that does not show.
            ('A G{B*} H~{C}', 'ACB', "command('collapse-group');", 'A* G~{B} H~{C}'),
            # Another group is no reason to go.
            ('A G{B*} H{C}', 'AB', "command('toggle-group-2');", 'A G{B*} H~{C}'),
            ('A* G{B}', 'BA', "command('toggle-group-1');", 'A* G~{B}'),
            # With all groups, only tabs outside of them still show.
            ('A G{B*} H{C}', 'ACB', "command('toggle-all-groups');", 'A* G~{B} H~{C}'),
            # Expanding them goes nowhere, and neither does a list.
            ('A G~{B*} H~{C}', 'AB', "command('toggle-all-groups');", 'A G{B*} H{C}'),
            ('A G{B} H{C*}', 'ABC', "command('-'); await openMenu(); await popupKeys('all', 'Enter'); await waitForPopupClosed();",
             'A* G~{B} H~{C}')):
        s.setup(before)
        s.js(f"for (const n of args[0]) {{ gBrowser.selectedTab = tab(n); await sleep(60); }} {do}"
             "await until(() => strip() === args[1], args[1]).catch(() => {}); await sleep(200);", used, after)
        s.expect(after, (before, used, do))


@test
def leaving_a_collapsed_group_opens_a_tab_when_there_is_none(s):
    # As Firefox did when it left the group by itself, up to version 141.
    s.js("await setOption('leaveCollapsed', true);")
    for before, do, after in (
            ('G{A* B}', 'collapse-group', 'G~{A B} +*'),
            ('G{A* B} H~{C}', 'toggle-group-1', 'G~{A B} H~{C} +*'),
            ('G{A*} H{B}', 'toggle-all-groups', 'G~{A} H~{B} +*')):
        s.setup(before)
        s.js("command(args[0]); await sleep(300);", do)
        s.expect(after, do)
    # A hidden tab is not there either.
    s.setup('A G{B*}')
    s.js("gBrowser.hideTab(tab('A')); command('collapse-group'); await sleep(300);")
    s.expect('A G~{B} +*')


@test
def leaving_a_group_goes_with_collapsing_the_others(s):
    s.js("for (const name of ['collapseOthers', 'leaveCollapsed']) await setOption(name, true);")
    s.setup('A G{B*} H{C} I{D}')
    s.js("for (const n of 'ADCB') { gBrowser.selectedTab = tab(n); await sleep(60); } command('collapse-group');")
    s.expect('A G~{B} H{C*} I~{D}', 'Groupies goes to a group here')
    s.js("await setOption('collapseAlways', true);")
    s.setup('A G~{B} H{C D*}')
    s.js("gBrowser.selectedTab = tab('A'); await sleep(60); gBrowser.selectedTab = tab('D'); await sleep(500);"
         "command('collapse-group'); await sleep(500);")
    s.expect('A* G~{B} H~{C D}')
    s.js("command('toggle-group-2'); await sleep(500);")
    s.expect('A* G~{B} H{C D}', 'expanding it does not go back')
    s.js("command('group-1'); await sleep(500);")
    s.expect('A G{B*} H~{C D}')


@test
def expand_picker_shows_the_toggle_shortcuts(s):
    # H is second in the window, though first in the list.
    s.setup('A* G{B} H~{C}')
    state = s.js("command('expand-group'); return await waitForPopup();")
    assert state['list'] == ['>H, collapsed, 1 tab, Alt+Shift+2'], state
    assert state['shown'] == [['2', 'H', 'Alt Shift 2']], state
    s.js("closePopups();")


# ── Real key presses ────────────────────────────────────────────────────────

NINE_GROUPS = list(zip('PQRSTUVWX', 'BCDEFGHIJ'))


def nine_groups(selected):
    mark = lambda t: t + ('*' if t == selected else '')
    return ' '.join([mark('A')] + [f'{g}{{{mark(t)}}}' for g, t in NINE_GROUPS])


def press_each(s, cases):
    """cases: (keys, strip before, condition to wait for, strip after)."""
    for keys, spec, check, after in cases:
        s.setup(spec)
        menus = s.js("await focusPage(); shortcut(args[0]);"
                     f"try {{ await until(() => {check}, args[0]); }} catch (e) {{}}"
                     "const menus = openMenus(); closePopups(); await sleep(200); return menus;", keys)
        s.expect(after, f'{keys} (open menus: {menus})')


DEFAULT_KEYS = [
    ('Alt+Shift+N', 'A B*', 'gBrowser.tabGroups.length === 1', 'A {B*}'),
    ('Alt+Shift+C', 'G{A* B} C', 'gBrowser.tabs.length === 4', 'G{A B +*} C'),
    ('Alt+Shift+L', 'G{A* B}', 'popupOpen()', 'G{A* B}'),
    ('Alt+Shift+M', 'A* G{B}', 'popupOpen()', 'A* G{B}'),
    ('Alt+Shift+R', 'G{A* B}', '!tab("A").group', 'A* G{B}'),
    ('Alt+Shift+Up', 'G{A* B}', 'gBrowser.tabGroups[0].collapsed', 'G~{A* B}'),
    ('Alt+Shift+Down', 'G~{A* B}', '!gBrowser.tabGroups[0].collapsed', 'G{A* B}'),
    ('Alt+Shift+Home', 'A* G{B} H{C}', 'gBrowser.tabGroups.every(g => g.collapsed)', 'A* G~{B} H~{C}'),
    ('Alt+Shift+K', 'G{A* B} C', '!gBrowser.tabGroups.length', 'A* B C'),
    ('Alt+Shift+W', 'G{A* B} C', '!gBrowser.tabGroups.length', 'C*'),
    ('Alt+Shift+Insert', 'G{A* B}', 'popupOpen()', 'G{A* B}'),
    ('Alt+Shift+PageUp', 'A G{B*} C', 'strip().startsWith("G")', 'G{B*} A C'),
    ('Alt+Shift+PageDown', 'A G{B*} C', 'strip().endsWith("}")', 'A C G{B*}'),
    ('Alt+Shift+Delete', 'A* G{B}', 'popupOpen()', 'A* G{B}'),
    ('Alt+Shift+0', 'A* G{B}', 'popupOpen()', 'A* G{B}'),
    ('Alt+Shift+X', 'A* G{B} H{C}', 'tab("B").selected', 'A G{B*} H{C}'),
    ('Alt+Shift+Z', 'A* G{B} H{C}', 'tab("C").selected', 'A G{B} H{C*}'),
    ('Alt+Shift+Right', 'G{A* B C} D', 'tab("B").selected', 'G{A B* C} D'),
    ('Alt+Shift+Left', 'G{A* B C} D', 'tab("C").selected', 'G{A B C*} D'),
    ('Alt+Shift+End', 'A* G{B} H{C}', 'tab("C").selected', 'A G{B} H{C*}'),
    ('Alt+Shift+G', 'A* G{B}', 'popupOpen()', 'A* G{B}'),
]
# On Linux, Firefox's own Alt+1 to Alt+9 switch tabs; with Shift held, the
# digit keys must still reach Groupies.
GO_KEYS = [(f'Ctrl+Shift+{n}', nine_groups('A'), f'tab("{t}").selected', nine_groups(t))
           for n, (_, t) in enumerate(NINE_GROUPS[:8], 1)]
TOGGLE_KEYS = [(f'Alt+Shift+{n}', nine_groups('A'), f'gBrowser.tabGroups[{n - 1}].collapsed',
                nine_groups('A').replace(f'{{{t}}}', f'~{{{t}}}'))
               for n, (_, t) in enumerate(NINE_GROUPS, 1)]


@test
def every_default_shortcut_arrives(s):
    # On Windows and Linux, Alt with a letter that is a menu's access key
    # opens that menu, even with Shift held, and the shortcut never arrives:
    # Alt+Shift+E opens the Edit menu.
    s.js("await setOption('askName', false);")
    defaults = s.js("return Object.values(await currentShortcuts());")
    assert sorted(k for k, *_ in DEFAULT_KEYS + GO_KEYS + TOGGLE_KEYS) == sorted(defaults), defaults
    press_each(s, DEFAULT_KEYS)


@test
def every_go_to_group_number_arrives(s):
    press_each(s, GO_KEYS)


@test
def every_collapse_or_expand_number_arrives(s):
    press_each(s, TOGGLE_KEYS)


# ── Menu ────────────────────────────────────────────────────────────────────

@test
def toolbar_menu_runs_a_command(s):
    s.setup('A G{B*}')
    # This tab: new group, move, take out.
    s.js("await openMenu(); await popupKeys('ArrowDown', 'ArrowDown', 'Enter');"
         "await until(() => !tab('B').group, 'ungroup');")
    s.expect('A B*')


@test
def menu_creates_a_group_and_asks_for_its_name(s):
    s.setup('A B*')
    s.js("await openMenu(); await popupKeys('Enter');"
         "await waitForPopup(s => s.nameForm && s.title === 'Name the new group');"
         "await popupKeys('Work', 'Enter'); await waitForPopupClosed();")
    s.expect('A Work{B*}')
    s.js("await setOption('askName', false);")
    s.setup('A B*')
    s.js("await openMenu(); await popupKeys('Enter'); await waitForPopupClosed();")
    s.expect('A {B*}')


@test
def menu_works_on_all_selected_tabs(s):
    s.setup('A* B G{C} H{D}')
    state = s.js("for (const n of ['B', 'C']) gBrowser.addToMultiSelectedTabs(tab(n)); await sleep(100);"
                 "const state = await openMenu(); await popupKeys('new group', 'Enter');"
                 "await waitForPopup(s => s.nameForm); await popupKeys('Three', 'Enter');"
                 "await waitForPopupClosed(); return state;")
    assert state['sections'][0] == '3 selected tabs', state
    s.expect('Three{A* B C} H{D}')


@test
def toolbar_menu_opens_a_picker(s):
    s.setup('A* G~{B}')
    # A is not in a group, so the list opens in place, without the text typed.
    s.js("await openMenu(); await popupKeys('expand', 'Enter');"
         "await waitForPopup(s => s.title === 'Expand a group' && s.input === ''); await popupKeys('Enter');"
         "await until(() => !gBrowser.tabGroups[0].collapsed, 'expand');")
    s.expect('A* G{B}')


@test
def toolbar_menu_goes_to_a_group(s):
    s.setup('A* G{B} H{C}')
    # Take out is dimmed, so this is the third entry.
    s.js("await openMenu(); await popupKeys('ArrowDown', 'ArrowDown');"
         "await waitForPopup(s => s.pointsAt === 'Go to a group, Alt+Shift+0'); await popupKeys('Enter');"
         "await waitForPopup(s => s.title === 'Go to a group'); await popupKeys('ArrowDown', 'Enter');"
         "await until(() => tab('C').selected, 'go to H'); await waitForPopupClosed();")
    s.expect('A G{B} H{C*}')


@test
def menu_filters_the_actions(s):
    s.setup('A* G{B}')
    s.js("await openMenu(); await popupKeys('settings');"
         "await waitForPopup(s => s.list?.length === 1 && s.list[0] === '>' + s.pointsAt"
         "  && s.pointsAt === 'Open the settings to change shortcuts');"
         "await popupKeys('x');"
         "await waitForPopup(s => !s.list && s.message === 'No action or group matches.' && s.pointsAt === null);"
         "await popupKeys('Enter'); await sleep(200);"
         "if (!popupOpen()) throw new Error('Enter closed the popup');"
         "await popupKeys('Escape'); await waitForPopupClosed();")


@test
def menu_shows_the_groups_with_their_numbers(s):
    s.setup('A* ' + ' '.join(f'{g}{{{t}}}' for g, t in zip('PQRSTUVWX', 'bcdefghij')) + ' Y~{k}')
    state = s.js("return await openMenu();")
    # The number is the one to press: 9 is the last group.
    assert state['chips'] == [f'{n}{g}' for n, g in enumerate('PQRSTUVW', 1)] + ['X', '9Y~'], state
    # On macOS, 9 goes to the last group too.
    assert state['legend'] == ['Alt Shift 1-9: collapse or expand', f'Ctrl Shift 1-{9 if MAC else 8}: go to'], state
    s.js("await popupClick('.chip', 2); await until(() => tab('d').selected, 'go to R'); await waitForPopupClosed();")
    # A shortcut the user has changed does not go with the others any more.
    state = s.js("""
        await setShortcut('group-3', 'Ctrl+Alt+K');
        await setShortcut('toggle-last-group', '');
        return await openMenu();
    """)
    assert state['legend'] == ['Alt Shift 1-8: collapse or expand'], state


@test
def menu_counts_a_double_click_once(s):
    # The second click would go on to the first tab of the group.
    for click in ("await openMenu(); await popupClick('.chip', 0, 2);",
                  "command('go-to-group'); await waitForPopup(); await popupClick('.item', 0, 2);"):
        s.setup('A G{B C} H{D*}')
        s.js("for (const n of ['C', 'D']) { gBrowser.selectedTab = tab(n); await sleep(50); }"
             f"{click} await waitForPopupClosed(); await sleep(300);")
        s.expect('A G{B C*} H{D}', click)


@test
def menu_does_not_choose_from_the_list_it_opens(s):
    # Neither with the second click of a double click nor with Enter held down.
    spec = 'A* ' + ' '.join(f'G{n}{{T{n}}}' for n in range(1, 9))
    for js in ("await popupDoubleClick('Close with its tabs');",
               "await popupKeys('close a group and'); await hold('Enter');"):
        s.setup(spec)
        state = s.js(f'await openMenu(); {js} return popupState();')
        assert state['title'] == 'Close a group and its tabs', state
        s.expect(spec, js)


@test
def menu_opens_while_groupies_is_starting(s):
    # The background page is there by then, but has not run its script yet, so
    # the popup cannot call it.
    s.setup('A* G{B}')
    s.js("""
        await inBackground('w.saved = w.popupOpened; w.popupOpened = popup => (typeof popup === "number" ? w.saved(popup) : undefined);');
        try {
          const { list } = await openMenu();
          if (list.length !== 17) throw new Error('the menu has ' + list.length + ' entries');
        } finally {
          await inBackground('w.popupOpened = w.saved; delete w.saved;');
        }
    """)


@test
def menu_finds_a_group_by_its_number(s):
    s.setup('A* G{B} H{C}')
    s.js("await openMenu(); await popupKeys('2', 'Enter');"
         "await until(() => tab('C').selected, 'go to H'); await waitForPopupClosed();")


@test
def menu_collapses_and_expands_all_groups(s):
    s.setup('A* G{B} H~{C} I{D}')
    lists = s.js('''
        const lists = [];
        for (const collapsed of [true, false]) {
          await openMenu(); await popupKeys('all groups');
          lists.push((await popupState()).list);
          await popupKeys('Enter');
          await until(() => gBrowser.tabGroups.every(g => g.collapsed === collapsed), 'all groups'); await waitForPopupClosed();
        }
        return lists;
    ''')
    # Once all are collapsed, only expanding is left to do. The shortcut does what is next.
    assert lists == [['>Collapse all groups, Alt+Shift+Home', 'Expand all groups'],
                     ['xCollapse all groups', '>Expand all groups, Alt+Shift+Home']], lists


@test
def menu_offers_to_undo_ungrouping(s):
    s.setup('A G{B} Work{C* D}')
    state = s.js('''
        command('ungroup'); await until(() => gBrowser.tabGroups.length === 1, 'ungroup');
        const st = await openMenu();
        await popupClick('.item', st.list.findIndex(e => e.startsWith('Undo')));
        await until(() => gBrowser.tabGroups.length === 2, 'the group to come back'); await waitForPopupClosed();
        return st;
    ''')
    assert 'Undo ungrouping, Alt+Shift+K' in state['list'] and not state['cutOff'], state
    assert not any('keep its tabs' in e for e in state['list']) and len(state['list']) == 17, state
    s.expect('A G{B} Work{C* D}')


@test
def menu_finds_the_way_to_undo_ungrouping(s):
    s.setup('A Work{B C*} D')
    entries = s.js('''
        command('ungroup'); await until(() => !gBrowser.tabGroups.length, 'ungroup');
        gBrowser.selectedTab = tab('A'); await sleep(100);
        const { list } = await openMenu(); await popupKeys('undo ungrouping');
        const found = (await popupState()).list; await popupKeys('Enter');
        await until(() => gBrowser.tabGroups.length, 'the group to come back'); await waitForPopupClosed();
        return [list.find(e => e.includes('keep its tabs')), found];
    ''')
    # Without any groups, the list is there for this alone.
    assert entries == ['Close a group but keep its tabs, Alt+Shift+K', ['>Bring back Work, 2 tabs']], entries
    s.expect('A* Work{B C} D')


@test
def menu_finds_the_actions_it_does_not_show(s):
    s.setup('A G{B*} C')
    state = s.js("const st = await openMenu(); await popupKeys('to the ri');"
                 "const { list } = await waitForPopup(s => s.list?.length === 1); await popupKeys('Enter'); return [st.list, list];")
    assert not any('to the right' in e for e in state[0]), state
    assert state[1] == ['>Move the group to the right, Alt+Shift+PageDown'], state
    s.js("await waitForPopupClosed(); await until(() => strip() === 'A C G{B*}', 'the move');")


@test
def menu_with_two_lines_of_groups_fits(s):
    s.setup('A* ' + ' '.join(f'Group_number_{n}{{T{n}}}' for n in range(10)))
    s.js("""
        await openMenu();
        const mm = popupBrowser().messageManager;
        const answer = new Promise(r => mm.addMessageListener('test:size', m => r(m.data)));
        mm.loadFrameScript('data:,' + encodeURIComponent(`{
          const d = content.document, list = d.getElementById('list'), chips = d.getElementById('chips');
          sendAsyncMessage('test:size', { list: [list.clientHeight, list.scrollHeight], chips: chips.offsetHeight });
        }`), false);
        const { list, chips } = await answer;
        if (chips !== 66 || list[0] !== list[1]) throw new Error('chips ' + chips + ', list ' + list);
    """)


@test
def menu_shows_its_labels_in_full(s):
    for spec in ('A* B G{C D}', 'G{A* B} C'):
        s.setup(spec)
        state = s.js("const st = await openMenu(); closePopups(); await waitForPopupClosed(); return st;")
        assert state['cutOff'] == [], state['cutOff']


@test
def popup_fits_on_a_low_screen(s):
    # With everything half as big again, 512 px are left of the 768 there are.
    s.setup('A* ' + ' '.join(f'G{n}{{T{n}}}' for n in range(12)))
    missing = s.js("""
        const pref = 'layout.css.devPixelsPerPx';
        Services.prefs.setStringPref(pref, '1.5');
        try {
          await sleep(500);
          const missing = [];
          for (const open of [openMenu, () => { command('go-to-group'); return waitForPopup(); }]) {
            await open();
            const b = popupBrowser();
            missing.push(Math.round(b.screenY + b.clientHeight - b.closest('panel').getOuterScreenRect().bottom));
            closePopups(); await waitForPopupClosed();
          }
          return missing;
        } finally {
          Services.prefs.clearUserPref(pref);
          await sleep(500);
        }
    """)
    # No more than the empty 16 px at the lower edge.
    assert max(missing) <= 16, missing


@test
def menu_dims_what_cannot_be_done(s):
    s.setup('A* B')
    state = s.js("return await openMenu();")
    assert state['chips'] == [], state
    assert [e for e in state['list'] if not e.startswith('x')] == [
        '>Create a group from the current tab, Alt+Shift+N', 'Move the current tab to a group, Alt+Shift+M',
        'Go to the next ungrouped tab, Alt+Shift+Right', 'Go to the previous ungrouped tab, Alt+Shift+Left',
        'Open the settings to change shortcuts'], state
    # The arrow keys skip the rest, and so does Enter after typing.
    s.js("await popupKeys('ArrowDown', 'ArrowDown', 'ArrowDown', 'ArrowDown');"
         "await waitForPopup(s => s.pointsAt === 'Open the settings to change shortcuts');"
         "await popupKeys('ArrowDown'); await waitForPopup(s => s.pointsAt.startsWith('Create'));"
         "await popupKeys('collapse'); const { list } = await waitForPopup(s => s.list?.length === 2);"
         "if (!list.every(e => e.startsWith('xCollapse'))) throw new Error(list);"
         "await popupKeys('Enter'); await sleep(200);"
         "if (!popupOpen()) throw new Error('Enter closed the popup');")
    s.expect('A* B')
    # In a group with everything else there is, all but one entry makes sense.
    # In one with a single tab, there is nothing to unload.
    s.setup('G{A*}')
    state = s.js("const st = await openMenu(); closePopups(); await waitForPopupClosed(); return st;")
    assert [e[1:].split(',')[0] for e in state['list'] if e.startswith('x')] == [
        'Go to the next group', 'Go to the previous group', 'Go to the next tab in the group',
        'Go to the previous tab in the group', 'Expand a group', 'Unload a group to free memory'], state
    s.setup('G{A* B}')
    state = s.js("return await openMenu();")
    assert [e[1:].split(',')[0] for e in state['list'] if e.startswith('x')] == [
        'Go to the next group', 'Go to the previous group', 'Expand a group'], state


@test
def menu_moves_between_its_columns(s):
    s.setup('G{A* C} H~{B}')
    s.js("await openMenu(); const at = text => waitForPopup(s => s.pointsAt.startsWith(text));"
         "await popupKeys('ArrowRight'); await at('Open a new tab');"
         "await popupKeys('ArrowDown', 'ArrowDown', 'ArrowLeft'); await at('Take');"
         "await popupKeys('ArrowLeft'); await at('Take');"
         "await popupKeys(...Array(5).fill('ArrowDown'), 'ArrowRight'); await at('Open the settings');"
         # With something typed, these keys move the cursor in the input box.
         "await popupKeys('ne', 'ArrowLeft', 'o'); await waitForPopup(s => s.input === 'noe');")


@test
def menu_finds_groups_by_name(s):
    s.setup('A* Work{B} Reading~{C}')
    state = s.js("await openMenu(); await popupKeys('READ'); return await waitForPopup(s => s.list?.length === 1);")
    assert state['list'] == ['>Go to Reading, collapsed, 1 tab, Ctrl+Shift+2'], state
    s.js("await popupKeys('Enter'); await until(() => tab('C').selected, 'go to Reading'); await waitForPopupClosed();")
    s.expect('A Work{B} Reading{C*}')


@test
def lists_start_with_the_best_match(s):
    # "rea" is in "Create a group" and "Bread" too, but not at the start.
    s.setup('A* Bread{B} Plan_reading{C} Reading{D}')
    s.js("gBrowser.tabGroups[1].label = 'Plan reading'; await sleep(200);")
    state = s.js("await openMenu(); await popupKeys('rea'); return await waitForPopup(s => s.input === 'rea' && s.list?.length === 4);")
    assert [e.split(',')[0] for e in state['list']] == [
        '>Go to Plan reading', 'Go to Reading', 'Create a group from the current tab', 'Go to Bread'], state
    s.js("await popupKeys('Escape'); await waitForPopupClosed();")
    state = s.js("command('move-to-group'); await waitForPopup(); await popupKeys('rea');"
                 "return await waitForPopup(s => s.input === 'rea' && s.list?.length === 4);")
    assert [e.split(',')[0] for e in state['list']] == [
        '>Plan reading', 'Reading', 'Bread', 'New group "rea"'], state


@test
def menu_keeps_its_size(s):
    s.setup('A* G{B}')
    first, *heights = s.js("""
        const { height } = await openMenu();
        const first = await popupRequest('test:first-height', 'test:first-height-is');
        await popupKeys('group'); const some = await waitForPopup(s => s.sections.length === 0);
        await popupKeys('qq'); const none = await waitForPopup(s => s.message);
        await popupKeys('Backspace', 'Backspace', ...Array(5).fill('Backspace'));
        const all = await waitForPopup(s => s.sections.length === 3);
        return [first, height, some.height, none.height, all.height];
    """)
    assert {f'{h}px' for h in heights} == {first}, (first, heights)


@test
def menu_shortcut_opens_the_settings_with_the_keyboard(s):
    s.setup('A*')
    s.js("await focusPage(); shortcut('Alt+Shift+G');"
         "await waitForPopup(s => s.title === 'Groupies'); await popupKeys('ArrowUp', 'Enter');"
         "await until(() => gBrowser.selectedBrowser.currentURI.spec.endsWith('/options.html'), 'the settings');"
         "await waitForPopupClosed();")


# ── Options page ────────────────────────────────────────────────────────────

COLLAPSE_ROW = 5  # order on the page: create, new tab, rename, move, take out, collapse, ...


@test
def options_records_and_verifies_a_shortcut(s):
    s.setup('A G{B* C}')
    s.js("await openOptions();")
    s.js(f"await optClick('.shortcut', {COLLAPSE_ROW});"
         "await optWait('Collapse', r => r.recording, 'recording');"
         "shortcut('Ctrl+Alt+K');"
         "await optWait('Collapse', r => r.status.startsWith('Saved'), 'saved');")
    got = s.js("return (await currentShortcuts())['collapse-group'];")
    assert got == 'Ctrl+Alt+K', got
    # The test press is reported, not acted on: the group must stay expanded.
    s.js("shortcut('Ctrl+Alt+K'); await optWait('Collapse', r => r.status === 'Works.', 'Works.');"
         "await sleep(1200);"
         "if (gBrowser.tabGroups[0].collapsed) throw new Error('the test press ran the command');")
    # From then on it is a normal shortcut again.
    s.js("gBrowser.selectedTab = tab('C'); await focusPage();"
         "shortcut('Ctrl+Alt+K'); await until(() => gBrowser.tabGroups[0].collapsed, 'collapse by the new key');")


@test
def options_rejects_bad_combinations(s):
    wanted = 'Include ⌘, ⌃ or ⌥.' if MAC else 'Include Ctrl or Alt.'
    s.js("await openOptions();")
    row = s.js(f"await optClick('.shortcut', {COLLAPSE_ROW});"
               "await optWait('Collapse', r => r.recording, 'recording');"
               "press('k');"
               "return await optWait('Collapse', r => r.kind === 'error', 'an error');")
    assert row['status'] == wanted, row
    row = s.js("press('K', ['Shift']); await sleep(200); return await optRow('Collapse');")
    assert row['status'] == wanted, row
    s.js("press('k', ['Control', 'Alt', 'Shift']);"
         "await optWait('Collapse', r => r.status === 'Use at most two modifier keys.', 'an error');")
    s.js("press('\"', ['Control', 'Shift']);"
         "await optWait('Collapse', r => r.status === 'That key cannot be used in a shortcut.', 'an error');")
    if not MAC:
        s.js("press('k', ['Meta']); await optWait('Collapse', r => r.status.includes('Super'), 'an error');")
    row = s.js("shortcut('Alt+Shift+N');"
               "return await optWait('Collapse', r => r.status.includes('already used for'), 'an error');")
    assert row['recording'], 'still recording after errors'
    s.js("press('Escape'); await optWait('Collapse', r => !r.recording && r.status === '', 'the end');")


@test
def options_with_the_keyboard(s):
    # Three checkboxes and one that is greyed out, then the shortcuts.
    s.js("await openOptions(); for (let i = 0; i < 4; i++) press('Tab');"
         "for (const key of ['Enter', ' ']) {"
         "  press(key); await optWait('Create', r => r.recording, 'recording');"
         "  press('Escape'); await optWait('Create', r => !r.recording && r.shortcut === 'Alt+Shift+N', 'the end');"
         "}"
         # Tab goes on to the next one, and the first keeps its shortcut.
         "press('Enter'); await optWait('Create', r => r.recording, 'recording'); press('Tab');"
         "await optWait('Create', r => !r.recording && r.shortcut === 'Alt+Shift+N', 'the end');"
         "press('Enter'); await optWait('Open a new tab', r => r.recording, 'recording the next one');")


@test
def options_backspace_removes_and_reset_restores(s):
    s.js("await openOptions();")
    s.js(f"await optClick('.shortcut', {COLLAPSE_ROW});"
         "await optWait('Collapse', r => r.recording, 'recording');"
         "press('Backspace');"
         "await optWait('Collapse', r => r.shortcut === 'Not set', 'Not set');")
    assert s.js("return (await currentShortcuts())['collapse-group'];") == ''
    row = s.js(f"await optClick('.reset', {COLLAPSE_ROW});"
               "return await optWait('Collapse', r => r.shortcut === 'Alt+Shift+Up', 'the default');")
    assert not row['reset'], 'Reset still offered for the default'
    assert s.js("return (await currentShortcuts())['collapse-group'];") == 'Alt+Shift+Up'


@test
def options_reset_does_not_take_a_shortcut_in_use(s):
    s.js("await setShortcut('collapse-group', 'Ctrl+Alt+K'); await setShortcut('expand-group', 'Alt+Shift+Up');"
         "await openOptions();")
    row = s.js(f"await optClick('.reset', {COLLAPSE_ROW});"
               "return await optWait('Collapse', r => r.kind === 'error', 'an error');")
    assert row['status'] == 'Alt+Shift+Up is already used for "Expand a group".', row
    assert row['shortcut'] == 'Ctrl+Alt+K', row


@test
def options_warns_about_a_shortcut_firefox_keeps(s):
    # This one shows or hides the bookmarks toolbar; Firefox's own key wins.
    s.js("await openOptions();")
    row = s.js(f"await optClick('.shortcut', {COLLAPSE_ROW});"
               "await optWait('Collapse', r => r.recording, 'recording');"
               "shortcut(args[0]);"
               "await optWait('Collapse', r => r.status.startsWith('Saved'), 'saved');"
               "shortcut(args[0]);"
               "return await optWait('Collapse', r => r.status.startsWith('Nothing arrived'), 'the warning');",
               'Command+Shift+B' if MAC else 'Ctrl+Shift+B')
    assert row['kind'] == 'error', row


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
         "gBrowser.selectedTab = tab('B'); await focusPage();"
         "shortcut('Ctrl+Alt+K');"
         "await until(() => gBrowser.tabGroups[0].collapsed, 'collapse in another tab');")


@test
def options_another_change_ends_the_test_press(s):
    s.setup('G{A* C}')
    first, second = s.js(f"""
        const page = await openOptions();
        gBrowser.addTabGroup([page], {{ label: 'S' }}); await sleep(300);
        for (const [label, index, keys] of [['Collapse', {COLLAPSE_ROW}, 'Ctrl+Alt+K'], ['Expand', {COLLAPSE_ROW + 1}, 'Ctrl+Alt+J']]) {{
          await optClick('.shortcut', index); await optWait(label, r => r.recording, 'recording');
          shortcut(keys); await optWait(label, r => r.status.startsWith('Saved. Press'), 'saved');
        }}
        const first = (await optRow('Collapse')).status;
        shortcut('Ctrl+Alt+J'); await optWait('Expand', r => r.status === 'Works.', 'the test press of the second');
        // The first one is in use already.
        shortcut('Ctrl+Alt+K'); await until(() => page.group.collapsed, 'collapse');
        return [first, (await optRow('Collapse')).status];
    """)
    assert first == second == 'Saved.', (first, second)


@test
def options_menu_shortcut_is_confirmed_by_the_menu(s):
    s.setup('A* G{B}')
    before, after = s.js("""
        await openOptions();
        const { rows } = await optState();
        const menu = 'Open the Groupies menu';
        await optClick('.shortcut', rows.findIndex(r => r.label === menu));
        await optWait(menu, r => r.recording, 'recording');
        shortcut('Ctrl+Alt+K');
        await optWait(menu, r => r.status.startsWith('Saved'), 'saved');
        // Another list on the page, and the menu in another tab.
        command('move-to-group');
        await waitForPopup();
        closePopups();
        await waitForPopupClosed();
        const page = gBrowser.selectedTab;
        gBrowser.selectedTab = tab('A');
        await openMenu();
        closePopups();
        await waitForPopupClosed();
        gBrowser.selectedTab = page;
        await sleep(300);
        const before = (await optRow(menu)).status;
        page.linkedBrowser.focus();
        shortcut('Ctrl+Alt+K');
        await waitForPopup(s => s.title === 'Groupies');
        closePopups();
        await sleep(200);
        return [before, (await optRow(menu)).status];
    """)
    assert before.startswith('Saved') and after == 'The menu opened.', (before, after)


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


@test
def options_lists_the_group_shortcuts_in_their_own_box(s):
    s.js("await openOptions();")
    rows = s.js("return (await optState()).rows;")
    going = [(r['label'], r['shortcut']) for r in rows if r['box'] == 'group-shortcuts']
    assert going == [('Go to a group', 'Alt+Shift+0'), ('Go to the next group', 'Alt+Shift+X'),
                     ('Go to the previous group', 'Alt+Shift+Z'), ('Go to the next tab in the group', 'Alt+Shift+Right'),
                     ('Go to the previous tab in the group', 'Alt+Shift+Left')] + [
        (f'Go to group {n}', f'Ctrl+Shift+{n}') for n in range(1, 9)] + [
        ('Go to the last group', 'Alt+Shift+End')], going
    toggles = [(r['label'], r['shortcut']) for r in rows if r['box'] == 'toggle-shortcuts']
    assert toggles == [(f'Collapse or expand group {n}', f'Alt+Shift+{n}') for n in range(1, 9)] + [
        ('Collapse or expand the last group', 'Alt+Shift+9')], toggles
    assert not any(r['reset'] for r in rows), 'Reset offered for a default'
    others = [r['label'] for r in rows if r['box'] == 'shortcuts']
    assert len(others) == 15 and others[-1] == 'Open the Groupies menu', others


@test
def options_shows_the_version_and_where_to_get_help(s):
    version, footer = s.js("await openOptions(); return [ext.version, (await optState()).footer];")
    assert footer[0] == [f'Groupies {version}', None], footer
    assert [(text, url.startswith('https://github.com/simddev/Groupies/')) for text, url in footer[1:]] == [
        ('Guide', True), ('Report a problem', True)], footer


@test
def options_links_lead_to_sections_of_the_guide(s):
    page, guide = (open(os.path.join(os.path.dirname(HERE), *path), encoding='utf-8').read()
                   for path in (('extension', 'options.html'), ('docs', 'guide.md')))
    # The way GitHub makes a link from a heading.
    sections = [re.sub(r'[^\w -]', '', h.lower()).replace(' ', '-') for h in re.findall(r'^#+ (.+)$', guide, re.M)]
    links = re.findall(r'guide\.md#([^"]+)"', page) + re.findall(r'\]\(#([^)]+)\)', guide)
    assert 'when-a-shortcut-does-nothing' in links and set(links) <= set(sections), (links, sections)


@test
def options_opens_the_list_of_all_add_ons(s):
    # Firefox gives the list the focus once it has loaded. On a slow computer, it
    # would otherwise come to the front in the middle of the next test.
    s.js("await openOptions(); await optClick('#firefox-editor', 0);"
         "const view = () => gBrowser.selectedBrowser.contentWindow?.gViewController?.currentViewId;"
         "await until(() => view()?.startsWith('addons://shortcuts/'), 'the list of Firefox');")


@test
def options_ask_name_setting(s):
    s.js("await setOption('askName', true); await openOptions();")
    state = s.js("return await optState();")
    assert state['checks'] == {'askName': True, 'collapseOthers': False, 'collapseAlways': False,
                               'leaveCollapsed': False}, state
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


@test
def options_collapse_others_setting(s):
    s.js("await openOptions(); await optClick('#collapseOthers', 0); await sleep(300);")
    assert s.js("return getOption('collapseOthers');") is True
    s.setup('A* G{B} H{C}')
    s.js("command('group-1'); await until(() => gBrowser.tabGroups[1].collapsed, 'the other group to collapse');")
    s.expect('A G{B*} H~{C}')


@test
def options_collapse_always_setting(s):
    # It is there only for those who have the one above it.
    states = s.js("""
        const states = [];
        const look = async () => { await sleep(300); const { checks, greyedOut } = await optState(); states.push([checks.collapseAlways, greyedOut]); };
        await openOptions(); await look();
        for (const box of ['collapseOthers', 'collapseAlways', 'collapseOthers', 'collapseOthers']) { await optClick('#' + box, 0); await look(); }
        return states;
    """)
    greyed_out = ['collapseAlways']
    assert states == [[False, greyed_out], [False, []], [True, []], [True, greyed_out], [True, []]], states
    s.setup('A* G{B} H{C}')
    s.js("gBrowser.selectedTab = tab('B'); await until(() => gBrowser.tabGroups[1].collapsed, 'the other group to collapse');")
    s.expect('A G{B*} H~{C}')
    # The page shows what is stored when it opens.
    s.js("await setOption('collapseOthers', false); await openOptions();")
    state = s.js("return await optState();")
    assert state['checks']['collapseAlways'] and state['greyedOut'] == greyed_out, state


@test
def options_leave_collapsed_setting(s):
    s.js("await openOptions(); await optClick('#leaveCollapsed', 0); await sleep(300);")
    assert s.js("return getOption('leaveCollapsed');") is True
    s.setup('A G{B*}')
    s.js("command('collapse-group'); await until(() => tab('A').selected, 'another tab');")
    s.expect('A* G~{B}')


# ── Default shortcuts ───────────────────────────────────────────────────────

RELOAD = """
const { AddonManager } = ChromeUtils.importESModule('resource://gre/modules/AddonManager.sys.mjs');
const { requestedLocales, availableLocales } = Services.locale;
const names = Object.keys(ext.manifest.commands);

// Starts the extension again, as Firefox does when it starts itself and after
// an update. Returns the shortcuts that are not the ones in the manifest.
async function restart(language = 'en-US') {
  Services.locale.availableLocales = [language, ...availableLocales];
  Services.locale.requestedLocales = [language];
  try {
    await (await AddonManager.getAddonByID(ext.id)).reload();
    await sleep(700);
  } finally {
    Services.locale.availableLocales = availableLocales;
    Services.locale.requestedLocales = requestedLocales;
  }
  const now = Object.entries(await currentShortcuts());
  return Object.fromEntries(now.filter(([name, keys]) => keys !== ext.manifest.commands[name].suggested_key.default));
}

// As if Groupies had last looked at the defaults with these in its manifest.
async function settledBefore(language, manifest) {
  await setOption('settled', { language, manifest, defaults: manifest });
}

async function resetShortcuts() {
  for (const name of names) await WebExtensionPolicy.getByID(ext.id).extension.shortcuts.resetCommand(name);
}
"""


@test
def defaults_for_macos_follow_the_rule(s):
    # Control+Command types nothing in a text field, unlike Option+Shift.
    problems = s.js("""
        const { ShortcutUtils } = ChromeUtils.importESModule('resource://gre/modules/ShortcutUtils.sys.mjs');
        const problems = [];
        for (const [name, { suggested_key: keys }] of Object.entries(ext.manifest.commands)) {
          if (toMac(keys.default) !== keys.mac || fromMac(keys.mac) !== keys.default) problems.push([name, keys]);
          if (ShortcutUtils.validate(keys.mac, { extensionManifest: true }) !== ShortcutUtils.IS_VALID) problems.push([keys.mac, 'not valid']);
        }
        return problems;
    """)
    assert not problems, problems


@test_menu_letters
def defaults_avoid_the_menu_letters_of_the_language(s):
    # In French, Alt+Shift+N and Alt+Shift+M open menus.
    s.setup('A*')
    french, chosen, german, english = s.js(RELOAD + """
        try {
          const french = await restart('fr');
          // Somebody who wants the old key anyway keeps it.
          await setShortcut('new-group', 'Alt+Shift+N');
          const chosen = await restart('fr');
          // Another language: C, L and X open menus, but not N and M.
          await setShortcut('new-group', 'Alt+Shift+I');
          return [french, chosen, await restart('de'), await restart()];
        } finally { await resetShortcuts(); }
    """)
    assert french == {'new-group': 'Alt+Shift+Q', 'move-to-group': 'Alt+Shift+J'}, french
    assert chosen == {'move-to-group': 'Alt+Shift+J'}, chosen
    # What the user has chosen stays.
    chosen = {'new-group': 'Alt+Shift+I'}
    assert german == {**chosen, 'new-tab': 'Alt+Shift+Q', 'rename-group': 'Alt+Shift+F',
                      'next-group': 'Alt+Shift+J'}, german
    assert english == chosen, english


@test_menu_letters
def options_reset_restores_the_key_for_the_language(s):
    # Firefox itself knows only the one in the manifest, which opens a menu here.
    s.setup('A*')
    try:
        s.js(RELOAD + """
            win.localesBefore = { availableLocales, requestedLocales };
            Services.locale.availableLocales = ['fr', ...availableLocales];
            Services.locale.requestedLocales = ['fr'];
            await (await AddonManager.getAddonByID(ext.id)).reload(); await sleep(700);
            await setShortcut('new-group', 'Ctrl+Alt+K');
        """)
        row = s.js("await openOptions(); await optClick('.reset', 0);"
                   "return await optWait('Create', r => r.shortcut !== 'Ctrl+Alt+K' && r.status.startsWith('Saved'), 'the default');")
        assert row['shortcut'] == 'Alt+Shift+Q' and not row['reset'], row
    finally:
        s.js("Object.assign(Services.locale, win.localesBefore);" + RELOAD + "await resetShortcuts(); await restart();")


@test
def defaults_work_out_in_every_language(s):
    problems = s.js("""
        const source = await (await win.fetch(ext.baseURI.resolve('defaults.js'))).text();
        const sandbox = new Components.utils.Sandbox(win);
        sandbox.commands = JSON.stringify(ext.manifest.commands);
        Components.utils.evalInSandbox(`
          let language;
          const platform = Promise.resolve('linux');
          const browser = { runtime: { getManifest: () => ({ commands: JSON.parse(commands) }) },
                            i18n: { getUILanguage: () => language } };
          ${source}
          async function check() {
            const problems = [];
            // With C and K taken by the user, English needs spare letters as well.
            const taken = [{ name: 'collapse-group', shortcut: 'Alt+Shift+C' },
                           { name: 'expand-group', shortcut: 'Alt+Shift+K' }];
            for (language of ['en-US', ...Object.keys(MENU_LETTERS)]) {
              const letters = MENU_LETTERS[language] ?? 'FEVSBPTH';
              for (const settled of [[], taken]) {
                const defaults = await defaultShortcuts(settled);
                for (const { name } of settled) delete defaults[name];
                const keys = [...Object.values(defaults), ...settled.map(c => c.shortcut)];
                if (new Set(keys).size !== keys.length) problems.push(language + ' has a key twice');
                for (const key of Object.values(defaults)) {
                  if (!/^(Alt|Ctrl)[+]Shift[+]([A-Z0-9]|Up|Down|Left|Right|PageUp|PageDown|Home|End|Insert|Delete)$/.test(key)
                      || (/^Alt[+]Shift[+][A-Z]$/.test(key) && letters.includes(key.at(-1)))) {
                    problems.push(language + ' ' + key);
                  }
                }
              }
            }
            return JSON.stringify([Object.keys(MENU_LETTERS).length, problems]);
          }`, sandbox, 'latest', 'defaults.js', 1, false);
        return JSON.parse(await sandbox.check());
    """)
    assert problems[0] > 50 and problems[1] == [], problems


@test
def defaults_know_the_menus_of_this_browser(s):
    # LibreWolf has all of its languages built in, Firefox only its own.
    languages, problems = s.js("""
        const registry = L10nRegistry.getInstance();
        const menus = [...win.document.querySelectorAll('#main-menubar > menu')].map(m => m.dataset.l10nId);
        const source = await (await win.fetch(ext.baseURI.resolve('defaults.js'))).text();
        const sandbox = new Components.utils.Sandbox(win);
        Components.utils.evalInSandbox(`const platform = null; const browser = null; ${source}
          function known(language) { return MENU_LETTERS[language] ?? ENGLISH_MENU_LETTERS; }`,
          sandbox, 'latest', 'defaults.js', 1, false);
        const languages = registry.getAvailableLocales();
        const problems = [];
        for (const language of languages) {
          const bundles = [...registry.generateBundlesSync([language, 'en-US'], ['browser/menubar.ftl'])];
          for (const menu of menus) {
            const bundle = bundles.find(b => b.hasMessage(menu));
            const key = bundle.getMessage(menu).attributes?.accesskey;
            const letter = key ? bundle.formatPattern(key).toUpperCase() : '';
            if (/[A-Z]/.test(letter) && !sandbox.known(language).includes(letter)) problems.push([language, menu, letter]);
          }
        }
        return [languages.length, problems];
    """)
    assert languages and not problems, problems


@test
def an_update_does_not_take_a_key_from_the_user(s):
    # Commands that an update adds, with keys that are in use already.
    s.setup('A*')
    after, again = s.js(RELOAD + """
        try {
          await setShortcut('collapse-group', 'Alt+Shift+C');
          await setShortcut('expand-group', 'Alt+Shift+1');
          await setShortcut('close-group', 'Alt+Shift+Home');
          const known = names.filter(n => !/^(new-tab|toggle-.*)$/.test(n));
          await settledBefore('en-US', Object.fromEntries(known.map(n => [n, manifestKey(n)])));
          const after = await restart();
          // Clearing a shortcut is a choice as well.
          await setShortcut('new-tab', '');
          return [after, await restart()];
        } finally { await resetShortcuts(); }
    """)
    user = {'collapse-group': 'Alt+Shift+C', 'expand-group': 'Alt+Shift+1', 'toggle-group-1': '',
            'close-group': 'Alt+Shift+Home', 'toggle-all-groups': ''}
    # There are spare letters only for Windows and Linux.
    assert after == {**user, 'new-tab': '' if MAC else 'Alt+Shift+Q'}, after
    assert again == {**user, 'new-tab': ''}, again


@test_menu_letters
def an_update_checks_a_default_it_changes(s):
    # In Finnish, K, M and N open menus.
    s.setup('A*')
    after = s.js(RELOAD + """
        try {
          const keys = Object.fromEntries(names.map(n => [n, manifestKey(n)]));
          await settledBefore('fi', { ...keys, ungroup: 'Alt+Shift+U' });
          return await restart('fi');
        } finally { await resetShortcuts(); }
    """)
    # As on a new profile: M and N would have been given by mistake.
    assert after == {'new-group': 'Alt+Shift+Q', 'move-to-group': 'Alt+Shift+F', 'ungroup': 'Alt+Shift+J'}, after


@test_menu_letters
def an_update_replaces_a_default_that_opens_a_menu(s):
    # Groupies 0.3.0 did not know the Profiles menu, which is on R in Slovak.
    s.setup('A*')
    first, after, chosen = s.js(RELOAD + """
        try {
          const first = await restart('sk');
          const settled = await getOption('settled');
          await setShortcut('remove-from-group', 'Alt+Shift+R');
          await setOption('settled', { ...settled, defaults: { ...settled.defaults, 'remove-from-group': 'Alt+Shift+R' } });
          const after = await restart('sk');
          // Somebody who wants R anyway keeps it.
          await setShortcut('remove-from-group', 'Alt+Shift+R');
          return [first, after, await restart('sk')];
        } finally { await resetShortcuts(); }
    """)
    assert first == {'new-group': 'Alt+Shift+Q', 'remove-from-group': 'Alt+Shift+F', 'previous-group': 'Alt+Shift+J'}, first
    assert after == first, after
    assert 'remove-from-group' not in chosen, chosen


@test_menu_letters
def an_update_remembers_the_letters_it_gave(s):
    s.setup('A*')
    french, updated, english = s.js(RELOAD + """
        try {
          const french = await restart('fr');
          const settled = await getOption('settled');
          await setOption('settled', { ...settled, manifest: { ...settled.manifest, 'go-to-group': 'Alt+Shift+J' } });
          return [french, await restart('fr'), await restart()];
        } finally { await resetShortcuts(); }
    """)
    assert french and updated == french, (french, updated)
    # So they are still open to change in another language.
    assert english == {}, english


def start_browser():
    """Starts a browser with Groupies in it that is ready for the tests."""
    b = Browser(BINARY)
    try:
        b.context('chrome')
        b.install_addon(EXT)
        time.sleep(0.5)
        s = Session(b)
        s.js('await waitForStart();')
        # The first command in a new browser can take two seconds, all others
        # take milliseconds.
        s.setup('G{A*}')
        s.js("command('collapse-group'); await until(() => gBrowser.tabGroups[0].collapsed, 'the first command', 15000);")
        return s
    except Exception:
        b.quit()
        raise


def run(tests):
    """Runs the tests one after the other in the same browser. When one fails,
    the browser may hang or have a window too many, so the next gets a new one."""
    failed = 0
    s = start_browser()
    try:
        print(s.js("return `${Services.appinfo.name} ${Services.appinfo.version}, ${Services.appinfo.OS}`;"))
        for fn in tests:
            start = time.time()
            try:
                s.js('await startClean();')
                fn(s)
                print(f'PASS  {fn.__name__} ({time.time() - start:.1f} s)')
            except Exception as e:
                failed += 1
                print(f'FAIL  {fn.__name__}\n      {str(e).strip()[:1500]}')
                s.b.quit()
                s = start_browser()
            sys.stdout.flush()
    finally:
        s.b.quit()
    return len(tests) - failed, failed


def run_side_by_side(jobs, words):
    """Splits the tests over several browsers that run at the same time."""
    command = [sys.executable, os.path.abspath(__file__), *words]
    parts = [subprocess.Popen([*command, f'--part={n}/{jobs}'], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, encoding='utf-8') for n in range(jobs)]
    passed = failed = 0
    browser = None
    for part in parts:
        *lines, summary = part.communicate()[0].rstrip().split('\n')
        # Every part starts with the browser it ran in; once is enough.
        if lines and lines[0] == browser:
            del lines[0]
        elif lines:
            browser = lines[0]
        counts = re.fullmatch(r'(\d+) passed, (\d+) failed', summary)
        if counts:
            passed += int(counts[1])
            failed += int(counts[2])
        else:
            failed += 1
            lines.append(summary)
        print('\n'.join(lines).rstrip())
    return passed, failed


def main():
    sys.stdout.reconfigure(encoding='utf-8')  # not what Windows starts with
    parser = argparse.ArgumentParser(description='End-to-end tests for Groupies.')
    parser.add_argument('words', nargs='*', help='run only the tests whose names contain one of these')
    parser.add_argument('-j', dest='jobs', type=int, default=1, metavar='N', help='split the tests over N browsers')
    parser.add_argument('--part', default='0/1', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.jobs > 1:
        passed, failed = run_side_by_side(args.jobs, args.words)
    else:
        part, parts = map(int, args.part.split('/'))
        tests = [t for t in TESTS if not args.words or any(w in t.__name__ for w in args.words)]
        passed, failed = run(tests[part::parts])
    print(f'\n{passed} passed, {failed} failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
