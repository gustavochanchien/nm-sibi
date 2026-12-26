import { describe, expect, it } from 'vitest';
import { mount } from '@vue/test-utils';
import fs from 'node:fs';
import path from 'node:path';
import ExploreMapView from '../src/views/ExploreMapView.vue';
import ComparePoolView from '../src/views/ComparePoolView.vue';
import EquityDisparityView from '../src/views/EquityDisparityView.vue';
import VerifyIbisDrawer from '../src/components/VerifyIbisDrawer.vue';
import { countyMatrixToCsv, escapeCsvCell, rowsToCsv } from '../src/utils/ibisVerify.js';

const mockGeo = {
  viewbox: [500, 560],
  counties: [
    { fips: '35001', name: 'Bernalillo', region: 'Metro', pop: 676444, is_metro: true, is_frontier: false, path: 'M0,0 L10,0 L10,10 Z', cx: 5, cy: 5 },
    { fips: '35011', name: 'De Baca', region: 'Southeast', pop: 1698, is_metro: false, is_frontier: true, path: 'M20,0 L30,0 L30,10 Z', cx: 25, cy: 5 },
    { fips: '35013', name: 'Dona Ana', region: 'Southwest', pop: 219561, is_metro: true, is_frontier: false, path: 'M40,0 L50,0 L50,10 Z', cx: 45, cy: 5 },
  ],
};

const mockIndicator = {
  name: 'AlcoholRelatedDth',
  title: 'Alcohol - Alcohol-Related Death',
  org_unit: 'NMDOH Bureau of Vital Records',
  data_sources: ['NM Death Certificate Database'],
  published_date: '2025-03-14',
  summary_url: 'https://ibis.doh.nm.gov/indicator/summary/AlcoholRelatedDth.html',
  measure_title: 'Deaths per 100,000 Population, Age-adjusted',
  rate_base: 100000,
  data_notes: 'Rates have been age-adjusted to the 2000 US standard population.',
  views: [
    {
      view_name: 'AlcoholRelatedDth.Cnty',
      dimension: 'county',
      source_url: 'https://ibis.doh.nm.gov/indicator/view/AlcoholRelatedDth.Cnty.html',
      fetched_at: '2026-12-24T00:00:00Z',
      rows: [
        { category_code: 'GeoCnty.1', category_title: 'Bernalillo', fips: '35001', constant_title: '2019-2023', value: 85.3, lcl: 82.2, ucl: 88.4, numerator: 3106, denominator: 3380302, attr: '', note: '' },
        { category_code: 'GeoCnty.11', category_title: 'De Baca', fips: '35011', constant_title: '2019-2023', value: 100.1, lcl: 26.5, ucl: 173.8, numerator: 9, denominator: 8445, attr: 'Unstable', note: '#' },
        { category_code: 'GeoCnty.13', category_title: 'Dona Ana', fips: '35013', constant_title: '2019-2023', value: 53.1, lcl: 48.7, ucl: 57.5, numerator: 602, denominator: 1118541, attr: '', note: '' },
        { category_code: 'GeoState.35', category_title: 'New Mexico', fips: null, constant_title: '2019-2023', value: 78.4, lcl: 76.2, ucl: 80.6, numerator: 8400, denominator: 10550000, attr: '', note: '' },
      ],
    },
    {
      view_name: 'AlcoholRelatedDth.RacEth',
      dimension: 'raceth',
      source_url: 'https://ibis.doh.nm.gov/indicator/view/AlcoholRelatedDth.RacEth.html',
      fetched_at: '2026-12-24T00:00:00Z',
      rows: [
        { category_code: 'RacEth.1', category_title: 'American Indian / Alaska Native', constant_title: '2019-2023', value: 190.5, lcl: 178.0, ucl: 203.0, attr: '', note: '' },
        { category_code: 'RacEth.2', category_title: 'Hispanic', constant_title: '2019-2023', value: 79.0, lcl: 75.5, ucl: 82.5, attr: '', note: '' },
        { category_code: 'RacEth.3', category_title: 'White (Non-Hispanic)', constant_title: '2019-2023', value: 55.2, lcl: 52.0, ucl: 58.4, attr: '', note: '' },
      ],
    },
  ],
};

