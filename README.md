# <img src="extension/icons/groupies.svg" alt="" width="40" align="top"> Groupies

[![Firefox Add-ons](https://img.shields.io/amo/v/groupies?label=Firefox%20Add-ons)](https://addons.mozilla.org/firefox/addon/groupies/)
[![Tests](https://github.com/simddev/Groupies/actions/workflows/tests.yml/badge.svg?branch=main&event=push)](https://github.com/simddev/Groupies/actions/workflows/tests.yml)

Keyboard shortcuts for Firefox tab groups. Create, rename, collapse, expand,
move, unload, ungroup and close groups, jump between them, open new tabs in
them, and move tabs in and out of them, without touching the mouse. Works in
Firefox and LibreWolf.

<p align="center">
  <img src="docs/popups.png" alt="Groupies: the menu, moving a tab to a group, and naming a new group" width="860">
</p>

## Installation

Install Groupies from
[Firefox Add-ons](https://addons.mozilla.org/firefox/addon/groupies/). Then press
**Alt+Shift+G**, or **⌃⌘G** on macOS, for a menu with everything it can do.

It needs Firefox 142 or newer, or LibreWolf, on a computer: Firefox for Android
does not let add-ons use its tab groups. If the tab context menu has no Add Tab to
New Group, tab groups are turned off: set `browser.tabs.groups.enabled` to `true`
in `about:config`.

## Shortcuts

| Windows, Linux | macOS | Action |
|---|---|---|
| **Alt+Shift+G** | **⌃⌘G** | Open the Groupies menu |
| **Alt+Shift+N** | **⌃⌘N** | Create a group from the current tab |
| **Alt+Shift+C** | **⌃⌘C** | Open a new tab in the current group |
| **Alt+Shift+L** | **⌃⌘L** | Rename a group or change its color |
| **Alt+Shift+M** | **⌃⌘M** | Move the current tab to a group |
| **Alt+Shift+R** | **⌃⌘R** | Take the current tab out of its group |
| **Alt+Shift+Up** | **⌃⌘↑** | Collapse a group |
| **Alt+Shift+Down** | **⌃⌘↓** | Expand a group |
| **Alt+Shift+1** to **8** | **⌃⌘1** to **8** | Collapse or expand group 1 to 8 |
| **Alt+Shift+9** | **⌃⌘9** | Collapse or expand the last group |
| **Alt+Shift+Home** | **⌃⌘A** | Collapse or expand all groups |
| **Ctrl+Shift+1** to **8** | **⌃⇧1** to **8** | Go to group 1 to 8 |
| **Alt+Shift+End** | **⌃⇧9** | Go to the last group |
| **Alt+Shift+0** | **⌃⌘0** | Go to a group, chosen from a list |
| **Alt+Shift+X** | **⌃⌘X** | Go to the next group |
| **Alt+Shift+Z** | **⌃⌘Z** | Go to the previous group |
| **Alt+Shift+Right** | **⌃⌘→** | Go to the next tab in the group |
| **Alt+Shift+Left** | **⌃⌘←** | Go to the previous tab in the group |
| **Alt+Shift+PageUp** | **⌃⌘⇞** | Move the group to the left |
| **Alt+Shift+PageDown** | **⌃⌘⇟** | Move the group to the right |
| **Alt+Shift+Insert** | **⌃⌘O** | Move a group, also to another window |
| **Alt+Shift+Delete** | **⌃⌘U** | Unload a group to free memory |
| **Alt+Shift+K** | **⌃⌘K** | Close a group but keep its tabs |
| **Alt+Shift+W** | **⌃⌘W** | Close a group and its tabs |

On Windows and Linux, some letters are different when Firefox is not in English,
because **Alt** with an underlined letter opens a menu. The menu and the settings
show the shortcuts you have, and every one of them can be changed or removed.

## How it works

- **It acts on the group you are in.** When that is not possible, a list of the
  window's groups opens: type a name or a number, and press **Enter**.
- **Groups have numbers**, counted from the left. The menu and the lists show them.
- **Going to a group** takes you to the tab you used last in it.
- **Closing a group** with its tabs can be undone with **Ctrl+Shift+T**, or
  **⌘⇧T** on macOS. To undo ungrouping, press its shortcut again and **Enter**.
- **One expanded group at a time**, if you like: turn that on in the settings, and
  the others collapse when you go to a group.
- **The settings** test each new shortcut, because Firefox, another add-on or the
  desktop may already use it.

The [guide](docs/guide.md) explains everything in detail, and what to do
[when a shortcut does nothing](docs/guide.md#when-a-shortcut-does-nothing).
Groupies collects no data, and its only permissions are to see and change tab
groups and to store its settings.

## Development

There is no build step. The `extension` folder is the extension as it gets
installed. To try a change, go to `about:debugging` → This Firefox → Load
Temporary Add-on and select `extension/manifest.json`. Temporary add-ons are
removed when the browser closes.

```bash
# End-to-end tests in a headless LibreWolf or Firefox
python3 tests/run.py

# The same in four browsers side by side, about a minute in all
python3 tests/run.py -j 4

# Only the tests whose names contain one of the words
python3 tests/run.py picker options

# Regenerate the table of menu letters in extension/defaults.js, from a folder
# with Firefox's language packs
python3 tests/menu_letters.py langpacks/

# Regenerate the screenshots in docs/ (needs Pillow)
python3 tests/screenshots.py

# Lint the extension the way addons.mozilla.org checks it
npx web-ext lint --source-dir extension
```

The tests start the browser with a fresh profile and the extension installed
as a temporary add-on, then drive it over Marionette with real key presses:
the shortcuts themselves, typing in the popup, and recording shortcuts on the
settings page. They need Python 3.8 or newer and no other packages.
`GROUPIES_BROWSER` picks the browser binary.

GitHub runs them on Linux, Windows and macOS after every push, and also with the
oldest Firefox that Groupies supports and with the next one, Firefox Beta.

```
extension/              The WebExtension, installed as it is
  manifest.json         MV2 manifest; extension ID: groupies@localhost
  background.js         Shortcuts and what they do with tabs and groups
  popup.html/.js/.css   The menu, the lists, and the name and color form
  options.html/.js/.css Settings page: shortcut recorder and options
  shared.js             What several of these need
  defaults.js           Default shortcuts that work in the language of Firefox
  colors.css            Theme colors and Firefox's tab group colors
  icons/groupies.svg    Icon

tests/                  End-to-end tests, Python with no packages to install
  run.py                The test suite
  helpers.js            Browser-side helpers the tests run with
  marionette.py         Minimal Marionette client
  menu_letters.py       Prints the table of menu letters for defaults.js
  screenshots.py        Regenerates the images in docs/

docs/                   The guide, and screenshots for the README and the listing
```

## Issues

Bug reports and ideas are welcome in the
[GitHub issues](https://github.com/simddev/Groupies/issues).

## License

GNU General Public License v3 - see [LICENSE](LICENSE).
