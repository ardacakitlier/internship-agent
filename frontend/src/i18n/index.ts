import i18next from "i18next";
import { initReactI18next } from "react-i18next";
import { language } from "@/lib/preferences";
import en from "./en.json";
import tr from "./tr.json";

/** To add a language: its file here, one line below, and its code in lib/preferences.ts. */
export const resources = { en: { translation: en }, tr: { translation: tr } };

/** Every language in its own words, so that people find theirs on a page they cannot read. */
export const LANGUAGE_NAMES = { en: "English", tr: "Türkçe" } satisfies Record<
  keyof typeof resources,
  string
>;

function apply(code: string): void {
  document.documentElement.lang = code;
}

void i18next.use(initReactI18next).init({
  resources,
  lng: language.get(),
  fallbackLng: "en",
  interpolation: { escapeValue: false }, // React escapes every text already.
  initAsync: false,
});
apply(language.get());

language.subscribe(() => {
  apply(language.get());
  void i18next.changeLanguage(language.get());
});

export { i18next };
