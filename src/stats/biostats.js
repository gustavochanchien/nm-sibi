/**
 * NM-SIBI In-Browser Light Biostatistics Engine
 * Pure ES module (zero dependencies) cross-validated against Python scipy.stats
 * and CDC / NCHS / NMDOH public health epidemiology standards.
 */

const Z_95 = 1.959963984540054;

/** Abramowitz & Stegun 7.1.26 erf(x), max error < 1.5e-7 */
export function erf(x) {
  const sign = x < 0 ? -1 : 1;
  const ax = Math.abs(x);
  const t = 1 / (1 + 0.3275911 * ax);
  const y =
    1 -
    (((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) *
      t) *
      Math.exp(-ax * ax);
  return sign * y;
}

export function normalCdf(z) {
  return 0.5 * (1 + erf(z / Math.SQRT2));
}

export function twoSidedPFromZ(z) {
  if (!Number.isFinite(z)) return 1;
  return Math.max(0, Math.min(1, 2 * (1 - normalCdf(Math.abs(z)))));
}

/** Lanczos log-gamma for exact Beta / Student-t CDF */
function lnGamma(z) {
  const g = 7;
  const p = [
    0.99999999999980993, 676.5203681218851, -1259.1392167224028, 771.32342877765313,
    -176.61502916214059, 12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6,
    1.5056327351493116e-7,
  ];
  if (z < 0.5) {
    return Math.log(Math.PI / Math.sin(Math.PI * z)) - lnGamma(1 - z);
  }
  const zm = z - 1;
  let x = p[0];
  for (let i = 1; i < g + 2; i++) {
    x += p[i] / (zm + i);
  }
  const t = zm + g + 0.5;
  return 0.5 * Math.log(2 * Math.PI) + (zm + 0.5) * Math.log(t) - t + Math.log(x);
}

function betacf(a, b, x) {
  const MAXIT = 200;
  const EPS = 3e-12;
  const FPMIN = 1e-30;
  const qab = a + b;
  const qap = a + 1;
  const qam = a - 1;
  let c = 1;
  let d = 1 - (qab * x) / qap;
  if (Math.abs(d) < FPMIN) d = FPMIN;
  d = 1 / d;
  let h = d;
  for (let m = 1; m <= MAXIT; m++) {
    const m2 = 2 * m;
    let aa = (m * (b - m) * x) / ((qam + m2) * (a + m2));
    d = 1 + aa * d;
    if (Math.abs(d) < FPMIN) d = FPMIN;
    c = 1 + aa / c;
    if (Math.abs(c) < FPMIN) c = FPMIN;
    d = 1 / d;
    h *= d * c;
    aa = (-(a + m) * (qab + m) * x) / ((a + m2) * (qap + m2));
    d = 1 + aa * d;
    if (Math.abs(d) < FPMIN) d = FPMIN;
    c = 1 + aa / c;
    if (Math.abs(c) < FPMIN) c = FPMIN;
    d = 1 / d;
    const del = d * c;
    h *= del;
    if (Math.abs(del - 1) < EPS) break;
  }
  return h;
}

/** Regularized incomplete beta I_x(a, b) */
export function regIncompleteBeta(x, a, b) {
  if (x <= 0) return 0;
  if (x >= 1) return 1;
  const bt = Math.exp(
    lnGamma(a + b) - lnGamma(a) - lnGamma(b) + a * Math.log(x) + b * Math.log(1 - x)
  );
  if (x < (a + 1) / (a + b + 2)) {
    return (bt * betacf(a, b, x)) / a;
  }
  return 1 - (bt * betacf(b, a, 1 - x)) / b;
}

/** Exact two-sided Student's t-distribution p-value */
export function studentTPValue(t, df) {
  if (!Number.isFinite(t) || !Number.isFinite(df) || df <= 0) return 1;
  const x = df / (df + t * t);
  return Math.max(0, Math.min(1, regIncompleteBeta(x, df / 2, 0.5)));
}

/** Critical t_{0.975, df} via bisection on studentTPValue */
export function studentTCrit95(df) {
  if (!Number.isFinite(df) || df <= 0) return Z_95;
  if (df > 500) return Z_95;
  let lo = 1.95;
  let hi = 15.0;
  for (let i = 0; i < 48; i++) {
    const mid = (lo + hi) / 2;
    if (studentTPValue(mid, df) > 0.05) lo = mid;
    else hi = mid;
  }
  return (lo + hi) / 2;
}

/**
 * Check NCHS / NMDOH statistical reliability of a rate observation.
 * RSE >= 30% or official NMDOH 'Unstable' (#) flag -> unstable.
 */
export function checkReliability(row) {
  if (!row || row.value == null || !Number.isFinite(row.value)) {
    return {
      status: 'suppressed',
      label: 'Suppressed / No Data',
      rsePct: null,
      warning: 'Value suppressed or unavailable in official NM-IBIS.',
    };
  }
  const attr = String(row.attr || '').toLowerCase();
  const note = String(row.note || '');
  let rsePct = null;
  if (row.lcl != null && row.ucl != null && row.value > 0) {
    const se = (row.ucl - row.lcl) / (2 * Z_95);
    rsePct = (se / row.value) * 100;
  } else if (row.numerator != null && row.numerator > 0) {
    rsePct = (1 / Math.sqrt(row.numerator)) * 100;
  }

  const smallCount = row.numerator != null && row.numerator > 0 && row.numerator < 20;
  if (attr.includes('unstable') || note.includes('#') || (rsePct != null && rsePct >= 30)) {
    return {
      status: 'unstable',
      label: 'Unstable (#)',
      rsePct: rsePct != null ? Number(rsePct.toFixed(1)) : null,
      warning:
        'NMDOH / NCHS reliability caution: RSE ≥ 30% or small event count. Interpret with caution or pool multiple counties/years.',
    };
  }
  if (smallCount || (rsePct != null && rsePct >= 20)) {
    return {
      status: 'caution',
      label: 'Moderate Precision',
      rsePct: rsePct != null ? Number(rsePct.toFixed(1)) : null,
      warning: 'Moderate sampling/small-number variability (RSE 20–30% or count < 20).',
    };
  }
  return {
    status: 'reliable',
    label: 'Reliable',
    rsePct: rsePct != null ? Number(rsePct.toFixed(1)) : null,
    warning: '',
  };
}

/**
 * Byar's approximation for exact Poisson 95% CI on a crude rate (CDC / NMDOH standard).
 */
export function byarPoissonCI(count, denominator, rateBase = 100000) {
  if (!Number.isFinite(count) || !Number.isFinite(denominator) || denominator <= 0 || count < 0) {
    return { rate: null, lcl: null, ucl: null, rsePct: null };
  }
  const rate = (count / denominator) * rateBase;
  if (count === 0) {
    // Exact upper 95% Poisson limit for 0 events: -ln(0.025) = 3.68887945
    const ucl = (3.6888794541139363 / denominator) * rateBase;
    return { rate: 0, lcl: 0, ucl, rsePct: null };
  }
  const lowerCount =
    count * Math.pow(1 - 1 / (9 * count) - Z_95 / (3 * Math.sqrt(count)), 3);
  const cp1 = count + 1;
  const upperCount =
    cp1 * Math.pow(1 - 1 / (9 * cp1) + Z_95 / (3 * Math.sqrt(cp1)), 3);
  return {
    rate,
    lcl: Math.max(0, (lowerCount / denominator) * rateBase),
    ucl: (upperCount / denominator) * rateBase,
    rsePct: (1 / Math.sqrt(count)) * 100,
  };
}

/** Infer Standard Error from published 95% CI (preferred for age-adjusted rates) or Poisson count */
export function inferSE(obs, rateBase = 100000) {
  if (!obs || obs.value == null) return null;
  if (obs.lcl != null && obs.ucl != null && obs.ucl > obs.lcl) {
    return (obs.ucl - obs.lcl) / (2 * Z_95);
  }
  if (obs.numerator != null && obs.denominator != null && obs.numerator > 0 && obs.denominator > 0) {
    return (Math.sqrt(obs.numerator) / obs.denominator) * rateBase;
  }
  return null;
}

/**
 * Compare two rates (e.g. County A vs County B or Coalition vs NM State).
 * Returns Rate Ratio (RR), Rate Difference (RD), 95% CIs, p-values, Excess Events & plain-English verdict.
 */
export function compareRates(a, b, rateBase = 100000, unitLabel = 'per 100,000') {
  if (!a || !b || a.value == null || b.value == null) {
    return null;
  }
  const seA = inferSE(a, rateBase);
  const seB = inferSE(b, rateBase);

  const rd = a.value - b.value;
  let rdLcl = null;
  let rdUcl = null;
  let pDiff = null;
  let zDiff = null;
  if (seA != null && seB != null) {
    const seDiff = Math.hypot(seA, seB);
    if (seDiff > 0) {
      zDiff = rd / seDiff;
      pDiff = twoSidedPFromZ(zDiff);
      rdLcl = rd - Z_95 * seDiff;
      rdUcl = rd + Z_95 * seDiff;
    }
  }

  let rr = null;
  let rrLcl = null;
  let rrUcl = null;
  let pRR = null;
  if (a.value > 0 && b.value > 0) {
    rr = a.value / b.value;
    if (seA != null && seB != null) {
      const seLogRR = Math.hypot(seA / a.value, seB / b.value);
      if (seLogRR > 0) {
        const logRR = Math.log(rr);
        rrLcl = Math.exp(logRR - Z_95 * seLogRR);
        rrUcl = Math.exp(logRR + Z_95 * seLogRR);
        pRR = twoSidedPFromZ(logRR / seLogRR);
      }
    }
  }

  const cisOverlap =
    a.lcl != null && a.ucl != null && b.lcl != null && b.ucl != null
      ? !(a.lcl > b.ucl || b.lcl > a.ucl)
      : null;

  let excessEvents = null;
  if (a.denominator != null && a.denominator > 0 && rateBase > 1) {
    excessEvents = ((a.value - b.value) / rateBase) * a.denominator;
  }

  const pMain = pRR ?? pDiff;
  const sig = pMain != null && pMain < 0.05;
  const dir = rd > 0 ? 'higher' : rd < 0 ? 'lower' : 'identical';
  const pctDiff = b.value > 0 ? Math.abs(((a.value - b.value) / b.value) * 100) : null;

  let verdict = 'Comparison computed (no 95% CI available for significance testing).';
  if (pMain != null) {
    if (sig) {
      verdict = `Statistically significantly ${dir} (${formatPValue(pMain)}): ${a.label} is ${
        rr != null ? `${rr.toFixed(2)}×` : `${Math.abs(rd).toFixed(1)} ${dir} than`
      } ${b.label}.`;
    } else {
      verdict = `No statistically significant difference (${formatPValue(pMain)}): the observed difference (${rd >= 0 ? '+' : ''}${rd.toFixed(1)}) is within 95% statistical uncertainty.`;
    }
  }

  const relA = checkReliability(a);
  const relB = checkReliability(b);

  const ciA = a.lcl != null && a.ucl != null ? ` (95% CI: ${a.lcl.toFixed(1)}–${a.ucl.toFixed(1)})` : '';
  const ciB = b.lcl != null && b.ucl != null ? ` (95% CI: ${b.lcl.toFixed(1)}–${b.ucl.toFixed(1)})` : '';
  const rrTxt =
    rr != null
      ? ` — a Rate Ratio of ${rr.toFixed(2)}${rrLcl != null ? ` (95% CI: ${rrLcl.toFixed(2)}–${rrUcl.toFixed(2)})` : ''}, or ${pctDiff.toFixed(0)}% ${dir}`
      : '';
  const excessTxt =
    excessEvents != null && Math.abs(excessEvents) >= 1
      ? ` This corresponds to approximately ${Math.abs(Math.round(excessEvents)).toLocaleString()} ${
          excessEvents > 0 ? 'excess' : 'fewer'
        } events in ${a.label} relative to the ${b.label} benchmark.`
      : '';
  const cautionTxt =
    relA.status === 'unstable' || relB.status === 'unstable'
      ? ' Note: At least one rate is flagged Unstable (#) due to small numbers and should be interpreted cautiously.'
      : '';

  const summaryParagraph = `In ${a.label}, the rate was ${a.value.toFixed(1)} ${unitLabel}${ciA}, compared to ${b.value.toFixed(1)} ${unitLabel}${ciB} in ${b.label}${rrTxt} (${pMain != null ? formatPValue(pMain) : 'p-value N/A'}; ${
    sig ? 'statistically significant at α = 0.05' : 'not statistically significant at α = 0.05'
  }).${excessTxt}${cautionTxt}`;

  return {
    a,
    b,
    rd,
    rdLcl,
    rdUcl,
    zDiff,
    pDiff,
    rr,
    rrLcl,
    rrUcl,
    pRR,
    pMain,
    significant: sig,
    cisOverlap,
    excessEvents,
    verdict,
    summaryParagraph,
    reliabilityA: relA,
    reliabilityB: relB,
  };
}

/**
 * Pool multiple counties into a custom regional coalition using exact summed numerators & denominators.
 * Returns exact pooled crude rate + Byar 95% CI.
 */
export function poolCounties(rows, rateBase = 100000, isAgeAdjustedSource = false) {
  const valid = [];
  const missingNumDenom = [];
  let unstableCount = 0;

  for (const r of rows || []) {
    const rel = checkReliability(r);
    if (rel.status === 'unstable') unstableCount++;
    if (r.numerator != null && r.denominator != null && r.denominator > 0) {
      valid.push(r);
    } else {
      missingNumDenom.push(r.category_title || r.label || r.fips);
    }
  }

  if (valid.length === 0) {
    return {
      ok: false,
      reason: 'Selected indicator view does not publish raw numerators & denominators for exact pooling.',
      missingCounties: missingNumDenom,
    };
  }

  const totalNumerator = valid.reduce((s, r) => s + r.numerator, 0);
  const totalDenominator = valid.reduce((s, r) => s + r.denominator, 0);
  const ci = byarPoissonCI(totalNumerator, totalDenominator, rateBase);
  const pooledRow = {
    label: `Custom Coalition (${valid.length} ${valid.length === 1 ? 'county' : 'counties'})`,
    value: ci.rate,
    lcl: ci.lcl,
    ucl: ci.ucl,
    numerator: totalNumerator,
    denominator: totalDenominator,
    attr: ci.rsePct != null && ci.rsePct >= 30 ? 'Unstable' : '',
  };

  return {
    ok: true,
    ...pooledRow,
    rsePct: ci.rsePct != null ? Number(ci.rsePct.toFixed(1)) : null,
    includedCount: valid.length,
    missingCounties: missingNumDenom,
    unstableComponentCount: unstableCount,
    reliability: checkReliability(pooledRow),
    ageAdjustedNotice: isAgeAdjustedSource
      ? 'Pooled rate is an exact crude rate (Σ events ÷ Σ population) with Byar 95% CI. Individual county cards show age-adjusted rates; for direct age-adjusted regional pooling, verify in IBIS-Q.'
      : '',
  };
}

/**
 * Trend & Policy Check: Log-linear Annual Percent Change (APC %/yr) & linear slope.
 * points: Array<{ year: number, value: number, lcl?: number, ucl?: number }>
 */
export function analyzeTrend(points, policyYear = null) {
  const clean = (points || [])
    .filter((p) => Number.isFinite(p.year) && p.value != null && Number.isFinite(p.value))
    .sort((a, b) => a.year - b.year);

  const n = clean.length;
  if (n < 3) {
    return { ok: false, reason: 'At least 3 time points are required for trend regression.' };
  }

  const xs = clean.map((p) => p.year);
  const ys = clean.map((p) => p.value);
  const meanX = xs.reduce((a, b) => a + b, 0) / n;
  const meanY = ys.reduce((a, b) => a + b, 0) / n;

  let sxx = 0;
  let sxy = 0;
  let syy = 0;
  for (let i = 0; i < n; i++) {
    const dx = xs[i] - meanX;
    const dy = ys[i] - meanY;
    sxx += dx * dx;
    sxy += dx * dy;
    syy += dy * dy;
  }
  if (sxx === 0) return { ok: false, reason: 'Zero variance in years.' };

  const linearSlope = sxy / sxx;
  const linearIntercept = meanY - linearSlope * meanX;
  const df = n - 2;
  const r2Linear = syy > 0 ? (sxy * sxy) / (sxx * syy) : 0;

  let sseLin = 0;
  for (let i = 0; i < n; i++) {
    const err = ys[i] - (linearIntercept + linearSlope * xs[i]);
    sseLin += err * err;
  }
  const seSlopeLin = Math.sqrt(sseLin / df / sxx);
  const tLin = seSlopeLin > 0 ? linearSlope / seSlopeLin : 0;
  const pLinear = studentTPValue(tLin, df);

  // Log-linear APC for strictly positive rates (standard CDC/NCI Joinpoint formula)
  let apcPct = null;
  let apcLcl = null;
  let apcUcl = null;
  let pApc = null;
  let r2Log = null;
  const allPos = ys.every((y) => y > 0);
  if (allPos) {
    const lys = ys.map((y) => Math.log(y));
    const meanLy = lys.reduce((a, b) => a + b, 0) / n;
    let sxl = 0;
    let sll = 0;
    for (let i = 0; i < n; i++) {
      const dx = xs[i] - meanX;
      const dl = lys[i] - meanLy;
      sxl += dx * dl;
      sll += dl * dl;
    }
    const b1 = sxl / sxx;
    const b0 = meanLy - b1 * meanX;
    let sseLog = 0;
    for (let i = 0; i < n; i++) {
      const err = lys[i] - (b0 + b1 * xs[i]);
      sseLog += err * err;
    }
    const seB1 = Math.sqrt(sseLog / df / sxx);
    const tLog = seB1 > 0 ? b1 / seB1 : 0;
    const tCrit = studentTCrit95(df);
    pApc = studentTPValue(tLog, df);
    apcPct = (Math.exp(b1) - 1) * 100;
    apcLcl = (Math.exp(b1 - tCrit * seB1) - 1) * 100;
    apcUcl = (Math.exp(b1 + tCrit * seB1) - 1) * 100;
    r2Log = sll > 0 ? (sxl * sxl) / (sxx * sll) : 0;
  }

  const first = clean[0];
  const last = clean[n - 1];
  const totalChangeAbs = last.value - first.value;
  const totalChangePct = first.value > 0 ? ((last.value - first.value) / first.value) * 100 : null;
  const pMain = pApc ?? pLinear;
  const sig = pMain < 0.05;

  let direction = 'stable';
  let verdict = `No statistically significant linear trend from ${first.year} to ${last.year} (${formatPValue(pMain)}).`;
  if (sig && (apcPct ?? linearSlope) > 0) {
    direction = 'increasing';
    verdict = `Statistically significant upward trend (${apcPct != null ? `+${apcPct.toFixed(1)}%/yr` : `+${linearSlope.toFixed(2)}/yr`}, ${formatPValue(pMain)}) from ${first.year} to ${last.year}.`;
  } else if (sig && (apcPct ?? linearSlope) < 0) {
    direction = 'decreasing';
    verdict = `Statistically significant downward trend (${apcPct != null ? `${apcPct.toFixed(1)}%/yr` : `${linearSlope.toFixed(2)}/yr`}, ${formatPValue(pMain)}) from ${first.year} to ${last.year}.`;
  }

  // Optional pre/post policy split
  let policySplit = null;
  if (policyYear != null && Number.isFinite(policyYear)) {
    const pre = clean.filter((p) => p.year < policyYear);
    const post = clean.filter((p) => p.year >= policyYear);
    if (pre.length >= 1 && post.length >= 1) {
      const preMean = pre.reduce((s, p) => s + p.value, 0) / pre.length;
      const postMean = post.reduce((s, p) => s + p.value, 0) / post.length;
      const preTrend = pre.length >= 3 ? analyzeTrend(pre, null) : null;
      const postTrend = post.length >= 3 ? analyzeTrend(post, null) : null;
      policySplit = {
        policyYear,
        preCount: pre.length,
        postCount: post.length,
        preMean,
        postMean,
        meanDiff: postMean - preMean,
        meanPctDiff: preMean > 0 ? ((postMean - preMean) / preMean) * 100 : null,
        preApc: preTrend?.ok ? preTrend.apcPct : null,
        postApc: postTrend?.ok ? postTrend.apcPct : null,
      };
    }
  }

  return {
    ok: true,
    n,
    startYear: first.year,
    endYear: last.year,
    startValue: first.value,
    endValue: last.value,
    totalChangeAbs,
    totalChangePct,
    linearSlope,
    linearIntercept,
    r2Linear,
    pLinear,
    apcPct,
    apcLcl,
    apcUcl,
    pApc,
    r2Log,
    pMain,
    significant: sig,
    direction,
    verdict,
    policySplit,
    fittedLine: clean.map((p) => ({
      year: p.year,
      fitted: linearIntercept + linearSlope * p.year,
    })),
  };
}

/** Compute average ranks with tie handling (for Spearman's rho) */
function averageRanks(arr) {
  const indexed = arr.map((v, i) => ({ v, i })).sort((a, b) => a.v - b.v);
  const ranks = new Array(arr.length);
  let i = 0;
  while (i < indexed.length) {
    let j = i;
    while (j + 1 < indexed.length && indexed[j + 1].v === indexed[i].v) j++;
    const avgRank = (i + j) / 2 + 1;
    for (let k = i; k <= j; k++) ranks[indexed[k].i] = avgRank;
    i = j + 1;
  }
  return ranks;
}

/**
 * Cross-Indicator County Correlation Lab:
 * Pearson r, Spearman rho, R^2, OLS regression, p-values, and standardized residuals.
 */
export function correlateIndicators(pairs) {
  const clean = (pairs || []).filter(
    (p) => p.x != null && p.y != null && Number.isFinite(p.x) && Number.isFinite(p.y)
  );
  const n = clean.length;
  if (n < 4) {
    return { ok: false, reason: 'At least 4 counties with valid X and Y rates are required.' };
  }

  const xs = clean.map((p) => p.x);
  const ys = clean.map((p) => p.y);
  const mx = xs.reduce((a, b) => a + b, 0) / n;
  const my = ys.reduce((a, b) => a + b, 0) / n;

  let sxx = 0;
  let syy = 0;
  let sxy = 0;
  for (let i = 0; i < n; i++) {
    const dx = xs[i] - mx;
    const dy = ys[i] - my;
    sxx += dx * dx;
    syy += dy * dy;
    sxy += dx * dy;
  }
  if (sxx === 0 || syy === 0) {
    return { ok: false, reason: 'Zero variance in one of the indicators.' };
  }

  const pearsonR = sxy / Math.sqrt(sxx * syy);
  const r2 = pearsonR * pearsonR;
  const df = n - 2;
  const tPearson =
    Math.abs(pearsonR) >= 1 ? Infinity : pearsonR * Math.sqrt(df / (1 - r2));
  const pPearson = Math.abs(pearsonR) >= 1 ? 0 : studentTPValue(tPearson, df);

  // Spearman rho (Pearson correlation of average ranks)
  const rx = averageRanks(xs);
  const ry = averageRanks(ys);
  const mrx = (n + 1) / 2;
  let srxx = 0;
  let sryy = 0;
  let srxy = 0;
  for (let i = 0; i < n; i++) {
    const dx = rx[i] - mrx;
    const dy = ry[i] - mrx;
    srxx += dx * dx;
    sryy += dy * dy;
    srxy += dx * dy;
  }
  const spearmanRho = srxx > 0 && sryy > 0 ? srxy / Math.sqrt(srxx * sryy) : 0;
  const tSpearman =
    Math.abs(spearmanRho) >= 1
      ? Infinity
      : spearmanRho * Math.sqrt(df / (1 - spearmanRho * spearmanRho));
  const pSpearman = Math.abs(spearmanRho) >= 1 ? 0 : studentTPValue(tSpearman, df);

  const slope = sxy / sxx;
  const intercept = my - slope * mx;
  const residuals = clean.map((p) => p.y - (intercept + slope * p.x));
  const rmse = Math.sqrt(residuals.reduce((s, r) => s + r * r, 0) / df);

  const points = clean.map((p, idx) => {
    const predicted = intercept + slope * p.x;
    const residual = residuals[idx];
    const zResidual = rmse > 0 ? residual / rmse : 0;
    return {
      ...p,
      predicted,
      residual,
      zResidual,
      isOutlier: Math.abs(zResidual) >= 1.5,
    };
  });

  const outliers = points
    .filter((p) => p.isOutlier)
    .sort((a, b) => Math.abs(b.zResidual) - Math.abs(a.zResidual));

  const strength =
    Math.abs(pearsonR) >= 0.7
      ? 'Strong'
      : Math.abs(pearsonR) >= 0.4
        ? 'Moderate'
        : Math.abs(pearsonR) >= 0.2
          ? 'Weak'
          : 'Negligible';
  const dir = pearsonR >= 0 ? 'positive' : 'negative';

  const verdict =
    pPearson < 0.05
      ? `${strength} ${dir} county-level association (r = ${pearsonR.toFixed(2)}, ρ = ${spearmanRho.toFixed(2)}, ${formatPValue(pPearson)}; R² = ${(r2 * 100).toFixed(0)}%).`
      : `No statistically significant county-level correlation (r = ${pearsonR.toFixed(2)}, ρ = ${spearmanRho.toFixed(2)}, ${formatPValue(pPearson)}).`;

  return {
    ok: true,
    n,
    pearsonR,
    r2,
    pPearson,
    spearmanRho,
    pSpearman,
    slope,
    intercept,
    rmse,
    points,
    outliers,
    verdict,
    minX: Math.min(...xs),
    maxX: Math.max(...xs),
  };
}

/**
 * Equity & Disparity Lens:
 * Computes Disparity Ratios vs. reference (default: lowest/best reliable group),
 * Max/Min Ratio, and Pearcy-Keppel Index of Disparity (ID%).
 */
export function disparityMetrics(groups, refCode = null, rateBase = 100000) {
  const valid = (groups || []).filter((g) => g.value != null && Number.isFinite(g.value));
  if (valid.length < 2) {
    return { ok: false, reason: 'At least 2 demographic groups with published rates are required.' };
  }

  const annotated = valid.map((g) => ({
    ...g,
    reliability: checkReliability(g),
  }));

  // Pick reference group: explicit refCode, or lowest positive reliable group, else lowest positive group
  let ref = refCode ? annotated.find((g) => g.code === refCode) : null;
  if (!ref) {
    const reliablePos = annotated.filter((g) => g.value > 0 && g.reliability.status !== 'unstable');
    const pool = reliablePos.length > 0 ? reliablePos : annotated.filter((g) => g.value > 0);
    ref = pool.sort((a, b) => a.value - b.value)[0] || annotated[0];
  }

  const comparisons = annotated
    .map((g) => {
      const isRef = g.code === ref.code;
      const cmp = isRef ? null : compareRates(g, ref, rateBase);
      return {
        ...g,
        isRef,
        rr: isRef ? 1 : cmp?.rr ?? null,
        rrLcl: isRef ? 1 : cmp?.rrLcl ?? null,
        rrUcl: isRef ? 1 : cmp?.rrUcl ?? null,
        rd: isRef ? 0 : cmp?.rd ?? null,
        pValue: isRef ? null : cmp?.pMain ?? null,
        significant: isRef ? false : Boolean(cmp?.significant),
      };
    })
    .sort((a, b) => b.value - a.value);

  const reliableNonZero = comparisons.filter((g) => g.value > 0 && g.reliability.status !== 'unstable');
  const maxGroup = (reliableNonZero.length >= 2 ? reliableNonZero : comparisons)[0];
  const minGroup = (reliableNonZero.length >= 2 ? reliableNonZero : comparisons).slice(-1)[0];
  const maxMinRatio = minGroup && minGroup.value > 0 ? maxGroup.value / minGroup.value : null;

  // Pearcy-Keppel Index of Disparity (%): average absolute relative difference from reference
  const nonRef = comparisons.filter((g) => !g.isRef && ref.value > 0);
  const indexOfDisparity =
    nonRef.length > 0 && ref.value > 0
      ? (100 / nonRef.length) * nonRef.reduce((s, g) => s + Math.abs(g.value - ref.value) / ref.value, 0)
      : null;

  return {
    ok: true,
    reference: ref,
    comparisons,
    maxGroup,
    minGroup,
    maxMinRatio,
    indexOfDisparity,
  };
}

export function formatPValue(p) {
  if (p == null || !Number.isFinite(p)) return 'p = N/A';
  if (p < 0.0001) return 'p < 0.0001';
  if (p < 0.001) return 'p < 0.001';
  if (p < 0.01) return `p = ${p.toFixed(3)}`;
  return `p = ${p.toFixed(2)}`;
}

/**
 * Combine 2+ county-level (or category-level) measures into a composite / weighted scale.
 *
 * seriesList: Array<{
 *   key: string,
 *   label: string,
 *   weight?: number,
 *   reverse?: boolean,
 *   valuesByKey: Record<string, number | null>
 * }>
 * options: { method?: 'sum' | 'mean' | 'minmax' | 'zscore', minCoverage?: number }
 */
export function computeCompositeScale(seriesList, options = {}) {
  const method = ['sum', 'mean', 'minmax', 'zscore'].includes(options.method)
    ? options.method
    : 'sum';
  const minCoverage = Math.max(1, Number(options.minCoverage || 1));

  const items = (seriesList || [])
    .map((s) => ({
      key: String(s.key),
      label: String(s.label || s.key),
      weight: Number.isFinite(Number(s.weight)) && Number(s.weight) > 0 ? Number(s.weight) : 1,
      reverse: Boolean(s.reverse),
      valuesByKey: s.valuesByKey || {},
    }))
    .filter((s) => Object.keys(s.valuesByKey).length > 0);

  if (items.length === 0) {
    return { ok: false, reason: 'No measure values available to build a scale.', byKey: {}, ranked: [], measureStats: [] };
  }

  const allKeys = new Set();
  const measureStats = items.map((item) => {
    const vals = [];
    for (const [k, raw] of Object.entries(item.valuesByKey)) {
      allKeys.add(k);
      if (raw != null && Number.isFinite(Number(raw))) vals.push(Number(raw));
    }
    const n = vals.length;
    const mean = n ? vals.reduce((a, b) => a + b, 0) / n : null;
    const variance = n ? vals.reduce((s, v) => s + (v - mean) ** 2, 0) / n : null;
    const sd = variance != null ? Math.sqrt(variance) : null;
    const min = n ? Math.min(...vals) : null;
    const max = n ? Math.max(...vals) : null;
    return {
      key: item.key,
      label: item.label,
      weight: item.weight,
      reverse: item.reverse,
      n,
      mean,
      sd,
      min,
      max,
    };
  });

  const byKey = {};
  const ranked = [];

  for (const rowKey of allKeys) {
    let weightedSum = 0;
    let weightTotal = 0;
    let coverage = 0;
    const components = {};

    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      const st = measureStats[i];
      const raw = item.valuesByKey[rowKey];
      const val = raw != null && Number.isFinite(Number(raw)) ? Number(raw) : null;
      components[item.key] = val;
      if (val == null) continue;

      let transformed = val;
      if (method === 'minmax') {
        const span = st.max != null && st.min != null ? st.max - st.min : 0;
        const norm = span > 0 ? ((val - st.min) / span) * 100 : 50;
        transformed = item.reverse ? 100 - norm : norm;
      } else if (method === 'zscore') {
        const z = st.sd != null && st.sd > 0 ? (val - st.mean) / st.sd : 0;
        transformed = item.reverse ? -z : z;
      }

      weightedSum += item.weight * transformed;
      weightTotal += item.weight;
      coverage += 1;
    }

    let score = null;
    if (coverage >= minCoverage && weightTotal > 0) {
      if (method === 'sum') {
        score = weightedSum;
      } else {
        score = weightedSum / weightTotal;
      }
      score = Number(score.toFixed(method === 'zscore' ? 3 : 2));
    }

    const entry = {
      key: rowKey,
      score,
      coverage,
      totalMeasures: items.length,
      components,
    };
    byKey[rowKey] = entry;
    if (score != null) ranked.push(entry);
  }

  ranked.sort((a, b) => b.score - a.score);
  ranked.forEach((r, idx) => {
    r.rank = idx + 1;
  });

  const unitMap = {
    sum: 'Additive Composite Sum',
    mean: 'Weighted Mean',
    minmax: '0–100 Weighted Scale',
    zscore: 'Standardized Z-Score Index',
  };

  return {
    ok: ranked.length > 0,
    method,
    unitLabel: unitMap[method],
    measureStats,
    byKey,
    ranked,
  };
}
