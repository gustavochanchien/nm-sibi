<template>
  <div class="card">
    <div class="card-header">
      <div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <h2 class="card-title">{{ indicator.title }}</h2>
          <span v-if="indicator.higher_is_better" class="badge badge-ready">Higher is better</span>
        </div>
        <p class="card-subtitle">
          {{ unitLabel }}
          <span v-if="selectedPeriod"> · Period: <strong>{{ selectedPeriod }}</strong></span>
          <span v-if="indicator.org_unit"> · {{ indicator.org_unit }}</span>
        </p>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button
          v-if="activeView"
          class="btn btn-sm"
          data-testid="export-map-csv"
          @click="exportRawCsv"
        >
          Export Raw CSV
        </button>
        <button class="btn btn-verify btn-sm" @click="$emit('verify', activeView)">
          Verify on NM-IBIS ↗
        </button>
      </div>
    </div>

    <div v-if="!countyViews.length" class="banner banner-warn">
      No county-level view has been harvested yet for <strong>{{ indicator.title }}</strong>.
      Try switching to <strong>Trend &amp; Policy</strong> or <strong>Equity Lens</strong>, or view the
      <a :href="indicator.summary_url" target="_blank" rel="noopener">Official NM-IBIS Summary ↗</a>.
    </div>

    <template v-else>
      <!-- Sibling Sub-Measure Tabs (shown when an indicator has multiple county sub-measures/breakdowns) -->
      <div
        v-if="countyViews.length > 1"
        class="topic-pills"
        data-testid="indicator-submeasure-tabs"
        role="tablist"
        aria-label="Indicator Sub-Measures"
        style="margin-bottom:10px;"
      >
        <button
          v-for="v in countyViews"
          :key="v.view_name"
          type="button"
          role="tab"
          :aria-selected="selectedViewName === v.view_name"
          class="pill"
          :class="selectedViewName === v.view_name ? 'active' : ''"
          @click="selectedViewName = v.view_name"
        >
          {{ v.view_label || v.view_name }}
        </button>
      </div>

      <!-- Filter Controls -->
      <div class="control-row">
        <div v-if="countyViews.length > 1" class="field-group">
          <label for="map-view-select">Dataset View</label>
          <select id="map-view-select" v-model="selectedViewName">
            <option v-for="v in countyViews" :key="v.view_name" :value="v.view_name">
              {{ v.view_label || v.view_name }}
            </option>
          </select>
        </div>

        <div v-if="periods.length > 1" class="field-group">
          <label for="map-period-select">Time Period</label>
          <select id="map-period-select" v-model="selectedPeriod">
            <option v-for="p in periods" :key="p" :value="p">{{ p }}</option>
          </select>
        </div>

        <div v-if="seriesList.length > 1" class="field-group">
          <label for="map-series-select">Subgroup</label>
          <select id="map-series-select" v-model="selectedSeries">
            <option v-for="s in seriesList" :key="s" :value="s">{{ s }}</option>
          </select>
        </div>

        <div class="field-group">
          <label for="map-rank-filter">Ranking Filter</label>
          <select id="map-rank-filter" v-model="rankFilter">
            <option value="all">All 33 Counties</option>
            <option value="reliable">Reliable Rates Only (Hide #)</option>
            <option value="frontier">Frontier Counties Only</option>
            <option value="metro">Metro Counties Only</option>
          </select>
        </div>

        <label style="display:inline-flex;align-items:center;gap:6px;margin-bottom:4px;cursor:pointer;font-size:12.5px;font-weight:600;">
          <input type="checkbox" v-model="showValuesOnMap" />
          Show values on map
        </label>
      </div>

      <!-- Compact Tufte Stat Strip (Zero KPI Cards) -->
      <div class="stat-strip">
        <div class="stat-cell">
          <div class="stat-label">
            New Mexico Benchmark
            <InfoTip
              label="95% Confidence Interval"
              text="The 95% CI shows statistical uncertainty around the rate. Narrower intervals mean larger populations and higher precision."
            />
          </div>
          <div class="stat-main">
            <span class="stat-val accent">{{ nmStateRow ? fmt(nmStateRow.value) : fmt(medianCountyRate) }}</span>
            <span class="stat-meta">{{ shortUnit }}</span>
            <span v-if="nmStateRow?.lcl != null" class="stat-meta">({{ fmt(nmStateRow.lcl) }}–{{ fmt(nmStateRow.ucl) }})</span>
          </div>
        </div>

        <div class="stat-cell">
          <div class="stat-label">Highest Reliable County</div>
          <div class="stat-main">
            <span class="stat-val" :class="indicator.higher_is_better ? 'good' : 'danger'">
              {{ highestReliable ? fmt(highestReliable.value) : '—' }}
            </span>
            <span class="stat-meta">{{ highestReliable ? highestReliable.name : 'N/A' }}</span>
          </div>
        </div>

        <div class="stat-cell">
          <div class="stat-label">Lowest Reliable County</div>
          <div class="stat-main">
            <span class="stat-val" :class="indicator.higher_is_better ? 'danger' : 'good'">
              {{ lowestReliable ? fmt(lowestReliable.value) : '—' }}
            </span>
            <span class="stat-meta">{{ lowestReliable ? lowestReliable.name : 'N/A' }}</span>
          </div>
        </div>

        <div class="stat-cell">
          <div class="stat-label">
            Reliability
            <InfoTip
              label="Unstable (# / RSE ≥ 30%)"
              text="NMDOH & NCHS flag rates as Unstable (#) when Relative Standard Error is ≥30% or counts are very small (<20). Pool counties or years before drawing conclusions."
            />
          </div>
          <div class="stat-main">
            <span class="stat-val" :class="unstableCount > 0 ? 'warn' : ''">
              {{ validCounties.length - unstableCount }}/{{ validCounties.length }}
            </span>
            <span class="stat-meta">reliable · {{ unstableCount }} #</span>
          </div>
        </div>
      </div>

      <!-- Above-the-Fold Selected County Executive Strip -->
      <div
        v-if="selectedCounty"
        class="banner"
        :class="selectedCountyBannerTone"
        style="margin-bottom:13px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;"
      >
        <div style="min-width:0;flex:1;">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
            <strong style="font-size:14px;color:var(--ink-primary);">{{ selectedCounty.name }} County</strong>
            <span class="badge">{{ selectedCounty.region }}</span>
            <span v-if="selectedCounty.is_frontier" class="badge badge-accent">Frontier</span>
            <span v-if="selectedCounty.reliability.status === 'unstable'" class="badge badge-warn">⚠ Unstable (#)</span>
            <span v-if="selectedRank" class="badge">Rank #{{ selectedRank }} of {{ validCounties.length }}</span>
          </div>
          <div v-if="selectedCounty.value != null" style="font-size:12.5px;margin-top:3px;">
            <strong>{{ fmt(selectedCounty.value) }} {{ unitLabel }}</strong>
            <span v-if="selectedCounty.lcl != null"> (95% CI: {{ fmt(selectedCounty.lcl) }}–{{ fmt(selectedCounty.ucl) }})</span>
            <span v-if="selectedCounty.numerator != null">
              · {{ Math.round(selectedCounty.numerator).toLocaleString() }} events / {{ Math.round(selectedCounty.denominator).toLocaleString() }} pop.
            </span>
            <span v-if="selectedVsState"> — {{ selectedVsState.verdict }}</span>
          </div>
          <div v-else style="font-size:12.5px;margin-top:3px;">
            Value suppressed or unavailable in official NM-IBIS for this period.
          </div>
        </div>
        <div style="display:flex;gap:6px;flex-shrink:0;">
          <button class="btn btn-primary btn-sm" @click="$emit('compareCounty', selectedCounty.fips)">
            Compare A vs. B →
          </button>
        </div>
      </div>

      <!-- Side-by-Side Map + High-Contrast Dot-and-Whisker Ranked Plot -->
      <div class="split-2">
        <!-- Left: 33-County Choropleth with SVG Halos, Los Alamos Callout & Rich Hover Popover -->
        <div class="map-stage">
          <!-- Floating Rich Hover Popover (smooth fade, zero layout shift) -->
          <Transition name="pop-fade">
            <div v-if="hoveredCounty" class="map-popover">
              <div style="font-weight:700;font-size:13px;margin-bottom:2px;">{{ hoveredCounty.name }} County</div>
              <div v-if="hoveredCounty.value != null">
                <strong style="color:#7dd3fc;">{{ fmt(hoveredCounty.value) }}</strong> {{ shortUnit }}
                <span v-if="hoveredCounty.lcl != null" style="color:#cbd5e1;">
                  ({{ fmt(hoveredCounty.lcl) }}–{{ fmt(hoveredCounty.ucl) }})
                </span>
              </div>
              <div v-else style="color:#cbd5e1;">Suppressed / No Data</div>
              <div style="font-size:11px;color:#94a3b8;margin-top:2px;">
                {{ hoveredCounty.region }}
                <span v-if="hoveredCounty.reliability.status === 'unstable'" style="color:#fbbf24;"> · ⚠ Unstable (#)</span>
              </div>
            </div>
          </Transition>

          <svg
            v-if="geo?.counties?.length && mapViewBox"
            :viewBox="mapViewBox"
            data-testid="nm-choropleth-svg"
            style="width:100%;height:auto;max-height:540px;display:block;"
            role="img"
            :aria-label="`New Mexico 33-county choropleth map of ${indicator.title}`"
            @mouseleave="hoveredFips = null"
          >
            <defs>
              <pattern id="unstableHatch" width="8" height="8" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">
                <line x1="0" y1="0" x2="0" y2="8" stroke="rgba(180,83,9,0.48)" stroke-width="2" />
              </pattern>
            </defs>

            <g
              v-for="c in geo.counties"
              :key="c.fips"
              :data-fips="c.fips"
              role="button"
              tabindex="0"
              :aria-label="countyTooltip(c.fips)"
              @click="selectCounty(c.fips)"
              @keydown.enter.prevent="selectCounty(c.fips)"
              @keydown.space.prevent="selectCounty(c.fips)"
              @mouseenter="hoveredFips = c.fips"
              style="cursor:pointer;"
            >
              <title>{{ countyTooltip(c.fips) }}</title>
              <path
                :d="c.path"
                :fill="countyFill(c.fips)"
                :stroke="
                  selectedFips === c.fips
                    ? effectiveDark ? '#38bdf8' : '#0f172a'
                    : hoveredFips === c.fips
                      ? effectiveDark ? '#cbd5e1' : '#1e293b'
                      : effectiveDark ? '#0f172a' : '#ffffff'
                "
                :stroke-width="selectedFips === c.fips ? 3.2 : hoveredFips === c.fips ? 2.2 : 1.2"
                stroke-linejoin="round"
              />
              <path
                v-if="rowByFips[c.fips]?.reliability.status === 'unstable'"
                :d="c.path"
                fill="url(#unstableHatch)"
                pointer-events="none"
              />
              <!-- Hide inline text on tiny Los Alamos (35028) — rendered cleanly as callout below -->
              <text
                v-if="showValuesOnMap && c.fips !== '35028' && shortMapValue(c.fips)"
                :x="c.cx"
                :y="c.cy"
                text-anchor="middle"
                dominant-baseline="central"
                class="map-label-halo"
                :fill="labelTextColor(c.fips)"
                :stroke="labelHaloColor(c.fips)"
                font-size="11.5"
                font-weight="700"
                pointer-events="none"
              >
                {{ shortMapValue(c.fips) }}
              </text>
            </g>

            <!-- Dedicated Callout for Tiny Los Alamos County (FIPS 35028) -->
            <g
              v-if="losAlamosCounty && showValuesOnMap"
              @click="selectCounty('35028')"
              @mouseenter="hoveredFips = '35028'"
              style="cursor:pointer;"
            >
              <line
                :x1="losAlamosCounty.cx"
                :y1="losAlamosCounty.cy"
                x2="148"
                y2="96"
                :stroke="effectiveDark ? '#94a3b8' : '#334155'"
                stroke-width="1.3"
                stroke-dasharray="3 2"
              />
              <rect
                x="14"
                y="76"
                width="134"
                height="34"
                rx="6"
                :fill="
                  selectedFips === '35028'
                    ? effectiveDark ? '#1e3a5f' : '#eff6ff'
                    : effectiveDark ? '#1e293b' : '#ffffff'
                "
                :stroke="
                  selectedFips === '35028'
                    ? effectiveDark ? '#60a5fa' : '#1d4ed8'
                    : effectiveDark ? '#475569' : '#cbd5e1'
                "
                stroke-width="1.4"
              />
              <text x="22" y="90" font-size="9.5" font-weight="600" :fill="effectiveDark ? '#94a3b8' : '#64748b'">Los Alamos</text>
              <text x="22" y="103" font-size="11.5" font-weight="800" :fill="effectiveDark ? '#f1f5f9' : '#0f172a'">
                {{ shortMapValue('35028') || 'NA' }} {{ shortUnit }}
              </text>
            </g>
          </svg>

          <!-- Numeric Color Scale + Unstable Symbol Legend -->
          <div class="legend-bar">
            <strong style="font-size:11px;text-transform:uppercase;color:var(--ink-muted);">Scale ({{ shortUnit }}):</strong>
            <span v-for="(bin, i) in colorBins" :key="i" class="legend-swatch">
              <span class="swatch-box" :style="{ background: bin.color }"></span>
              <span>{{ bin.label }}</span>
            </span>
            <span class="legend-swatch">
              <span class="swatch-box" style="background:var(--map-empty);"></span>
              <span>Suppressed</span>
            </span>
            <span class="legend-swatch">
              <span
                class="swatch-box"
                style="background:repeating-linear-gradient(45deg,#fef3c7,#fef3c7 3px,#d97706 3px,#d97706 4.5px);"
              ></span>
              <span>Unstable (#)</span>
            </span>
          </div>
        </div>

        <!-- Right: High-Contrast Dot-and-Capped-Whisker Ranked Chart -->
        <div
          class="ranked-scroll-box"
          style="border:1px solid var(--border-subtle);border-radius:10px;padding:11px;max-height:610px;overflow-y:auto;background:var(--bg-surface);"
        >
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:9px;gap:6px;flex-wrap:wrap;">
            <strong style="font-size:13px;">County Rankings &amp; 95% Confidence Intervals</strong>
            <span style="font-size:11px;color:var(--ink-muted);">Dashed line = NM ({{ fmt(stateBenchmark) }} {{ shortUnit }})</span>
          </div>

          <div style="display:flex;flex-direction:column;gap:4px;">
            <div
              v-for="(row, idx) in filteredRanked"
              :key="row.fips"
              role="button"
              tabindex="0"
              @click="selectCounty(row.fips)"
              @keydown.enter.prevent="selectCounty(row.fips)"
              @keydown.space.prevent="selectCounty(row.fips)"
              @mouseenter="hoveredFips = row.fips"
              @mouseleave="hoveredFips = null"
              :title="countyTooltip(row.fips)"
              :style="{
                display: 'grid',
                gridTemplateColumns: '122px minmax(0, 1fr) 82px',
                alignItems: 'center',
                gap: '8px',
                padding: '4.5px 6px',
                borderRadius: '6px',
                cursor: 'pointer',
                background: selectedFips === row.fips ? 'var(--accent-soft)' : 'transparent',
              }"
            >
              <div style="font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">
                <span style="color:var(--ink-subtle);font-weight:500;margin-right:3px;">{{ idx + 1 }}.</span>{{ row.name }}
                <span v-if="row.reliability.status === 'unstable'" style="color:var(--warn);" title="Unstable (#)">#</span>
              </div>

              <!-- High-Contrast Dot + Capped 95% CI Whisker Track -->
              <div style="position:relative;height:18px;background:var(--bg-track);border-radius:4px;">
                <!-- State benchmark dashed line -->
                <div
                  v-if="stateBenchmark != null && maxBarVal > 0"
                  :style="{
                    position: 'absolute',
                    left: `${Math.min(100, (stateBenchmark / maxBarVal) * 100)}%`,
                    top: '-2px',
                    bottom: '-2px',
                    borderLeft: '1.5px dashed var(--ink-muted)',
                    zIndex: 1,
                  }"
                ></div>
                <!-- Soft tint bar -->
                <div
                  v-if="row.value != null && maxBarVal > 0"
                  class="whisker-anim"
                  :style="{
                    position: 'absolute',
                    left: 0,
                    top: '4px',
                    bottom: '4px',
                    width: `${Math.min(100, (row.value / maxBarVal) * 100)}%`,
                    background: row.reliability.status === 'unstable' ? 'rgba(245,158,11,0.28)' : 'rgba(59,130,246,0.26)',
                    borderRadius: '3px',
                  }"
                ></div>
                <!-- Capped 95% CI Whisker -->
                <div
                  v-if="row.lcl != null && row.ucl != null && maxBarVal > 0"
                  class="whisker-anim"
                  :style="{
                    position: 'absolute',
                    left: `${Math.max(0, (row.lcl / maxBarVal) * 100)}%`,
                    width: `${Math.max(0.8, ((Math.min(maxBarVal, row.ucl) - Math.max(0, row.lcl)) / maxBarVal) * 100)}%`,
                    top: '8px',
                    height: '2px',
                    background: row.reliability.status === 'unstable' ? 'var(--warn)' : 'var(--ink-primary)',
                    zIndex: 2,
                  }"
                >
                  <span style="position:absolute;left:0;top:-3px;width:1.5px;height:8px;background:inherit;"></span>
                  <span style="position:absolute;right:0;top:-3px;width:1.5px;height:8px;background:inherit;"></span>
                </div>
                <!-- Crisp Point Estimate Dot -->
                <div
                  v-if="row.value != null && maxBarVal > 0"
                  class="whisker-anim"
                  :style="{
                    position: 'absolute',
                    left: `calc(${Math.min(100, (row.value / maxBarVal) * 100)}% - 4.5px)`,
                    top: '4.5px',
                    width: '9px',
                    height: '9px',
                    borderRadius: '999px',
                    background: row.reliability.status === 'unstable' ? 'var(--warn)' : 'var(--accent)',
                    border: '1.5px solid var(--bg-surface)',
                    zIndex: 3,
                  }"
                ></div>
              </div>

              <div class="num" style="font-weight:700;font-size:11.5px;">
                {{ row.value != null ? fmt(row.value) : 'NA' }}
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import InfoTip from '../components/InfoTip.vue';
import { checkReliability, compareRates } from '../stats/biostats.js';
import { rowsToCsv, triggerDownload } from '../utils/ibisVerify.js';
import { effectiveDark } from '../utils/theme.js';

