import "i18next";
import type en from "./en.json";

/** A key that is missing in en.json is a type error. A test compares the other languages. */
declare module "i18next" {
  interface CustomTypeOptions {
    defaultNS: "translation";
    resources: { translation: typeof en };
  }
}
