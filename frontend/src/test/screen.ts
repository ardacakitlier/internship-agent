/** What `matchMedia` answers: a wide, light screen unless a test says otherwise. */
export function setScreen({ isDark = false, isWide = true }) {
  window.matchMedia = (query: string) =>
    ({
      matches: query.includes("prefers-color-scheme: dark") ? isDark : isWide,
      media: query,
      addEventListener: () => {},
      removeEventListener: () => {},
    }) as unknown as MediaQueryList;
}