const props = defineProps({
  indicator: { type: Object, required: true },
  geo: { type: Object, default: null },
  initialFips: { type: String, default: '35001' },
});
const emit = defineEmits(['verify', 'compareCounty', 'selectCounty', 'toast']);

const countyViews = computed(() => (props.indicator?.views || []).filter((v) => v.dimension === 'county'));
const selectedViewName = ref('');
const selectedPeriod = ref('');
const selectedSeries = ref('');
const rankFilter = ref('all');
const showValuesOnMap = ref(true);
const selectedFips = ref(props.initialFips || '35001');
const hoveredFips = ref(null);

watch(
  () => props.initialFips,
  (val) => {
    if (val) selectedFips.value = val;
  }
);

function selectCounty(fips) {
  selectedFips.value = fips;
  emit('selectCounty', fips);
}

const mapViewBox = computed(() => {
  const vb = props.geo?.viewbox;
  if (!vb) return '0 0 620 700';
  if (Array.isArray(vb) && vb.length >= 2) return `0 0 ${vb[0]} ${vb[1]}`;
  if (typeof vb === 'object' && Number.isFinite(vb.width) && Number.isFinite(vb.height)) {
    return `0 0 ${vb.width} ${vb.height}`;
  }
  return '0 0 620 700';
});

watch(
  () => props.indicator?.name,
  () => {
    selectedViewName.value = countyViews.value[0]?.view_name || '';
  },
  { immediate: true }
);

