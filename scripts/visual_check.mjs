#!/usr/bin/env node
/**
 * Open each v3 page at 1440 and 390 px, wait for content, save screenshots
 * to docs/revamp/qa/{date}/.
 *
 * Usage: node scripts/visual_check.mjs [--base http://127.0.0.1:9001]
 */
import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const BASE = process.argv.includes("--base")
  ? process.argv[process.argv.indexOf("--base") + 1]
  : "http://127.0.0.1:9001";
const DATE = new Date().toISOString().slice(0, 10);
const OUT = join(ROOT, "docs/revamp/qa", DATE);

const PAGES = [
  { name: "home", path: "/v2/home" },
  { name: "season", path: "/v2/performance?tab=season" },
  { name: "status", path: "/v2/performance?tab=status" },
  { name: "week", path: "/v2/training/plan" },
  { name: "log", path: "/v2/training/log" },
  { name: "trends", path: "/v2/training/trends" },
  { name: "settings", path: "/v2/settings" },
  { name: "pwa-week", path: "/m/week" },
];
const WIDTHS = [1440, 390];

async function main() {
  let chromium;
  try {
    ({ chromium } = await import("playwright"));
  } catch (err) {
    console.error("playwright is not installed. npm i -D playwright && npx playwright install chromium");
    process.exit(1);
  }
  await mkdir(OUT, { recursive: true });
  const browser = await chromium.launch();
  const log = [];
  for (const pageDef of PAGES) {
    for (const width of WIDTHS) {
      const context = await browser.newContext({ viewport: { width, height: width === 390 ? 844 : 1100 } });
      const page = await context.newPage();
      const url = BASE + pageDef.path;
      await page.goto(url, { waitUntil: "domcontentloaded", timeout: 20000 });
      await page.waitForTimeout(1200);
      const file = `${pageDef.name}-${width}.png`;
      await page.screenshot({ path: join(OUT, file), fullPage: true });
      log.push(`${file} ${url}`);
      await context.close();
    }
  }
  await writeFile(join(OUT, "index.txt"), log.join("\n") + "\n");
  await browser.close();
  console.log("Wrote", OUT);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
