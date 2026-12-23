import { describe, expect, it, vi } from "vitest";
import { setScreen } from "@/test/screen";
import { createFormat } from "./format";
import { applyThemes, createPreference, theme } from "./preferences";
import { simplify } from "./text";

describe("format", () => {
  const en = createFormat("en");
  const tr = createFormat("tr");

  it("follows the language", () => {
    expect(en.number(1234567)).toBe("1,234,567");
    expect(tr.number(1234567)).toBe("1.234.567");
    expect(en.language("pl")).toBe("Polish");
    expect(tr.language("en")).toBe("İngilizce");
    expect([en.weekday("mon"), tr.weekday("sun")]).toEqual(["Mon", "Paz"]);
  });

  it("does not move a calendar day into another time zone", () => {
    expect(en.day("2026-12-01")).toBe("Dec 1");
    expect(tr.day("2026-12-31")).toBe("31 Ara");
  });

  it("keeps small estimates readable", () => {
    expect(en.usd(0)).toBe("$0.00");
    expect(en.usd(0.000123)).toBe("$0.00012");
    expect(en.usd(12.345)).toBe("$12.35");
  });

  it.each([
    [20, "this minute"],
    [60 * 5, "5 minutes ago"],
    [3600 * 3, "3 hours ago"],
    [86400, "yesterday"],
    [86400 * 40, "40 days ago"],
  ])("says how long ago: %i seconds", (seconds, text) => {
    const now = Date.parse("2026-12-23T12:00:00Z");
    expect(en.relative(new Date(now - seconds * 1000).toISOString(), now)).toBe(text);
  });
});

it("compares words without accents", () => {
  expect(simplify("Yapay ZEKÂ Işık Łódź")).toBe("yapay zeka isik lodz");
});

describe("preferences", () => {
  it("are remembered", () => {
    createPreference("test", ["a", "b"], "a").set("b");
    expect(createPreference("test", ["a", "b"], "a").get()).toBe("b");
  });

  it("ignore a value they do not know", () => {
    localStorage.setItem("internos.test", "broken");
    expect(createPreference("test", ["a", "b"], "a").get()).toBe("a");
  });

  it("still work when the browser refuses to store them", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("denied");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("denied");
    });
    const preference = createPreference("test", ["a", "b"], "a");
    preference.set("b");
    expect(preference.get()).toBe("b");
  });

  it("follow a change in another tab", () => {
    const preference = createPreference("test", ["a", "b"], "a");
    const listener = vi.fn();
    preference.subscribe(listener);
    localStorage.setItem("internos.test", "b");
    window.dispatchEvent(new StorageEvent("storage", { key: "internos.test" }));
    expect(preference.get()).toBe("b");
    expect(listener).toHaveBeenCalledOnce();
  });
});

it("applies the chosen theme, and the system's when none is chosen", () => {
  setScreen({ isDark: true });
  applyThemes();
  const shown = () => document.documentElement.dataset.theme;
  expect(shown()).toBe("dark");
  theme.set("light");
  expect(shown()).toBe("light");
  theme.set("system");
  expect(shown()).toBe("dark");
});