const activeView = computed(
  () => countyViews.value.find((v) => v.view_name === selectedViewName.value) || countyViews.value[0] || null
);

const periods = computed(() => {
  const set = new Set((activeView.value?.rows || []).map((r) => r.constant_title).filter(Boolean));
  return [...set].sort();
});

const seriesList = computed(() => {
  const set = new Set((activeView.value?.rows || []).map((r) => r.series_title).filter(Boolean));
  return [...set].sort();
});

watch(
  activeView,
  () => {
    selectedPeriod.value = periods.value.slice(-1)[0] || '';
    selectedSeries.value = seriesList.value[0] || '';
  },
  { immediate: true }
);

const filteredViewRows = computed(() => {
  const rows = activeView.value?.rows || [];
  return rows.filter(
    (r) =>
      (!selectedPeriod.value || r.constant_title === selectedPeriod.value) &&
      (!selectedSeries.value || r.series_title === selectedSeries.value)
  );
});

const nmStateRow = computed(() =>
  filteredViewRows.value.find(
    (r) => !r.fips && /new mexico|state|total/i.test(`${r.category_title} ${r.category_code}`)
  )
);

const countyRows = computed(() => {
  const byFips = {};
  for (const r of filteredViewRows.value) {
    if (r.fips) byFips[r.fips] = r;
  }
  return (props.geo?.counties || []).map((g) => {
    const r = byFips[g.fips];
    const rel = checkReliability(r);
    return {
      ...g,
      value: r?.value ?? null,
      lcl: r?.lcl ?? null,
      ucl: r?.ucl ?? null,
      numerator: r?.numerator ?? null,
      denominator: r?.denominator ?? null,
      attr: r?.attr || '',
      note: r?.note || '',
      reliability: rel,
    };
  });
});

