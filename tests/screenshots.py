"""Screenshots for the README and the add-on listing, written to docs/.

    python3 tests/screenshots.py

Opens the popup in its main views and the top of the settings page in a
headless browser with the dark theme, then lays three popups side by side in
docs/popups.png. Needs Pillow for that last step.
"""

import base64
import os
import time

from PIL import Image, ImageDraw

from marionette import Browser
from run import BINARY, EXT, Session

DOCS = os.path.join(os.path.dirname(EXT), 'docs')
SCALE = 2

SNAPSHOT = r'''
async function snapshot(browser, rect) {
  const bitmap = await browser.browsingContext.currentWindowGlobal.drawSnapshot(rect, args[0], 'black');
  const canvas = win.document.createElementNS('http://www.w3.org/1999/xhtml', 'canvas');
  canvas.width = bitmap.width;
  canvas.height = bitmap.height;
  canvas.getContext('2d').drawImage(bitmap, 0, 0);
  return canvas.toDataURL('image/png');
}

function snapshotPopup() {
  const b = popupBrowser();
  return snapshot(b, new win.DOMRect(0, 0, b.clientWidth, b.clientHeight));
}

const MAIN_RECT_SCRIPT = `
addMessageListener('shot:rect', () => {
  const r = content.document.querySelector('main').getBoundingClientRect();
  // Down to the shortcuts by number: the whole page is far too tall.
  const end = content.document.getElementById('toggle-shortcuts').getBoundingClientRect().bottom;
  sendAsyncMessage('shot:rect', { x: r.x + content.scrollX, y: r.y + content.scrollY, width: r.width, height: end + 24 - r.y });
});
`;

async function snapshotSettings() {
  const b = gBrowser.selectedBrowser;
  b.messageManager.loadFrameScript('data:,' + encodeURIComponent(MAIN_RECT_SCRIPT), false);
  const r = await optRequest('shot:rect', 'shot:rect');
  return snapshot(b, new win.DOMRect(r.x, r.y, r.width, r.height));
}
'''

# Tab strip behind the screenshots: the current tab is in "Work", so moving
# it offers the other groups and taking it out of its group.
STRIP = 'A Work{B* C D} Reading_list~{E F} Shopping{G} {H}'
COLORS = "['blue', 'orange', 'green', 'purple']"


def save(name, data_url):
    path = os.path.join(DOCS, name)
    with open(path, 'wb') as f:
        f.write(base64.b64decode(data_url.split(',', 1)[1]))
    print(path)
    return path


def take():
    prefs = {'ui.systemUsesDarkTheme': 1, 'layout.css.prefers-color-scheme.content-override': 0}
    b = Browser(BINARY, prefs=prefs)
    shots = {}
    try:
        b.context('chrome')
        b.install_addon(EXT)
        time.sleep(1.5)
        s = Session(b)
        snap = lambda body: s.js(SNAPSHOT + body, SCALE)

        s.js("win.resizeTo(1280, 1400); await sleep(300); await setOption('askName', true);")
        s.setup(STRIP)
        s.js(f"gBrowser.tabGroups.forEach((g, i) => {{ g.color = {COLORS}[i]; g.label = g.label.replace('_', ' '); }});"
             "await sleep(300);")

        s.js("command('move-to-group'); await waitForPopup();")
        shots['move'] = save('popup_move.png', snap('return snapshotPopup();'))
        s.js("await popupKeys('Escape'); await waitForPopupClosed();")

        s.js("command('new-group'); await waitForPopup(); await popupKeys('Travel'); await sleep(300);")
        shots['name'] = save('popup_name.png', snap('return snapshotPopup();'))
        s.js("await popupKeys('Escape'); await waitForPopupClosed();")

        s.js("command('go-to-group'); await waitForPopup();")
        save('popup_go.png', snap('return snapshotPopup();'))
        s.js("await popupKeys('Escape'); await waitForPopupClosed();")

        s.js("const { ExtensionParent } = ChromeUtils.importESModule('resource://gre/modules/ExtensionParent.sys.mjs');"
             "ExtensionParent.apiManager.global.browserActionFor(ext).triggerAction(win); await waitForPopup();")
        shots['menu'] = save('popup_menu.png', snap('return snapshotPopup();'))
        s.js("await popupKeys('Escape'); await waitForPopupClosed();")

        s.js("await openOptions(); await sleep(500);")
        save('settings.png', snap('return snapshotSettings();'))
    finally:
        b.quit()
    return shots


def rounded(image, radius):
    mask = Image.new('L', image.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, image.width - 1, image.height - 1), radius, fill=255)
    return image, mask


def compose(paths, out):
    """The popups side by side on a dark ground, centered on one line."""
    cards = [Image.open(p).convert('RGB') for p in paths]
    gap, radius = 18 * SCALE, 8 * SCALE
    width = gap + sum(c.width + gap for c in cards)
    height = max(c.height for c in cards) + 2 * gap
    sheet = Image.new('RGB', (width, height), (11, 11, 15))
    draw = ImageDraw.Draw(sheet)
    x = gap
    for card in cards:
        y = (height - card.height) // 2
        # A faint edge so the cards read against the ground.
        draw.rounded_rectangle((x - SCALE, y - SCALE, x + card.width - 1 + SCALE, y + card.height - 1 + SCALE),
                               radius + SCALE, fill=(52, 52, 60))
        image, mask = rounded(card, radius)
        sheet.paste(image, (x, y), mask)
        x += card.width + gap
    sheet.save(out, optimize=True)
    print(out)


if __name__ == '__main__':
    os.makedirs(DOCS, exist_ok=True)
    shots = take()
    compose([shots['move'], shots['name'], shots['menu']], os.path.join(DOCS, 'popups.png'))