describe('NM-SIBI UI Workspaces & Official Verify Drawer', () => {
  it('ExploreMapView renders choropleth, exact map values, unstable badge, and Verify button', () => {
    const wrapper = mount(ExploreMapView, {
      props: { indicator: mockIndicator, geo: mockGeo },
    });
    expect(wrapper.text()).toContain('Alcohol - Alcohol-Related Death');
    expect(wrapper.text()).toContain('Verify on NM-IBIS');
    expect(wrapper.text()).toContain('Unstable (#)');
    expect(wrapper.text()).toContain('Highest Reliable County');
    expect(wrapper.find('svg').exists()).toBe(true);
    expect(wrapper.text()).toContain('85.3');
  });

  it('ComparePoolView computes Rate Ratio, Excess Events, and Grant-Ready Summary Paragraph', () => {
    const wrapper = mount(ComparePoolView, {
      props: { indicator: mockIndicator, geo: mockGeo, initialCountyFips: '35001' },
    });
    expect(wrapper.text()).toContain('Rate Ratio (A ÷ B)');
    expect(wrapper.text()).toContain('Grant-Ready / CHNA Plain-English Summary Paragraph');
    expect(wrapper.text()).toContain('Bernalillo County');
  });

  it('EquityDisparityView renders Forest Plot, Disparity Ratios, and Pearcy-Keppel Index', () => {
    const wrapper = mount(EquityDisparityView, {
      props: { indicator: mockIndicator },
    });
    expect(wrapper.text()).toContain('Forest Plot');
    expect(wrapper.text()).toContain('American Indian / Alaska Native');
    expect(wrapper.text()).toContain('Index of Disparity');
    expect(wrapper.text()).toContain('3.45×');
  });

  it('VerifyIbisDrawer exposes exact official ibis.doh.nm.gov link, query builder, and citation', () => {
    const wrapper = mount(VerifyIbisDrawer, {
      props: { open: true, indicator: mockIndicator, activeView: mockIndicator.views[0] },
    });
    const links = wrapper.findAll('a').map((a) => a.attributes('href'));
    expect(links).toContain('https://ibis.doh.nm.gov/indicator/view/AlcoholRelatedDth.Cnty.html');
    expect(links).toContain('https://ibis.doh.nm.gov/indicator/summary/AlcoholRelatedDth.html');
    expect(links).toContain('https://ibis.doh.nm.gov/query/selection/mort/_MortSelection.html');
    expect(wrapper.text()).toContain('NM-IBIS');
  });

  it('ExploreMapView renders valid numeric SVG viewBox with real public/data/nm_geo.json object schema', () => {
    const realGeo = JSON.parse(
      fs.readFileSync(path.resolve(process.cwd(), 'public/data/nm_geo.json'), 'utf-8')
    );
    const wrapper = mount(ExploreMapView, {
      props: { indicator: mockIndicator, geo: realGeo },
    });
    const svg = wrapper.find('[data-testid="nm-choropleth-svg"]');
    expect(svg.exists()).toBe(true);
    const vb = svg.attributes('viewbox') || svg.attributes('viewBox');
    expect(vb).toMatch(/^0 0 620(\.0)? 697\.4$/);
    expect(wrapper.findAll('g[data-fips]').length).toBe(33);
  });

  it('raw CSV serializers prepend UTF-8 BOM and neutralize spreadsheet formula injection', () => {
    expect(escapeCsvCell('=CMD()')).toBe("'=CMD()");
    expect(escapeCsvCell('+1+1')).toBe("'+1+1");
    const csv = rowsToCsv(mockIndicator.views[0].rows, mockIndicator, mockIndicator.views[0]);
    expect(csv.charCodeAt(0)).toBe(0xfeff);
    expect(csv).toContain('Bernalillo');
    expect(csv).toContain('https://ibis.doh.nm.gov/indicator/view/AlcoholRelatedDth.Cnty.html');

    const realGeo = JSON.parse(
      fs.readFileSync(path.resolve(process.cwd(), 'public/data/nm_geo.json'), 'utf-8')
    );
    const realMat = JSON.parse(
      fs.readFileSync(path.resolve(process.cwd(), 'public/data/county_matrix.json'), 'utf-8')
    );
    const mcsv = countyMatrixToCsv(realMat, realGeo);
    expect(mcsv.charCodeAt(0)).toBe(0xfeff);
    expect(mcsv.trim().split('\n').length).toBe(34);
  });
});
