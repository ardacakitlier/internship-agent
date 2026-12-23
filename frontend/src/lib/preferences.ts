import { useSyncExternalStore } from "react";

export interface Preference<T extends string> {
  readonly values: readonly T[];
  get: () => T;
  set: (value: T) => void;
  subscribe: (listener: () => void) => () => void;
}

/** A choice kept in this browser. Works without storage too, but is then forgotten on reload. */
export function createPreference<T extends string>(
  name: string,
  values: readonly T[],
  fallback: T,
): Preference<T> {
  const key = `internos.${name}`;
  const listeners = new Set<() => void>();
  let current = read();

  function read(): T {
    try {
      const stored = localStorage.getItem(key);
      return values.find((value) => value === stored) ?? fallback;
    } catch {
      return fallback;
    }
  }

  function change(value: T): void {
    if (value === current) return;
    current = value;
    listeners.forEach((listener) => {
      listener();
    });
  }

  // Another tab changed it.
  window.addEventListener("storage", (event) => {
    if (event.key === key) change(read());
  });

  return {
    values,
    get: () => current,
    set: (value) => {
      try {
        localStorage.setItem(key, value);
      } catch {
        // Private windows can refuse. The choice still holds until the page is closed.
      }
      change(value);
    },
    subscribe: (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

export function usePreference<T extends string>(preference: Preference<T>) {
  return [useSyncExternalStore(preference.subscribe, preference.get), preference.set] as const;
}

export type Theme = "light" | "dark" | "system";
export type Language = "en" | "tr";

export const theme = createPreference<Theme>("theme", ["light", "dark", "system"], "system");
export const language = createPreference<Language>("language", ["en", "tr"], "en");
export const sidebar = createPreference("sidebar", ["open", "collapsed"], "open");

/** public/theme.js does the same once, before the first paint. */
export function applyThemes(): void {
  const systemIsDark = window.matchMedia("(prefers-color-scheme: dark)");
  const apply = () => {
    const chosen = theme.get();
    const isDark = chosen === "dark" || (chosen === "system" && systemIsDark.matches);
    document.documentElement.dataset.theme = isDark ? "dark" : "light";
  };
  apply();
  theme.subscribe(apply);
  systemIsDark.addEventListener("change", apply);
}
