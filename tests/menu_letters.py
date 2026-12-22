"""Print the table of menu bar letters for extension/defaults.js.

    python3 tests/menu_letters.py FOLDER

FOLDER holds Firefox's language packs, the .xpi files in the xpi folder of a
release on https://ftp.mozilla.org/pub/firefox/releases/. Languages that use
another script need xkbcli, which tells the key a letter is on.
"""

import glob
import os
import re
import subprocess
import sys
import zipfile

MENUS = ('menu-file', 'menu-edit', 'menu-view', 'menu-history', 'menu-bookmarks-menu', 'menu-tools', 'menu-help')

# The usual keyboard layout for each language with another script.
LAYOUTS = {'ar': 'ara', 'be': 'by', 'bg': 'bg', 'el': 'gr', 'fa': 'ir', 'he': 'il', 'hy-AM': 'am', 'ka': 'ge',
           'kk': 'kz', 'mk': 'mk', 'ru': 'ru', 'sr': 'rs', 'tg': 'tj', 'th': 'th', 'uk': 'ua'}

# The letters in English, ENGLISH_MENU_LETTERS in defaults.js. Languages that
# have the same ones are left out of the table.
ENGLISH = set('BEFHSTV')

# Names of the letter keys, row by row, and what they type on a US keyboard.
KEYS = {f'{row}{n:02}': letter
        for row, letters in (('AD', 'QWERTYUIOP'), ('AC', 'ASDFGHJKL'), ('AB', 'ZXCVBNM'))
        for n, letter in enumerate(letters, 1)}


def access_keys(pack):
    """The letters underlined in the menu bar of a language pack."""
    with zipfile.ZipFile(pack) as z:
        name = next(n for n in z.namelist() if n.endswith('/browser/menubar.ftl'))
        text = z.read(name).decode()
    for menu in MENUS:
        entry = re.search(rf'^{menu} *=.*\n(?:[ \t].*\n)*', text, re.M).group(0)
        yield re.search(r'\.accesskey *= *(\S)', entry).group(1)


def latin_key(letter, language):
    """The Latin letter on the key that types the letter, or None."""
    if re.fullmatch('[A-Za-z]', letter):
        return letter.upper()
    if language not in LAYOUTS:
        return None
    found = subprocess.run(['xkbcli', 'how-to-type', '--layout', LAYOUTS[language], letter],
                           capture_output=True, text=True).stdout
    key = re.search(r'^\d+ +(\w+) ', found, re.M)
    return KEYS.get(key.group(1)) if key else None


def main(folder):
    line = '   '
    for pack in sorted(glob.glob(os.path.join(folder, '*.xpi'))):
        language = os.path.basename(pack)[:-len('.xpi')]
        letters = {latin_key(letter, language) for letter in access_keys(pack)} - {None}
        if letters == ENGLISH:
            continue
        name = language if language.isalpha() else f"'{language}'"
        entry = f" {name}: '{''.join(sorted(letters))}',"
        if len(line + entry) > 100:
            print(line)
            line = '   '
        line += entry
    print(line)


if __name__ == '__main__':
    main(sys.argv[1])
