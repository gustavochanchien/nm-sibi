/**
 * External Federal Public Health, Demographic, Workforce & Environmental Databases
 * Powers Query Studio multi-database selector, Bring-Your-Own-Key (BYOK) guidance,
 * canonical relay URL builder, and reproducible Python / R / SAS / cURL codegen.
 */

export const DATA_SOURCES = [
  {
    id: 'nmibis',
    label: 'NM-IBIS (NMDOH)',
    short: 'NM-IBIS',
    badge: '594 datasets · Free',
    agency: 'New Mexico Department of Health',
    description: 'Official NMDOH mortality, births, BRFSS, YRRS, ED visits, hospitalizations, cancer, and PRAMS.',
    keyMode: 'none',
  },
  {
    id: 'census',
    label: 'U.S. Census ACS 5-Year',
    short: 'Census ACS',
    badge: '19 SDOH · BYOK',
    agency: 'U.S. Census Bureau',
    description: 'County-level income, poverty, uninsured, broadband, housing cost burden, SNAP, vehicle access, disability, and language (2012–2024) with 90% MOEs.',
    keyMode: 'required',
    keyConfig: {
      envVar: 'CENSUS_API_KEY',
      label: 'U.S. Census API Key',
      placeholder: 'Paste your 40-character Census API key...',
      needsEmail: false,
      signupUrl: 'https://api.census.gov/data/key_signup.html',
      docsUrl: 'https://www.census.gov/data/developers/guidance/api-user-guide.html',
      helpTitle: 'Free Instant U.S. Census API Key',
      helpBody:
        'The U.S. Census Bureau requires a free API key for ACS queries. Sign up with your email at api.census.gov — activation is automatic and usually arrives in under 60 seconds. Your key is only forwarded over HTTPS to api.census.gov and is never logged or stored on NM-SIBI servers.',
    },
    years: ['2024', '2023', '2022', '2021', '2020', '2019', '2018', '2017', '2016', '2015', '2014', '2013', '2012'],
    defaultYears: ['2023', '2022', '2021'],
    metrics: [
      { id: 'DP03_0062E', title: 'Median Household Income ($)', dataset: 'acs/acs5/profile', moe: 'DP03_0062M', unit: 'dollars ($)', group: 'Income & Poverty' },
      { id: 'DP03_0128PE', title: 'All People Below Poverty Level (%)', dataset: 'acs/acs5/profile', moe: 'DP03_0128PM', unit: '% of residents', group: 'Income & Poverty' },
      { id: 'DP03_0129PE', title: 'Children Under 18 Below Poverty (%)', dataset: 'acs/acs5/profile', moe: 'DP03_0129PM', unit: '% of children', group: 'Income & Poverty' },
      { id: 'DP03_0119PE', title: 'Families Below Poverty Level (%)', dataset: 'acs/acs5/profile', moe: 'DP03_0119PM', unit: '% of families', group: 'Income & Poverty' },
      { id: 'DP03_0099PE', title: 'No Health Insurance Coverage (%)', dataset: 'acs/acs5/profile', moe: 'DP03_0099PM', unit: '% uninsured', group: 'Health Coverage' },
      { id: 'DP03_0098PE', title: 'Public Health Insurance Coverage (%)', dataset: 'acs/acs5/profile', moe: 'DP03_0098PM', unit: '% public coverage', group: 'Health Coverage' },
      { id: 'DP03_0009PE', title: 'Civilian Unemployment Rate (%)', dataset: 'acs/acs5/profile', moe: 'DP03_0009PM', unit: '% unemployed', group: 'Economic' },
      { id: 'DP03_0074PE', title: 'Households Receiving SNAP / Food Stamps (%)', dataset: 'acs/acs5/profile', moe: 'DP03_0074PM', unit: '% of households', group: 'Food & Assistance' },
      { id: 'DP02_0154PE', title: 'Households with Broadband Internet (%)', dataset: 'acs/acs5/profile', moe: 'DP02_0154PM', unit: '% of households', group: 'Digital & Telehealth' },
      { id: 'DP02_0153PE', title: 'Households with a Computer (%)', dataset: 'acs/acs5/profile', moe: 'DP02_0153PM', unit: '% of households', group: 'Digital & Telehealth' },
      { id: 'DP04_0058PE', title: 'Occupied Housing Units with No Vehicle (%)', dataset: 'acs/acs5/profile', moe: 'DP04_0058PM', unit: '% of households', group: 'Housing & Transit' },
      { id: 'DP04_0142PE', title: 'Severe Rent Burden (Rent ≥35% of Income)', dataset: 'acs/acs5/profile', moe: 'DP04_0142PM', unit: '% of renters', group: 'Housing & Transit' },
      { id: 'DP02_0072PE', title: 'Population with a Disability (%)', dataset: 'acs/acs5/profile', moe: 'DP02_0072PM', unit: '% of residents', group: 'Demographics' },
      { id: 'DP02_0114PE', title: 'Non-English Language Spoken at Home (%)', dataset: 'acs/acs5/profile', moe: 'DP02_0114PM', unit: '% age 5+', group: 'Language' },
      { id: 'DP02_0115PE', title: 'Speaks English Less Than Very Well (%)', dataset: 'acs/acs5/profile', moe: 'DP02_0115PM', unit: '% age 5+', group: 'Language' },
      { id: 'DP02_0068PE', title: "Bachelor's Degree or Higher (%)", dataset: 'acs/acs5/profile', moe: 'DP02_0068PM', unit: '% age 25+', group: 'Education' },
      { id: 'DP05_0024PE', title: 'Population Age 65 and Older (%)', dataset: 'acs/acs5/profile', moe: 'DP05_0024PM', unit: '% of population', group: 'Demographics' },
      { id: 'DP05_0071PE', title: 'Hispanic or Latino Population (%)', dataset: 'acs/acs5/profile', moe: 'DP05_0071PM', unit: '% of population', group: 'Demographics' },
      { id: 'B19083_001E', title: 'Gini Index of Income Inequality (0–1)', dataset: 'acs/acs5', moe: 'B19083_001M', unit: 'Gini index', group: 'Income & Poverty' },
    ],
  },
  {
    id: 'cdc_places',
    label: 'CDC PLACES',
    short: 'CDC PLACES',
    badge: '36 measures · Free',
    agency: 'CDC / Robert Wood Johnson Foundation',
    description: 'Small-area county estimates for chronic disease, preventive screenings, disability, and Health-Related Social Needs (food/housing/transportation) with 95% CIs.',
    keyMode: 'optional',
    keyConfig: {
      envVar: 'SOCRATA_APP_TOKEN',
      label: 'CDC / Socrata App Token (Optional)',
      placeholder: 'Optional — leave blank for immediate free access...',
      needsEmail: false,
      signupUrl: 'https://dev.socrata.com/docs/app-tokens.html',
      docsUrl: 'https://data.cdc.gov/500-Cities-Places/PLACES-Local-Data-for-Better-Health-County-Data-20/swc5-untb',
      helpTitle: 'Optional CDC Open Data App Token',
      helpBody:
        'CDC PLACES works immediately without any API key. If you run heavy automated scripts in Python or R, registering a free Socrata App Token lifts anonymous throttling limits.',
    },
    supportsValueType: true,
    metrics: [
      { id: 'FOODINSECU', title: 'Food Insecurity (Past 12 Mo)', unit: '% of adults', group: 'Social Needs (HRSN)' },
      { id: 'HOUSINSECU', title: 'Housing Insecurity (Past 12 Mo)', unit: '% of adults', group: 'Social Needs (HRSN)' },
      { id: 'LACKTRPT', title: 'Lack of Reliable Transportation', unit: '% of adults', group: 'Social Needs (HRSN)' },
      { id: 'SHUTUTILITY', title: 'Utility Services Shut-Off Threat', unit: '% of adults', group: 'Social Needs (HRSN)' },
      { id: 'FOODSTAMP', title: 'Received Food Stamps / SNAP', unit: '% of adults', group: 'Social Needs (HRSN)' },
      { id: 'LONELINESS', title: 'Social Isolation / Loneliness', unit: '% of adults', group: 'Social Needs (HRSN)' },
      { id: 'EMOTIONSPT', title: 'Lack of Social & Emotional Support', unit: '% of adults', group: 'Social Needs (HRSN)' },
      { id: 'DEPRESSION', title: 'Depression Among Adults', unit: '% of adults', group: 'Health Outcomes' },
      { id: 'MHLTH', title: 'Frequent Mental Distress (≥14 Days)', unit: '% of adults', group: 'Health Status' },
      { id: 'DIABETES', title: 'Diagnosed Diabetes Among Adults', unit: '% of adults', group: 'Health Outcomes' },
      { id: 'OBESITY', title: 'Obesity Among Adults', unit: '% of adults', group: 'Health Risk Behaviors' },
      { id: 'BINGE', title: 'Binge Drinking Among Adults', unit: '% of adults', group: 'Health Risk Behaviors' },
      { id: 'CSMOKING', title: 'Current Smoking Among Adults', unit: '% of adults', group: 'Health Risk Behaviors' },
      { id: 'LPA', title: 'No Leisure-Time Physical Activity', unit: '% of adults', group: 'Health Risk Behaviors' },
      { id: 'SLEEP', title: 'Short Sleep Duration (<7 Hours)', unit: '% of adults', group: 'Health Risk Behaviors' },
      { id: 'BPHIGH', title: 'High Blood Pressure Among Adults', unit: '% of adults', group: 'Health Outcomes' },
      { id: 'CASTHMA', title: 'Current Asthma Among Adults', unit: '% of adults', group: 'Health Outcomes' },
      { id: 'CHD', title: 'Coronary Heart Disease Among Adults', unit: '% of adults', group: 'Health Outcomes' },
      { id: 'COPD', title: 'COPD Among Adults', unit: '% of adults', group: 'Health Outcomes' },
      { id: 'CANCER', title: 'Cancer (Non-Skin) Among Adults', unit: '% of adults', group: 'Health Outcomes' },
      { id: 'STROKE', title: 'Stroke Among Adults', unit: '% of adults', group: 'Health Outcomes' },
      { id: 'ARTHRITIS', title: 'Arthritis Among Adults', unit: '% of adults', group: 'Health Outcomes' },
      { id: 'ACCESS2', title: 'Uninsured Adults (Age 18–64)', unit: '% of adults 18–64', group: 'Prevention' },
      { id: 'CHECKUP', title: 'Annual Routine Doctor Checkup', unit: '% of adults', group: 'Prevention' },
      { id: 'DENTAL', title: 'Annual Dental Visit', unit: '% of adults', group: 'Prevention' },
      { id: 'MAMMOUSE', title: 'Mammography Screening (Women 50–74)', unit: '% of women 50–74', group: 'Prevention' },
      { id: 'COLON_SCREEN', title: 'Colorectal Cancer Screening (45–75)', unit: '% of adults 45–75', group: 'Prevention' },
      { id: 'CHOLSCREEN', title: 'Cholesterol Screening Among Adults', unit: '% of adults', group: 'Prevention' },
      { id: 'BPMED', title: 'Taking BP Medication (Adults w/ High BP)', unit: '% of adults', group: 'Prevention' },
      { id: 'GHLTH', title: 'Fair or Poor Self-Rated Health', unit: '% of adults', group: 'Health Status' },
      { id: 'PHLTH', title: 'Frequent Physical Distress (≥14 Days)', unit: '% of adults', group: 'Health Status' },
      { id: 'DISABILITY', title: 'Any Disability Among Adults', unit: '% of adults', group: 'Disability' },
      { id: 'COGNITION', title: 'Cognitive Disability Among Adults', unit: '% of adults', group: 'Disability' },
      { id: 'MOBILITY', title: 'Mobility Disability Among Adults', unit: '% of adults', group: 'Disability' },
      { id: 'HEARING', title: 'Hearing Disability Among Adults', unit: '% of adults', group: 'Disability' },
      { id: 'VISION', title: 'Vision Disability Among Adults', unit: '% of adults', group: 'Disability' },
    ],
  },
  {
    id: 'cdc_svi',
    label: 'CDC SVI & SDOH',
    short: 'CDC SVI',
    badge: '16 themes · Free',
    agency: 'CDC / ATSDR (Census ACS-Derived)',
    description: 'Social Vulnerability Index composite percentiles plus key Census-derived poverty, housing burden, no-vehicle, and limited-English indicators (zero API key required).',
    keyMode: 'none',
    metrics: [
      { id: 'RPL_THEMES', title: 'Overall Social Vulnerability Index (SVI)', unit: 'percentile (0–100)', group: 'Composite Themes' },
      { id: 'RPL_THEME1', title: 'SVI Theme 1: Socioeconomic Status', unit: 'percentile (0–100)', group: 'Composite Themes' },
      { id: 'RPL_THEME2', title: 'SVI Theme 2: Household & Disability', unit: 'percentile (0–100)', group: 'Composite Themes' },
      { id: 'RPL_THEME3', title: 'SVI Theme 3: Racial & Ethnic Minority Status', unit: 'percentile (0–100)', group: 'Composite Themes' },
      { id: 'RPL_THEME4', title: 'SVI Theme 4: Housing Type & Transportation', unit: 'percentile (0–100)', group: 'Composite Themes' },
      { id: 'EP_POV150', title: 'Below 150% Federal Poverty Level (%)', unit: '% of residents', group: 'SDOH Indicators' },
      { id: 'EP_UNEMP', title: 'Unemployment Rate (%)', unit: '% of labor force', group: 'SDOH Indicators' },
      { id: 'EP_HBURD', title: 'Housing Cost Burdened Households (%)', unit: '% of households', group: 'SDOH Indicators' },
      { id: 'EP_UNINSUR', title: 'Uninsured Population (%)', unit: '% of residents', group: 'SDOH Indicators' },
      { id: 'EP_NOHSDP', title: 'No High School Diploma (Age 25+, %)', unit: '% of adults 25+', group: 'SDOH Indicators' },
      { id: 'EP_DISABL', title: 'Civilian Population with a Disability (%)', unit: '% of residents', group: 'SDOH Indicators' },
      { id: 'EP_NOVEH', title: 'Households Without a Vehicle (%)', unit: '% of households', group: 'SDOH Indicators' },
      { id: 'EP_LIMENG', title: 'Limited English Proficiency (%)', unit: '% of residents 5+', group: 'SDOH Indicators' },
      { id: 'EP_CROWD', title: 'Crowded Housing Units (%)', unit: '% of households', group: 'SDOH Indicators' },
      { id: 'EP_MOBILE', title: 'Mobile Home Housing Units (%)', unit: '% of housing units', group: 'SDOH Indicators' },
      { id: 'EP_MINRTY', title: 'Racial & Ethnic Minority Population (%)', unit: '% of residents', group: 'SDOH Indicators' },
    ],
  },
  {
    id: 'hrsa',
    label: 'HRSA & Providers',
    short: 'HRSA / NPPES',
    badge: '10 workforce · Free',
    agency: 'HRSA Bureau of Health Workforce & CMS NPPES',
    description: 'Live HRSA Health Professional Shortage Area (HPSA) scores for Primary Care, Mental Health & Dental plus active CMS NPPES clinician density per 100k.',
    keyMode: 'none',
    metrics: [
      { id: 'hpsa_pc', title: 'Primary Care HPSA Shortage Score (Live HRSA)', unit: 'HPSA score (0–25)', group: 'HRSA HPSA Live' },
      { id: 'hpsa_mh', title: 'Mental Health HPSA Shortage Score (Live HRSA)', unit: 'HPSA score (0–25)', group: 'HRSA HPSA Live' },
      { id: 'hpsa_dh', title: 'Dental Health HPSA Shortage Score (Live HRSA)', unit: 'HPSA score (0–25)', group: 'HRSA HPSA Live' },
      { id: 'doctors_per100k', title: 'Active Physicians (MD/DO) per 100k', unit: 'physicians per 100k', group: 'CMS NPPES Supply' },
      { id: 'pcp_per100k', title: 'Primary Care Physicians per 100k', unit: 'PCPs per 100k', group: 'CMS NPPES Supply' },
      { id: 'np_pa_per100k', title: 'Nurse Practitioners & PAs per 100k', unit: 'NPs & PAs per 100k', group: 'CMS NPPES Supply' },
      { id: 'behavioral_per100k', title: 'Behavioral Health Providers per 100k', unit: 'BH providers per 100k', group: 'CMS NPPES Supply' },
      { id: 'dentists_per100k', title: 'Active Dentists per 100k', unit: 'dentists per 100k', group: 'CMS NPPES Supply' },
      { id: 'pharmacists_per100k', title: 'Active Pharmacists per 100k', unit: 'pharmacists per 100k', group: 'CMS NPPES Supply' },
      { id: 'beds_per100k', title: 'Hospital Beds per 100k', unit: 'beds per 100k', group: 'Hospital Capacity' },
    ],
  },
  {
    id: 'epa',
    label: 'EPA Environment',
    short: 'EPA Air & TRI',
    badge: '8 metrics · TRI Free / AQS BYOK',
    agency: 'U.S. Environmental Protection Agency',
    description: 'Keyless EPA Envirofacts Toxic Release Inventory (TRI) industrial facilities per county, plus live EPA AQS Air Quality (PM2.5, Ozone, NO2, SO2) via free BYOK.',
    keyMode: 'metric',
    keyConfig: {
      envVar: 'EPA_AQS_KEY',
      emailEnvVar: 'EPA_AQS_EMAIL',
      label: 'EPA AQS API Key',
      placeholder: 'Paste your EPA AQS key (e.g. sandhawk92)...',
      needsEmail: true,
      signupUrl: 'https://aqs.epa.gov/data/api/signup?email=YOUR_EMAIL_HERE',
      docsUrl: 'https://aqs.epa.gov/aqsweb/documents/data_api.html',
      helpTitle: 'Free Instant EPA AQS Email + Key',
      helpBody:
        'EPA Envirofacts TRI (Toxic Release facilities) works immediately without a key. For EPA AQS air monitoring (PM2.5, Ozone, PM10, NO2, SO2, CO), request a free key by visiting the EPA signup link with your email address — EPA emails your key automatically within 1 minute.',
    },
    years: ['2025', '2024', '2023', '2022', '2021', '2020', '2019', '2018', '2015', '2010', '2005', '2000'],
    defaultYears: ['2024', '2023'],
    metrics: [
      { id: 'tri_rate', title: 'Active Toxic Release (TRI) Facilities per 100k (Free)', unit: 'facilities per 100k', group: 'Envirofacts TRI (No Key)', needsKey: false },
      { id: 'tri_count', title: 'Active Toxic Release (TRI) Facility Count (Free)', unit: 'active facilities', group: 'Envirofacts TRI (No Key)', needsKey: false },
      { id: 'aqs_88101', title: 'PM2.5 Fine Particulate Matter — Annual Mean (AQS Key)', unit: 'µg/m³', param: '88101', group: 'EPA AQS Air Quality (BYOK)', needsKey: true },
      { id: 'aqs_44201', title: 'Ground-Level Ozone — Annual Mean (AQS Key)', unit: 'ppm', param: '44201', group: 'EPA AQS Air Quality (BYOK)', needsKey: true },
      { id: 'aqs_81102', title: 'PM10 Coarse Particulate Matter — Annual Mean (AQS Key)', unit: 'µg/m³', param: '81102', group: 'EPA AQS Air Quality (BYOK)', needsKey: true },
      { id: 'aqs_42602', title: 'Nitrogen Dioxide (NO2) — Annual Mean (AQS Key)', unit: 'ppb', param: '42602', group: 'EPA AQS Air Quality (BYOK)', needsKey: true },
      { id: 'aqs_42401', title: 'Sulfur Dioxide (SO2) — Annual Mean (AQS Key)', unit: 'ppb', param: '42401', group: 'EPA AQS Air Quality (BYOK)', needsKey: true },
      { id: 'aqs_42101', title: 'Carbon Monoxide (CO) — Annual Mean (AQS Key)', unit: 'ppm', param: '42101', group: 'EPA AQS Air Quality (BYOK)', needsKey: true },
    ],
  },
];

