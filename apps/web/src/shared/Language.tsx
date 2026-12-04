import { LANGUAGES, lang, setLanguage, type Lang } from './i18n';

/** Language switch on the phone screens. The label is in all three languages so anyone can find it. */
export function LanguagePicker() {
  return (
    <label className="lang-picker text-small">
      <span>Language · <span lang="kn">ಭಾಷೆ</span> · <span lang="hi">भाषा</span></span>
      <select className="select select-sm" value={lang()} onChange={(e) => setLanguage(e.target.value as Lang)}>
        {LANGUAGES.map((l) => <option key={l.code} value={l.code} lang={l.code}>{l.name}</option>)}
      </select>
    </label>
  );
}