const rowByFips = computed(() => {
  const m = {};
  for (const c of countyRows.value) m[c.fips] = c;
  return m;
});

const losAlamosCounty = computed(() => (props.geo?.counties || []).find((c) => c.fips === '35028') || null);
const validCounties = computed(() => countyRows.value.filter((c) => c.value != null));
const reliableCounties = computed(() => validCounties.value.filter((c) => c.reliability.status !== 'unstable'));
const unstableCount = computed(() => validCounties.value.length - reliableCounties.value.length);

const sortedValues = computed(() => validCounties.value.map((c) => c.value).sort((a, b) => a - b));
const medianCountyRate = computed(() => {
  const arr = sortedValues.value;
  if (!arr.length) return null;
  const mid = Math.floor(arr.length / 2);
  return arr.length % 2 ? arr[mid] : (arr[mid - 1] + arr[mid]) / 2;
});
const stateBenchmark = computed(() => nmStateRow.value?.value ?? medianCountyRate.value);

// Reliable-only headline extremes (fallback to valid if all unstable)
const headlinePool = computed(() => (reliableCounties.value.length ? reliableCounties.value : validCounties.value));
const highestReliable = computed(() => [...headlinePool.value].sort((a, b) => b.value - a.value)[0] || null);
const lowestReliable = computed(() => [...headlinePool.value].sort((a, b) => a.value - b.value)[0] || null);

