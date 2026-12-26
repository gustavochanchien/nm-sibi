<template>
  <div class="card">
    <div class="card-header">
      <div>
        <h2 class="card-title">Equity &amp; Disparity Forest Plot</h2>
        <p class="card-subtitle">
          {{ indicator.title }} · {{ indicator.unit_label || indicator.measure_title || 'Official NM-IBIS Rate' }}
          <span v-if="selectedPeriod"> · Period: <strong>{{ selectedPeriod }}</strong></span>
        </p>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button
          v-if="disparity?.ok"
          class="btn btn-sm"
          data-testid="export-equity-csv"
          @click="exportEquityCsv"
        >
          Export Raw CSV
        </button>
        <button class="btn btn-verify btn-sm" @click="$emit('verify', activeEquityView)">
          Verify on NM-IBIS ↗
        </button>
      </div>
    </div>

    <div v-if="!equityViews.length" class="banner banner-warn">
      No Race/Ethnicity, Urban/Rural, or Sex view has been harvested yet for <strong>{{ indicator.title }}</strong>.
      Select an indicator with the <strong>Equity</strong> badge in the sidebar, or open the
      <a :href="indicator.summary_url" target="_blank" rel="noopener">Official NM-IBIS Summary ↗</a>.
    </div>

    <template v-else>
      <div class="control-row">
        <div v-if="equityViews.length > 1" class="field-group">
          <label>Stratification View</label>
          <select v-model="selectedViewName">
            <option v-for="v in equityViews" :key="v.view_name" :value="v.view_name">
              {{ v.view_name }} ({{ v.dimension }})
            </option>
          </select>
        </div>

        <div v-if="periods.length > 1" class="field-group">
          <label>Time Period</label>
          <select v-model="selectedPeriod">
            <option v-for="p in periods" :key="p" :value="p">{{ p }}</option>
          </select>
        </div>

        <div v-if="seriesList.length > 1" class="field-group">
          <label>Stratum / Series</label>
          <select v-model="selectedSeries">
            <option v-for="s in seriesList" :key="s" :value="s">{{ s }}</option>
          </select>
        </div>

        <div v-if="groups.length >= 2" class="field-group">
          <label>Reference Group (for Disparity Ratio)</label>
          <select v-model="refCode">
            <option value="">Auto: Lowest Reliable Group (Healthy People 2030)</option>
            <option v-for="g in groups" :key="g.code" :value="g.code">
              {{ g.label }} ({{ g.value.toFixed(1) }})
            </option>
          </select>
        </div>
      </div>

      <template v-if="disparity?.ok">
        <!-- Compact Disparity Ledger (Zero KPI Cards) -->
        <div class="stat-strip">
          <div class="stat-cell">
            <div class="stat-label">Highest-Burden Group</div>
            <div class="stat-main">
              <span class="stat-val danger">{{ disparity.maxGroup.value.toFixed(1) }}</span>
              <span class="stat-meta">{{ disparity.maxGroup.label }}</span>
            </div>
          </div>

          <div class="stat-cell">
            <div class="stat-label">Reference Group</div>
            <div class="stat-main">
              <span class="stat-val good">{{ disparity.reference.value.toFixed(1) }}</span>
              <span class="stat-meta">{{ disparity.reference.label }}</span>
            </div>
          </div>

          <div class="stat-cell">
            <div class="stat-label">Max / Min Ratio</div>
            <div class="stat-main">
              <span class="stat-val accent">{{ disparity.maxMinRatio ? `${disparity.maxMinRatio.toFixed(2)}×` : '—' }}</span>
              <span class="stat-meta">reliable groups</span>
            </div>
          </div>

          <div class="stat-cell">
            <div class="stat-label">
              Index of Disparity
              <InfoTip
                label="Pearcy-Keppel Index of Disparity (ID%)"
                text="Average percentage gap across all demographic groups relative to the reference group (CDC Healthy People standard). 0% = complete equity; higher values indicate wider disparities."
              />
            </div>
            <div class="stat-main">
              <span class="stat-val warn">{{ disparity.indexOfDisparity != null ? `${disparity.indexOfDisparity.toFixed(0)}%` : '—' }}</span>
              <span class="stat-meta">avg % gap vs. ref</span>
            </div>
          </div>
        </div>

        <!-- Responsive Forest Plot with 95% CI Whiskers -->
        <div style="border:1px solid var(--border-subtle);border-radius:10px;padding:12px;background:var(--bg-map);margin-bottom:14px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;gap:6px;flex-wrap:wrap;">
            <strong style="font-size:13px;">Forest Plot (Point Estimate &amp; 95% Confidence Interval)</strong>
            <span style="font-size:11.5px;color:var(--ink-muted);">
              Dashed line = Reference ({{ disparity.reference.label }}: {{ disparity.reference.value.toFixed(1) }})
            </span>
          </div>

          <div style="display:flex;flex-direction:column;gap:8px;">
            <div
              v-for="row in disparity.comparisons"
              :key="row.code"
              class="forest-row"
            >
              <div style="font-size:12.5px;font-weight:600;line-height:1.25;">
                {{ row.label }}
                <span v-if="row.isRef" class="badge badge-ready" style="margin-left:4px;">Ref</span>
                <span v-if="row.reliability.status === 'unstable'" class="badge badge-warn" style="margin-left:4px;">#</span>
              </div>

              <div style="position:relative;height:22px;background:var(--bg-track);border-radius:5px;">
                <!-- Reference vertical line -->
                <div
                  :style="{
                    position: 'absolute',
                    left: `${(disparity.reference.value / maxPlotVal) * 100}%`,
                    top: '-3px',
                    bottom: '-3px',
                    borderLeft: '2px dashed var(--verify)',
                  }"
                ></div>
                <!-- 95% CI Whisker -->
                <div
                  v-if="row.lcl != null && row.ucl != null"
                  class="whisker-anim"
                  :style="{
                    position: 'absolute',
                    left: `${Math.max(0, (row.lcl / maxPlotVal) * 100)}%`,
                    width: `${Math.max(0.8, ((Math.min(maxPlotVal, row.ucl) - Math.max(0, row.lcl)) / maxPlotVal) * 100)}%`,
                    top: '10px',
                    height: '2.5px',
                    background: row.significant ? 'var(--danger)' : 'var(--ink-secondary)',
                  }"
                ></div>
                <!-- Point Estimate Dot -->
                <div
                  class="whisker-anim"
                  :style="{
                    position: 'absolute',
                    left: `calc(${Math.min(100, (row.value / maxPlotVal) * 100)}% - 5px)`,
                    top: '6px',
                    width: '10px',
                    height: '10px',
                    borderRadius: '999px',
                    background: row.isRef ? 'var(--verify)' : row.significant ? 'var(--danger)' : 'var(--accent)',
                    border: '2px solid var(--bg-surface)',
                  }"
                ></div>
              </div>

              <div class="num" style="font-size:12px;">
                <strong>{{ row.value.toFixed(1) }}</strong>
                <span v-if="!row.isRef && row.rr" style="color:var(--ink-muted);"> ({{ row.rr.toFixed(2) }}×)</span>
              </div>
            </div>
          </div>
        </div>

        <!-- Detailed Disparity Table -->
        <div class="data-table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Demographic Group</th>
                <th class="num">Rate</th>
                <th class="num">95% CI</th>
                <th class="num">Disparity Ratio (RR)</th>
                <th class="num">Rate Diff</th>
                <th class="num">Significance</th>
                <th>Reliability</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in disparity.comparisons" :key="row.code" :class="row.isRef ? 'selected-row' : ''">
                <td><strong>{{ row.label }}</strong></td>
                <td class="num"><strong>{{ row.value.toFixed(1) }}</strong></td>
                <td class="num">{{ row.lcl != null ? `${row.lcl.toFixed(1)} – ${row.ucl.toFixed(1)}` : '—' }}</td>
                <td class="num">
                  <template v-if="row.isRef">1.00× (Ref)</template>
                  <template v-else-if="row.rr">
                    {{ row.rr.toFixed(2) }}×
                    <span v-if="row.rrLcl" style="color:var(--ink-muted);">({{ row.rrLcl.toFixed(2) }}–{{ row.rrUcl.toFixed(2) }})</span>
                  </template>
                  <template v-else>—</template>
                </td>
                <td class="num">{{ row.isRef ? '0.0' : `${row.rd >= 0 ? '+' : ''}${row.rd.toFixed(1)}` }}</td>
                <td class="num">
                  <span v-if="row.isRef" class="badge">Reference</span>
                  <span v-else class="badge" :class="row.significant ? 'badge-danger' : ''">
                    {{ formatPValue(row.pValue) }}
                  </span>
                </td>
                <td>
                  <span
                    class="badge"
                    :class="row.reliability.status === 'unstable' ? 'badge-warn' : 'badge-ready'"
                  >
                    {{ row.reliability.label }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <div v-else class="banner banner-warn">
        {{ disparity?.reason || 'Not enough demographic categories with published rates in this view.' }}
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import InfoTip from '../components/InfoTip.vue';
import { disparityMetrics, formatPValue } from '../stats/biostats.js';
import { disparityToCsv, triggerDownload } from '../utils/ibisVerify.js';

const props = defineProps({
  indicator: { type: Object, required: true },
});
const emit = defineEmits(['verify', 'toast']);

const equityViews = computed(() =>
  (props.indicator?.views || []).filter((v) => ['raceth', 'urban_rural', 'sex'].includes(v.dimension))
);
const selectedViewName = ref('');
const selectedPeriod = ref('');
const selectedSeries = ref('');
const refCode = ref('');

watch(
  () => props.indicator?.name,
  () => {
    selectedViewName.value = equityViews.value[0]?.view_name || '';
    refCode.value = '';
  },
  { immediate: true }
);

const activeEquityView = computed(
  () => equityViews.value.find((v) => v.view_name === selectedViewName.value) || equityViews.value[0] || null
);

const periods = computed(() => {
  const set = new Set((activeEquityView.value?.rows || []).map((r) => r.constant_title).filter(Boolean));
  return [...set].sort();
});

const seriesList = computed(() => {
  const set = new Set((activeEquityView.value?.rows || []).map((r) => r.series_title).filter(Boolean));
  return [...set];
});

watch(
  activeEquityView,
  () => {
    selectedPeriod.value = periods.value.slice(-1)[0] || '';
    selectedSeries.value = seriesList.value.find((s) => /25-64|all|total/i.test(s)) || seriesList.value[0] || '';
    refCode.value = '';
  },
  { immediate: true }
);

const groups = computed(() => {
  const rows = (activeEquityView.value?.rows || []).filter(
    (r) =>
      (!selectedPeriod.value || r.constant_title === selectedPeriod.value) &&
      (!selectedSeries.value || !seriesList.value.length || r.series_title === selectedSeries.value) &&
      r.value != null
  );
  // Filter out overall state total row when plotting subgroup disparities, unless fewer than 2 remain
  const sub = rows.filter((r) => !/^(new mexico|all|total|state)/i.test(r.category_title || ''));
  const target = sub.length >= 2 ? sub : rows;
  // Deduplicate by category_code (keep first series if multi-series)
  const seen = new Set();
  const out = [];
  for (const r of target) {
    const code = r.category_code || r.category_title;
    if (seen.has(code)) continue;
    seen.add(code);
    out.push({
      code,
      label: r.category_title || code,
      value: r.value,
      lcl: r.lcl,
      ucl: r.ucl,
      numerator: r.numerator,
      denominator: r.denominator,
      attr: r.attr,
      note: r.note,
    });
  }
  return out;
});

const disparity = computed(() =>
  disparityMetrics(groups.value, refCode.value || null, props.indicator.rate_base || 100000)
);

function exportEquityCsv() {
  if (!disparity.value?.ok) return;
  const csv = disparityToCsv(
    disparity.value,
    props.indicator,
    activeEquityView.value,
    selectedPeriod.value,
    selectedSeries.value
  );
  triggerDownload(`${activeEquityView.value?.view_name || props.indicator.name}_equity.csv`, csv);
  emit('toast', `Exported ${disparity.value.comparisons.length} demographic disparity rows to CSV.`);
}

const maxPlotVal = computed(() => {
  if (!disparity.value?.ok) return 100;
  let m = 0;
  for (const r of disparity.value.comparisons) {
    if (r.value > m) m = r.value;
    if (r.ucl != null && r.ucl < r.value * 2.5 && r.ucl > m) m = r.ucl;
  }
  return m * 1.1 || 1;
});
</script>
