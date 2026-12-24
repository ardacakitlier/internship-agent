import {
  choose,
  expectAccessible,
  expectNothingCutOff,
  type Look,
  jobIn,
  PATHS,
  test,
  visit,
} from "./fixtures";

const LOOKS: Look[] = [
  { theme: "dark", language: "tr" },
  { theme: "light", language: "en" },
  { theme: "dark", language: "en" },
  { theme: "light", language: "tr" },
];
/** The usual sizes in every look, and the ones between them in both themes and languages. */
const SIZES = [
  { width: 1920, height: 1080, looks: 2 },
  { width: 1440, height: 900, looks: 4 },
  { width: 1280, height: 720, looks: 4 },
  { width: 1024, height: 768, looks: 2 },
  { width: 768, height: 1024, looks: 2 },
  // What is left of 1280 x 720 at a zoom of 200 %.
  { width: 640, height: 360, looks: 2 },
  { width: 430, height: 932, looks: 2 },
  { width: 390, height: 844, looks: 4 },
  { width: 375, height: 667, looks: 2 },
  { width: 320, height: 568, looks: 2 },
];

for (const { looks, ...viewport } of SIZES) {
  for (const look of LOOKS.slice(0, looks)) {
    const name = `${viewport.width}x${viewport.height} ${look.theme} ${look.language}`;
    test(`every page fits and is accessible at ${name}`, async ({ page }) => {
      test.slow(); // Every page in one test, so a busy computer needs more than the usual limit.
      await page.setViewportSize(viewport);
      await choose(page, look);
      const failed = await jobIn(page, "failed");
      for (const path of [
        ...PATHS,
        `/applications?job=${failed}`,
        "/discover?match=open&min_score=80",
      ]) {
        await test.step(path, async () => {
          await visit(page, path);
          await expectNothingCutOff(page);
          await expectAccessible(page);
        });
      }
    });
  }
}