const PALETTE = ['#eff6ff', '#bfdbfe', '#60a5fa', '#2563eb', '#1e3a8a'];

const colorBins = computed(() => {
  const vals = sortedValues.value;
  if (!vals.length) return [];
  const q = (p) => vals[Math.min(vals.length - 1, Math.floor(p * vals.length))];
  const breaks = [vals[0], q(0.2), q(0.4), q(0.6), q(0.8), vals[vals.length - 1]];
  return PALETTE.map((color, i) => ({
    color,
    min: breaks[i],
    max: breaks[i + 1],
    label: `${fmt(breaks[i])}–${fmt(breaks[i + 1])}`,
  }));
});

function countyFill(fips) {
  const row = rowByFips.value[fips];
  if (!row || row.value == null || !colorBins.value.length) return effectiveDark.value ? '#334155' : '#e2e8f0';
  for (let i = 0; i < colorBins.value.length; i++) {
    if (row.value <= colorBins.value[i].max || i === colorBins.value.length - 1) {
      return colorBins.value[i].color;
    }
  }
  return PALETTE[2];
}

function labelTextColor(fips) {
  const fill = countyFill(fips);
  return fill === '#2563eb' || fill === '#1e3a8a' ? '#ffffff' : '#0f172a';
}

function labelHaloColor(fips) {
  const fill = countyFill(fips);
  return fill === '#2563eb' || fill === '#1e3a8a' ? 'rgba(15,23,42,0.72)' : 'rgba(255,255,255,0.88)';
}

