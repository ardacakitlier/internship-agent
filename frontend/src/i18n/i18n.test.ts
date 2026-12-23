import { describe, expect, it } from "vitest";
import { LANGUAGE_NAMES, resources } from "./index";
import { language } from "@/lib/preferences";

type Tree = { [key: string]: string | Tree };

function flatten(tree: Tree, prefix = ""): [string, string][] {
  return Object.entries(tree).flatMap(([key, value]): [string, string][] =>
    typeof value === "string" ? [[prefix + key, value]] : flatten(value, `${prefix}${key}.`),
  );
}

/** Languages differ in how many plural forms they have: Polish needs four, Turkish two. */
const withoutPlural = (key: string) => key.replace(/_(zero|one|two|few|many|other)$/, "");
const placeholders = (text: string) =>
  [...text.matchAll(/{{\s*(\w+)/g)].map(([, name]) => name).sort();

const english = flatten(resources.en.translation);

describe.each(Object.entries(resources))("translations: %s", (code, { translation }) => {
  const entries = flatten(translation);
  const texts = new Map(entries);

  it("covers exactly the keys of English", () => {
    const keys = (list: [string, string][]) =>
      [...new Set(list.map(([key]) => withoutPlural(key)))].sort();
    expect(keys(entries)).toEqual(keys(english));
  });

  it("has every plural form that the language needs", () => {
    const forms = new Intl.PluralRules(code).resolvedOptions().pluralCategories;
    const plurals = new Set(
      english.filter(([key]) => key.endsWith("_other")).map(([key]) => withoutPlural(key)),
    );
    expect(plurals.size).toBeGreaterThan(5);
    for (const key of plurals) {
      for (const form of forms) expect(texts.has(`${key}_${form}`), `${key}_${form}`).toBe(true);
    }
  });

  it("has no empty text and keeps every value that is filled in", () => {
    for (const [key, text] of entries) {
      expect(text.trim(), key).not.toBe("");
      const original = english.find(([name]) => name === key)?.[1];
      if (original) expect(placeholders(text), key).toEqual(placeholders(original));
    }
  });
});

it("offers every translated language, and only those", () => {
  expect(Object.keys(resources).sort()).toEqual([...language.values].sort());
  expect(Object.keys(LANGUAGE_NAMES).sort()).toEqual([...language.values].sort());
});
