/**
 * Official NM-IBIS Verification, Reproducibility & Formula-Safe Raw CSV Export Helpers
 * Guarantees every number shown in NM-SIBI maps 1:1 back to ibis.doh.nm.gov
 */

export function escapeCsvCell(v) {
  const s = v == null ? '' : String(v);
  const safe = /^[=+\-@\t\r]/.test(s) ? `'${s}` : s;
  return /[",\n\r]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
}

export function serializeCsv(headers, rows) {
  const lines = [headers.map(escapeCsvCell).join(',')];
  for (const row of rows) {
    lines.push(row.map(escapeCsvCell).join(','));
  }
  return '\uFEFF' + lines.join('\n');
}

export function buildIbisQueryHelperUrl(dataSources = []) {
  const joined = (dataSources || []).join(' ').toLowerCase();
  if (joined.includes('death') || joined.includes('mortality') || joined.includes('vital')) {
    return {
      label: 'NM-IBIS Mortality Query Builder',
      url: 'https://ibis.doh.nm.gov/query/selection/mort/_MortSelection.html',
    };
  }
  if (joined.includes('birth') || joined.includes('natality') || joined.includes('prams')) {
    return {
      label: 'NM-IBIS Birth Query Builder',
      url: 'https://ibis.doh.nm.gov/query/selection/birth/_BirthSelection.html',
    };
  }
  if (joined.includes('emergency') || joined.includes('ed')) {
    return {
      label: 'NM-IBIS Emergency Dept Query Builder',
      url: 'https://ibis.doh.nm.gov/query/selection/ed/_EDSelection.html',
    };
  }
  if (joined.includes('hospital') || joined.includes('hidd')) {
    return {
      label: 'NM-IBIS Hospital Inpatient Query Builder',
      url: 'https://ibis.doh.nm.gov/query/selection/hidd/_HIDDSelection.html',
    };
  }
  if (joined.includes('brfss') || joined.includes('behavioral risk')) {
    return {
      label: 'NM-IBIS BRFSS Adult Survey Query Builder',
      url: 'https://ibis.doh.nm.gov/query/selection/brfss/_BRFSSSelection11_.html',
    };
  }
  if (joined.includes('cancer') || joined.includes('tumor')) {
    return {
      label: 'NM-IBIS Cancer Query Builder',
      url: 'https://ibis.doh.nm.gov/query/selection/cancer/_CancerSelection.html',
    };
  }
  if (joined.includes('infectious') || joined.includes('std') || joined.includes('syphilis') || joined.includes('hiv')) {
    return {
      label: 'NM-IBIS Infectious Disease Query Builder',
      url: 'https://ibis.doh.nm.gov/query/selection/idepi/_IDEpiSelection.html',
    };
  }
  return {
    label: 'NM-IBIS Custom Query Portal',
    url: 'https://ibis.doh.nm.gov/query/Index.html',
  };
}

export function buildCitation(indicator, view) {
  const title = indicator?.title || 'NM-IBIS Indicator';
  const pub = indicator?.published_date || 'Latest NMDOH Release';
  const url = view?.source_url || indicator?.summary_url || 'https://ibis.doh.nm.gov/';
  const accessed = new Date().toISOString().slice(0, 10);
  return `New Mexico Department of Health (NMDOH), New Mexico Indicator-Based Information System (NM-IBIS). "${title}"${
    view?.view_name ? ` (View: ${view.view_name})` : ''
  }. Published ${pub}. Retrieved via NM-SIBI open-source mirror on ${accessed} from ${url}`;
}

/** Raw mirrored observations CSV for any NM-IBIS view */
export function rowsToCsv(rows, indicator, view) {
  const headers = [
    'indicator_name',
    'indicator_title',
    'measure_unit',
    'view_name',
    'category_code',
    'category_title',
    'fips',
    'series_title',
    'period',
    'rate_value',
    'lcl_95',
    'ucl_95',
    'numerator',
    'denominator',
    'reliability_flag',
    'official_ibis_url',
  ];
  const outRows = (rows || []).map((r) => [
    indicator?.name || '',
    indicator?.title || '',
    indicator?.measure_title || '',
    view?.view_name || '',
    r.category_code || '',
    r.category_title || r.name || '',
    r.fips || '',
    r.series_title || '',
    r.constant_title || '',
    r.value ?? '',
    r.lcl ?? '',
    r.ucl ?? '',
    r.numerator ?? '',
    r.denominator ?? '',
    r.attr || '',
    view?.source_url || indicator?.summary_url || '',
  ]);
  return serializeCsv(headers, outRows);
}

/** Compare A vs. B / Coalition CSV including computed statistical tests */
export function comparisonToCsv(comparison, indicator, view, coalitionRows = []) {
  const headers = [
    'record_type',
    'label',
    'fips',
    'rate_value',
    'lcl_95',
    'ucl_95',
    'numerator',
    'denominator',
    'rate_ratio_vs_b',
    'rr_lcl_95',
    'rr_ucl_95',
    'rate_diff_vs_b',
    'p_value',
    'excess_events',
    'official_ibis_url',
  ];
  const url = view?.source_url || indicator?.summary_url || '';
  const rows = [
    [
      'group_a',
      comparison.a.label,
      comparison.a.fips || '',
      comparison.a.value ?? '',
      comparison.a.lcl ?? '',
      comparison.a.ucl ?? '',
      comparison.a.numerator ?? '',
      comparison.a.denominator ?? '',
      comparison.rr != null ? comparison.rr.toFixed(4) : '',
      comparison.rrLcl != null ? comparison.rrLcl.toFixed(4) : '',
      comparison.rrUcl != null ? comparison.rrUcl.toFixed(4) : '',
      comparison.rd != null ? comparison.rd.toFixed(4) : '',
      comparison.pMain != null ? comparison.pMain.toExponential(4) : '',
      comparison.excessEvents != null ? Math.round(comparison.excessEvents) : '',
      url,
    ],
    [
      'group_b_benchmark',
      comparison.b.label,
      comparison.b.fips || '',
      comparison.b.value ?? '',
      comparison.b.lcl ?? '',
      comparison.b.ucl ?? '',
      comparison.b.numerator ?? '',
      comparison.b.denominator ?? '',
      '1.0000',
      '',
      '',
      '0',
      '',
      '0',
      url,
    ],
  ];
  for (const c of coalitionRows || []) {
    rows.push([
      'coalition_member_county',
      `${c.name} County`,
      c.fips || '',
      c.value ?? '',
      c.lcl ?? '',
      c.ucl ?? '',
      c.numerator ?? '',
      c.denominator ?? '',
      '',
      '',
      '',
      '',
      '',
      '',
      url,
    ]);
  }
  return serializeCsv(headers, rows);
}

/** Trend & Policy CSV */
export function trendToCsv(points, trend, indicator, view) {
  const fitMap = {};
  for (const f of trend?.fittedLine || []) fitMap[f.year] = f.fitted;
  const headers = [
    'indicator_name',
    'series',
    'year',
    'rate_value',
    'lcl_95',
    'ucl_95',
    'numerator',
    'denominator',
    'linear_fitted',
    'apc_pct_per_year',
    'apc_p_value',
    'official_ibis_url',
  ];
  const url = view?.source_url || indicator?.summary_url || '';
  const rows = (points || []).map((pt) => [
    indicator?.name || '',
    pt.series || '',
    pt.year,
    pt.value ?? '',
    pt.lcl ?? '',
    pt.ucl ?? '',
    pt.numerator ?? '',
    pt.denominator ?? '',
    fitMap[pt.year] != null ? fitMap[pt.year].toFixed(3) : '',
    trend?.apcPct != null ? trend.apcPct.toFixed(3) : '',
    trend?.pMain != null ? trend.pMain.toExponential(4) : '',
    url,
  ]);
  return serializeCsv(headers, rows);
}

/** Cross-Indicator Correlation Lab CSV */
export function correlationToCsv(corr, indX, indY) {
  const headers = [
    'fips',
    'county_name',
    'county_type',
    'x_indicator',
    'x_value',
    'y_indicator',
    'y_value',
    'ols_predicted_y',
    'residual',
    'z_residual',
    'is_outlier',
    'pearson_r',
    'spearman_rho',
    'r_squared',
    'pearson_p_value',
  ];
  const rows = (corr?.points || []).map((p) => [
    p.fips,
    p.name,
    p.is_frontier ? 'Frontier' : p.is_metro ? 'Metro' : 'Rural',
    indX?.name || '',
    p.x,
    indY?.name || '',
    p.y,
    p.predicted.toFixed(3),
    p.residual.toFixed(3),
    p.zResidual.toFixed(3),
    p.isOutlier ? 'TRUE' : 'FALSE',
    corr.pearsonR.toFixed(4),
    corr.spearmanRho.toFixed(4),
    corr.r2.toFixed(4),
    corr.pPearson.toExponential(4),
  ]);
  return serializeCsv(headers, rows);
}

/** Equity & Disparity CSV */
export function disparityToCsv(disparity, indicator, view, period = '', stratum = '') {
  const headers = [
    'indicator_name',
    'view_name',
    'period',
    'stratum',
    'group_code',
    'group_label',
    'is_reference',
    'rate_value',
    'lcl_95',
    'ucl_95',
    'numerator',
    'denominator',
    'disparity_ratio_rr',
    'rr_lcl_95',
    'rr_ucl_95',
    'rate_diff',
    'p_value',
    'reliability',
    'index_of_disparity_pct',
    'official_ibis_url',
  ];
  const url = view?.source_url || indicator?.summary_url || '';
  const rows = (disparity?.comparisons || []).map((g) => [
    indicator?.name || '',
    view?.view_name || '',
    period,
    stratum,
    g.code,
    g.label,
    g.isRef ? 'TRUE' : 'FALSE',
    g.value ?? '',
    g.lcl ?? '',
    g.ucl ?? '',
    g.numerator ?? '',
    g.denominator ?? '',
    g.rr != null ? g.rr.toFixed(4) : '',
    g.rrLcl != null ? g.rrLcl.toFixed(4) : '',
    g.rrUcl != null ? g.rrUcl.toFixed(4) : '',
    g.rd != null ? g.rd.toFixed(3) : '',
    g.pValue != null ? g.pValue.toExponential(4) : '',
    g.reliability?.label || '',
    disparity.indexOfDisparity != null ? disparity.indexOfDisparity.toFixed(2) : '',
    url,
  ]);
  return serializeCsv(headers, rows);
}

/** Wide 33-County × All Harvested Indicators Raw Matrix CSV */
export function countyMatrixToCsv(countyMatrix, geo) {
  const keys = Object.keys(countyMatrix || {}).sort();
  const headers = [
    'fips',
    'county_name',
    'region',
    'population',
    'classification',
    ...keys.map((k) => `${k} (${countyMatrix[k].period || 'latest'})`),
  ];
  const counties = [...(geo?.counties || [])].sort((a, b) => a.name.localeCompare(b.name));
  const rows = counties.map((c) => [
    c.fips,
    c.name,
    c.region || '',
    c.pop ?? '',
    c.is_frontier ? 'Frontier' : c.is_metro ? 'Metro' : 'Rural',
    ...keys.map((k) => countyMatrix[k]?.by_fips?.[c.fips]?.value ?? ''),
  ]);
  return serializeCsv(headers, rows);
}

export function triggerDownload(filename, content, mime = 'text/csv;charset=utf-8;') {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