function shortMapValue(fips) {
  const r = rowByFips.value[fips];
  if (!r || r.value == null) return '';
  const num = r.value >= 100 ? Math.round(r.value) : r.value.toFixed(1);
  return r.reliability.status === 'unstable' ? `${num}#` : String(num);
}

const filteredRanked = computed(() => {
  let list = [...countyRows.value];
  if (rankFilter.value === 'frontier') list = list.filter((c) => c.is_frontier);
  if (rankFilter.value === 'metro') list = list.filter((c) => c.is_metro);
  if (rankFilter.value === 'reliable') list = list.filter((c) => c.reliability.status !== 'unstable' && c.value != null);
  return list.sort((a, b) => (b.value ?? -1) - (a.value ?? -1));
});

const maxBarVal = computed(() => {
  let max = stateBenchmark.value || 0;
  for (const r of filteredRanked.value) {
    if (r.value != null && r.value > max) max = r.value;
    if (r.ucl != null && r.ucl < (r.value || 0) * 2.5 && r.ucl > max) max = r.ucl;
  }
  return max * 1.08 || 1;
});

const selectedCounty = computed(() => rowByFips.value[selectedFips.value] || null);
const hoveredCounty = computed(() => (hoveredFips.value ? rowByFips.value[hoveredFips.value] : null));

