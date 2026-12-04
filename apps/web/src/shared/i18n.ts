import { setTranslate } from '@trekker-tracker/ui';
import kn from '../locales/kn.json';
import hi from '../locales/hi.json';

/**
 * Words on the phone screens in English, Kannada or Hindi (TRD T-UI-10). The English text is the key, so a word with
 * no translation yet shows in English rather than a blank. `{name}` marks a value filled in: t('{n} people', { n }).
 * Each phone screen calls startLanguages() once before it draws; the dashboard stays English, so t() there is English.
 * The translations were drafted without a native speaker and need review before a site relies on them.
 */
export type Lang = 'en' | 'kn' | 'hi';
export const LANGUAGES: { code: Lang; name: string }[] = [
  { code: 'en', name: 'English' },
  { code: 'kn', name: 'ಕನ್ನಡ' },
  { code: 'hi', name: 'हिन्दी' },
];
const TABLES: Partial<Record<Lang, Record<string, string>>> = { kn, hi };
const KEY = 'tt.lang';
let active: Lang = 'en';

function isLang(x: unknown): x is Lang { return x === 'en' || x === 'kn' || x === 'hi'; }

/** The chosen language, or the phone's own language if it is Kannada or Hindi. */
function detect(): Lang {
  try { const saved = localStorage.getItem(KEY); if (isLang(saved)) return saved; } catch { /* private mode */ }
  for (const l of navigator.languages?.length ? navigator.languages : [navigator.language]) {
    const p = (l || '').toLowerCase().split('-')[0];
    if (isLang(p)) return p;
  }
  return 'en';
}

export function startLanguages() {
  active = detect();
  document.documentElement.lang = active === 'en' ? 'en' : `${active}-IN`;
  setTranslate(t);
}

export function lang(): Lang { return active; }

export function t(text: string, vars?: Record<string, string | number>): string {
  const s = TABLES[active]?.[text] || text;
  return vars ? s.replace(/\{(\w+)\}/g, (m, k: string) => (k in vars ? String(vars[k]) : m)) : s;
}

/** Marks English kept in a table and translated where it is shown, with t(). Lets the locale check find it. */
export const tx = (text: string) => text;

export function setLanguage(l: Lang) {
  try { localStorage.setItem(KEY, l); } catch { /* still switches for this visit */ }
  window.location.reload();
}
