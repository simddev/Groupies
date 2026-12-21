# Groupies

<p align="center">
  <img src="docs/popups.png" alt="Groupies popups - moving a tab to a group, naming a new group, and the menu" width="860">
</p>

Keyboard shortcuts for Firefox tab groups. Create, collapse, expand, ungroup
and close groups, jump between them, and move tabs in and out of them, without
touching the mouse. Works in Firefox and LibreWolf.

## What it does

| Default shortcut | Action |
|---|---|
| **Alt+Shift+N** | Create a group from the current tab |
| **Alt+Shift+M** | Move the current tab to a group |
| **Alt+Shift+R** | Take the current tab out of its group |
| **Alt+Shift+Up** | Collapse a group |
| **Alt+Shift+Down** | Expand a group |
| **Alt+Shift+U** | Close a group but keep its tabs |
| **Alt+Shift+W** | Close a group and its tabs |
| **Alt+Shift+1** to **8** | Collapse or expand group 1 to 8 |
| **Alt+Shift+9** | Collapse or expand the last group |
| **Ctrl+Shift+1** to **8** | Go to group 1 to 8 |
| **Ctrl+Shift+9** | Go to the last group |
| **Alt+Shift+0** | Go to a group, chosen from a list |
| **Alt+Shift+G** | Open the Groupies menu |

On macOS, the shortcuts that go to a group by number use **⌃** (Control)
instead of **Ctrl**. Every shortcut can be changed or removed.

### Groups by number

Groups count from the left, in the window you are in.

- **Alt+Shift** and a number collapses the group, or expands it if it is
  collapsed. You stay on the tab you are on.
- **Ctrl+Shift** and a number takes you to the group: to the tab you used last
  in it, or to its first tab if you have not used any yet. Press it again
  inside the group to go to the first tab. A collapsed group expands.

The lists that collapse, expand and go to a group show each group's number
shortcut next to it.

### The current group, or a list

Collapse, expand and both kinds of close act straight away on the group of
the current tab. When that is not possible, because the tab is not in a group
or its group is already collapsed or expanded, a small list of the window's
groups opens instead:

- Type to filter it, **Up**/**Down** to move, **Enter** to choose, **Esc** to close.
- Collapse lists the expanded groups, Expand the collapsed ones.
- Groups appear in tab strip order, with their color and number of tabs. A
  hollow dot marks a collapsed group.

### Moving tabs

Move to group always opens the list, with every group of the window except
the tab's own. Below the groups:

- **New group** moves the tab into a new group. When no group matches what
  you typed, **Enter** creates the new group with that name.
- **Take the tab out of its group** is there when the tab is in a group.

Tabs selected with **Ctrl**+click (**⌘**+click on macOS) or **Shift**+click in
the tab strip go together. The same goes for creating a group and taking tabs
out of their groups.

### New groups

A new group starts where the tab is, the way Firefox's own Add Tab to New
Group does it. Groupies then asks for a name and a color: type the name, press
**Tab** to get to the colors, choose one with the arrow keys and press
**Enter**. Both apply as you go, so **Esc** keeps what you have so far.

To create groups without the question, turn off **Ask for a name and color
when creating a group** in the settings.

### Closing groups

**Close a group but keep its tabs** ungroups the tabs and leaves them where
they are, in the same order.

**Close a group and its tabs** closes every tab of the group. Firefox keeps a
group whose tabs all close together, just as when you select them and close
them yourself: **Ctrl+Shift+T** brings it back with all its tabs, and it is
listed under Recent tab groups in the tab list at the end of the tab strip
until you reopen it or delete it there. If the group holds every tab of the
window, Groupies leaves a new tab behind so the window stays open, like
Firefox's own Delete Group.

### Toolbar button

The Groupies button lists all the actions with their shortcuts. **Up**/**Down**
and **Enter** run one, and **Settings** at the bottom opens the settings.
**Alt+Shift+G** opens the same menu from the keyboard.
Firefox puts new extensions in the Extensions menu (the puzzle piece); pin
Groupies from there to keep the button on the toolbar.

## Changing the shortcuts

Open the settings with **Settings** in the Groupies menu, or in `about:addons`
from the **...** menu of Groupies → Preferences (Options on Windows). Click a
shortcut and press the keys you want instead. **Backspace** removes the
shortcut, **Esc** cancels, and **Reset** goes back to the default.

