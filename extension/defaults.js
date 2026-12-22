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
// Firefox 162.
const MENU_LETTERS = {
    ach: 'AGKNPUY', af: 'BEHKLSU', an: 'CEFSTUV', ar: 'JLPSU', ast: 'AEFMSV', az: 'ADFGKR',
    be: 'AGHLPTU', bg: 'BFIKMR', br: 'ELNORSW', bs: 'BEFPST', 'ca-valencia': 'AEFNRSV',
    ca: 'AEFNRSV', cak: 'INTY', cs: 'AHNOSVZ', cy: 'CFGHOT', da: 'BFHIRUV', de: 'ABCDHLX',
    dsb: 'BCDHNPR', el: 'ABEGIRW', eo: 'DEHILRV', 'es-AR': 'AEHMTVY', 'es-CL': 'AEHMSTV',
    'es-ES': 'AEMSTUV', 'es-MX': 'AEHMTVY', et: 'ABFJRTV', eu: 'EFHILMT', fa: 'HJKM', ff: 'BFHKLMT',
    fi: 'KMNOSTY', fr: 'AEFHMNO', fur: 'CEFJSV', 'fy-NL': 'BDEHSWY', 'ga-IE': 'ACEHILU',
    gd: 'CEFHIS', gl: 'AEFHMTV', gn: 'BEFPSTV', he: 'EFGVXZ', hr: 'BDEGPST', hsb: 'BDHNPTZ',
    hu: 'EFKMNSZ', 'hy-AM': 'DK', ia: 'ACFIMOV', id: 'ABEMNRT', is: 'BEFHKSV', it: 'ACEFMSV',
    ka: 'DFIRSWX', kab: 'AFIRT', kk: 'AHKNR', lij: 'ABCFIST', lt: 'AFPRTU', lv: 'DGLPRSV',
    mk: 'BDEGST', ms: 'ABEFJP', 'nb-NO': 'BEFHRSV', nl: 'ABGHLWX', 'nn-NO': 'BEFHRSV', oc: 'AEFMSU',
    pl: 'CEHNPWZ', 'pt-BR': 'AEFHUVX', 'pt-PT': 'EFIMTUV', rm: 'ACDMSUV', ru: 'ABCDGP', sat: 'FHT',
    sc: 'ACGIMSV', sk: 'HNOPSUZ', sl: 'DMOPUVZ', son: 'BFGT', sq: 'FHKMNPS', sr: 'ABDIPRU',
    'sv-SE': 'ABHORSV', szl: 'ENPSZ', tg: 'AFNRY', th: 'ADMX', tl: 'BEFST', tr: 'ADGMRYZ',
    uk: 'ACDHJPS', uz: 'AFKRTXY', xh: 'BHIJU',
};
// In English and in the languages that are not in the table.
const ENGLISH_MENU_LETTERS = 'BEFHSTV';

// The letters no default uses, the least used by other add-ons first. With Alt
// and Shift, U and Y belong to Bitwarden, A and D to Dark Reader.
const SPARE_LETTERS = 'QFJEBTSHVIPOYUAD';

// Command name -> the shortcut in the manifest.
async function manifestShortcuts() {
    const os = await platform;
    return Object.fromEntries(Object.entries(browser.runtime.getManifest().commands)
        .map(([name, { suggested_key: keys }]) => [name, keys?.[os] ?? keys?.default ?? '']));
}

// Command name -> the shortcut Groupies starts with here. The commands given
// keep the shortcuts they have, so no other command gets one of those.
async function defaultShortcuts(settled = []) {
    const defaults = await manifestShortcuts();
    const underlined = await platform === 'mac' ? ''
        : MENU_LETTERS[browser.i18n.getUILanguage()] ?? ENGLISH_MENU_LETTERS;
    const hasLetter = shortcut => /^Alt\+Shift\+[A-Z]$/.test(shortcut);
    const works = (shortcut, name) => !settled.some(c => c.shortcut === shortcut && c.name !== name)
        && !(hasLetter(shortcut) && underlined.includes(shortcut.at(-1)));

    const spare = [...SPARE_LETTERS].map(letter => `Alt+Shift+${letter}`).filter(s => works(s));
    for (const [name, shortcut] of Object.entries(defaults)) {
        if (!works(shortcut, name)) defaults[name] = (hasLetter(shortcut) && spare.shift()) || '';
    }
    return defaults;
}
