<template>
  <div class="card">
    <div class="card-header">
      <div>
        <h2 class="card-title">Compare A vs. B &amp; Custom Regional Coalition</h2>
        <p class="card-subtitle">
          {{ indicator.title }} · {{ unitLabel }}
          <span v-if="latestPeriod"> · {{ latestPeriod }}</span>
        </p>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button
          v-if="comparison"
          class="btn btn-sm"
          data-testid="export-compare-csv"
          @click="exportCompareCsv"
        >
          Export Raw CSV
        </button>
        <button class="btn btn-verify btn-sm" @click="$emit('verify', countyView)">
          Verify on NM-IBIS ↗
        </button>
      </div>
    </div>

    <div v-if="!countyView" class="banner banner-warn">
      This indicator does not yet have a harvested county view. Pick an indicator with the <strong>County</strong> badge in the catalog.
    </div>

    <template v-else>
      <!-- Mode Toggle -->
      <div class="control-row">
        <button class="btn btn-sm" :class="mode === 'single' ? 'btn-primary' : ''" @click="mode = 'single'">
          Single County vs. Benchmark
        </button>
        <button class="btn btn-sm" :class="mode === 'coalition' ? 'btn-primary' : ''" @click="mode = 'coalition'">
          Custom Regional Coalition Pooling
        </button>
        <InfoTip
          label="Exact Coalition Pooling (Byar 95% CI)"
          text="Combines exact event counts (numerators) and populations (denominators) across multiple rural/frontier counties to create a statistically stable regional rate."
        />
      </div>

      <!-- Single County Mode -->
      <div v-if="mode === 'single'" class="control-row">
        <div class="field-group">
          <label for="cmp-a-select">Group A (Focus County)</label>
          <select id="cmp-a-select" v-model="countyAFips">
            <option v-for="c in countiesWithData" :key="c.fips" :value="c.fips">
              {{ c.name }} County ({{ fmt(c.value) }}{{ c.attr ? ' #' : '' }})
            </option>
          </select>
        </div>

        <div class="field-group">
          <label for="cmp-b-select">Group B (Benchmark)</label>
          <select id="cmp-b-select" v-model="benchmarkKey">
            <option v-if="nmStateRow" value="STATE">New Mexico State ({{ fmt(nmStateRow.value) }})</option>
            <option v-for="c in countiesWithData" :key="c.fips" :value="c.fips">
              {{ c.name }} County ({{ fmt(c.value) }}{{ c.attr ? ' #' : '' }})
            </option>
          </select>
        </div>
      </div>

      <!-- Coalition Builder Mode -->
      <div v-else style="margin-bottom:14px;">
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px;align-items:center;">
          <span style="font-size:11px;font-weight:700;color:var(--ink-muted);text-transform:uppercase;">Regional Presets:</span>
          <button class="pill" @click="applyPreset('frontier')">All Frontier Counties</button>
          <button class="pill" @click="applyPreset('nw')">Northwest / Four Corners</button>
          <button class="pill" @click="applyPreset('ne')">Northeast Frontier</button>
          <button class="pill" @click="applyPreset('se')">Southeast / Permian</button>
          <button class="pill" @click="applyPreset('sw')">Southwest Border</button>
          <button class="pill" @click="selectedCoalition = []">Clear</button>
        </div>

        <div class="county-chips">
          <button
            v-for="c in countiesWithData"
            :key="c.fips"
            class="county-chip"
            :class="selectedCoalition.includes(c.fips) ? 'active' : ''"
            @click="toggleCoalition(c.fips)"
          >
            {{ c.name }} ({{ fmt(c.value) }})
          </button>
        </div>

        <div class="control-row" style="margin-top:10px;">
          <div class="field-group">
            <label for="cmp-coal-bench">Compare Coalition Against</label>
            <select id="cmp-coal-bench" v-model="benchmarkKey">
              <option v-if="nmStateRow" value="STATE">New Mexico State ({{ fmt(nmStateRow.value) }})</option>
              <option v-for="c in countiesWithData" :key="c.fips" :value="c.fips">
                {{ c.name }} County ({{ fmt(c.value) }})
              </option>
            </select>
          </div>
          <div style="font-size:12px;color:var(--ink-secondary);margin-bottom:4px;">
            <strong>{{ selectedCoalition.length }}</strong> counties pooled via exact Σ numerator ÷ Σ denominator.
          </div>
        </div>

        <div v-if="pooledResult && !pooledResult.ok" class="banner banner-warn">
          {{ pooledResult.reason }}
        </div>
        <div v-else-if="pooledResult?.ageAdjustedNotice" class="banner banner-info" style="margin-bottom:10px;">
          <strong>Methodology Note:</strong> {{ pooledResult.ageAdjustedNotice }}
        </div>
      </div>

      <!-- Statistical Comparison Results -->
      <template v-if="comparison">
        <div
          class="banner"
          :class="verdictBannerClass"
          style="margin-bottom:12px;font-weight:600;font-size:13.5px;"
        >
          {{ verdictIcon }} {{ comparison.verdict }}
        </div>

        <!-- Visual Side-by-Side 95% CI Comparison Bar -->
        <div
          style="border:1px solid var(--border-subtle);border-radius:10px;padding:12px 14px;background:var(--bg-map);margin-bottom:14px;"
        >
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;gap:8px;flex-wrap:wrap;">
            <strong style="font-size:12.5px;">Visual Rate &amp; 95% Confidence Interval Comparison ({{ unitLabel }})</strong>
            <span class="badge" :class="comparison.cisOverlap === false ? 'badge-accent' : ''">
              {{ comparison.cisOverlap === false ? '95% CIs do not overlap' : comparison.cisOverlap === true ? '95% CIs overlap' : 'Point comparison' }}
            </span>
          </div>
          <div style="display:flex;flex-direction:column;gap:9px;">
            <div v-for="item in visualPair" :key="item.key" class="forest-row">
              <div style="font-size:12.5px;font-weight:700;color:var(--ink-primary);">{{ item.label }}</div>
              <div style="position:relative;height:22px;background:var(--bg-track);border-radius:5px;">
                <div
                  class="whisker-anim"
                  :style="{
                    position: 'absolute',
                    left: 0,
                    top: '4px',
                    bottom: '4px',
                    width: `${Math.min(100, (item.value / visualMax) * 100)}%`,
                    background: item.tint,
                    borderRadius: '4px',
                  }"
                ></div>
                <div
                  v-if="item.lcl != null && item.ucl != null"
                  class="whisker-anim"
                  :style="{
                    position: 'absolute',
                    left: `${Math.max(0, (item.lcl / visualMax) * 100)}%`,
                    width: `${Math.max(0.8, ((Math.min(visualMax, item.ucl) - Math.max(0, item.lcl)) / visualMax) * 100)}%`,
                    top: '10px',
                    height: '2.5px',
                    background: 'var(--ink-primary)',
                  }"
                >
                  <span style="position:absolute;left:0;top:-4px;width:2px;height:10px;background:var(--ink-primary);"></span>
                  <span style="position:absolute;right:0;top:-4px;width:2px;height:10px;background:var(--ink-primary);"></span>
                </div>
                <div
                  class="whisker-anim"
                  :style="{
                    position: 'absolute',
                    left: `calc(${Math.min(100, (item.value / visualMax) * 100)}% - 5.5px)`,
                    top: '5.5px',
                    width: '11px',
                    height: '11px',
                    borderRadius: '999px',
                    background: item.dot,
                    border: '2px solid var(--bg-surface)',
                  }"
                ></div>
              </div>
              <div class="num" style="font-size:12px;">
                <strong>{{ fmt(item.value) }}</strong>
                <span v-if="item.lcl != null" style="color:var(--ink-muted);"> ({{ fmt(item.lcl) }}–{{ fmt(item.ucl) }})</span>
              </div>
            </div>
          </div>
        </div>

        <!-- Compact Statistical Comparison Ledger (Zero KPI Cards) -->
        <div class="stat-strip">
          <div class="stat-cell">
            <div class="stat-label">
              Rate Ratio (A ÷ B)
              <InfoTip
                label="Rate Ratio (RR)"
                text="Relative multiplier comparing Group A to Group B. RR = 1.50× means Group A's rate is 50% higher than Group B. Statistically significant when 95% CI excludes 1.00 (p < 0.05)."
              />
            </div>
            <div class="stat-main">
              <span class="stat-val" :class="rrCardTone">{{ comparison.rr != null ? `${comparison.rr.toFixed(2)}×` : '—' }}</span>
              <span v-if="comparison.rrLcl != null" class="stat-meta">({{ comparison.rrLcl.toFixed(2) }}–{{ comparison.rrUcl.toFixed(2) }})</span>
              <span class="stat-meta">· {{ formatPValue(comparison.pMain) }}</span>
            </div>
          </div>

          <div class="stat-cell">
            <div class="stat-label">Rate Difference (A − B)</div>
            <div class="stat-main">
              <span class="stat-val">{{ comparison.rd >= 0 ? '+' : '' }}{{ fmt(comparison.rd) }}</span>
              <span class="stat-meta">{{ shortUnit }}</span>
              <span v-if="comparison.rdLcl != null" class="stat-meta">({{ fmt(comparison.rdLcl) }} to {{ fmt(comparison.rdUcl) }})</span>
            </div>
          </div>

          <div v-if="comparison.excessEvents != null" class="stat-cell">
            <div class="stat-label">
              Implied Excess Events
              <InfoTip
                label="Implied Excess Events"
                text="Estimated additional (or fewer) events in Group A over the reporting period compared to what would have occurred at Group B's rate."
              />
            </div>
            <div class="stat-main">
              <span class="stat-val">{{ comparison.excessEvents >= 0 ? '+' : '' }}{{ Math.round(comparison.excessEvents).toLocaleString() }}</span>
              <span class="stat-meta">vs. {{ comparison.b.label }}</span>
            </div>
          </div>
        </div>

        <!-- Grant-Ready Plain-English Narrative -->
        <div class="card" style="background:var(--bg-page);padding:13px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;gap:8px;flex-wrap:wrap;">
            <strong style="font-size:13px;">Grant-Ready / CHNA Plain-English Summary Paragraph</strong>
            <button class="btn btn-primary btn-sm" @click="copyNarrative">Copy Summary Paragraph</button>
          </div>
          <p data-testid="grant-summary-text" style="margin:0;font-size:13px;color:var(--ink-secondary);line-height:1.58;">
            {{ comparison.summaryParagraph }}
          </p>
        </div>
      </template>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import InfoTip from '../components/InfoTip.vue';
