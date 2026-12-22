# Groupies

<p align="center">
  <img src="docs/popups.png" alt="Groupies: the menu, moving a tab to a group, and naming a new group" width="860">
</p>

Keyboard shortcuts for Firefox tab groups. Create, rename, collapse, expand,
move, unload, ungroup and close groups, jump between them, open new tabs in
them, and move tabs in and out of them, without touching the mouse. Works in
Firefox and LibreWolf.

## What it does

| Default shortcut | Action |
|---|---|
| **Alt+Shift+N** | Create a group from the current tab |
| **Alt+Shift+C** | Open a new tab in the current group |
| **Alt+Shift+L** | Rename a group or change its color |
| **Alt+Shift+M** | Move the current tab to a group |
| **Alt+Shift+R** | Take the current tab out of its group |
| **Alt+Shift+Up** | Collapse a group |
| **Alt+Shift+Down** | Expand a group |
| **Alt+Shift+K** | Close a group but keep its tabs |
| **Alt+Shift+W** | Close a group and its tabs |
| **Alt+Shift+Insert** | Move a group, also to another window |
| **Alt+Shift+PageUp** | Move the group to the left |
| **Alt+Shift+PageDown** | Move the group to the right |
| **Alt+Shift+Delete** | Unload a group to free memory |
| **Alt+Shift+1** to **8** | Collapse or expand group 1 to 8 |
| **Alt+Shift+9** | Collapse or expand the last group |
| **Ctrl+Shift+1** to **8** | Go to group 1 to 8 |
| **Alt+Shift+End** | Go to the last group |
| **Alt+Shift+X** | Go to the next group |
| **Alt+Shift+Z** | Go to the previous group |
| **Alt+Shift+0** | Go to a group, chosen from a list |
| **Alt+Shift+Right** | Go to the next tab in the group |
| **Alt+Shift+Left** | Go to the previous tab in the group |
| **Alt+Shift+G** | Open the Groupies menu |

Every shortcut can be changed or removed. On macOS, some are different from the
start:

- **⌃⇧1** to **8** go to group 1 to 8, and **⌃⇧9** to the last group.
- **⌥⇟** and **⌥⇞** (Option with Page Down and Page Up) go to the next and
  previous tab in the group.
- **⌃⇧O** moves a group, and **⌃⇧U** unloads one.

On Windows and Linux, some letters are different when Firefox is not in
English. **Alt** with a letter opens the menu bar menu that has the letter
underlined, even with **Shift** held, and other languages underline other
letters. Groupies starts with letters that are free in your language: in
French, for example, **Alt+Shift+Q** creates a group, because **Alt+Shift+N**
opens the Edit menu. The Groupies menu and the settings show the shortcuts you
have.

### The Groupies menu

**Alt+Shift+G** opens a menu with everything Groupies can do and the shortcut
for each action. So does the Groupies button in the toolbar.

- At the top are the groups of the window with their numbers, in their colors.
  A hollow one is collapsed. Click a group to go to it.
- The arrow keys move through the actions and **Enter** runs one. An action
  that has nothing to act on right now is dimmed.
- Type to find an action or a group: **read** and **Enter** take you to a group
  called Reading list.
- **Settings** is the last entry, so **Up** and **Enter** open it.

Firefox puts new extensions in the Extensions menu (the puzzle piece). Pin
Groupies from there to keep its button on the toolbar.

### Groups by number

Groups count from the left, or from the top with vertical tabs, in the window
you are in.

- **Alt+Shift** and a number collapses the group, or expands it if it is
  collapsed. You stay on the tab you are on.
- **Ctrl+Shift** and a number takes you to the group: to the tab you used last
  in it, or to its first tab if you have not used any yet. Press it again
  inside the group to go to the first tab. A collapsed group expands.

The Groupies menu shows the number of each group, and the lists that collapse,
expand and go to a group show the shortcut next to it.

### Next, previous and last used

**Alt+Shift+X** goes to the next group in the tab strip, **Alt+Shift+Z** to the
previous one. After the last group comes the first one again. A collapsed group
stays collapsed and shows only the tab you arrive at, so going through your
groups does not leave them all expanded.

**Alt+Shift+Right** and **Alt+Shift+Left** stay in the current group and go to
its next and previous tab. After the last tab comes the first one again. From a
tab that is in no group, they go through the tabs that are in none.

The list of **Alt+Shift+0** starts on the group you used last before the
current one. **Alt+Shift+0** and **Enter** take you back and forth between two
groups.

### One expanded group at a time

Turn on **Collapse the other groups when going to a group** in the settings.
Whenever Groupies takes you to a group, that group then expands and all others
collapse. This includes next and previous. Collapsing or expanding a group
yourself leaves the others alone.

### The current group, or a list

New tab, rename, move, collapse, expand and both kinds of close act straight
away on the group of the current tab. When that is not possible, because the tab
is not in a group or its group is already collapsed or expanded, a small list of
the window's groups opens instead:

