import { describe, expect, it } from 'vitest';
import {
  buildIbisParams,
  buildRelayQueryUrl,
  generateCurlCode,
  generateMultiMeasureCode,
  generatePythonCode,
  generateRCode,
  generateSasCode,
} from '../src/utils/queryCodegen.js';
import {
  buildExternalRelayUrl,
  generateExternalCode,
  getSourceById,
} from '../src/utils/externalSources.js';

const sampleBuilder = {
  path: 'mort/Indicator/Alcohol.html',
  module: 'mort',
  title: 'Mortality Indicators - Alcohol-related Death Rates, Age-adjusted',
  builder_url: 'https://ibis.doh.nm.gov/query/builder/mort/Indicator/Alcohol.html',
  submit_url: 'https://ibis.doh.nm.gov/query/submit/mort/Indicator/Alcohol.html',
  result_url: 'https://ibis.doh.nm.gov/query/result/mort/Indicator/Alcohol.html',
};

const sampleConfig = {
  geoMode: 'GeoCnty',
  selectedCountyFips: ['35001', '35031'],
  yearDim: 'Year',
  years: ['2025', '2024', '2023'],
  demoFilters: { Sex: ['1'] },
  rowDim: 'GeoProxy',
  colDim: 'YearProxy',
};

describe('queryCodegen.js — Python, R, SAS, and cURL NM-IBIS generators', () => {
  it('buildIbisParams maps 5-digit NM FIPS to NM-IBIS GeoCnty codes and disables server charts/maps', () => {
    const params = buildIbisParams(sampleConfig);
    expect(params).toContainEqual(['GeoProxy', 'GeoCnty']);
    expect(params).toContainEqual(['GeoCnty', '1']); // Bernalillo
    expect(params).toContainEqual(['GeoCnty', '31']); // McKinley
    expect(params).toContainEqual(['YearProxy', 'Year']);
    expect(params).toContainEqual(['Year', '2025']);
    expect(params).toContainEqual(['Sex', '1']);
    expect(params).toContainEqual(['_ChartName', 'None']);
    expect(params).toContainEqual(['_MapName', 'None']);
  });

  it('generates complete self-contained Python, R, SAS, and cURL scripts', () => {
    const py = generatePythonCode(sampleBuilder, sampleConfig);
    expect(py).toContain('http.cookiejar.CookieJar()');
    expect(py).toContain('mort/Indicator/Alcohol.html');
    expect(py).toContain('DataViz\\.records');

    const r = generateRCode(sampleBuilder, sampleConfig);
    expect(r).toContain('library(httr2)');
    expect(r).toContain('req_cookie_preserve');
    expect(r).toContain('fromJSON');

    const sas = generateSasCode(sampleBuilder, sampleConfig);
    expect(sas).toContain('proc http');
    expect(sas).toContain('cookiefile=cookies');
    expect(sas).toContain('libname ibisjson json');

    const sh = generateCurlCode(sampleBuilder, sampleConfig);
    expect(sh).toContain('curl -sS -c "$COOKIES"');
    expect(sh).toContain('--data-urlencode "GeoCnty=31"');
  });

  it('buildRelayQueryUrl produces canonical sorted GET URLs for CDN caching', () => {
    const urlA = buildRelayQueryUrl(sampleBuilder, sampleConfig, '/api/query');
    const urlB = buildRelayQueryUrl(
      sampleBuilder,
      {
        ...sampleConfig,
        selectedCountyFips: ['35031', '35001'],
        years: ['2023', '2025', '2024'],
      },
      '/api/query'
    );
    expect(urlA).toBe(urlB);
    expect(urlA).toContain('path=mort%2FIndicator%2FAlcohol.html');
    expect(urlA).toContain('cnty=1%2C31');
    expect(urlA).toContain('years=2025%2C2024%2C2023');
    expect(urlA).toContain('f=Sex%3A1');
  });

  it('generates external Census & EPA BYOK code safely (env var by default, opt-in embed when checked)', () => {
    const census = getSourceById('census');
    const incMetric = census.metrics[0];
    const url = buildExternalRelayUrl('census', { metricId: incMetric.id, years: ['2022', '2023'], selectedCountyFips: ['35031', '35001'] });
    expect(url).toContain('source=census');
    expect(url).toContain('years=2023%2C2022');
    expect(url).not.toContain('secret');

    const pyEnv = generateExternalCode('python', census, incMetric, { years: ['2023'] }, { includeKey: false, apiKey: 'demo_key_123' });
    expect(pyEnv).toContain('CENSUS_API_KEY');
    expect(pyEnv).not.toContain('demo_key_123');
    expect(pyEnv).toContain('api.census.gov/data/key_signup.html');

    const pyEmbed = generateExternalCode('python', census, incMetric, { years: ['2023'] }, { includeKey: true, apiKey: 'demo_key_123' });
    expect(pyEmbed).toContain('demo_key_123');

    const epa = getSourceById('epa');
    const pm25 = epa.metrics.find((m) => m.id === 'aqs_88101');
    const rCode = generateExternalCode('r', epa, pm25, { years: ['2024'] }, { includeKey: true, apiKey: 'mykey', apiEmail: 'test@nm.gov' });
    expect(rCode).toContain('test@nm.gov');
    expect(rCode).toContain('mykey');
  });

  it('generates combined multi-measure & composite scale scripts in Python, R, SAS, and cURL', () => {
    const entries = [
      {
        label: 'Spanish (< Very Well)',
        weight: 1,
        reverse: false,
        builder: {
          path: 'acs/ACSSocial/SpanNoEn.html',
          title: 'Spanish',
          builder_url: 'https://ibis.doh.nm.gov/query/builder/acs/ACSSocial/SpanNoEn.html',
          submit_url: 'https://ibis.doh.nm.gov/query/submit/acs/ACSSocial/SpanNoEn.html',
          result_url: 'https://ibis.doh.nm.gov/query/result/acs/ACSSocial/SpanNoEn.html',
        },
      },
      {
        label: 'Other / Indigenous (< Very Well)',
        weight: 2,
        reverse: false,
        builder: {
          path: 'acs/ACSSocial/OthrNoEn.html',
          title: 'Other Language',
          builder_url: 'https://ibis.doh.nm.gov/query/builder/acs/ACSSocial/OthrNoEn.html',
          submit_url: 'https://ibis.doh.nm.gov/query/submit/acs/ACSSocial/OthrNoEn.html',
          result_url: 'https://ibis.doh.nm.gov/query/result/acs/ACSSocial/OthrNoEn.html',
        },
      },
    ];
    const py = generateMultiMeasureCode('python', entries, sampleConfig, { method: 'sum', label: 'English < Very Well' });
    expect(py).toContain('SpanNoEn.html');
    expect(py).toContain('OthrNoEn.html');
    expect(py).toContain('composite_scale');
    expect(py).toContain('SCALE_METHOD = "sum"');

    const r = generateMultiMeasureCode('r', entries, sampleConfig, { method: 'minmax', label: 'English Scale' });
    expect(r).toContain('SpanNoEn.html');
    expect(r).toContain('scale_method <- "minmax"');

    const sas = generateMultiMeasureCode('sas', entries, sampleConfig, { method: 'sum' });
    expect(sas).toContain('%macro fetch_ibis');
    expect(sas).toContain('composite_sum');

    const sh = generateMultiMeasureCode('curl', entries, sampleConfig, { method: 'sum' });
    expect(sh).toContain('SpanNoEn.html');
    expect(sh).toContain('OthrNoEn.html');
  });
});
