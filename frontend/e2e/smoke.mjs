// Browser smoke test of the judge flow: demo import -> overview -> receipt -> autopsy -> DNA -> recovery/report.
// Usage (from frontend/): npm run e2e -- [baseUrl] [screenshotDir]
// Needs a running backend + frontend and Playwright (npm i -D playwright, or a global install).
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";

const BASE = process.argv[2] ?? "http://127.0.0.1:5173";
const OUT = process.argv[3] ?? "../docs/screenshots";
mkdirSync(OUT, { recursive: true });
const launch = { headless: true };
if (process.env.CHROME_PATH) launch.executablePath = process.env.CHROME_PATH;
const browser = await chromium.launch(launch);
const results = [];
// Fails when the page scrolls sideways (common phone bug); names the widest offending element.
const noOverflow = async (page) => {
  const r = await page.evaluate(() => {
    const vw = document.documentElement.clientWidth;
    if (document.documentElement.scrollWidth <= vw + 1) return null;
    const bad = [...document.querySelectorAll("body *")].filter((e) => e.getBoundingClientRect().right > vw + 1 && !e.closest("[class*='overflow-x-auto'],[class*='overflow-auto']"));
    return bad.slice(-3).map((e) => `${e.tagName.toLowerCase()}.${String(e.className).slice(0, 60)}`).join(" | ");
  });
  if (r) throw new Error("horizontal overflow: " + r);
};
const step = async (name, fn) => {
  try { await fn(); results.push(["PASS", name]); } catch (e) { results.push(["FAIL", name, String(e).split("\n")[0]]); }
};

for (const vp of [{ name: "desktop", width: 1440, height: 900 }, { name: "phone", width: 390, height: 844 }]) {
  for (const motion of ["no-preference", "reduce"]) {
    if (vp.name === "phone" && motion === "no-preference") continue; // phone run uses reduced motion only to keep it short
    const ctx = await browser.newContext({ viewport: { width: vp.width, height: vp.height }, reducedMotion: motion, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    const tag = `${vp.name}-${motion === "reduce" ? "reduced" : "motion"}`;
    await step(`${tag}: landing renders`, async () => {
      await page.goto(BASE + "/");
      await page.getByRole("heading", { level: 1 }).waitFor();
      await page.waitForTimeout(motion === "reduce" ? 300 : 4000);
      if (vp.name === "phone") await noOverflow(page);
      await page.screenshot({ path: `${OUT}/${tag}-landing.png` });
    });
    await step(`${tag}: try demo -> overview`, async () => {
      await page.getByRole("button", { name: /Try demo/ }).click();
      await page.getByText("The receipts are in.").waitFor({ timeout: 15000 });
      await page.getByText("DEMO (synthetic)").first().waitFor();
      if (vp.name === "phone") await noOverflow(page);
      await page.screenshot({ path: `${OUT}/${tag}-overview.png`, fullPage: true });
    });
    await step(`${tag}: finding -> verified receipt with counterexample`, async () => {
      await page.getByRole("link", { name: /demo-1002/ }).first().click();
      await page.getByText("Counterexample, expected vs actual").waitFor();
      await page.getByText("exclusive upper bound").first().waitFor();
      if (vp.name === "phone") await noOverflow(page);
      await page.screenshot({ path: `${OUT}/${tag}-receipt.png`, fullPage: true });
    });
    await step(`${tag}: contest autopsy timeline`, async () => {
      await page.getByRole("link", { name: "Contest Autopsy" }).click();
      await page.getByText("What the record shows").waitFor();
      await page.locator('svg[aria-label^="Contest timeline"]').waitFor();
      if (vp.name === "phone") await noOverflow(page);
      await page.screenshot({ path: `${OUT}/${tag}-autopsy.png`, fullPage: true });
    });
    await step(`${tag}: DNA pattern traces to code evidence`, async () => {
      await page.getByRole("link", { name: "Skill Issue DNA" }).click();
      await page.getByText("Skill issue located.").waitFor();
      await page.getByRole("link", { name: /demo-1013/ }).first().waitFor();
      if (vp.name === "phone") await noOverflow(page);
      await page.screenshot({ path: `${OUT}/${tag}-dna.png`, fullPage: true });
    });
    await step(`${tag}: recovery objectives + report export`, async () => {
      await page.getByRole("link", { name: "Recovery" }).click();
      await page.getByText("Boundaries that hold at the first and last element").waitFor();
      const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: /Export report/ }).click()]);
      if (!dl.suggestedFilename().endsWith(".md")) throw new Error("report not markdown");
      if (vp.name === "phone") await noOverflow(page);
      await page.screenshot({ path: `${OUT}/${tag}-recovery.png`, fullPage: true });
    });
    await step(`${tag}: no console errors`, async () => { if (errors.length) throw new Error(errors.join(" | ")); });
    await ctx.close();
  }
}
await browser.close();
for (const r of results) console.log(r.join("  "));
const failed = results.filter((r) => r[0] === "FAIL").length;
console.log(`\n${results.length - failed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