- Type to filter it, **Up**/**Down** to move, **Enter** to choose, **Esc** to close.
- Collapse lists the expanded groups, Expand the collapsed ones. When there is
  more than one, **All groups** at the end does them all.
- Groups appear in tab strip order, with their number, color and how many tabs
  they have. The number of a collapsed group is hollow. When you type, groups
  with a word that starts that way come first.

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

**Alt+Shift+L** opens the same form for a group you already have. There,
**Esc** brings back the old name and color.

### New tabs in a group

**Alt+Shift+C** opens a new tab at the end of the current group, with the
cursor in the address bar. **Ctrl+T** opens it at the end of the tab strip
instead, outside the group. Closing the new tab takes you back to the tab you
opened it from.

### Moving groups

**Alt+Shift+PageUp** and **Alt+Shift+PageDown** move the current group along the
tab strip, past one tab or one whole group at a time: to the left and right, or
up and down with vertical tabs. Firefox moves a single tab the same way with
**Ctrl+Shift+PageUp** and **PageDown**.

**Alt+Shift+Insert** lists every place the group can go to:

- **Another window**, the one you used last first. Windows are listed by the
  groups in them.
- **A new window**.
- **In this window**, one place to the left or right, or the start or end of the
  tab strip.

In another window, the group comes after the tabs that are there. It keeps its
name and color, and stays collapsed if it was. When the tab you are on is in the
group, you go with it. Groups cannot move between private and other windows.

### Unloading groups

**Alt+Shift+Delete** frees the memory that the tabs of a group use. The tabs
stay where they are, and load again when you go to them.

It always opens the list, which starts on the group you have not used for the
longest time: **Alt+Shift+Delete** and **Enter** unload that one. **All other
groups** at the end unloads all but the group you are in.

Some tabs stay loaded: what you see on the screen, tabs that play sound or use
the camera or microphone, pages that ask before you leave them, and some of
Firefox's own pages.

### Closing groups

**Close a group but keep its tabs** ungroups the tabs and leaves them where
they are, in the same order.

**Close a group and its tabs** closes every tab of the group. Firefox keeps a
group whose tabs all close together, just as when you select them and close
them yourself: **Ctrl+Shift+T** brings it back with all its tabs, and it is
listed under Recent tab groups in the tab list at the end of the tab strip
until you reopen it or delete it there. If the group holds every tab of the
window, Groupies leaves a new tab behind so the window stays open, like
Firefox's own Delete Group. If a page asks whether to leave it and you choose
to stay, the whole group stays.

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
itself, another add-on or your desktop already uses, and such a shortcut may
never reach Groupies. The test press shows whether it does. If nothing arrives
within ten seconds, the settings page says so, and it is best to pick another
combination. In any other tab the shortcut does its job as usual.

Firefox's own editor works as well: `about:addons` → gear icon → Manage
Extension Shortcuts. It lists the shortcuts of all your add-ons and marks those
that are used twice.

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
`GROUPIES_BROWSER` picks the browser binary; by default it is `librewolf`, or
`firefox`, from `PATH`.

## Known limitations

- **No closed groups in private windows.** Firefox does not keep tab groups
  from private windows, so a group closed there cannot be brought back as a
  group. If a page there asks whether to leave it and you choose to stay, the
  tabs closed before it are gone.

- **Some websites use the same keys.** A page can give its links and buttons
  access keys, which work with **Alt+Shift** on Windows and Linux and come before
  the shortcuts of add-ons. On Wikipedia, for example, **Alt+Shift+X** opens a
  random article. To turn access keys off on all websites, set
  `ui.key.contentAccess` to `0` in `about:config`.

- **Some shortcuts never arrive.** Firefox and the desktop keep certain key
  combinations for themselves. Xfce, for example, raises and lowers windows with
  **Alt+Shift+PageUp** and **PageDown**. The settings page catches these with its
  test press, but only when you change a shortcut there.

- **On macOS, ⌥ types special characters.** While the cursor is in a text field,
  and that includes the address bar, **⌥⇧** with a letter or a digit types one
  instead of running the shortcut. If that gets in your way, give the shortcut a
  combination with **⌃** in the settings.

- **Other add-ons can use the same keys.** Then the add-on that Firefox loaded
  first gets them. NoScript, for example, uses **Alt+Shift+N**, MetaMask
  **Alt+Shift+M**, KeePassXC-Browser **Alt+Shift+G**, Tree Style Tab
  **Alt+Shift** with an arrow key, Translate Web Pages **Alt+Shift+0** to **3**,
  and Multi-Account Containers **Ctrl+Shift** with a number. If a shortcut does
  the wrong thing, change it in one of the two.

- **Left and right are swapped in right-to-left languages.** In Arabic or
  Hebrew, for example, Firefox's tab strip starts on the right, and so do the
  numbers of the groups.

- **Menu letters can change.** Groupies knows the underlined letters of the
  menu bar in every language Firefox 162 comes in. If a shortcut opens a menu
  instead of doing its job, a newer Firefox may have changed one: give the
  shortcut another key in the settings.

## Project structure

```
extension/              The WebExtension, installed as it is
  manifest.json         MV2 manifest; extension ID: groupies@localhost
  background.js         Shortcuts, group actions, and what the popup shows
  popup.html/.js/.css   The group list, the name and color form, and the menu
  options.html/.js/.css Settings page: shortcut recorder and options
  shared.js             Shortcut display, shared by the popup and settings
  defaults.js           Default shortcuts that work in the language of Firefox
  colors.css            Theme colors and Firefox's tab group colors
  icons/groupies.svg    Icon

tests/                  End-to-end tests, Python with no packages to install
  run.py                The test suite
  helpers.js            Browser-side helpers the tests run with
  marionette.py         Minimal Marionette client
  menu_letters.py       Prints the table of menu letters for defaults.js
  screenshots.py        Regenerates the images in docs/

docs/                   Screenshots for this README and the add-on listing
```

## License

GNU General Public License v3 - see [LICENSE](LICENSE).

## Issues

Bug reports and ideas are welcome in the
[GitHub issues](https://github.com/simddev/Groupies/issues).