export function getSourceById(id) {
  return DATA_SOURCES.find((s) => s.id === id) || DATA_SOURCES[0];
}

export function metricNeedsKey(sourceObj, metricObj) {
  if (!sourceObj) return 'none';
  if (sourceObj.keyMode === 'metric') {
    return metricObj?.needsKey ? 'required' : 'none';
  }
  return sourceObj.keyMode || 'none';
}

export function buildExternalRelayUrl(sourceId, config, basePath = '/api/external/query') {
  const sp = new URLSearchParams();
  sp.set('source', sourceId);
  sp.set('metric', config.metricId || '');
  if (config.years?.length) {
    sp.set('years', [...new Set(config.years)].sort().reverse().join(','));
  }
  if (config.selectedCountyFips?.length) {
    sp.set('cnty', [...new Set(config.selectedCountyFips)].sort().join(','));
  }
  if (sourceId === 'cdc_places' && config.valueType) {
    sp.set('value_type', config.valueType);
  }
  return `${basePath}?${sp.toString()}`;
}

function keyExprPy(envVar, includeKey, rawVal) {
  if (includeKey && rawVal) return JSON.stringify(rawVal);
  return `os.environ.get("${envVar}", "YOUR_${envVar}")`;
}

function keyExprR(envVar, includeKey, rawVal) {
  if (includeKey && rawVal) return JSON.stringify(rawVal);
  return `Sys.getenv("${envVar}", "YOUR_${envVar}")`;
}

