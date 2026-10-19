/**
 * Capture real UI screenshots of the running dashboard with a headless browser.
 *
 * Requires the backend and the built frontend to be reachable, so the captures
 * show genuine API responses rather than placeholder data:
 *
 *   cd backend  && uvicorn app.main:app --port 8000 &
 *   cd frontend && npm run build && npx vite preview --port 4173 &
 *   cd frontend && node scripts/capture_ui.mjs
 *
 * Every image written to screenshots/ is produced from a live page load.
 */
import { chromium } from 'playwright';
import { mkdir } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const outDir = resolve(here, '../../screenshots');

const FRONTEND = process.env.FRONTEND_URL || 'http://127.0.0.1:4173';
const BACKEND = process.env.BACKEND_URL || 'http://127.0.0.1:8000';

async function main() {
  await mkdir(outDir, { recursive: true });

  const browser = await chromium.launch();
  const context = await browser.newContext({
    viewport: { width: 1440, height: 980 },
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();

  // Fail loudly if the backend is not up, instead of screenshotting an error page.
  const health = await page.request.get(`${BACKEND}/health`);
  const healthBody = await health.json();
  console.log('backend /health:', JSON.stringify(healthBody));

  // ---- 1. Detection page, empty state ----
  await page.goto(`${FRONTEND}/detect`, { waitUntil: 'networkidle' });
  await page.waitForSelector('.dropzone');
  await page.screenshot({ path: `${outDir}/01-detection-empty-state.png`, fullPage: true });
  console.log('wrote 01-detection-empty-state.png');

  // ---- 2. Run a real detection by clicking a demo image ----
  const sample = page.locator('.sample').filter({ hasText: /Crowd of 13 \(street\)/ }).first();
  await sample.click();
  // Wait for the client-side overlay canvas to appear, i.e. a real result rendered.
  await page.waitForSelector('.canvas-wrap__canvas', { timeout: 120000 });
  await page.waitForSelector('.stat__value', { timeout: 60000 });
  await page.waitForTimeout(1200);

  const counts = await page.locator('.stat__value').allInnerTexts();
  console.log('detection cards:', JSON.stringify(counts));

  await page.screenshot({ path: `${outDir}/02-detection-crowd-overlay.png`, fullPage: true });
  console.log('wrote 02-detection-crowd-overlay.png');

  // ---- 3. A single-person image, to show a clean single box ----
  const single = page.locator('.sample').filter({ hasText: /One person/ }).first();
  await single.click();
  await page.waitForTimeout(4000);
  const singleCounts = await page.locator('.stat__value').allInnerTexts();
  console.log('single-person cards:', JSON.stringify(singleCounts));
  await page.screenshot({ path: `${outDir}/03-detection-single-person.png`, fullPage: true });
  console.log('wrote 03-detection-single-person.png');

  // ---- 4. History page, populated from the API ----
  await page.goto(`${FRONTEND}/history`, { waitUntil: 'networkidle' });
  await page.waitForSelector('.table tbody tr', { timeout: 60000 });
  await page.waitForTimeout(1500);
  const rowCount = await page.locator('.table tbody tr').count();
  console.log('history rows rendered:', rowCount);
  await page.screenshot({ path: `${outDir}/04-history-dashboard.png`, fullPage: true });
  console.log('wrote 04-history-dashboard.png');

  // ---- 5. No-detection case, to evidence the zero-detection contract ----
  await page.goto(`${FRONTEND}/detect`, { waitUntil: 'networkidle' });
  const none = page.locator('.sample').filter({ hasText: /No people \(interior\)/ }).first();
  await none.click();
  await page.waitForSelector('.canvas-wrap__badge', { timeout: 120000 });
  await page.waitForTimeout(1000);
  const noneCounts = await page.locator('.stat__value').allInnerTexts();
  console.log('no-people cards:', JSON.stringify(noneCounts));
  await page.screenshot({ path: `${outDir}/05-detection-no-people.png`, fullPage: true });
  console.log('wrote 05-detection-no-people.png');

  // ---- 6. Mobile layout ----
  await context.close();
  const mobile = await browser.newContext({ viewport: { width: 420, height: 900 } });
  const mobilePage = await mobile.newPage();
  await mobilePage.goto(`${FRONTEND}/history`, { waitUntil: 'networkidle' });
  await mobilePage.waitForTimeout(2500);
  await mobilePage.screenshot({ path: `${outDir}/06-mobile-history.png`, fullPage: true });
  console.log('wrote 06-mobile-history.png');

  await browser.close();
  console.log('done');
}

main().catch((error) => {
  console.error('CAPTURE_FAILED:', error.message);
  process.exit(1);
});
