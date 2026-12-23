/** For comparing what was typed with a label: no capitals, no accents, no dotless i. */
export function simplify(text: string): string {
  return text
    .toLowerCase()
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .replaceAll("ı", "i")
    .replaceAll("ł", "l");
}
