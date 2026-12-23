import base from "./playwright.config";

/** Takes the pictures in docs/screenshots from the running demo: npm run screenshots */
export default { ...base, testDir: "screenshots" };
