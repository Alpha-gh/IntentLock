import type { LanguageCode } from "../types";

interface LangSwitchProps {
  value: LanguageCode;
  onChange: (lang: LanguageCode) => void;
}

const LANGUAGES: ReadonlyArray<{ code: LanguageCode; label: string }> = [
  { code: "en", label: "English" },
  { code: "hi", label: "हिन्दी" },
  { code: "bn", label: "বাংলা" },
];

export function LangSwitch({ value, onChange }: LangSwitchProps) {
  return (
    <div
      role="group"
      aria-label="Explanation language"
      className="inline-flex items-center rounded-lg border border-slate-300 bg-slate-100 p-0.5"
    >
      {LANGUAGES.map((lang) => {
        const active = value === lang.code;
        return (
          <button
            key={lang.code}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(lang.code)}
            className={`cursor-pointer rounded-md px-2.5 py-1 text-xs font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600 focus-visible:ring-offset-1 ${
              active
                ? "bg-white text-slate-900 shadow-xs"
                : "text-slate-700 hover:text-slate-900"
            }`}
          >
            {lang.label}
          </button>
        );
      })}
    </div>
  );
}
