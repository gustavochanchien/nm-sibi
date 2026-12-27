import { describe, expect, it } from 'vitest';
import {
  analyzeTrend,
  byarPoissonCI,
  checkReliability,
  compareRates,
  computeCompositeScale,
  correlateIndicators,
  disparityMetrics,
  formatPValue,
  normalCdf,
  poolCounties,
  studentTPValue,
  twoSidedPFromZ,
} from '../src/stats/biostats.js';

describe('biostats.js — epidemiological & statistical precision', () => {
  it('normalCdf & twoSidedPFromZ match standard normal tables to 5 decimals', () => {
    expect(normalCdf(0)).toBeCloseTo(0.5, 6);
    expect(normalCdf(1.959964)).toBeCloseTo(0.975, 5);
    expect(twoSidedPFromZ(1.959964)).toBeCloseTo(0.05, 5);
    expect(twoSidedPFromZ(2.575829)).toBeCloseTo(0.01, 5);
  });

  it('studentTPValue matches scipy.stats.t.sf(abs(t), df)*2', () => {
    // Verified against scipy.stats.t.sf:
    // t=2.228139, df=10 -> p=0.050000
    // t=3.169273, df=10 -> p=0.010000
    // t=2.039513, df=31 -> p=0.050000
    expect(studentTPValue(2.228139, 10)).toBeCloseTo(0.05, 4);
    expect(studentTPValue(3.169273, 10)).toBeCloseTo(0.01, 4);
    expect(studentTPValue(2.039513, 31)).toBeCloseTo(0.05, 4);
    expect(studentTPValue(0, 20)).toBeCloseTo(1.0, 6);
  });

  it('byarPoissonCI produces exact CDC/NCHS Poisson 95% CIs including zero-event upper bound', () => {
    // 100 events / 200,000 pop -> crude rate 50.0 per 100k; Byar CI approx [40.68, 60.81]
    const ci = byarPoissonCI(100, 200000, 100000);
    expect(ci.rate).toBeCloseTo(50.0, 4);
    expect(ci.lcl).toBeCloseTo(40.68, 1);
    expect(ci.ucl).toBeCloseTo(60.81, 1);
    expect(ci.rsePct).toBeCloseTo(10.0, 4);

    // Zero events exact upper 95% Poisson limit: -ln(0.025)/denom * 100,000
    const zci = byarPoissonCI(0, 10000, 100000);
    expect(zci.rate).toBe(0);
    expect(zci.lcl).toBe(0);
    expect(zci.ucl).toBeCloseTo(36.89, 1);
  });

  it('checkReliability honors NMDOH Unstable (#) flag and NCHS RSE >= 30% rule', () => {
    // Real NM-IBIS AlcoholRelatedDth.Cnty De Baca row: 100.1 [26.5, 173.8], n=9, Unstable (#)
    const debaca = checkReliability({
      value: 100.1,
      lcl: 26.5,
      ucl: 173.8,
      numerator: 9,
      attr: 'Unstable',
      note: '#',
    });
    expect(debaca.status).toBe('unstable');
    expect(debaca.rsePct).toBeGreaterThan(35);

    // Real NM-IBIS Bernalillo row: 85.3 [82.2, 88.4], n=3106
    const bern = checkReliability({
      value: 85.3,
      lcl: 82.2,
      ucl: 88.4,
      numerator: 3106,
      attr: '',
      note: '',
    });
    expect(bern.status).toBe('reliable');
    expect(bern.rsePct).toBeLessThan(3);

    expect(checkReliability({ value: null }).status).toBe('suppressed');
  });

  it('compareRates computes exact RR, RD, p-value, excess events & grant-ready narrative', () => {
    const a = {
      label: 'Bernalillo',
      value: 85.3,
      lcl: 82.2,
      ucl: 88.4,
      numerator: 3106,
      denominator: 3380302,
    };
    const b = {
      label: 'Dona Ana',
      value: 53.1,
      lcl: 48.7,
      ucl: 57.5,
      numerator: 602,
      denominator: 1118541,
    };
    const cmp = compareRates(a, b, 100000, 'deaths per 100,000');
    expect(cmp.rd).toBeCloseTo(32.2, 4);
    expect(cmp.rr).toBeCloseTo(85.3 / 53.1, 4);
    expect(cmp.significant).toBe(true);
    expect(cmp.pMain).toBeLessThan(0.0001);
    expect(cmp.cisOverlap).toBe(false);
    expect(cmp.excessEvents).toBeCloseTo(((85.3 - 53.1) / 100000) * 3380302, 0);
    expect(cmp.summaryParagraph).toContain('Bernalillo');
    expect(cmp.summaryParagraph).toContain('Rate Ratio');
  });

  it('poolCounties sums numerators & denominators across a frontier coalition cleanly', () => {
    const res = poolCounties(
      [
        { category_title: 'De Baca', value: 100.1, lcl: 26.5, ucl: 173.8, numerator: 9, denominator: 8445, attr: 'Unstable' },
        { category_title: 'Guadalupe', value: 93.6, lcl: 56.6, ucl: 130.6, numerator: 27, denominator: 21930, attr: '' },
      ],
      100000,
      true
    );
    expect(res.ok).toBe(true);
    expect(res.numerator).toBe(36);
    expect(res.denominator).toBe(30375);
    expect(res.value).toBeCloseTo((36 / 30375) * 100000, 3);
    expect(res.unstableComponentCount).toBe(1);
    expect(res.reliability.status).toBe('reliable'); // Pooling lifted RSE below 20%!
    expect(res.ageAdjustedNotice).toContain('crude rate');
  });

  it('analyzeTrend computes log-linear APC, 95% CI, p-value, and pre/post policy split', () => {
    // Exact 10%/year exponential growth: y = 10 * 1.1^(year - 2015)
    const pts = [2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022].map((y) => ({
      year: y,
      value: 10 * Math.pow(1.1, y - 2015),
    }));
    const tr = analyzeTrend(pts, 2019);
    expect(tr.ok).toBe(true);
    expect(tr.apcPct).toBeCloseTo(10.0, 3);
    expect(tr.significant).toBe(true);
    expect(tr.direction).toBe('increasing');
    expect(tr.policySplit.policyYear).toBe(2019);
    expect(tr.policySplit.postMean).toBeGreaterThan(tr.policySplit.preMean);
  });

  it('correlateIndicators computes exact Pearson r, Spearman rho, R^2, OLS & outliers', () => {
    const pairs = [
      { fips: '35001', name: 'A', x: 10, y: 20 },
      { fips: '35003', name: 'B', x: 20, y: 40 },
      { fips: '35005', name: 'C', x: 30, y: 60 },
      { fips: '35007', name: 'D', x: 40, y: 80 },
      { fips: '35009', name: 'E', x: 50, y: 100 },
      { fips: '35011', name: 'F', x: 60, y: 120 },
    ];
    const corr = correlateIndicators(pairs);
    expect(corr.ok).toBe(true);
    expect(corr.pearsonR).toBeCloseTo(1.0, 6);
    expect(corr.spearmanRho).toBeCloseTo(1.0, 6);
    expect(corr.slope).toBeCloseTo(2.0, 6);
    expect(corr.intercept).toBeCloseTo(0.0, 6);
    expect(corr.pPearson).toBeLessThan(0.0001);
  });

  it('disparityMetrics identifies reference group, Max/Min ratio & Index of Disparity', () => {
    const res = disparityMetrics([
      { code: 'AIAN', label: 'American Indian / Alaska Native', value: 180, lcl: 165, ucl: 195 },
      { code: 'Hisp', label: 'Hispanic', value: 75, lcl: 70, ucl: 80 },
      { code: 'White', label: 'White (Non-Hispanic)', value: 50, lcl: 46, ucl: 54 },
      { code: 'Asian', label: 'Asian / Pacific Islander', value: 25, lcl: 18, ucl: 32 },
    ]);
    expect(res.ok).toBe(true);
    expect(res.reference.code).toBe('Asian');
    expect(res.maxMinRatio).toBeCloseTo(180 / 25, 4);
    expect(res.indexOfDisparity).toBeGreaterThan(200);
    expect(formatPValue(0.00001)).toBe('p < 0.0001');
  });

  it('computeCompositeScale computes exact sum, weighted mean, 0-100 minmax (with reverse), and z-score scales', () => {
    const series = [
      {
        key: 'spanish',
        label: 'Spanish (< Very Well)',
        weight: 1,
        reverse: false,
        valuesByKey: { '35001': 5.0, '35013': 12.0, '35031': 2.0 },
      },
      {
        key: 'other',
        label: 'Other / Indigenous (< Very Well)',
        weight: 1,
        reverse: false,
        valuesByKey: { '35001': 1.0, '35013': 0.5, '35031': 14.0 },
      },
    ];

    const sumRes = computeCompositeScale(series, { method: 'sum' });
    expect(sumRes.ok).toBe(true);
    expect(sumRes.byKey['35031'].score).toBeCloseTo(16.0, 2);
    expect(sumRes.byKey['35013'].score).toBeCloseTo(12.5, 2);
    expect(sumRes.byKey['35001'].score).toBeCloseTo(6.0, 2);
    expect(sumRes.ranked[0].key).toBe('35031');

    const meanRes = computeCompositeScale(series, { method: 'mean' });
    expect(meanRes.byKey['35031'].score).toBeCloseTo(8.0, 2);

    const mmRes = computeCompositeScale(
      [
        { key: 'a', label: 'A', weight: 1, reverse: false, valuesByKey: { c1: 0, c2: 50, c3: 100 } },
        { key: 'b', label: 'B', weight: 1, reverse: true, valuesByKey: { c1: 100, c2: 50, c3: 0 } },
      ],
      { method: 'minmax' }
    );
    expect(mmRes.byKey.c3.score).toBeCloseTo(100, 2);
    expect(mmRes.byKey.c2.score).toBeCloseTo(50, 2);
    expect(mmRes.byKey.c1.score).toBeCloseTo(0, 2);

    const zRes = computeCompositeScale(series, { method: 'zscore' });
    expect(zRes.ok).toBe(true);
    expect(zRes.byKey['35031'].score).toBeGreaterThan(zRes.byKey['35001'].score);
  });
});
