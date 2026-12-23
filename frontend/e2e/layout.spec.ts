import {
  choose,
  expectAccessible,
  expectNothingCutOff,
  type Look,
  PATHS,
  test,
  visit,
} from "./fixtures";

const SIZES = [
  { width: 1920, height: 1080 },
  { width: 1440, height: 900 },
  { width: 1280, height: 720 },
  { width: 390, height: 844 },
];
const LOOKS: Look[] = [
  { theme: "dark", language: "en" },
  { theme: "dark", language: "tr" },
  { theme: "light", language: "en" },
  { theme: "light", language: "tr" },
];

for (const viewport of SIZES) {
  for (const look of LOOKS) {
    const name = `${viewport.width}x${viewport.height} ${look.theme} ${look.language}`;
    test(`every page fits and is accessible at ${name}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await choose(page, look);
      for (const path of [...PATHS, "/discover?job=3", "/discover?match=open&min_score=80"]) {
        await test.step(path, async () => {
          await visit(page, path);
          await expectNothingCutOff(page);
          await expectAccessible(page);
        });
      }
    });
  }
}