const selectedRank = computed(() => {
  if (!selectedCounty.value || selectedCounty.value.value == null) return null;
  const sorted = [...validCounties.value].sort((a, b) => b.value - a.value);
  return sorted.findIndex((c) => c.fips === selectedFips.value) + 1;
});

const unitLabel = computed(() => props.indicator.unit_label || props.indicator.measure_title || `per ${(props.indicator.rate_base || 100000).toLocaleString()}`);
const shortUnit = computed(() => {
  if (props.indicator.short_unit) return props.indicator.short_unit;
  const rb = props.indicator.rate_base || 100000;
  if (rb === 100) return '%';
  if (rb === 1000) return 'per 1k';
  if (rb === 10000) return 'per 10k';
  if (rb === 1) return '';
  return 'per 100k';
});

const selectedVsState = computed(() => {
  if (!selectedCounty.value || selectedCounty.value.value == null || stateBenchmark.value == null) return null;
  const ref = nmStateRow.value
    ? {
        label: 'New Mexico State',
        value: nmStateRow.value.value,
        lcl: nmStateRow.value.lcl,
        ucl: nmStateRow.value.ucl,
        numerator: nmStateRow.value.numerator,
        denominator: nmStateRow.value.denominator,
      }
    : { label: 'NM County Median', value: stateBenchmark.value };
  return compareRates(
    { ...selectedCounty.value, label: `${selectedCounty.value.name} County` },
    ref,
    props.indicator.rate_base || 100000,
    unitLabel.value
  );
});

const selectedCountyBannerTone = computed(() => {
  if (!selectedVsState.value?.significant) return 'banner-info';
  const higher = selectedVsState.value.rd > 0;
  const isWorse = props.indicator.higher_is_better ? !higher : higher;
  return isWorse ? 'banner-warn' : 'banner-good';
});

function countyTooltip(fips) {
  const r = rowByFips.value[fips];
  if (!r) return '';
  if (r.value == null) return `${r.name} County: Suppressed / No Data`;
  const ci = r.lcl != null && r.ucl != null ? ` (95% CI: ${fmt(r.lcl)}–${fmt(r.ucl)})` : '';
  const flag = r.reliability.status === 'unstable' ? ' [Unstable #]' : '';
  return `${r.name} County: ${fmt(r.value)} ${unitLabel.value}${ci}${flag}`;
}

function exportRawCsv() {
  if (!activeView.value) return;
  const csv = rowsToCsv(filteredViewRows.value, props.indicator, activeView.value);
  const suffix = selectedPeriod.value ? `_${selectedPeriod.value.replace(/[^a-z0-9-]+/gi, '')}` : '';
  triggerDownload(`${activeView.value.view_name}${suffix}.csv`, csv);
  emit('toast', `Exported ${filteredViewRows.value.length} raw NM-IBIS rows to CSV.`);
}

function fmt(v) {
  if (v == null || !Number.isFinite(v)) return '—';
  return Math.abs(v) >= 1000 ? Math.round(v).toLocaleString() : v.toFixed(1);
}
</script>