function keyExprSh(envVar, includeKey, rawVal) {
  if (includeKey && rawVal) return JSON.stringify(rawVal);
  return `"\${${envVar}:-YOUR_${envVar}}"`;
}

export function generateExternalCode(lang, sourceObj, metricObj, config, byok = {}) {
  if (!sourceObj || !metricObj) return '# Select a database and metric to generate code.';
  const sid = sourceObj.id;
  const yr = (config.years && config.years[0]) || (sourceObj.defaultYears && sourceObj.defaultYears[0]) || '2023';
  const includeKey = Boolean(byok.includeKey);
  const apiKey = (byok.apiKey || '').trim();
  const apiEmail = (byok.apiEmail || '').trim();

  // ── 1. U.S. CENSUS ACS 5-YEAR ──
  if (sid === 'census') {
    const ds = metricObj.dataset || 'acs/acs5/profile';
    const moe = metricObj.moe || '';
    const getVars = moe ? `NAME,${metricObj.id},${moe}` : `NAME,${metricObj.id}`;
    const signup = sourceObj.keyConfig.signupUrl;
    if (lang === 'python') {
      return `#!/usr/bin/env python3
"""
NM-SIBI Reproducible Query — U.S. Census Bureau ACS 5-Year API
Metric : ${metricObj.title} (${metricObj.id})
Years  : ${(config.years || [yr]).join(', ')} (All 33 New Mexico Counties, FIPS 35)
Key    : Free instant signup -> ${signup}
"""
import csv, json, os, urllib.parse, urllib.request

API_KEY = ${keyExprPy('CENSUS_API_KEY', includeKey, apiKey)}
YEARS = ${JSON.stringify(config.years?.length ? config.years : [yr])}
VARS = "${getVars}"

all_rows = []
for yr in YEARS:
    qs = urllib.parse.urlencode({"get": VARS, "for": "county:*", "in": "state:35", "key": API_KEY})
    url = f"https://api.census.gov/data/{yr}/${ds}?{qs}"
    with urllib.request.urlopen(url, timeout=30) as r:
        data = json.loads(r.read().decode("utf-8"))
    header = data[0]
    for row in data[1:]:
        rec = dict(zip(header, row))
        rec["year"] = yr
        rec["fips"] = f"{rec['state']}{rec['county']}"
        all_rows.append(rec)

out_csv = "nm_census_${metricObj.id.toLowerCase()}.csv"
with open(out_csv, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
    w.writeheader()
    w.writerows(all_rows)
print(f"Saved {len(all_rows)} rows to {out_csv}")
`;
    }
    if (lang === 'r') {
      return `# NM-SIBI Reproducible Query — U.S. Census Bureau ACS 5-Year API
# Metric: ${metricObj.title} (${metricObj.id})
# Free instant API key: ${signup}
library(httr2)
library(jsonlite)
library(dplyr)

api_key <- ${keyExprR('CENSUS_API_KEY', includeKey, apiKey)}
url <- "https://api.census.gov/data/${yr}/${ds}"

resp <- request(url) |>
  req_url_query(get = "${getVars}", \`for\` = "county:*", \`in\` = "state:35", key = api_key) |>
  req_perform()

mat <- fromJSON(resp_body_string(resp))
df <- as.data.frame(mat[-1, , drop = FALSE], stringsAsFactors = FALSE)
names(df) <- mat[1, ]
df$fips <- paste0(df$state, df$county)
write.csv(df, "nm_census_${metricObj.id.toLowerCase()}_${yr}.csv", row.names = FALSE)
print(head(df, 10))
`;
    }
    if (lang === 'sas') {
      const kLit = includeKey && apiKey ? apiKey : '&CENSUS_API_KEY.';
      return `/* NM-SIBI Reproducible Query — U.S. Census Bureau ACS 5-Year API */
/* Metric: ${metricObj.title} (${metricObj.id}) | Free key: ${signup} */
%let CENSUS_API_KEY = ${includeKey && apiKey ? apiKey : 'YOUR_CENSUS_API_KEY'};
filename resp temp;

proc http
  url="https://api.census.gov/data/${yr}/${ds}?get=${getVars}&for=county:*&in=state:35&key=${kLit}"
  method="GET"
  out=resp;
run;

libname census json fileref=resp;
proc print data=census.root(obs=15); run;
`;
    }
    return `#!/usr/bin/env bash
# NM-SIBI Reproducible Query — U.S. Census ACS 5-Year (${metricObj.title})
# Free instant API key: ${signup}
set -euo pipefail
CENSUS_KEY=${keyExprSh('CENSUS_API_KEY', includeKey, apiKey)}
curl -sS -G "https://api.census.gov/data/${yr}/${ds}" \\
  --data-urlencode "get=${getVars}" \\
  --data-urlencode "for=county:*" \\
  --data-urlencode "in=state:35" \\
  --data-urlencode "key=\${CENSUS_KEY}" \\
  -o "nm_census_${metricObj.id.toLowerCase()}_${yr}.json"
echo "Saved nm_census_${metricObj.id.toLowerCase()}_${yr}.json"
`;
  }

  // ── 2. CDC PLACES (SOCRATA OPEN DATA) ──
  if (sid === 'cdc_places') {
    const vt = config.valueType === 'crude' ? 'Crude prevalence' : 'Age-adjusted prevalence';
    const hasToken = includeKey && apiKey;
    if (lang === 'python') {
      return `#!/usr/bin/env python3
"""
NM-SIBI Reproducible Query — CDC PLACES County API (No API key required)
Metric : ${metricObj.title} (${metricObj.id}, ${vt})
Source : https://data.cdc.gov/resource/swc5-untb.json
"""
import csv, json, os, urllib.parse, urllib.request

qs = urllib.parse.urlencode({
    "stateabbr": "NM",
    "measureid": "${metricObj.id}",
    "data_value_type": "${vt}",
    "$limit": "200",
})
url = f"https://data.cdc.gov/resource/swc5-untb.json?{qs}"
headers = {"User-Agent": "NM-SIBI/1.0"}
token = ${hasToken ? JSON.stringify(apiKey) : 'os.environ.get("SOCRATA_APP_TOKEN", "")'}
if token:
    headers["X-App-Token"] = token

req = urllib.request.Request(url, headers=headers)
with urllib.request.urlopen(req, timeout=30) as r:
    rows = json.loads(r.read().decode("utf-8"))

out_csv = "nm_cdc_places_${metricObj.id.toLowerCase()}.csv"
cols = ["locationid", "locationname", "year", "measureid", "data_value", "low_confidence_limit", "high_confidence_limit", "totalpopulation"]
with open(out_csv, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
print(f"Saved {len(rows)} rows to {out_csv}")
`;
    }
    if (lang === 'r') {
      return `# NM-SIBI Reproducible Query — CDC PLACES County API (No key required)
library(httr2)
library(jsonlite)

req <- request("https://data.cdc.gov/resource/swc5-untb.json") |>
  req_url_query(stateabbr = "NM", measureid = "${metricObj.id}", data_value_type = "${vt}", \`$limit\` = 200)
${hasToken ? `req <- req |> req_headers("X-App-Token" = ${JSON.stringify(apiKey)})` : '# Optional: req <- req |> req_headers("X-App-Token" = Sys.getenv("SOCRATA_APP_TOKEN"))'}
df <- fromJSON(resp_body_string(req_perform(req)))
write.csv(df, "nm_cdc_places_${metricObj.id.toLowerCase()}.csv", row.names = FALSE)
print(head(df[, c("locationid", "locationname", "data_value", "low_confidence_limit", "high_confidence_limit")], 10))
`;
    }
    if (lang === 'sas') {
      return `/* NM-SIBI Reproducible Query — CDC PLACES (${metricObj.title}) */
filename resp temp;
proc http
  url="https://data.cdc.gov/resource/swc5-untb.json?stateabbr=NM&measureid=${metricObj.id}&data_value_type=${encodeURIComponent(vt)}&$limit=200"
  method="GET"
  out=resp;
run;
libname places json fileref=resp;
proc print data=places.root(obs=15); var locationid locationname data_value low_confidence_limit high_confidence_limit; run;
`;
    }
    return `#!/usr/bin/env bash
# NM-SIBI Reproducible Query — CDC PLACES (${metricObj.title})
curl -sS -G "https://data.cdc.gov/resource/swc5-untb.json" \\
  ${hasToken ? `-H "X-App-Token: ${apiKey}" \\\n  ` : ''}--data-urlencode "stateabbr=NM" \\
  --data-urlencode "measureid=${metricObj.id}" \\
  --data-urlencode "data_value_type=${vt}" \\
  --data-urlencode "\$limit=200" \\
  -o "nm_cdc_places_${metricObj.id.toLowerCase()}.json"
echo "Saved nm_cdc_places_${metricObj.id.toLowerCase()}.json"
`;
  }

  // ── 3. CDC / ATSDR SVI 2022 ──
  if (sid === 'cdc_svi') {
    const base = 'https://services3.arcgis.com/ZvidGQkLaDJxRSJ2/arcgis/rest/services/CDC_ATSDR_Social_Vulnerability_Index_2022_USA/FeatureServer/1/query';
    if (lang === 'python') {
      return `#!/usr/bin/env python3
"""NM-SIBI Reproducible Query — CDC/ATSDR Social Vulnerability Index 2022 (No API key required)"""
import csv, json, urllib.parse, urllib.request

qs = urllib.parse.urlencode({
    "where": "ST_ABBR='NM'",
    "outFields": "FIPS,COUNTY,E_TOTPOP,${metricObj.id}",
    "returnGeometry": "false",
    "f": "json",
})
with urllib.request.urlopen(f"${base}?{qs}", timeout=30) as r:
    feats = json.loads(r.read().decode("utf-8")).get("features", [])
rows = [f["attributes"] for f in feats]
out_csv = "nm_cdc_svi_${metricObj.id.toLowerCase()}.csv"
with open(out_csv, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print(f"Saved {len(rows)} NM counties to {out_csv}")
`;
    }
    if (lang === 'r') {
      return `# NM-SIBI Reproducible Query — CDC/ATSDR SVI 2022 (No API key required)
library(httr2); library(jsonlite)
resp <- request("${base}") |>
  req_url_query(where = "ST_ABBR='NM'", outFields = "FIPS,COUNTY,E_TOTPOP,${metricObj.id}", returnGeometry = "false", f = "json") |>
  req_perform()
df <- fromJSON(resp_body_string(resp))$features$attributes
write.csv(df, "nm_cdc_svi_${metricObj.id.toLowerCase()}.csv", row.names = FALSE)
print(head(df, 10))
`;
    }
    if (lang === 'sas') {
      return `/* NM-SIBI Reproducible Query — CDC/ATSDR SVI 2022 */
filename resp temp;
proc http
  url="${base}?where=ST_ABBR%3D%27NM%27&outFields=FIPS,COUNTY,E_TOTPOP,${metricObj.id}&returnGeometry=false&f=json"
  method="GET" out=resp;
run;
libname svi json fileref=resp;
proc print data=svi.features_attributes(obs=15); run;
`;
    }
    return `#!/usr/bin/env bash
# NM-SIBI Reproducible Query — CDC/ATSDR SVI 2022 (${metricObj.title})
curl -sS -G "${base}" \\
  --data-urlencode "where=ST_ABBR='NM'" \\
  --data-urlencode "outFields=FIPS,COUNTY,E_TOTPOP,${metricObj.id}" \\
  --data-urlencode "returnGeometry=false" \\
  --data-urlencode "f=json" \\
  -o "nm_cdc_svi_${metricObj.id.toLowerCase()}.json"
`;
  }

  // ── 4. HRSA HPSA & CMS NPPES ──
  if (sid === 'hrsa') {
    const csvMap = {
      hpsa_pc: 'https://data.hrsa.gov/DataDownload/DD_Files/BCD_HPSA_FCT_DET_PC.csv',
      hpsa_mh: 'https://data.hrsa.gov/DataDownload/DD_Files/BCD_HPSA_FCT_DET_MH.csv',
      hpsa_dh: 'https://data.hrsa.gov/DataDownload/DD_Files/BCD_HPSA_FCT_DET_DH.csv',
    };
    const url = csvMap[metricObj.id] || `https://nm-sibi.com/api/external/query?source=hrsa&metric=${metricObj.id}`;
    if (lang === 'python') {
      return csvMap[metricObj.id]
        ? `#!/usr/bin/env python3
"""NM-SIBI Reproducible Query — Official HRSA HPSA Feed (${metricObj.title})"""
import csv, io, urllib.request

req = urllib.request.Request("${url}", headers={"User-Agent": "NM-SIBI/1.0"})
with urllib.request.urlopen(req, timeout=45) as r:
    text = r.read().decode("utf-8-sig", errors="replace")
nm_rows = [row for row in csv.DictReader(io.StringIO(text))
           if row.get("Primary State Abbreviation") == "NM" and row.get("HPSA Status") == "Designated"]
print(f"Found {len(nm_rows)} active NM HPSA designations")
`
        : `#!/usr/bin/env python3
"""NM-SIBI Reproducible Query — CMS NPPES NM Workforce (${metricObj.title})"""
import json, urllib.request
with urllib.request.urlopen("${url}", timeout=30) as r:
    data = json.loads(r.read().decode("utf-8"))
print(f"Loaded {data['record_count']} counties:", data["records"][:3])
`;
    }
    if (lang === 'r') {
      return csvMap[metricObj.id]
        ? `# NM-SIBI Reproducible Query — HRSA HPSA Feed (${metricObj.title})\ndf <- read.csv("${url}")\nnm <- subset(df, Primary.State.Abbreviation == "NM" & HPSA.Status == "Designated")\nprint(head(nm[, c("Common.State.County.FIPS.Code", "Common.County.Name", "HPSA.Score")], 10))\n`
        : `# NM-SIBI Reproducible Query — CMS NPPES NM Workforce\nlibrary(jsonlite)\ndf <- fromJSON("${url}")$records\nprint(head(df[, c("fips", "category_title", "value")], 10))\n`;
    }
    if (lang === 'sas') {
      return `/* NM-SIBI Reproducible Query — HRSA / CMS NPPES (${metricObj.title}) */\nfilename resp temp;\nproc http url="${url}" method="GET" out=resp; run;\n`;
    }
    return `#!/usr/bin/env bash\n# NM-SIBI Reproducible Query — HRSA / CMS NPPES (${metricObj.title})\ncurl -sS -A "NM-SIBI/1.0" "${url}" -o "nm_hrsa_${metricObj.id}.out"\n`;
  }

  // ── 5. EPA ENVIROFACTS TRI (FREE) & EPA AQS AIR QUALITY (BYOK) ──
  if (sid === 'epa') {
    if (!metricObj.needsKey) {
      const url = 'https://data.epa.gov/efservice/TRI_FACILITY/STATE_ABBR/NM/JSON';
      if (lang === 'python') {
        return `#!/usr/bin/env python3
"""NM-SIBI Reproducible Query — EPA Envirofacts TRI (No API key required)"""
import collections, json, urllib.request

with urllib.request.urlopen("${url}", timeout=30) as r:
    rows = json.loads(r.read().decode("utf-8"))
active = [x for x in rows if str(x.get("fac_closed_ind") or "") != "1"]
by_county = collections.Counter(x.get("county_name", "Unknown") for x in active)
for cnty, n in by_county.most_common(15):
    print(f"{cnty:20s}: {n}")
`;
      }
      if (lang === 'r') {
        return `# NM-SIBI Reproducible Query — EPA Envirofacts TRI (No key required)\nlibrary(jsonlite)\ndf <- fromJSON("${url}")\nprint(sort(table(df$county_name[df$fac_closed_ind != "1"]), decreasing = TRUE))\n`;
      }
      if (lang === 'sas') {
        return `/* NM-SIBI Reproducible Query — EPA Envirofacts TRI */\nfilename resp temp;\nproc http url="${url}" method="GET" out=resp; run;\nlibname tri json fileref=resp;\nproc freq data=tri.root; tables county_name / nocum; run;\n`;
      }
      return `#!/usr/bin/env bash\n# NM-SIBI Reproducible Query — EPA Envirofacts TRI (No key required)\ncurl -sS "${url}" -o "nm_epa_tri.json"\n`;
    }
    // EPA AQS (BYOK email + key)
    const param = metricObj.param || '88101';
    const signup = sourceObj.keyConfig.signupUrl;
    if (lang === 'python') {
      return `#!/usr/bin/env python3
"""
NM-SIBI Reproducible Query — EPA Air Quality System (AQS) API
Metric : ${metricObj.title} (Parameter ${param}, Year ${yr})
Signup : Free instant email+key -> ${signup}
"""
import json, os, urllib.parse, urllib.request

EMAIL = ${keyExprPy('EPA_AQS_EMAIL', includeKey, apiEmail)}
API_KEY = ${keyExprPy('EPA_AQS_KEY', includeKey, apiKey)}

qs = urllib.parse.urlencode({
    "email": EMAIL,
    "key": API_KEY,
    "param": "${param}",
    "bdate": "${yr}0101",
    "edate": "${yr}1231",
    "state": "35",
})
url = f"https://aqs.epa.gov/data/api/annualData/byState?{qs}"
with urllib.request.urlopen(url, timeout=30) as r:
    data = json.loads(r.read().decode("utf-8"))
print("Header:", data.get("Header"))
print(f"Monitor rows returned: {len(data.get('Data', []))}")
`;
    }
    if (lang === 'r') {
      return `# NM-SIBI Reproducible Query — EPA AQS Air Quality (${metricObj.title})
# Free signup: ${signup}
library(httr2); library(jsonlite)
resp <- request("https://aqs.epa.gov/data/api/annualData/byState") |>
  req_url_query(
    email = ${keyExprR('EPA_AQS_EMAIL', includeKey, apiEmail)},
    key = ${keyExprR('EPA_AQS_KEY', includeKey, apiKey)},
    param = "${param}", bdate = "${yr}0101", edate = "${yr}1231", state = "35"
  ) |>
  req_perform()
df <- fromJSON(resp_body_string(resp))$Data
print(head(df[, c("county", "arithmetic_mean", "units_of_measure")], 10))
`;
    }
    if (lang === 'sas') {
      return `/* NM-SIBI Reproducible Query — EPA AQS Air Quality (${metricObj.title}) */
/* Free signup: ${signup} */
%let EPA_AQS_EMAIL = ${includeKey && apiEmail ? apiEmail : 'YOUR_EMAIL'};
%let EPA_AQS_KEY   = ${includeKey && apiKey ? apiKey : 'YOUR_EPA_AQS_KEY'};
filename resp temp;
proc http
  url="https://aqs.epa.gov/data/api/annualData/byState?email=&EPA_AQS_EMAIL.&key=&EPA_AQS_KEY.&param=${param}&bdate=${yr}0101&edate=${yr}1231&state=35"
  method="GET" out=resp;
run;
libname aqs json fileref=resp;
proc print data=aqs.data(obs=15); run;
`;
    }
    return `#!/usr/bin/env bash
# NM-SIBI Reproducible Query — EPA AQS (${metricObj.title})
# Free signup: ${signup}
EPA_EMAIL=${keyExprSh('EPA_AQS_EMAIL', includeKey, apiEmail)}
EPA_KEY=${keyExprSh('EPA_AQS_KEY', includeKey, apiKey)}
curl -sS -G "https://aqs.epa.gov/data/api/annualData/byState" \\
  --data-urlencode "email=\${EPA_EMAIL}" \\
  --data-urlencode "key=\${EPA_KEY}" \\
  --data-urlencode "param=${param}" \\
  --data-urlencode "bdate=${yr}0101" \\
  --data-urlencode "edate=${yr}1231" \\
  --data-urlencode "state=35" \\
  -o "nm_epa_aqs_${param}_${yr}.json"
`;
  }

  return '# Select a source and metric.';
}