Firefox's rules for extension shortcuts apply: include **Ctrl** or **Alt**
(**⌘**, **⌃** or **⌥** on macOS) and use at most two modifier keys. Function
keys work on their own.

After a change, Groupies asks you to press the new shortcut once, on the
settings page. Firefox saves any well-formed shortcut, even one that Firefox
itself or your desktop already uses, and such a shortcut never reaches the
extension. The test press shows whether it does. If nothing arrives within ten
seconds, the settings page says so, and it is best to pick another
combination. In any other tab the shortcut does its job as usual.

Firefox's own editor works as well: `about:addons` → gear icon → Manage
Extension Shortcuts.

## Requirements

- Firefox 142 or newer, or LibreWolf. Desktop only, as Firefox for Android has
  no tab groups.
- Tab groups turned on. They are on by default. If the tab context menu has no
  Add Tab to New Group, set `browser.tabs.groups.enabled` to `true` in
  `about:config`.

## Installation

Install Groupies from
[Firefox Add-ons](https://addons.mozilla.org/firefox/addon/groupies/).

To use it in private windows, allow it there: `about:addons` → Groupies →
Run in Private Windows → Allow.

> **Developers:** you can load the extension without installing it by going to
> `about:debugging` → This Firefox → Load Temporary Add-on and selecting
> `extension/manifest.json`. Temporary add-ons are removed when the browser
> closes.

## Building and testing

There is no build step. The `extension` folder is the extension as it gets
installed.

```bash
# End-to-end tests in a headless LibreWolf or Firefox
python3 tests/run.py

# Only the tests whose names contain one of the words
python3 tests/run.py picker options

# Regenerate the screenshots in docs/ (needs Pillow)
python3 tests/screenshots.py

# Lint the extension the way addons.mozilla.org checks it
npx web-ext lint --source-dir extension
```

The tests start the browser with a fresh profile and the extension installed
as a temporary add-on, then drive it over Marionette with real key presses:
the shortcuts themselves, typing in the popup, and recording shortcuts on the
settings page. They need Python 3.8 or newer and no other packages.
`GROUPIES_BROWSER` picks the browser binary; by default it is `librewolf`, or
`firefox`, from `PATH`.

## Known limitations

- **One-tab groups come back as a tab.** Firefox keeps a group closed with its
  tabs only if it had two or more tabs. **Ctrl+Shift+T** brings back a
  one-tab group as a plain tab.

- **No closed groups in private windows.** Firefox does not keep tab groups
  from private windows, so a group closed there cannot be brought back as a
  group.

- **Some shortcuts never arrive.** Firefox and the desktop keep certain key
  combinations for themselves. The settings page catches these with its test
  press, but only when you change a shortcut there.

- **Other extensions can use the same keys.** Multi-Account Containers, for
  example, may use **Ctrl+Shift** with a number too. If a shortcut does the
  wrong thing, change it in one of the two.

- **Menu letters come first.** On Windows and Linux, **Alt** with a letter
  opens the menu bar menu that has that letter underlined, even with **Shift**
  held. In English these are F, E, V, S, B, T and H, which no default uses,
  but other languages underline other letters: in French, for example,
  **Alt+Shift+N** and **Alt+Shift+M** open menus. If a shortcut opens a menu
  instead of doing its job, give it another key in the settings.

## Project structure

```
extension/              The WebExtension, installed as it is
  manifest.json         MV2 manifest; extension ID: groupies@localhost
  background.js         Shortcuts, group actions, and what the popup shows
  popup.html/.js/.css   The group list, the name and color form, and the menu
  options.html/.js/.css Settings page: shortcut recorder and options
  shared.js             Shortcut display, shared by the popup and settings
  colors.css            Theme colors and Firefox's tab group colors
  icons/groupies.svg    Icon

tests/                  End-to-end tests, Python with no packages to install
  run.py                The test suite
  helpers.js            Browser-side helpers the tests run with
  marionette.py         Minimal Marionette client
  screenshots.py        Regenerates the images in docs/

docs/                   Screenshots for this README and the add-on listing
```

## License

GNU General Public License v3 - see [LICENSE](LICENSE).

## Issues

Bug reports and ideas are welcome in the
[GitHub issues](https://github.com/simddev/Groupies/issues).