import { compareRates, formatPValue, poolCounties } from '../stats/biostats.js';
import { comparisonToCsv, triggerDownload } from '../utils/ibisVerify.js';

const props = defineProps({
  indicator: { type: Object, required: true },
  geo: { type: Object, default: null },
  initialCountyFips: { type: String, default: '35031' },
});
const emit = defineEmits(['verify', 'toast']);

const mode = ref('single');
const countyAFips = ref(props.initialCountyFips || '35031');
const benchmarkKey = ref('STATE');
const selectedCoalition = ref(['35031', '35045', '35006']);

watch(
  () => props.initialCountyFips,
  (val) => {
    if (val) {
      countyAFips.value = val;
      mode.value = 'single';
    }
  }
);

const countyView = computed(() => (props.indicator?.views || []).find((v) => v.dimension === 'county') || null);

const latestPeriod = computed(() => {
  const periods = [...new Set((countyView.value?.rows || []).map((r) => r.constant_title).filter(Boolean))].sort();
  return periods.slice(-1)[0] || '';
});

const latestRows = computed(() => {
  const rows = countyView.value?.rows || [];
  const p = latestPeriod.value;
  const sub = p ? rows.filter((r) => r.constant_title === p) : rows;
  const sList = [...new Set(sub.map((r) => r.series_title).filter(Boolean))].sort();
  return sList.length > 1 ? sub.filter((r) => r.series_title === sList[0]) : sub;
});

