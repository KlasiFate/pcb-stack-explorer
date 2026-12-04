/* Real Chromium checks. Requires Playwright; no server or network is used. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require(process.env.LOWLOSS_PLAYWRIGHT_MODULE || 'playwright');

(async () => {
  const report = path.resolve(process.argv[2] || 'lowloss-results/review.html');
  const artifacts = process.argv[3] && path.resolve(process.argv[3]);
  if (artifacts) fs.mkdirSync(artifacts, { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.LOWLOSS_CHROMIUM_PATH || undefined,
    args: ['--no-sandbox'],
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1100 }, acceptDownloads: true });
    page.setDefaultTimeout(15000);
    const errors = [], checks = [], timings = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
    await page.goto(pathToFileURL(report).href, { waitUntil: 'load' });
    assert.equal(await page.locator('#rows tr').count(), 3225);
    assert(await page.locator('#startup').isHidden());
    checks.push('All 3225 rows render and interactive initialization completes');

    const heading = key => page.locator(`[data-sort-key="${key}"]`);
    async function clickHeading(key, shift = false) {
      const start = Date.now();
      await heading(key).click({ modifiers: shift ? ['Shift'] : [] });
      timings.push({ action: (shift ? 'Shift+' : '') + key, ms: Date.now() - start });
    }
    await clickHeading('width');
    assert.equal(await page.locator('#sort1').inputValue(), 'width');
    assert.equal(await page.locator('#dir1').inputValue(), 'desc');
    assert.equal(await page.locator('#sort2').inputValue(), '');
    assert(await page.evaluate(() => current.every((r, i) => !i || current[i - 1].w_um >= r.w_um)));
    assert.equal(await heading('width').locator('..').getAttribute('aria-sort'), 'descending');
    await clickHeading('width');
    assert(await page.evaluate(() => current.every((r, i) => !i || current[i - 1].w_um <= r.w_um)));
    checks.push('Header clicks sort W in both directions, with visible and accessible indicators');

    await clickHeading('total_round');
    await clickHeading('width', true);
    await clickHeading('gap', true);
    assert.equal(await page.locator('#sort2').inputValue(), 'width');
    assert.equal(await page.locator('#sort3').inputValue(), 'gap');
    assert(await heading('width').textContent().then(text => text.includes('↓2')));
    assert(await page.evaluate(() => current.every((r, i) => {
      if (!i) return true;
      const prev = current[i - 1], a = roundedLoss(prev), b = roundedLoss(r);
      return a < b || (a === b && (prev.w_um > r.w_um || (prev.w_um === r.w_um && prev.s_um <= r.s_um)));
    })));
    await clickHeading('gap', true);
    assert.equal(await page.locator('#dir3').inputValue(), 'desc');
    await page.selectOption('#dir2', 'asc');
    assert((await heading('width').textContent()).includes('↑2'));
    checks.push('Shift-click adds/toggles secondary and tertiary keys; selectors and headers stay synchronized');

    await page.selectOption('#family', 'astra_mt77');
    await page.selectOption('#cu', '70');
    await page.selectOption('#freq', '8');
    await page.locator('#limit').fill('12');
    const selectedCount = await page.locator('#rows tr').count();
    assert(selectedCount > 0 && selectedCount < 3225);
    assert(await page.evaluate(() => current.every(r => SM[r.stack_id].family === 'astra_mt77' && SM[r.stack_id].outer_copper_um === 70 && lossAt(r).frequency_ghz === 8 && lossAt(r).total_db_m <= 12)));
    checks.push('Material, copper, frequency and loss controls change the visible rows');

    const selected = await page.locator('#rows tr').first().getAttribute('data-variant');
    await page.locator('#rows tr').first().locator('td').nth(4).click();
    assert(await page.locator('#detail').isVisible());
    assert((await page.locator('#detail').textContent()).includes('W '));
    assert((await page.locator('#detail').textContent()).includes('In4.Cu'));
    assert.equal(await page.locator('#rows tr.selected').getAttribute('data-variant'), selected);
    await page.locator('[data-close-detail]').click();
    assert(await page.locator('#detail').isHidden());
    await page.locator('#rows tr').first().focus();
    await page.keyboard.press('Enter');
    assert(await page.locator('#detail').isVisible());
    await page.locator('[data-close-detail]').click();
    checks.push('Mouse/keyboard row selection opens geometry and layers; close works');

    await page.locator('#plot').scrollIntoViewIfNeeded();
    // Click a real painted point; overlapping points may select a coincident variant.
    const point = await page.locator('#plot circle').last().boundingBox();
    await page.mouse.click(point.x + point.width / 2, point.y + point.height / 2);
    assert(await page.locator('#detail').isVisible());
    assert((await page.locator('#detail').textContent()).includes('W '));
    await page.locator('[data-close-detail]').click();
    checks.push('Plot point click opens the corresponding variant');

    const downloadEvent = page.waitForEvent('download');
    await page.locator('#table-csv').click();
    const download = await downloadEvent;
    assert.equal(download.suggestedFilename(), 'lowloss-selected.csv');
    const csv = fs.readFileSync(await download.path(), 'utf8');
    assert.equal(csv.trim().split('\r\n').length, selectedCount + 1);
    assert(csv.includes('total_rounded_0_1_db_m'));
    checks.push('CSV button produces a real download with every filtered row');

    await page.locator('#search').fill('no-such-material');
    assert.equal(await page.locator('#rows tr').count(), 0);
    await page.locator('#search').fill('');
    await page.locator('#limit').fill('');
    await page.selectOption('#family', '');
    await page.selectOption('#cu', '');
    await page.selectOption('#freq', '12.9');
    await page.locator('#table-reset').click();
    assert.equal(await page.locator('#sort1').inputValue(), 'total_round');
    assert.equal(await page.locator('#sort2').inputValue(), 'width');
    assert.equal(await page.locator('#dir2').inputValue(), 'desc');
    assert.equal(await page.locator('#rows tr').count(), 3225);
    await page.locator('#variants').scrollIntoViewIfNeeded();
    if (artifacts) await page.screenshot({ path: path.join(artifacts, 'interactive-table.png') });
    checks.push('Empty filters recover; table reset restores default ordering and all rows');
    assert.deepEqual(errors, []);
    const result = { browser: browser.version(), rows: 3225, checks, errors, timings };
    if (artifacts) fs.writeFileSync(path.join(artifacts, 'browser-validation.json'), JSON.stringify(result, null, 2) + '\n');
    console.log(JSON.stringify(result, null, 2));
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
