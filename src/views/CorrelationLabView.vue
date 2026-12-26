<template>
  <div class="card">
    <div class="card-header">
      <div>
        <h2 class="card-title">Cross-Indicator County Correlation Lab (X vs. Y)</h2>
        <p class="card-subtitle">
          Test county-level ecological relationships across all {{ indicatorKeys.length }} county indicators — NM-IBIS, CDC PLACES, CDC SVI, HRSA HPSA, CMS NPPES, US Census ACS &amp; EPA TRI.
        </p>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button
          v-if="corr?.ok"
          class="btn btn-sm"
          data-testid="export-corr-csv"
          @click="exportCorrCsv"
        >
          Export Raw CSV
        </button>
        <a
          v-if="indX?.summary_url || indX?.source_url"
          :href="indX.summary_url || indX.source_url"
          target="_blank"
          rel="noopener"
          class="btn btn-verify btn-sm"
        >
          Verify X ({{ indX.source || 'NM-IBIS' }}) ↗
        </a>
        <a
          v-if="indY?.summary_url || indY?.source_url"
          :href="indY.summary_url || indY.source_url"
          target="_blank"
          rel="noopener"
          class="btn btn-sm"
        >
          Verify Y ({{ indY.source || 'NM-IBIS' }}) ↗
        </a>
      </div>
    </div>

    <div v-if="indicatorKeys.length < 2" class="banner banner-warn">
      At least 2 county-level indicators must be harvested to run the Correlation Lab.
    </div>

    <template v-else>
      <div class="control-row">
        <div class="field-group" style="flex:1;min-width:240px;">
          <label>X-Axis Indicator (Predictor / Context)</label>
          <select v-model="xKey" style="width:100%;">
            <option v-for="k in indicatorKeys" :key="k" :value="k">
              {{ countyMatrix[k].title }} ({{ countyMatrix[k].period || 'Latest' }})
            </option>
          </select>
        </div>

        <div class="field-group" style="flex:1;min-width:240px;">
          <label>Y-Axis Indicator (Outcome)</label>
          <select v-model="yKey" style="width:100%;">
            <option v-for="k in indicatorKeys" :key="k" :value="k">
              {{ countyMatrix[k].title }} ({{ countyMatrix[k].period || 'Latest' }})
            </option>
          </select>
        </div>

        <label style="display:inline-flex;align-items:center;gap:6px;margin-top:14px;cursor:pointer;font-size:12.5px;font-weight:600;">
          <input type="checkbox" v-model="excludeUnstable" />
          Exclude Unstable (#) counties
        </label>
      </div>

      <template v-if="corr?.ok">
        <div class="banner banner-info" style="margin-bottom:12px;font-weight:600;">
          {{ corr.verdict }}
        </div>

        <!-- Scatterplot Leads Immediately Above Compact Regression Ledger -->
        <div style="height:360px;position:relative;margin-bottom:10px;">
          <Scatter v-if="scatterData" :data="scatterData" :options="scatterOptions" :plugins="[outlierLabelPlugin]" />
        </div>

        <!-- Compact Regression Summary Strip (Zero KPI Cards) -->
        <div class="stat-strip">
          <div class="stat-cell">
            <div class="stat-label">
              Pearson r
              <InfoTip
                label="Pearson r"
                text="Measures linear correlation between two county indicators from -1.0 (perfect negative) to +1.0 (perfect positive)."
              />
            </div>
            <div class="stat-main">
              <span class="stat-val accent">{{ corr.pearsonR.toFixed(3) }}</span>
              <span class="stat-meta">{{ formatPValue(corr.pPearson) }} · n={{ corr.n }}</span>
            </div>
          </div>

          <div class="stat-cell">
            <div class="stat-label">
              Spearman ρ
              <InfoTip
                label="Spearman ρ (Rank Correlation)"
                text="Non-parametric rank correlation resistant to extreme small-county outliers. Compare alongside Pearson r."
              />
            </div>
            <div class="stat-main">
              <span class="stat-val">{{ corr.spearmanRho.toFixed(3) }}</span>
              <span class="stat-meta">{{ formatPValue(corr.pSpearman) }}</span>
            </div>
          </div>

          <div class="stat-cell">
            <div class="stat-label">OLS Fit (R² / Slope)</div>
            <div class="stat-main">
              <span class="stat-val">{{ (corr.r2 * 100).toFixed(1) }}%</span>
              <span class="stat-meta">slope {{ corr.slope.toFixed(2) }} per +1 X</span>
            </div>
          </div>

          <div class="stat-cell">
            <div class="stat-label">
              Outliers (|z| ≥ 1.5)
              <InfoTip
                label="Standardized Residual (z-score)"
                text="Counties whose observed Y rate is at least 1.5 standard deviations above or below the OLS line—labeled directly on the chart."
              />
            </div>
            <div class="stat-main">
              <span class="stat-val" :class="corr.outliers.length ? 'warn' : ''">{{ corr.outliers.length }}</span>
              <span class="stat-meta">labeled on chart</span>
            </div>
          </div>
        </div>

        <!-- Symbol Legend -->
        <div class="legend-bar" style="margin-bottom:14px;">
          <strong style="font-size:11px;text-transform:uppercase;color:var(--ink-muted);">Symbol Legend:</strong>
          <span class="legend-swatch">
            <span class="swatch-box" style="background:var(--accent);border-radius:999px;"></span>
            <span>Frontier County</span>
          </span>
          <span class="legend-swatch">
            <span class="swatch-box" style="background:var(--verify);border-radius:999px;"></span>
            <span>Metro County</span>
          </span>
          <span class="legend-swatch">
            <span class="swatch-box" style="background:var(--ink-muted);border-radius:999px;"></span>
            <span>Rural Non-Frontier County</span>
          </span>
          <span class="legend-swatch">
            <span class="swatch-box" style="background:var(--warn);height:3px;"></span>
            <span>OLS Regression Trendline</span>
          </span>
        </div>

        <!-- Ecological Fallacy Guardrail -->
        <div class="banner banner-warn" style="margin-bottom:14px;">
          <strong>Ecological Analysis Guardrail:</strong> County-level correlations describe geographic co-occurrence across
          New Mexico’s 33 counties — they do <strong>not</strong> prove individual-level causation. Always inspect both
          Pearson <em>r</em> and rank-based Spearman <em>ρ</em> alongside small-population stability flags.
        </div>

        <!-- Outlier Counties Table -->
        <div v-if="corr.outliers.length">
          <h3 style="margin:0 0 8px;font-size:14px;">Notable Outlier Counties (Performing Above or Below Predicted Trend)</h3>
          <div class="data-table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>County</th>
                  <th class="num">X Value</th>
                  <th class="num">Observed Y</th>
                  <th class="num">Predicted Y</th>
                  <th class="num">Residual (z-score)</th>
                  <th>Interpretation</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="o in corr.outliers" :key="o.fips">
                  <td><strong>{{ o.name }}</strong></td>
                  <td class="num">{{ o.x.toFixed(1) }}</td>
                  <td class="num"><strong>{{ o.y.toFixed(1) }}</strong></td>
                  <td class="num">{{ o.predicted.toFixed(1) }}</td>
                  <td class="num">{{ o.zResidual >= 0 ? '+' : '' }}{{ o.zResidual.toFixed(2) }} SD</td>
                  <td>
                    <span class="badge" :class="o.zResidual > 0 ? 'badge-danger' : 'badge-ready'">
                      {{ o.zResidual > 0 ? 'Higher Y than expected' : 'Lower Y than expected' }}
                    </span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </template>

      <div v-else class="banner banner-warn">
        {{ corr?.reason || 'Not enough overlapping county values for this pair.' }}
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { Scatter } from 'vue-chartjs';
import {
  Chart as ChartJS,
  Legend,
  LinearScale,
  LineElement,
  PointElement,
  Tooltip,
} from 'chart.js';
import InfoTip from '../components/InfoTip.vue';
import { correlateIndicators, formatPValue } from '../stats/biostats.js';
import { correlationToCsv, triggerDownload } from '../utils/ibisVerify.js';
import { effectiveDark } from '../utils/theme.js';

ChartJS.register(LinearScale, PointElement, LineElement, Tooltip, Legend);

const props = defineProps({
  countyMatrix: { type: Object, required: true },
  geo: { type: Object, default: null },
  activeIndicatorName: { type: String, default: '' },
});
const emit = defineEmits(['toast']);

const indicatorKeys = computed(() =>
  Object.keys(props.countyMatrix || {}).sort((a, b) =>
    (props.countyMatrix[a].title || a).localeCompare(props.countyMatrix[b].title || b)
  )
);

const xKey = ref('');
const yKey = ref('');
const excludeUnstable = ref(false);

watch(
  [indicatorKeys, () => props.activeIndicatorName],
  () => {
    const keys = indicatorKeys.value;
    if (!keys.length) return;
    if (!xKey.value || !props.countyMatrix[xKey.value]) {
      xKey.value = keys.includes('PopDemoPov') ? 'PopDemoPov' : keys[0];
    }
    if (!yKey.value || !props.countyMatrix[yKey.value]) {
      if (props.activeIndicatorName && props.countyMatrix[props.activeIndicatorName] && props.activeIndicatorName !== xKey.value) {
        yKey.value = props.activeIndicatorName;
      } else {
        yKey.value = keys.find((k) => k !== xKey.value) || keys[0];
      }
    }
  },
  { immediate: true }
);

const indX = computed(() => props.countyMatrix?.[xKey.value] || null);
const indY = computed(() => props.countyMatrix?.[yKey.value] || null);

const geoByFips = computed(() => {
  const m = {};
  for (const c of props.geo?.counties || []) m[c.fips] = c;
  return m;
});

const pairs = computed(() => {
  if (!indX.value || !indY.value) return [];
  const out = [];
  for (const [fips, xObj] of Object.entries(indX.value.by_fips || {})) {
    const yObj = indY.value.by_fips?.[fips];
    if (!xObj || !yObj || xObj.value == null || yObj.value == null) continue;
    if (
      excludeUnstable.value &&
      (/unstable/i.test(xObj.attr || '') || /unstable/i.test(yObj.attr || ''))
    ) {
      continue;
    }
    const g = geoByFips.value[fips];
    out.push({
      fips,
      name: g?.name || fips,
      is_frontier: Boolean(g?.is_frontier),
      is_metro: Boolean(g?.is_metro),
      x: xObj.value,
      y: yObj.value,
    });
  }
  return out;
});

const corr = computed(() => correlateIndicators(pairs.value));

const scatterData = computed(() => {
  if (!corr.value?.ok) return null;
  const pts = corr.value.points;
  const frontierPts = pts.filter((p) => p.is_frontier).map((p) => ({ x: p.x, y: p.y, name: p.name }));
  const metroPts = pts.filter((p) => p.is_metro).map((p) => ({ x: p.x, y: p.y, name: p.name }));
  const ruralPts = pts
    .filter((p) => !p.is_frontier && !p.is_metro)
    .map((p) => ({ x: p.x, y: p.y, name: p.name }));

  const x1 = corr.value.minX;
  const x2 = corr.value.maxX;
  const linePts = [
    { x: x1, y: corr.value.intercept + corr.value.slope * x1 },
    { x: x2, y: corr.value.intercept + corr.value.slope * x2 },
  ];

  const dark = effectiveDark.value;
  return {
    datasets: [
      {
        label: 'Frontier Counties',
        data: frontierPts,
        backgroundColor: dark ? '#60a5fa' : '#1d4ed8',
        pointRadius: 6,
      },
      {
        label: 'Metro Counties',
        data: metroPts,
        backgroundColor: dark ? '#2dd4bf' : '#0f766e',
        pointRadius: 7,
      },
      {
        label: 'Rural Non-Frontier',
        data: ruralPts,
        backgroundColor: dark ? '#94a3b8' : '#64748b',
        pointRadius: 6,
      },
      {
        label: 'OLS Trendline',
        type: 'line',
        data: linePts,
        borderColor: dark ? '#fbbf24' : '#b45309',
        borderWidth: 2,
        borderDash: [5, 4],
        pointRadius: 0,
        fill: false,
      },
    ],
  };
});

const outlierLabelPlugin = {
  id: 'outlierLabels',
  afterDatasetsDraw(chart) {
    const outs = corr.value?.outliers || [];
    if (!outs.length) return;
    const xScale = chart.scales.x;
    const yScale = chart.scales.y;
    const ctx = chart.ctx;
    ctx.save();
    ctx.font = '600 11px Inter, sans-serif';
    ctx.fillStyle = effectiveDark.value ? '#f1f5f9' : '#0f172a';
    for (const o of outs.slice(0, 8)) {
      const px = xScale.getPixelForValue(o.x);
      const py = yScale.getPixelForValue(o.y);
      ctx.fillText(o.name, px + 8, py - 5);
    }
    ctx.restore();
  },
};

function exportCorrCsv() {
  if (!corr.value?.ok) return;
  const csv = correlationToCsv(corr.value, indX.value, indY.value);
  triggerDownload(`${xKey.value}_vs_${yKey.value}_correlation.csv`, csv);
  emit('toast', `Exported ${corr.value.n} paired county observations & residuals to CSV.`);
}

const scatterOptions = computed(() => {
  const dark = effectiveDark.value;
  const tickInk = dark ? '#cbd5e1' : '#334155';
  const gridInk = dark ? 'rgba(148, 163, 184, 0.16)' : 'rgba(15, 23, 42, 0.08)';
  return {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { display: false },
      tooltip: {
        callbacks: {
          label(ctx) {
            const raw = ctx.raw || {};
            if (!raw.name) return `Trendline: (${ctx.parsed.x.toFixed(1)}, ${ctx.parsed.y.toFixed(1)})`;
            return `${raw.name}: X = ${raw.x.toFixed(1)}, Y = ${raw.y.toFixed(1)}`;
          },
        },
      },
    },
    scales: {
      x: {
        ticks: { color: tickInk },
        grid: { color: gridInk },
        title: { display: true, text: indX.value?.title || 'X', color: tickInk },
      },
      y: {
        ticks: { color: tickInk },
        grid: { color: gridInk },
        title: { display: true, text: indY.value?.title || 'Y', color: tickInk },
      },
    },
  };
});
</script>