const geoByFips = computed(() => {
  const m = {};
  for (const g of props.geo?.counties || []) m[g.fips] = g;
  return m;
});

const countiesWithData = computed(() =>
  latestRows.value
    .filter((r) => r.fips && r.value != null)
    .map((r) => ({
      ...r,
      name: geoByFips.value[r.fips]?.name || r.category_title,
      region: geoByFips.value[r.fips]?.region || '',
      is_frontier: Boolean(geoByFips.value[r.fips]?.is_frontier),
    }))
    .sort((a, b) => a.name.localeCompare(b.name))
);

const nmStateRow = computed(() => {
  const row = latestRows.value.find(
    (r) => !r.fips && r.value != null && /new mexico|state|total/i.test(`${r.category_title} ${r.category_code}`)
  );
  if (row) return { ...row, label: 'New Mexico State' };
  const pool = poolCounties(countiesWithData.value, props.indicator.rate_base || 100000, false);
  if (pool.ok) return { ...pool, label: 'New Mexico (Pooled 33-County Crude)' };
  return null;
});

watch(
  countiesWithData,
  (list) => {
    if (list.length && !list.some((c) => c.fips === countyAFips.value)) {
      countyAFips.value = list[0].fips;
    }
    if (!nmStateRow.value && benchmarkKey.value === 'STATE' && list.length > 1) {
      benchmarkKey.value = list[0].fips;
    }
  },
  { immediate: true }
);

