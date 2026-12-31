'use strict';

// The default shortcuts on this computer, for the background and the settings
// page. Needs shared.js.
//
// On Windows and Linux, Alt with a letter opens the menu bar menu that has the
// letter underlined, even with Shift held, and no shortcut ever sees the key.
// Which letters those are depends on Firefox's language: in French, Alt+Shift+N
// opens the Edit menu. A default that would never arrive gets a spare letter.
// So does the default of a new command when the user has given it to another.

// The underlined letters per language. For another script, the Latin letters on
// the same keys. Printed by tests/menu_letters.py from the language packs of
// Firefox 162 and 163.
const MENU_LETTERS = {
    ach: 'AGKNPUY', af: 'BEHKLPSU', an: 'CEFPSTUV', ar: 'GJLPSU', ast: 'AEFMPSV', az: 'ADFGKPR',
    be: 'AGHJLPTU', bg: 'BFIKMR', br: 'ELNOPRSW', bs: 'BEFPST', ca: 'AEFNPRSV',
    'ca-valencia': 'AEFNPRSV', cak: 'INPTY', cs: 'AHNOPSVZ', cy: 'CFGHOPT', da: 'BFHIPRUV',
    de: 'ABCDHLPX', dsb: 'BCDHNPR', el: 'ABEGIPRW', eo: 'DEHILPRV', 'es-AR': 'AEHMPTVY',
    'es-CL': 'AEHMPSTV', 'es-ES': 'AEMPSTUV', 'es-MX': 'AEHMPTVY', et: 'ABFJPRTV', eu: 'EFHILMPT',
    fa: 'HJKM', ff: 'BFHKLMPT', fi: 'KMNOPSTY', fr: 'AEFHMNOP', fur: 'CEFJPSV', 'fy-NL': 'BDEHPSWY',
    'ga-IE': 'ACEHILPU', gd: 'CEFHIPS', gl: 'AEFHMPTV', gn: 'BEFPSTV', he: 'EFGPVXZ', hr: 'BDEGPST',
    hsb: 'BDHNPTZ', hu: 'EFKMNPSZ', 'hy-AM': 'DKP', ia: 'ACFIMOPV', id: 'ABEMNPRT', is: 'BEFHKSV',
    it: 'ACEFMPSV', ka: 'DFIPRSWX', kab: 'AFIMRT', kk: 'ACGHKNR', ku: 'ABPRS', lij: 'ABCFIPST',
    lt: 'AFPRTU', lv: 'DGLPRSV', mk: 'BDEGPST', ms: 'ABEFJP', 'nb-NO': 'BEFHPRSV', nl: 'ABGHLPWX',
    'nn-NO': 'BEFHPRSV', oc: 'AEFMPSU', pl: 'CEHNOPWZ', 'pt-BR': 'AEFHPUVX', 'pt-PT': 'EFIMPTUV',
    rm: 'ACDMPSUV', ru: 'ABCDGP', sat: 'FHPT', sc: 'ACGIMPSV', sk: 'HNOPRSUZ', sl: 'DMOPUVZ',
    son: 'BFGPT', sq: 'FHKMNPS', sr: 'ABDIPRU', 'sv-SE': 'ABHOPRSV', szl: 'ENPSZ', tg: 'AFGNRY',
    th: 'ADMX', tl: 'BEFPST', tr: 'ADGMPRYZ', uk: 'ACDGHJPS', uz: 'AFKPRTXY', xh: 'BHIJPU',
};
// In English and in the languages that are not in the table.
const ENGLISH_MENU_LETTERS = 'BEFHPSTV';

// The letters no default uses, the least used by other add-ons first. With Alt
// and Shift, U and Y belong to Bitwarden, A and D to Dark Reader.
const SPARE_LETTERS = 'QFJEBTSHVIPOYUAD';

// Command name -> the shortcut in the manifest.
async function manifestShortcuts() {
    const os = await platform;
    return Object.fromEntries(Object.entries(browser.runtime.getManifest().commands)
        .map(([name, { suggested_key: keys }]) => [name, keys?.[os] ?? keys?.default ?? '']));
}

// The letters that open a menu here. macOS has no such keys.
async function menuLetters() {
    if (await platform === 'mac') return '';
    return MENU_LETTERS[browser.i18n.getUILanguage()] ?? ENGLISH_MENU_LETTERS;
}

function hasLetter(shortcut) {
    return /^Alt\+Shift\+[A-Z]$/.test(shortcut);
}

function opensMenu(shortcut, letters) {
    return hasLetter(shortcut) && letters.includes(shortcut.at(-1));
}

// Command name -> the shortcut Groupies starts with here. The commands given
// keep the shortcuts they have, so they are left out, and no other command gets
// one of those.
async function defaultShortcuts(settled = []) {
    const defaults = await manifestShortcuts();
    const letters = await menuLetters();
    for (const { name } of settled) delete defaults[name];

    const works = shortcut => !settled.some(c => c.shortcut === shortcut) && !opensMenu(shortcut, letters);
    const spare = [...SPARE_LETTERS].map(letter => `Alt+Shift+${letter}`).filter(works);
    for (const [name, shortcut] of Object.entries(defaults)) {
        if (!works(shortcut)) defaults[name] = (hasLetter(shortcut) && spare.shift()) || '';
    }
    return defaults;
}
