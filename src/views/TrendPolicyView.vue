<template>
  <div class="card">
    <div class="card-header">
      <div>
        <h2 class="card-title">Trend &amp; Policy Impact Check</h2>
        <p class="card-subtitle">
          {{ indicator.title }} · {{ unitLabel }}
          <span v-if="activeYearView?.view_label"> · {{ activeYearView.view_label }}</span>
        </p>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button
          v-if="primaryPoints.length"
          class="btn btn-sm"
          data-testid="export-trend-csv"
          @click="exportTrendCsv"
        >
          Export Raw CSV
        </button>
        <button class="btn btn-verify btn-sm" @click="$emit('verify', activeYearView)">
          Verify on NM-IBIS ↗
        </button>
      </div>
    </div>

    <div v-if="!yearViews.length" class="banner banner-warn">
      No multi-year trend view has been harvested yet for <strong>{{ indicator.title }}</strong>.
      Select an indicator with the <strong>Trend</strong> badge in the catalog.
    </div>

    <template v-else>
      <div class="control-row">
        <div v-if="yearViews.length > 1" class="field-group">
          <label for="trend-view-select">Trend View</label>
          <select id="trend-view-select" v-model="selectedViewName">
            <option v-for="v in yearViews" :key="v.view_name" :value="v.view_name">
              {{ v.view_label || v.view_name }}
            </option>
          </select>
        </div>

        <div v-if="seriesNames.length > 1" class="field-group">
          <label for="trend-series-select">Primary Series (for APC)</label>
          <select id="trend-series-select" v-model="selectedSeries">
            <option v-for="s in seriesNames" :key="s" :value="s">{{ s }}</option>
          </select>
        </div>

        <div class="field-group">
          <label for="trend-start-yr">Start Year</label>
          <select id="trend-start-yr" v-model.number="startYear">
            <option v-for="y in availableYears" :key="y" :value="y">{{ y }}</option>
          </select>
        </div>

        <div class="field-group">
          <label for="trend-end-yr">End Year</label>
          <select id="trend-end-yr" v-model.number="endYear">
            <option v-for="y in availableYears" :key="y" :value="y">{{ y }}</option>
          </select>
        </div>

        <div class="field-group">
          <label for="trend-policy-yr">Policy / Event Marker</label>
          <select id="trend-policy-yr" v-model="policyYearStr">
            <option value="">None</option>
            <option v-for="y in availableYears.slice(1, -1)" :key="y" :value="String(y)">{{ y }}</option>
          </select>
        </div>

        <label style="display:inline-flex;align-items:center;gap:6px;margin-bottom:4px;cursor:pointer;font-size:12.5px;font-weight:600;">
          <input type="checkbox" v-model="showCiBand" />
          Show 95% CI band
        </label>
      </div>

      <!-- Polarity-Aware Trend Verdict -->
      <div
        v-if="trend?.ok"
        class="banner"
        :class="trendBannerClass"
        style="margin-bottom:12px;font-weight:600;"
      >
        {{ trend.direction === 'increasing' ? '↑' : trend.direction === 'decreasing' ? '↓' : '→' }} {{ trend.verdict }}
      </div>

      <!-- Line Chart Leads Immediately Above the Regression Ledger -->
      <div style="height:350px;position:relative;margin-bottom:12px;">
        <Line v-if="chartData" :data="chartData" :options="chartOptions" :plugins="[policyMarkerPlugin]" />
      </div>

      <!-- Compact Regression Ledger (Zero KPI Cards) -->
      <div v-if="trend?.ok" class="stat-strip">
        <div class="stat-cell">
          <div class="stat-label">
            Annual Percent Change (APC)
            <InfoTip
              label="Annual Percent Change (APC)"
              text="Average percentage change per year fitted via log-linear regression (CDC/NCI Joinpoint standard). Statistically significant when 95% CI excludes 0% (p < 0.05)."
            />
          </div>
          <div class="stat-main">
            <span class="stat-val accent">
              {{ trend.apcPct != null ? `${trend.apcPct >= 0 ? '+' : ''}${trend.apcPct.toFixed(1)}%/yr` : '—' }}
            </span>
            <span v-if="trend.apcLcl != null" class="stat-meta">({{ trend.apcLcl.toFixed(1) }}% to {{ trend.apcUcl.toFixed(1) }}%)</span>
            <span class="stat-meta">· {{ formatPValue(trend.pMain) }}</span>
          </div>
        </div>

        <div class="stat-cell">
          <div class="stat-label">Total Change ({{ trend.startYear }} → {{ trend.endYear }})</div>
          <div class="stat-main">
            <span class="stat-val">
              {{ trend.totalChangePct != null ? `${trend.totalChangePct >= 0 ? '+' : ''}${trend.totalChangePct.toFixed(1)}%` : '—' }}
            </span>
            <span class="stat-meta">{{ trend.startValue.toFixed(1) }} → {{ trend.endValue.toFixed(1) }} {{ shortUnit }}</span>
          </div>
        </div>

        <div class="stat-cell">
          <div class="stat-label">Linear Slope &amp; Fit</div>
          <div class="stat-main">
            <span class="stat-val">{{ trend.linearSlope >= 0 ? '+' : '' }}{{ trend.linearSlope.toFixed(2) }}/yr</span>
            <span class="stat-meta">R² = {{ (trend.r2Linear * 100).toFixed(0) }}% (n={{ trend.n }})</span>
          </div>
        </div>

        <div v-if="trend.policySplit" class="stat-cell">
          <div class="stat-label">Pre vs. Post {{ trend.policySplit.policyYear }}</div>
          <div class="stat-main">
            <span class="stat-val warn">{{ trend.policySplit.preMean.toFixed(1) }} → {{ trend.policySplit.postMean.toFixed(1) }}</span>
            <span class="stat-meta">({{ trend.policySplit.meanPctDiff >= 0 ? '+' : '' }}{{ trend.policySplit.meanPctDiff?.toFixed(1) }}%)</span>
          </div>
        </div>
      </div>

      <!-- Compact Annual Data Table -->
      <div class="data-table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Year</th>
              <th class="num">Rate ({{ shortUnit || unitLabel }})</th>
              <th class="num">95% CI</th>
              <th class="num">Events</th>
              <th class="num">Denominator</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="pt in primaryPoints" :key="pt.year">
              <td><strong>{{ pt.year }}</strong></td>
              <td class="num"><strong>{{ pt.value.toFixed(1) }}</strong></td>
              <td class="num">
                {{ pt.lcl != null ? `${pt.lcl.toFixed(1)}–${pt.ucl.toFixed(1)}` : '—' }}
              </td>
              <td class="num">{{ pt.numerator != null ? Math.round(pt.numerator).toLocaleString() : '—' }}</td>
              <td class="num">{{ pt.denominator != null ? Math.round(pt.denominator).toLocaleString() : '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { Line } from 'vue-chartjs';
import { effectiveDark } from '../utils/theme.js';
import {
  CategoryScale,
  Chart as ChartJS,
  Filler,
  Legend,
  LinearScale,
  LineElement,
  PointElement,
  Tooltip,
} from 'chart.js';
import InfoTip from '../components/InfoTip.vue';
import { analyzeTrend, formatPValue } from '../stats/biostats.js';
import { trendToCsv, triggerDownload } from '../utils/ibisVerify.js';

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend, Filler);

const props = defineProps({
  indicator: { type: Object, required: true },
});
const emit = defineEmits(['verify', 'toast']);

const yearViews = computed(() => (props.indicator?.views || []).filter((v) => v.dimension === 'year'));
const selectedViewName = ref('');
const selectedSeries = ref('');
const startYear = ref(2000);
const endYear = ref(2025);
const policyYearStr = ref('');
const showCiBand = ref(true);

const unitLabel = computed(() => props.indicator.unit_label || props.indicator.measure_title || 'Official NM-IBIS Rate');
const shortUnit = computed(() => props.indicator.short_unit || '');

watch(
  () => props.indicator?.name,
  () => {
    selectedViewName.value = yearViews.value[0]?.view_name || '';
  },
  { immediate: true }
);

const activeYearView = computed(
  () => yearViews.value.find((v) => v.view_name === selectedViewName.value) || yearViews.value[0] || null
);

function parseYear(row) {
  const s = `${row.category_title || ''} ${row.category_code || ''}`;
  const m = s.match(/(?:19|20)\d{2}/);
  return m ? Number(m[0]) : null;
}

const parsedRows = computed(() =>
  (activeYearView.value?.rows || [])
    .map((r) => ({
      ...r,
      year: parseYear(r),
      series: r.series_title || 'New Mexico',
    }))
    .filter((r) => r.year != null && r.value != null)
);

const seriesNames = computed(() => [...new Set(parsedRows.value.map((r) => r.series))]);
const availableYears = computed(() => [...new Set(parsedRows.value.map((r) => r.year))].sort((a, b) => a - b));

watch(
  activeYearView,
  () => {
    const nm = seriesNames.value.find((s) => /new mexico/i.test(s));
    selectedSeries.value = nm || seriesNames.value[0] || '';
    const yrs = availableYears.value;
    startYear.value = yrs[0] || 2010;
    endYear.value = yrs[yrs.length - 1] || 2024;
    policyYearStr.value = '';
  },
  { immediate: true }
);

const primaryPoints = computed(() =>
  parsedRows.value
    .filter((r) => r.series === selectedSeries.value && r.year >= startYear.value && r.year <= endYear.value)
    .sort((a, b) => a.year - b.year)
);

const policyYear = computed(() => (policyYearStr.value ? Number(policyYearStr.value) : null));
const trend = computed(() => analyzeTrend(primaryPoints.value, policyYear.value));

const trendBannerClass = computed(() => {
  if (!trend.value?.ok || trend.value.direction === 'stable') return 'banner-info';
  const inc = trend.value.direction === 'increasing';
  const isBetter = props.indicator.higher_is_better ? inc : !inc;
  return isBetter ? 'banner-good' : 'banner-warn';
});

const LIGHT_COLORS = ['#1d4ed8', '#64748b', '#0f766e', '#7c3aed', '#b45309'];
const DARK_COLORS = ['#60a5fa', '#94a3b8', '#2dd4bf', '#a78bfa', '#fbbf24'];

const chartData = computed(() => {
  const dark = effectiveDark.value;
  const palette = dark ? DARK_COLORS : LIGHT_COLORS;
  const yrs = availableYears.value.filter((y) => y >= startYear.value && y <= endYear.value);
  if (!yrs.length) return null;

  const datasets = [];
  const primByYear = {};
  for (const pt of primaryPoints.value) primByYear[pt.year] = pt;
  const hasCI = primaryPoints.value.some((p) => p.lcl != null && p.ucl != null);

  // Shaded 95% CI Band for primary series
  if (showCiBand.value && hasCI) {
    datasets.push({
      label: '95% CI Upper',
      data: yrs.map((y) => primByYear[y]?.ucl ?? null),
      borderColor: 'transparent',
      backgroundColor: dark ? 'rgba(96, 165, 250, 0.18)' : 'rgba(29, 78, 216, 0.13)',
      pointRadius: 0,
      fill: '+1',
      tension: 0.15,
    });
    datasets.push({
      label: '95% CI Lower',
      data: yrs.map((y) => primByYear[y]?.lcl ?? null),
      borderColor: 'transparent',
      backgroundColor: 'transparent',
      pointRadius: 0,
      fill: false,
      tension: 0.15,
    });
  }

  seriesNames.value.slice(0, 4).forEach((s, idx) => {
    const map = {};
    for (const r of parsedRows.value) {
      if (r.series === s) map[r.year] = r.value;
    }
    const isPrimary = s === selectedSeries.value;
    datasets.push({
      label: s,
      data: yrs.map((y) => map[y] ?? null),
      borderColor: isPrimary ? palette[0] : palette[(idx + 1) % palette.length],
      backgroundColor: 'transparent',
      borderWidth: isPrimary ? 2.6 : 1.8,
      borderDash: isPrimary ? [] : [5, 4],
      tension: 0.15,
      pointRadius: isPrimary ? 3.5 : 2.5,
      fill: false,
    });
  });

  if (trend.value?.ok) {
    const fitMap = {};
    for (const f of trend.value.fittedLine) fitMap[f.year] = f.fitted;
    datasets.push({
      label: `Linear Trend (${selectedSeries.value})`,
      data: yrs.map((y) => fitMap[y] ?? null),
      borderColor: dark ? '#fbbf24' : '#b45309',
      backgroundColor: 'transparent',
      borderWidth: 1.8,
      borderDash: [4, 4],
      pointRadius: 0,
      fill: false,
    });
  }

  return { labels: yrs.map(String), datasets };
});

// Custom Chart.js vertical policy marker & post-policy shaded background
const policyMarkerPlugin = {
  id: 'policyMarker',
  beforeDatasetsDraw(chart) {
    const py = policyYear.value;
    if (!py) return;
    const labels = chart.data.labels || [];
    const idx = labels.indexOf(String(py));
    if (idx === -1) return;
    const dark = effectiveDark.value;
    const xScale = chart.scales.x;
    const { top, bottom, right } = chart.chartArea;
    const xPos = xScale.getPixelForValue(idx);
    const ctx = chart.ctx;
    ctx.save();
    ctx.fillStyle = dark ? 'rgba(251, 191, 36, 0.1)' : 'rgba(245, 158, 11, 0.08)';
    ctx.fillRect(xPos, top, right - xPos, bottom - top);
    ctx.strokeStyle = dark ? '#fbbf24' : '#b45309';
    ctx.lineWidth = 2;
    ctx.setLineDash([5, 4]);
    ctx.beginPath();
    ctx.moveTo(xPos, top);
    ctx.lineTo(xPos, bottom);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = dark ? '#fde68a' : '#92400e';
    ctx.font = '600 11px Inter, sans-serif';
    ctx.fillText(`Policy / Event (${py})`, Math.min(xPos + 6, right - 120), top + 14);
    ctx.restore();
  },
};

function exportTrendCsv() {
  if (!primaryPoints.value.length) return;
  const csv = trendToCsv(primaryPoints.value, trend.value, props.indicator, activeYearView.value);
  triggerDownload(`${activeYearView.value?.view_name || props.indicator.name}_trend.csv`, csv);
  emit('toast', `Exported ${primaryPoints.value.length} annual trend observations to CSV.`);
}

const chartOptions = computed(() => {
  const dark = effectiveDark.value;
  const tickInk = dark ? '#cbd5e1' : '#334155';
  const gridInk = dark ? 'rgba(148, 163, 184, 0.16)' : 'rgba(15, 23, 42, 0.08)';
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: { duration: 180 },
    interaction: { mode: 'index', intersect: false },
    plugins: {
      legend: {
        position: 'top',
        labels: {
          color: tickInk,
          filter: (item) => !item.text.startsWith('95% CI '),
        },
      },
    },
    scales: {
      x: {
        ticks: { color: tickInk },
        grid: { color: gridInk },
      },
      y: {
        beginAtZero: true,
        ticks: { color: tickInk },
        grid: { color: gridInk },
        title: { display: true, text: unitLabel.value, color: tickInk },
      },
    },
  };
});
</script>
