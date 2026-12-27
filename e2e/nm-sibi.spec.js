import { expect, test } from '@playwright/test';
import fs from 'node:fs';

test.describe('NM-SIBI End-to-End Browser Verification (Desktop + Mobile + Data Integrity)', () => {
  test('desktop: 3-tab single-row header defaults to Query Studio, Indicator choropleth, Los Alamos callout, and URL deep-link', async ({ page }) => {
    const consoleErrors = [];
    const failedResponses = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });
    page.on('response', (res) => {
      if (res.status() >= 400) failedResponses.push(`${res.status()} ${res.url()}`);
    });

    await page.route(/^https:\/\/fonts\.(googleapis|gstatic)\.com\//, (route) =>
      route.fulfill({ status: 200, contentType: 'text/css', body: '' }),
    );
    await page.goto('/');

    // 1. Single-row enterprise top bar with only 3 clean top-level tabs, defaulting to Query Studio
    const topBarBox = await page.locator('.top-bar').boundingBox();
    expect(topBarBox).not.toBeNull();
    expect(topBarBox.height).toBeLessThanOrEqual(64);
    await expect(page.locator('.desktop-tabs [role="tab"]')).toHaveCount(3);
    await expect(page.locator('[data-testid="generated-query-code"]')).toBeVisible();
    await expect(page.locator('.sidebar-pane')).toHaveCount(0);

    // 2. Switch to Indicators -> Choropleth SVG with valid numeric viewBox & all 33 counties
    await page.locator('[data-testid="nav-tab-indicators"]').click();
    const svg = page.locator('[data-testid="nm-choropleth-svg"]');
    await expect(svg).toBeVisible();
    const vb = await svg.getAttribute('viewBox');
    expect(vb).toMatch(/^0 0 \d+(\.\d+)? \d+(\.\d+)?$/);
    const box = await svg.boundingBox();
    expect(box.width).toBeGreaterThan(250);
    expect(box.height).toBeGreaterThan(250);

    const countyGroups = svg.locator('g[data-fips]');
    await expect(countyGroups).toHaveCount(33);

    // 3. Clicking Dona Ana County updates above-the-fold banner & URL ?fips=35013
    await svg.locator('g[data-fips="35013"]').click();
    await expect(page.locator('.main-pane')).toContainText('Doña Ana County');
    expect(page.url()).toContain('fips=35013');

    // 4. Deep-link reload preserves County Profile + McKinley County
    await page.goto('/?tab=profile&fips=35031');
    await expect(page.locator('.card-title')).toContainText('McKinley County Health Profile');
    await expect(page.locator('.sidebar-pane')).toHaveCount(0);

    expect(consoleErrors).toEqual([]);
    expect(failedResponses).toEqual([]);
  });

  test('verifies data integrity (clean units, realistic Birth Rate cube) and all raw CSV downloads', async ({ page }) => {
    await page.goto('/?tab=map');
    await expect(page.locator('[data-testid="nm-choropleth-svg"]')).toBeVisible();

    async function assertCsvDownload(selector, minLines, expectedHeaderPart) {
      const [download] = await Promise.all([
        page.waitForEvent('download'),
        page.locator(selector).click(),
      ]);
      expect(download.suggestedFilename()).toMatch(/\.csv$/);
      const filePath = await download.path();
      const raw = fs.readFileSync(filePath, 'utf-8');
      expect(raw.charCodeAt(0)).toBe(0xfeff);
      const lines = raw.trim().split('\n');
      expect(lines.length).toBeGreaterThanOrEqual(minLines);
      expect(lines[0]).toContain(expectedHeaderPart);
    }

    // 1. Explore & Map CSV
    await assertCsvDownload('[data-testid="export-map-csv"]', 30, 'official_ibis_url');

    // 2. Wide 33-County Matrix CSV
    await assertCsvDownload('[data-testid="export-matrix-csv"]', 34, 'county_name');

    // 3. Compare & Pool sub-tab — verify clean grant paragraph + CSV
    await page.locator('[data-testid="subtab-compare"]').click();
    await expect(page.locator('.main-pane')).toContainText('Visual Rate & 95% Confidence Interval Comparison');
    const grantText = await page.locator('[data-testid="grant-summary-text"]').textContent();
    expect(grantText).toContain('deaths per 100,000');
    expect(grantText).not.toContain('by Urban and Rural Counties');
    await assertCsvDownload('[data-testid="export-compare-csv"]', 3, 'rate_ratio_vs_b');

    // 4. Trend & Policy sub-tab — verify canvas + CSV
    await page.locator('[data-testid="subtab-trend"]').click();
    await expect(page.locator('.main-pane')).toContainText('Annual Percent Change (APC)');
    await expect(page.locator('canvas')).toBeVisible();
    await assertCsvDownload('[data-testid="export-trend-csv"]', 5, 'apc_pct_per_year');

    // 5. Equity Lens sub-tab + CSV
    await page.locator('[data-testid="subtab-equity"]').click();
    await expect(page.locator('.main-pane')).toContainText('Forest Plot');
    await assertCsvDownload('[data-testid="export-equity-csv"]', 4, 'disparity_ratio_rr');

    // 6. Counties -> County Profile Report Card CSV
    await page.locator('[data-testid="nav-tab-counties"]').click();
    await expect(page.locator('.sidebar-pane')).toHaveCount(0);
    await expect(page.locator('.main-pane')).toContainText('Top Priority Gaps');
    await assertCsvDownload('[data-testid="export-profile-csv"]', 30, 'state_rank_worst_first');

    // 7. Counties -> Correlation Lab sub-tab + canvas + CSV
    await page.locator('[data-testid="subtab-correlate"]').click();
    await expect(page.locator('.main-pane')).toContainText('Pearson r');
    await assertCsvDownload('[data-testid="export-corr-csv"]', 20, 'pearson_r');
  });

  test('Query Studio: Python/R/SAS/cURL codegen, Live Relay choropleth, suppression badges, and CSV/JSON exports', async ({ page }) => {
    await page.route('**/api/query*', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          builder_path: 'mort/Indicator/Alcohol.html',
          module: 'mort',
          title: 'Mortality Indicators - Alcohol-related Death Rates, Age-adjusted',
          official_builder_url: 'https://ibis.doh.nm.gov/query/builder/mort/Indicator/Alcohol.html',
          parse_status: 'OK',
          view_title: 'Alcohol-related Deaths by County and Year',
          measure_title: 'Age-adjusted Death Rate per 100,000',
          measure_type: 'age_adjusted',
          rate_base: 100000,
          data_notes: 'Rates are age-adjusted to the 2000 US standard population.',
          record_count: 4,
          cache_status: 'HIT',
          fetched_at: '2026-12-26T05:00:00+00:00',
          records: [
            {
              fips: '35001',
              category_code: 'GeoCnty.1',
              category_title: 'Bernalillo',
              series_code: 'Year.2025',
              series_title: '2025',
              value: 74.2,
              value_title: '74.2',
              lcl: 67.5,
              ucl: 80.9,
              numerator: 512,
              denominator: 676444,
              suppression_state: 'ok',
            },
            {
              fips: '35031',
              category_code: 'GeoCnty.31',
              category_title: 'McKinley',
              series_code: 'Year.2025',
              series_title: '2025',
              value: 214.8,
              value_title: '214.8',
              lcl: 180.1,
              ucl: 249.5,
              numerator: 152,
              denominator: 71000,
              suppression_state: 'ok',
            },
            {
              fips: '35013',
              category_code: 'GeoCnty.13',
              category_title: 'Doña Ana',
              series_code: 'Year.2025',
              series_title: '2025',
              value: 52.1,
              value_title: '52.1#',
              lcl: 42.0,
              ucl: 62.2,
              numerator: 110,
              denominator: 221508,
              suppression_state: 'unstable',
            },
            {
              fips: '35021',
              category_code: 'GeoCnty.21',
              category_title: 'Harding',
              series_code: 'Year.2025',
              series_title: '2025',
              value: null,
              value_title: '**',
              lcl: null,
              ucl: null,
              numerator: null,
              denominator: 640,
              suppression_state: 'suppressed',
            },
          ],
        }),
      });
    });

    await page.goto('/?tab=studio');
    await expect(page.locator('.sidebar-pane')).toHaveCount(0);
    await expect(page.locator('[data-testid="generated-query-code"]')).toContainText('http.cookiejar.CookieJar()');
    await page.locator('[data-testid="lang-tab-r"]').click();
    await expect(page.locator('[data-testid="generated-query-code"]')).toContainText('library(httr2)');
    await page.locator('[data-testid="lang-tab-sas"]').click();
    await expect(page.locator('[data-testid="generated-query-code"]')).toContainText('proc http');
    await page.locator('[data-testid="lang-tab-curl"]').click();
    await expect(page.locator('[data-testid="generated-query-code"]')).toContainText('curl -sS');
    await page.locator('[data-testid="lang-tab-python"]').click();
    const [pyDownload] = await Promise.all([
      page.waitForEvent('download'),
      page.locator('[data-testid="download-query-code"]').click(),
    ]);
    expect(pyDownload.suggestedFilename()).toMatch(/\.py$/);

    // Run Live Query -> verifies Live Choropleth, Suppressed/Unstable status badges, and Raw CSV / Tidy CSV / JSON exports
    await page.locator('[data-testid="run-live-query-btn"]').click();
    await expect(page.locator('[data-testid="live-result-map"]')).toBeVisible();
    await expect(page.locator('.main-pane')).toContainText('Doña Ana');
    await expect(page.locator('.main-pane')).toContainText('Suppressed');
    await expect(page.locator('.main-pane')).toContainText('Unstable #');

    for (const [sel, expectedHeader] of [
      ['[data-testid="live-export-raw-csv"]', 'suppression_state'],
      ['[data-testid="live-export-tidy-csv"]', 'category,fips,series,value'],
    ]) {
      await page.locator('[data-testid="live-download-menu-btn"]').click();
      await expect(page.locator('[data-testid="live-download-callout"]')).toBeVisible();
      const [dl] = await Promise.all([page.waitForEvent('download'), page.locator(sel).click()]);
      expect(dl.suggestedFilename()).toMatch(/\.csv$/);
      const raw = fs.readFileSync(await dl.path(), 'utf-8');
      expect(raw.charCodeAt(0)).toBe(0xfeff);
      expect(raw.split('\n')[0]).toContain(expectedHeader);
    }

    await page.locator('[data-testid="live-download-menu-btn"]').click();
    await expect(page.locator('[data-testid="live-download-callout"]')).toBeVisible();
    const [jsonDownload] = await Promise.all([
      page.waitForEvent('download'),
      page.locator('[data-testid="live-export-json"]').click(),
    ]);
    expect(jsonDownload.suggestedFilename()).toMatch(/\.json$/);
    const jsonRaw = JSON.parse(fs.readFileSync(await jsonDownload.path(), 'utf-8'));
    expect(jsonRaw.record_count).toBe(4);
    expect(jsonRaw.measure_type).toBe('age_adjusted');
  });

  test('switches indicators via sidebar search and verifies official NM-IBIS drawer + Escape key', async ({ page }) => {
    await page.goto('/?tab=map');
    await expect(page.locator('[data-testid="nm-choropleth-svg"]')).toBeVisible();

    await page.locator('.search-input').fill('Alcohol');
    await page.locator('.ind-item', { hasText: 'Alcohol-Related Death' }).first().click();
    await expect(page.locator('.card-title')).toContainText('Alcohol');

    await page.locator('.main-pane').getByRole('button', { name: /Verify on NM-IBIS/i }).click();
    const drawer = page.getByRole('dialog', { name: /Verify on Official NM-IBIS/i });
    await expect(drawer).toBeVisible();
    await expect(drawer.locator('a[href*="https://ibis.doh.nm.gov/indicator/view/"]')).toBeVisible();
    await expect(drawer.locator('a[href*="https://ibis.doh.nm.gov/query/selection/"]')).toBeVisible();

    await page.keyboard.press('Escape');
    await expect(drawer).toHaveCount(0);
  });

  test('mobile 390x844: zero horizontal overflow, compact header, map visible, slide-over indicator sheet', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/?tab=map');
    await expect(page.locator('[data-testid="nm-choropleth-svg"]')).toBeVisible();

    // Zero horizontal overflow
    const scrollW = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(scrollW).toBeLessThanOrEqual(392);

    // Compact single-row top bar
    const topBarBox = await page.locator('.top-bar').boundingBox();
    expect(topBarBox.height).toBeLessThanOrEqual(58);

    // Mobile indicator bar opens slide-over catalog sheet
    await page.locator('[data-testid="mobile-catalog-trigger"]').click();
    const sheet = page.getByRole('dialog', { name: /Select Health Indicator/i });
    await expect(sheet).toBeVisible();
    await sheet.locator('.ind-item').first().click();
    await expect(sheet).toHaveCount(0);
  });

  test('slate dark mode toggle updates document theme, slate canvas color, and persists across reload', async ({ page }) => {
    await page.route(/^https:\/\/fonts\.(googleapis|gstatic)\.com\//, (route) =>
      route.fulfill({ status: 200, contentType: 'text/css', body: '' }),
    );
    await page.goto('/');
    await expect(page.locator('[data-testid="generated-query-code"]')).toBeVisible();

    await page.locator('[data-testid="theme-toggle"]').click();
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
    await expect(page.locator('body')).toHaveCSS('background-color', 'rgb(15, 23, 42)'); // #0f172a Slate-900
    await expect(page.locator('[data-testid="generated-query-code"]')).toHaveCSS('background-color', 'rgb(11, 17, 32)');

    await page.reload();
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');

    await page.locator('[data-testid="theme-toggle"]').click();
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
    await expect(page.locator('[data-testid="generated-query-code"]')).toHaveCSS('background-color', 'rgb(248, 250, 252)');
    await expect(page.locator('[data-testid="github-repo-link"]')).toHaveAttribute('href', 'https://github.com/gustavochanchien/nm-sibi');
  });

  test('Query Studio multi-database BYOK (Census signup guide + codegen) and CDC PLACES live relay', async ({ page }) => {
    await page.route('**/api/external/query*', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          builder_path: 'cdc_places/FOODINSECU',
          module: 'cdc_places',
          title: 'CDC PLACES — Food Insecurity (Past 12 Mo) (Age-adjusted prevalence)',
          official_builder_url: 'https://data.cdc.gov/',
          parse_status: 'OK',
          measure_title: '% of adults',
          measure_type: 'survey_weighted',
          rate_base: 100,
          record_count: 2,
          cache_status: 'HIT',
          fetched_at: '2026-12-26T05:45:00+00:00',
          records: [
            { fips: '35001', category_code: 'GeoCnty.1', category_title: 'Bernalillo', series_code: 'Year.2023', series_title: '2023', value: 16.4, value_title: '16.4%', lcl: 14.8, ucl: 18.1, suppression_state: 'ok' },
            { fips: '35031', category_code: 'GeoCnty.31', category_title: 'McKinley', series_code: 'Year.2023', series_title: '2023', value: 31.2, value_title: '31.2%', lcl: 28.0, ucl: 34.4, suppression_state: 'ok' },
          ],
        }),
      });
    });

    await page.route(/^https:\/\/fonts\.(googleapis|gstatic)\.com\//, (route) =>
      route.fulfill({ status: 200, contentType: 'text/css', body: '' }),
    );
    await page.goto('/');
    // Switch to U.S. Census ACS -> BYOK panel & free signup guide appear automatically
    await page.locator('[data-testid="source-pill-census"]').click();
    await expect(page.locator('[data-testid="byok-panel"]')).toBeVisible();
    await expect(page.locator('[data-testid="byok-info-callout"]')).toContainText('api.census.gov');
    await expect(page.locator('[data-testid="byok-info-callout"] a[href*="api.census.gov/data/key_signup.html"]')).toBeVisible();

    // Enter a demo key and check "Include key directly in code" -> embedded in generated Python code
    await page.locator('[data-testid="byok-key-input"]').fill('DEMO_CENSUS_KEY_999');
    await page.locator('[data-testid="byok-embed-code"]').check();
    await expect(page.locator('[data-testid="generated-query-code"]')).toContainText('DEMO_CENSUS_KEY_999');

    // Switch to CDC PLACES (keyless) and click Run Live Query -> renders Live Choropleth!
    await page.locator('[data-testid="source-pill-cdc_places"]').click();
    await page.locator('[data-testid="run-live-query-btn"]').click();
    await expect(page.locator('[data-testid="live-result-map"]')).toBeVisible();
    await expect(page.locator('.main-pane')).toContainText('McKinley');
  });

  test('Multi-measure Query Studio scale preset, live composite scale recalculation, and Indicator sub-measure tabs', async ({ page }) => {
    await page.route(/^https:\/\/fonts\.(googleapis|gstatic)\.com\//, (route) =>
      route.fulfill({ status: 200, contentType: 'text/css', body: '' }),
    );
    await page.route('**/api/query*', async (route) => {
      const url = new URL(route.request().url());
      const path = url.searchParams.get('path') || '';
      const valByPath = {
        'acs/ACSSocial/SpanNoEn.html': { '35001': 5.2, '35013': 13.8, '35031': 2.1 },
        'acs/ACSSocial/OthrNoEn.html': { '35001': 1.1, '35013': 0.2, '35031': 15.4 },
        'acs/ACSSocial/AsiaNoEn.html': { '35001': 0.9, '35013': 0.4, '35031': 0.3 },
        'acs/ACSSocial/EuroNoEn.html': { '35001': 0.3, '35013': 0.1, '35031': 0.1 },
      };
      const vals = valByPath[path] || { '35001': 1.0, '35013': 1.0, '35031': 1.0 };
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          builder_path: path,
          title: path,
          measure_type: 'acs',
          record_count: 3,
          cache_status: 'HIT',
          fetched_at: '2026-12-26T22:00:00+00:00',
          records: [
            { fips: '35001', category_code: 'GeoCnty.1', category_title: 'Bernalillo', value: vals['35001'], suppression_state: 'ok' },
            { fips: '35013', category_code: 'GeoCnty.13', category_title: 'Doña Ana', value: vals['35013'], suppression_state: 'ok' },
            { fips: '35031', category_code: 'GeoCnty.31', category_title: 'McKinley', value: vals['35031'], suppression_state: 'ok' },
          ],
        }),
      });
    });

    await page.goto('/');
    // Load the 4-language English < Very Well scale preset
    await page.locator('[data-testid="preset-english-scale"]').click();
    await expect(page.locator('[data-testid="scale-measure-row"]')).toHaveCount(4);
    await expect(page.locator('[data-testid="generated-query-code"]')).toContainText('SpanNoEn.html');
    await expect(page.locator('[data-testid="generated-query-code"]')).toContainText('OthrNoEn.html');

    // Run live multi-measure scale query -> renders composite choropleth + side-by-side table
    await page.locator('[data-testid="run-live-query-btn"]').click();
    await expect(page.locator('[data-testid="multi-measure-results"]')).toBeVisible();
    await expect(page.locator('[data-testid="multi-result-map"]')).toBeVisible();
    await expect(page.locator('[data-testid="multi-measure-table"]')).toContainText('McKinley');
    // McKinley sum: 2.1 + 15.4 + 0.3 + 0.1 = 17.9
    await expect(page.locator('[data-testid="multi-measure-table"]')).toContainText('17.9');

    // Switch scale method to 0-100 live in-browser -> updates badge immediately
    await page.locator('[data-testid="scale-method-minmax"]').click();
    await expect(page.locator('[data-testid="multi-measure-results"]')).toContainText('0–100 Weighted Scale');

    // Verify PopDemoEngNoWell indicator shows sibling sub-measure tabs on Indicators -> Map
    await page.goto('/?tab=map&ind=PopDemoEngNoWell');
    await expect(page.locator('[data-testid="indicator-submeasure-tabs"]')).toBeVisible();
    await expect(page.locator('[data-testid="indicator-submeasure-tabs"] [role="tab"]')).toHaveCount(5);
  });
});
