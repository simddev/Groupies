# Guide to Groupies

- [The keys in this guide](#the-keys-in-this-guide)
- [The Groupies menu](#the-groupies-menu)
- [The current group, or a list](#the-current-group-or-a-list)
- [Going to a group](#going-to-a-group)
- [Collapsing and expanding](#collapsing-and-expanding)
- [Tabs and groups](#tabs-and-groups)
- [Moving groups](#moving-groups)
- [Unloading groups](#unloading-groups)
- [Closing groups](#closing-groups)
- [Changing the shortcuts](#changing-the-shortcuts)
- [When a shortcut does nothing](#when-a-shortcut-does-nothing)
- [Good to know](#good-to-know)

## The keys in this guide

These are the shortcuts Groupies starts with on Windows and Linux. The menu and
the settings always show the ones you have.

**On macOS**, press **⌃⌘** (Control and Command) in place of **Alt+Shift**, and
**⌃⇧** (Control and Shift) in place of **Ctrl+Shift**. Four keys are different as
well:

| Windows, Linux | macOS | Action |
|---|---|---|
| **Alt+Shift+Home** | **⌃⌘A** | Collapse or expand all groups |
| **Alt+Shift+Insert** | **⌃⌘O** | Move a group, chosen from a list |
| **Alt+Shift+Delete** | **⌃⌘U** | Unload a group to free memory |
| **Alt+Shift+End** | **⌃⇧9** | Go to the last group |

Firefox's own shortcuts are different there, too: **Ctrl+T** is **⌘T**, and
**Ctrl+Shift+T** is **⌘⇧T**.

**On Windows and Linux, in other languages than English**, some letters are
different. **Alt** with a letter opens the menu bar menu that has the letter
underlined, even with **Shift** held, and other languages underline other
letters. Groupies starts with letters that are free in your language: in French,
for example, **Alt+Shift+Q** creates a group, because **Alt+Shift+N** opens the
Edit menu.

## The Groupies menu

**Alt+Shift+G** opens a menu with everything Groupies can do and the shortcut
for each action. So does the Groupies button in the toolbar.

- At the top are the groups of the window with their numbers, in their colors.
  A hollow one is collapsed. Click a group to go to it.
- The arrow keys move through the actions and **Enter** runs one. An action
  that has nothing to act on right now is dimmed.
- Type to find an action or a group: **read** and **Enter** take you to a group
  called Reading list. So does its number.
- Some actions are found only by typing, such as **Collapse all groups** and
  **Expand all groups**.
- **Settings** is the last entry, so **Up** and **Enter** open it.

Firefox puts new extensions in the Extensions menu (the puzzle piece). Pin
Groupies from there to keep its button on the toolbar.

## The current group, or a list

New tab, rename, move, collapse, expand and both kinds of close act straight
away on the group of the current tab. When that is not possible, because the tab
is not in a group or its group is already collapsed or expanded, a small list of
the window's groups opens instead:

- Type a part of the name or the number of a group, or use **Up** and **Down**.
  **Enter** chooses, **Esc** closes the list. **9** is the last group.
- Collapse lists the expanded groups, Expand the collapsed ones. When there is
  more than one, **All groups** at the end does them all.
- Groups appear in tab strip order, with their number, color and how many tabs
  they have. The number of a collapsed group is hollow. When you type, groups
  with a word that starts that way come first.

## Going to a group

### By number

Groups count from the left, or from the top with vertical tabs, in the window
you are in. The menu and the lists show the number of each group.

**Ctrl+Shift** and a number from **1** to **8** takes you to the group: to the
tab you used last in it, or to its first tab if you have not used any yet. Press
it again inside the group to go to the first tab. A collapsed group expands.
**Alt+Shift+End** goes to the last group.

### Next and previous

**Alt+Shift+X** goes to the next group in the tab strip, **Alt+Shift+Z** to the
previous one. After the last group comes the first one again. A collapsed group
stays collapsed and shows only the tab you arrive at, so going through your
groups does not leave them all expanded.

### Back and forth

**Alt+Shift+0** opens a list that starts on the group you used last before the
current one. **Alt+Shift+0** and **Enter** take you back and forth between two
groups.

### Within a group

**Alt+Shift+Right** and **Alt+Shift+Left** stay in the current group and go to
its next and previous tab. After the last tab comes the first one again. From a
tab that is in no group, they go through the tabs that are in none.

## Collapsing and expanding

**Alt+Shift** and a number from **1** to **8** collapses the group, or expands it
if it is collapsed, and **9** does the same for the last group. You stay on the
tab you are on.

**Alt+Shift+Up** and **Alt+Shift+Down** collapse and expand the current group.

**Alt+Shift+Home** collapses all groups of the window. When all of them are
collapsed, it expands them all.

### One expanded group at a time

Turn on **Collapse the other groups when Groupies takes you to a group** in the
settings. That group then expands and all others collapse. This includes next and
previous.

To get the same when you click a tab or press **Ctrl+Tab**, turn on **Also when you
switch tabs with the mouse or Ctrl+Tab** below it. It works for every other way to
switch tabs as well, a moment after you arrive. Going to a tab that is in no group
changes nothing, and a group that you expand or collapse yourself stays that way
until you switch tabs again.

### Leaving the group you collapse

When you collapse the group you are in, Firefox keeps your tab in sight next to the
name of the group. To close the group completely, turn on **Go to another tab when
Groupies collapses the group you are in**. That takes you to the tab you used last
outside the group. Tabs of collapsed groups do not count, and when there is no other,
a new tab opens.

Expanding the group again does not take you back to it. **Ctrl+Shift** and its number
do. When you click the name of a group to collapse it, you still stay on your tab.

## Tabs and groups

### New groups

**Alt+Shift+N** creates a group from the current tab. It starts where the tab is,
the way Firefox's own Add Tab to New Group does it. Groupies then asks for a name
and a color: type the name, press **Tab** to get to the colors, choose one with
the arrow keys and press **Enter**. Both apply as you go, so **Esc** keeps what
you have so far.

To create groups without the question, turn off **Ask for a name and color
when creating a group** in the settings.

**Alt+Shift+L** opens the same form for a group you already have. There,
**Ctrl+Z**, or **⌘Z** on a Mac, brings back the old name and color.

### New tabs in a group

**Alt+Shift+C** opens a new tab at the end of the current group, with the
cursor in the address bar. **Ctrl+T** opens it at the end of the tab strip
instead, outside the group. Closing the new tab takes you back to the tab you
opened it from.

### Moving tabs

**Alt+Shift+M** always opens the list, with every group of the window except the
tab's own. **Alt+Shift+M**, **2** and **Enter** move the tab to the second group.
Below the groups:

- **New group** moves the tab into a new group. When no group matches what
  you typed, **Enter** creates the new group with that name.
- **Take the tab out of its group** is there when the tab is in a group.
  **Alt+Shift+R** does the same without the list.

Tabs selected with **Ctrl**+click (**⌘**+click on macOS) or **Shift**+click in
the tab strip go together. The same goes for creating a group and taking tabs
out of their groups.

## Moving groups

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

## Unloading groups

**Alt+Shift+Delete** frees the memory that the tabs of a group use. The tabs
stay where they are, and load again when you go to them.

It always opens the list, which starts on the group you have not used for the
longest time: **Alt+Shift+Delete** and **Enter** unload that one. **All other
groups** at the end unloads all but the group you are in.

Some tabs stay loaded: what you see on the screen, tabs that play sound or use
the camera or microphone, pages that ask before you leave them, and some of
Firefox's own pages.

## Closing groups

**Alt+Shift+K** closes a group but keeps its tabs: they are no longer in a group
and stay where they are, in the same order. To undo that, press **Alt+Shift+K**
again and **Enter**, or choose **Undo ungrouping** in the menu. That brings back the
group you ungrouped last, with its name, color and tabs. It works until one of the
tabs goes into another group or you close the browser.

**Alt+Shift+W** closes a group with every tab in it. Firefox keeps a group whose
tabs all close together, just as when you select them and close them yourself:
**Ctrl+Shift+T** brings it back with all its tabs, and it is listed under Recent
tab groups in the tab list at the end of the tab strip until you reopen it or
delete it there. If the group holds every tab of the window, Groupies leaves a
new tab behind so the window stays open, like Firefox's own Delete group. If a
page asks whether to leave it and you choose to stay, the whole group stays.

Pressing one of them again within a second does nothing, so that holding it down too
long does not close the next group as well.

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

## When a shortcut does nothing

Or when it does something else. In each case, another key in the settings helps.

- **Another add-on uses the same keys.** Then the add-on that Firefox loaded
  first gets them. On Windows and Linux, NoScript uses **Alt+Shift+N**, for
  example, MetaMask **Alt+Shift+M**, KeePassXC-Browser **Alt+Shift+G**, Tree
  Style Tab **Alt+Shift** with an arrow key or **Home**, Translate Web Pages
  **Alt+Shift+0** to **3**, and Multi-Account Containers **Ctrl+Shift** with a
  number.

- **The website uses them.** A page can give its links and buttons access keys,
  which work with **Alt+Shift** on Windows and Linux and come before the
  shortcuts of add-ons. On Wikipedia, for example, **Alt+Shift+X** opens a random
  article. Firefox's own settings pages use some letters as well. To turn access
  keys off everywhere, set `ui.key.contentAccess` to `0` in `about:config`.

- **A web app has the same shortcut.** Its own comes first as well, and that setting
  does not change it. In Google Sheets, for example, **Alt+Shift+1** adds a border.

- **The desktop keeps them for itself.** Xfce, for example, raises and lowers
  windows with **Alt+Shift+PageUp** and **PageDown**.

- **They open a menu.** Groupies knows the underlined letters of the menu bar in
  every language Firefox 163 comes in. A newer Firefox may have changed one.

- **A video or another page fills the whole screen.** Firefox then closes the
  Groupies menu and the lists as soon as they open. Press **Esc** first. In a
  window made full screen with **F11**, they work.

- **On macOS, ⌥ types a character.** With **⌥** or **⌥⇧** and a letter or digit,
  a text field gets a special character, and the shortcut does not run. The
  address bar is one, too. Use **⌃** or **⌘** when you choose your own.

## Good to know

- **Private windows.** To use Groupies there, allow it: `about:addons` →
  Groupies → Run in Private Windows → Allow. Firefox does not keep tab groups
  from private windows, so a group closed there cannot be brought back as a
  group. If a page there asks whether to leave it and you choose to stay, the
  tabs closed before it are gone.

- **Right-to-left languages.** In Arabic or Hebrew, for example, Firefox's tab
  strip starts on the right, and so do the numbers of the groups. Left and right
  are swapped.