function toggleCoalition(fips) {
  if (selectedCoalition.value.includes(fips)) {
    selectedCoalition.value = selectedCoalition.value.filter((f) => f !== fips);
  } else {
    selectedCoalition.value = [...selectedCoalition.value, fips];
  }
}

function applyPreset(preset) {
  const list = countiesWithData.value;
  if (preset === 'frontier') selectedCoalition.value = list.filter((c) => c.is_frontier).map((c) => c.fips);
  else if (preset === 'nw') selectedCoalition.value = list.filter((c) => /northwest/i.test(c.region)).map((c) => c.fips);
  else if (preset === 'ne') selectedCoalition.value = list.filter((c) => /northeast/i.test(c.region)).map((c) => c.fips);
  else if (preset === 'se') selectedCoalition.value = list.filter((c) => /southeast/i.test(c.region)).map((c) => c.fips);
  else if (preset === 'sw') selectedCoalition.value = list.filter((c) => /southwest/i.test(c.region)).map((c) => c.fips);
}

const isAgeAdj = computed(() => /age-adjust/i.test(props.indicator.data_notes || ''));

const pooledResult = computed(() => {
  if (mode.value !== 'coalition') return null;
  const rows = countiesWithData.value.filter((c) => selectedCoalition.value.includes(c.fips));
  return poolCounties(rows, props.indicator.rate_base || 100000, isAgeAdj.value);
});

const groupA = computed(() => {
  if (mode.value === 'coalition') {
    return pooledResult.value?.ok ? pooledResult.value : null;
  }
  const c = countiesWithData.value.find((x) => x.fips === countyAFips.value);
  return c ? { ...c, label: `${c.name} County` } : null;
});

const groupB = computed(() => {
  if (benchmarkKey.value === 'STATE') return nmStateRow.value;
  const c = countiesWithData.value.find((x) => x.fips === benchmarkKey.value);
  return c ? { ...c, label: `${c.name} County` } : null;
});

const unitLabel = computed(() => props.indicator.unit_label || props.indicator.measure_title || `per ${(props.indicator.rate_base || 100000).toLocaleString()}`);
const shortUnit = computed(() => props.indicator.short_unit || '');

const comparison = computed(() => {
  if (!groupA.value || !groupB.value) return null;
  return compareRates(groupA.value, groupB.value, props.indicator.rate_base || 100000, unitLabel.value);
});

const isGroupAWorse = computed(() => {
  if (!comparison.value) return false;
  return props.indicator.higher_is_better ? comparison.value.rd < 0 : comparison.value.rd > 0;
});

const verdictBannerClass = computed(() => {
  if (!comparison.value?.significant) return 'banner-info';
  return isGroupAWorse.value ? 'banner-warn' : 'banner-good';
});

const verdictIcon = computed(() => {
  if (!comparison.value?.significant) return '≈';
  return comparison.value.rd > 0 ? '↑' : '↓';
});

const rrCardTone = computed(() => {
  if (!comparison.value?.significant) return '';
  return isGroupAWorse.value ? 'danger' : 'good';
});

const visualPair = computed(() => {
  if (!comparison.value) return [];
  return [
    { key: 'a', ...comparison.value.a, tint: 'rgba(59,130,246,0.24)', dot: 'var(--accent)' },
    { key: 'b', ...comparison.value.b, tint: 'rgba(20,184,166,0.24)', dot: 'var(--verify)' },
  ];
});

const visualMax = computed(() => {
  if (!comparison.value) return 100;
  const vals = [
    comparison.value.a.value,
    comparison.value.a.ucl || 0,
    comparison.value.b.value,
    comparison.value.b.ucl || 0,
  ];
  return Math.max(...vals, 1) * 1.12;
});

function fmt(v) {
  return v != null && Number.isFinite(v) ? v.toFixed(1) : '—';
}

function exportCompareCsv() {
  if (!comparison.value) return;
  const members =
    mode.value === 'coalition'
      ? countiesWithData.value.filter((c) => selectedCoalition.value.includes(c.fips))
      : [];
  const csv = comparisonToCsv(comparison.value, props.indicator, countyView.value, members);
  triggerDownload(`${props.indicator.name}_comparison.csv`, csv);
  emit('toast', 'Exported comparison & statistical test results to CSV.');
}

async function copyNarrative() {
  if (!comparison.value) return;
  try {
    await navigator.clipboard.writeText(comparison.value.summaryParagraph);
    emit('toast', 'Copied grant-ready summary paragraph to clipboard.');
  } catch {
    emit('toast', 'Copy failed — please select and copy the summary text.');
  }
}
</script>
