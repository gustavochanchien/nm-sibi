<template>
  <div class="card">
    <div class="card-header">
      <div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <h2 class="card-title">{{ selectedCounty ? `${selectedCounty.name} County Health Profile` : 'New Mexico County Report Card' }}</h2>
          <span v-if="selectedCounty" class="badge">{{ selectedCounty.region }}</span>
          <span v-if="selectedCounty?.is_frontier" class="badge badge-accent">Frontier</span>
          <span v-else-if="selectedCounty?.is_metro" class="badge badge-ready">Metro</span>
        </div>
        <p class="card-subtitle">
          Comprehensive community health scorecard across {{ scoredRows.length }} official NM-IBIS county indicators
          <span v-if="selectedCounty?.pop"> · Pop. {{ selectedCounty.pop.toLocaleString() }}</span>
        </p>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button
          v-if="scoredRows.length"
          class="btn btn-sm"
          data-testid="export-profile-csv"
          @click="exportProfileCsv"
        >
          Export Report Card CSV
        </button>
      </div>
    </div>

    <!-- County Picker + Quick County Chips -->
    <div class="control-row">
      <div class="field-group" style="min-width:220px;">
        <label for="profile-county-select">Select New Mexico County</label>
        <select id="profile-county-select" v-model="selectedFips">
          <option v-for="c in sortedCounties" :key="c.fips" :value="c.fips">
            {{ c.name }} County ({{ c.region }} · {{ c.pop?.toLocaleString() }})
          </option>
        </select>
      </div>

      <div class="field-group" style="flex:1;min-width:220px;">
        <label for="profile-search">Filter Indicators</label>
        <input
          id="profile-search"
          v-model="filterText"
          type="text"
          placeholder="Filter scorecard (e.g. diabetes, birth, cancer, ED, poverty)..."
        />
      </div>

      <div class="field-group">
        <label for="profile-status-filter">Standing vs. NM</label>
        <select id="profile-status-filter" v-model="standingFilter">
          <option value="all">All Indicators ({{ scoredRows.length }})</option>
          <option value="worse">Priority Gaps / Worse than NM ({{ worseCount }})</option>
          <option value="better">Strengths / Better than NM ({{ betterCount }})</option>
          <option value="reliable">Reliable Rates Only ({{ reliableCount }})</option>
        </select>
      </div>
    </div>

    <!-- Quick Jump Pills -->
    <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:14px;">
      <span style="font-size:11px;font-weight:600;color:var(--ink-muted);text-transform:uppercase;letter-spacing:0.04em;">Quick Select:</span>
      <button
        v-for="qf in QUICK_COUNTIES"
        :key="qf.fips"
        class="pill"
        :class="selectedFips === qf.fips ? 'active' : ''"
        @click="selectedFips = qf.fips"
      >
        {{ qf.name }}
      </button>
    </div>

    <!-- Visual Proportional Standing Distribution Bar (Replaces KPI Cards) -->
    <div v-if="scoredRows.length" class="standing-bar-wrap">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;font-size:12px;">
        <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;">
          <span style="color:var(--danger);font-weight:700;">
            ● {{ worseCount }} Priority Gaps
            <InfoTip
              label="Priority Gaps"
              text="Reliable county rates performing ≥10% worse than the New Mexico benchmark, accounting for indicator polarity."
            />
          </span>
          <span style="color:var(--ink-secondary);font-weight:600;">
            ● {{ nearCount }} Near NM
          </span>
          <span style="color:var(--good);font-weight:700;">
            ● {{ betterCount }} Community Strengths
          </span>
          <span v-if="unstableCount > 0" style="color:var(--warn);font-weight:600;">
            ● {{ unstableCount }} Unstable (#)
          </span>
        </div>
        <div style="font-size:11.5px;color:var(--ink-muted);font-family:var(--font-mono);">
          {{ scoredRows.length }} indicators · Pop. {{ selectedCounty?.pop ? selectedCounty.pop.toLocaleString() : '—' }}
        </div>
      </div>
      <div class="standing-bar-track" role="img" :aria-label="`${worseCount} priority gaps, ${nearCount} near state, ${betterCount} strengths`">
        <div v-if="worseCount" class="standing-seg-worse" :style="{ width: `${(worseCount / scoredRows.length) * 100}%` }"></div>
        <div v-if="nearCount" class="standing-seg-near" :style="{ width: `${(nearCount / scoredRows.length) * 100}%` }"></div>
        <div v-if="betterCount" class="standing-seg-better" :style="{ width: `${(betterCount / scoredRows.length) * 100}%` }"></div>
        <div v-if="unstableCount" class="standing-seg-unstable" :style="{ width: `${(unstableCount / scoredRows.length) * 100}%` }"></div>
      </div>
    </div>

    <!-- Side-by-Side Top 5 Priority Gaps & Top 5 Community Strengths -->
    <div class="split-2" style="margin-bottom:18px;">
      <div class="card" style="padding:14px;background:var(--danger-soft);border-color:var(--danger-border);">
        <div class="kpi-label" style="color:var(--danger);margin-bottom:8px;">
          Top Priority Gaps vs. New Mexico (Reliable Rates)
        </div>
        <div v-if="!topPriorities.length" style="font-size:12.5px;color:var(--ink-muted);">
          No reliable indicators exceed the 10% priority gap threshold for {{ selectedCounty?.name }} County.
        </div>
        <div v-else style="display:flex;flex-direction:column;gap:7px;">
          <div
            v-for="row in topPriorities"
            :key="row.name"
            class="profile-highlight-row"
          >
            <div style="min-width:0;">
              <div style="font-weight:600;font-size:12.5px;color:var(--ink-primary);">{{ row.title }}</div>
              <div style="font-size:11.5px;color:var(--ink-secondary);">
                <strong>{{ fmtVal(row.value) }}</strong> {{ row.short_unit }} vs. NM {{ fmtVal(row.benchmark) }}
                · Rank <strong>#{{ row.worseRank }}</strong> of {{ row.nCounties }}
              </div>
            </div>
            <button
              v-if="!row.isExternal"
              class="btn btn-sm"
              @click="$emit('openIndicator', { name: row.name, tab: 'compare', fips: selectedFips })"
            >
              Compare →
            </button>
            <a
              v-else-if="row.source_url"
              :href="row.source_url"
              target="_blank"
              rel="noopener"
              class="btn btn-sm"
            >
              {{ row.source }} ↗
            </a>
          </div>
        </div>
      </div>

      <div class="card" style="padding:14px;background:var(--good-soft);border-color:var(--good-border);">
        <div class="kpi-label" style="color:var(--good);margin-bottom:8px;">
          Top Community Strengths vs. New Mexico (Reliable Rates)
        </div>
        <div v-if="!topStrengths.length" style="font-size:12.5px;color:var(--ink-muted);">
          No reliable indicators outperform the NM benchmark by ≥10% for {{ selectedCounty?.name }} County.
        </div>
        <div v-else style="display:flex;flex-direction:column;gap:7px;">
          <div
            v-for="row in topStrengths"
            :key="row.name"
            class="profile-highlight-row"
          >
            <div style="min-width:0;">
              <div style="font-weight:600;font-size:12.5px;color:var(--ink-primary);">{{ row.title }}</div>
              <div style="font-size:11.5px;color:var(--ink-secondary);">
                <strong>{{ fmtVal(row.value) }}</strong> {{ row.short_unit }} vs. NM {{ fmtVal(row.benchmark) }}
                · {{ Math.abs(row.relGapPct).toFixed(0) }}% better than NM
              </div>
            </div>
            <button
              v-if="!row.isExternal"
              class="btn btn-sm"
              @click="$emit('openIndicator', { name: row.name, tab: 'map', fips: selectedFips })"
            >
              Map →
            </button>
            <a
              v-else-if="row.source_url"
              :href="row.source_url"
              target="_blank"
              rel="noopener"
              class="btn btn-sm"
            >
              {{ row.source }} ↗
            </a>
          </div>
        </div>
      </div>
    </div>

    <!-- Full Filterable Scorecard Table -->
    <div class="data-table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>Health Indicator</th>
            <th>Period</th>
            <th class="num">{{ selectedCounty?.name || 'County' }} Rate</th>
            <th class="num">NM Benchmark</th>
            <th class="num">State Rank</th>
            <th>Standing vs. NM</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in filteredRows" :key="row.name">
            <td>
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                <strong>{{ row.title }}</strong>
                <span v-if="row.isExternal" class="badge badge-accent">{{ row.source }}</span>
              </div>
              <div style="font-size:11px;color:var(--ink-muted);">
                {{ row.unit_label }}
                <span v-if="row.higher_is_better"> · higher is better</span>
              </div>
            </td>
            <td style="white-space:nowrap;">{{ row.period || 'Latest' }}</td>
            <td class="num">
              <strong>{{ fmtVal(row.value) }}</strong>
              <span v-if="row.isUnstable" class="badge badge-warn" style="margin-left:4px;" title="Unstable (#): small sample size / RSE ≥ 30%">#</span>
              <div v-if="row.lcl != null && row.ucl != null" style="font-size:10.5px;color:var(--ink-muted);">
                ({{ fmtVal(row.lcl) }}–{{ fmtVal(row.ucl) }})
              </div>
            </td>
            <td class="num">{{ fmtVal(row.benchmark) }}</td>
            <td class="num">
              #{{ row.worseRank }} / {{ row.nCounties }}
            </td>
            <td>
              <span v-if="row.isUnstable" class="badge badge-warn">⚠ Unstable (#)</span>
              <span v-else-if="row.standing === 'worse'" class="badge badge-danger">
                {{ row.higher_is_better ? '↓' : '↑' }} {{ Math.abs(row.relGapPct).toFixed(0) }}% worse
              </span>
              <span v-else-if="row.standing === 'better'" class="badge badge-ready">
                {{ row.higher_is_better ? '↑' : '↓' }} {{ Math.abs(row.relGapPct).toFixed(0) }}% better
              </span>
              <span v-else class="badge">≈ Near NM</span>
            </td>
            <td style="white-space:nowrap;">
              <template v-if="!row.isExternal">
                <button
                  class="btn btn-ghost btn-sm"
                  @click="$emit('openIndicator', { name: row.name, tab: 'map', fips: selectedFips })"
                >
                  Map
                </button>
                <button
                  class="btn btn-ghost btn-sm"
                  @click="$emit('openIndicator', { name: row.name, tab: 'compare', fips: selectedFips })"
                >
                  Compare
                </button>
              </template>
              <a
                v-else-if="row.source_url"
                :href="row.source_url"
                target="_blank"
                rel="noopener"
                class="btn btn-ghost btn-sm"
              >
                Source ↗
              </a>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import InfoTip from '../components/InfoTip.vue';
import { serializeCsv, triggerDownload } from '../utils/ibisVerify.js';

const props = defineProps({
  countyMatrix: { type: Object, required: true },
  geo: { type: Object, default: null },
  initialFips: { type: String, default: '35001' },
});
const emit = defineEmits(['openIndicator', 'selectCounty', 'toast']);

const QUICK_COUNTIES = [
  { fips: '35001', name: 'Bernalillo' },
  { fips: '35031', name: 'McKinley' },
  { fips: '35013', name: 'Doña Ana' },
  { fips: '35049', name: 'Santa Fe' },
  { fips: '35045', name: 'San Juan' },
  { fips: '35039', name: 'Rio Arriba' },
  { fips: '35025', name: 'Lea' },
  { fips: '35003', name: 'Catron' },
];

const selectedFips = ref(props.initialFips || '35001');
const filterText = ref('');
const standingFilter = ref('all');

watch(
  () => props.initialFips,
  (v) => {
    if (v) selectedFips.value = v;
  }
);

watch(selectedFips, (v) => {
  emit('selectCounty', v);
});

const sortedCounties = computed(() =>
  [...(props.geo?.counties || [])].sort((a, b) => a.name.localeCompare(b.name))
);

const selectedCounty = computed(() =>
  (props.geo?.counties || []).find((c) => c.fips === selectedFips.value) || sortedCounties.value[0] || null
);

const scoredRows = computed(() => {
  const fips = selectedFips.value;
  const out = [];
  for (const [name, meta] of Object.entries(props.countyMatrix || {})) {
    const entry = meta.by_fips?.[fips];
    if (!entry || entry.value == null) continue;
    const allVals = Object.entries(meta.by_fips || {})
      .filter(([, obj]) => obj && obj.value != null)
      .map(([f, obj]) => ({ fips: f, value: obj.value }));
    const sorted = [...allVals].sort((a, b) =>
      meta.higher_is_better ? a.value - b.value : b.value - a.value
    );
    const worseRank = sorted.findIndex((x) => x.fips === fips) + 1;
    const valsOnly = allVals.map((x) => x.value).sort((a, b) => a - b);
    const med = valsOnly[Math.floor(valsOnly.length / 2)];
    const benchmark = meta.state_value ?? med;
    const rawPct = benchmark > 0 ? ((entry.value - benchmark) / benchmark) * 100 : 0;
    // Positive relGapPct = WORSE than state; negative = BETTER than state
    const relGapPct = meta.higher_is_better ? -rawPct : rawPct;
    const isUnstable = /unstable/i.test(entry.attr || '');

    let standing = 'similar';
    if (!isUnstable && relGapPct >= 10) standing = 'worse';
    else if (!isUnstable && relGapPct <= -10) standing = 'better';

    out.push({
      name,
      title: meta.title,
      period: meta.period || '',
      unit_label: meta.unit_label || meta.measure_title || '',
      short_unit: meta.short_unit || '',
      higher_is_better: Boolean(meta.higher_is_better),
      value: entry.value,
      lcl: entry.lcl,
      ucl: entry.ucl,
      benchmark,
      worseRank,
      nCounties: allVals.length,
      relGapPct,
      isUnstable,
      standing,
      isExternal: name.startsWith('EXT_') || Boolean(meta.source),
      source: meta.source || 'NM-IBIS',
      source_url: meta.source_url || meta.summary_url || '',
      summary_url: meta.summary_url || meta.source_url || '',
    });
  }
  return out.sort((a, b) => {
    if (a.isUnstable !== b.isUnstable) return a.isUnstable ? 1 : -1;
    return b.relGapPct - a.relGapPct;
  });
});

const reliableCount = computed(() => scoredRows.value.filter((r) => !r.isUnstable).length);
const unstableCount = computed(() => scoredRows.value.length - reliableCount.value);
const worseCount = computed(() => scoredRows.value.filter((r) => r.standing === 'worse').length);
const betterCount = computed(() => scoredRows.value.filter((r) => r.standing === 'better').length);
const nearCount = computed(() => scoredRows.value.filter((r) => !r.isUnstable && r.standing === 'similar').length);

const topPriorities = computed(() =>
  scoredRows.value.filter((r) => r.standing === 'worse').slice(0, 5)
);

const topStrengths = computed(() =>
  [...scoredRows.value]
    .filter((r) => r.standing === 'better')
    .sort((a, b) => a.relGapPct - b.relGapPct)
    .slice(0, 5)
);

const filteredRows = computed(() => {
  const q = filterText.value.trim().toLowerCase();
  return scoredRows.value.filter((r) => {
    if (standingFilter.value === 'worse' && r.standing !== 'worse') return false;
    if (standingFilter.value === 'better' && r.standing !== 'better') return false;
    if (standingFilter.value === 'reliable' && r.isUnstable) return false;
    if (q && !`${r.title} ${r.name} ${r.unit_label} ${r.source}`.toLowerCase().includes(q)) return false;
    return true;
  });
});

function fmtVal(v) {
  if (v == null || !Number.isFinite(v)) return '—';
  return Math.abs(v) >= 1000 ? Math.round(v).toLocaleString() : v.toFixed(1);
}

function exportProfileCsv() {
  const cname = selectedCounty.value?.name || selectedFips.value;
  const headers = [
    'county_name',
    'fips',
    'indicator_name',
    'indicator_title',
    'period',
    'unit',
    'higher_is_better',
    'county_rate',
    'lcl_95',
    'ucl_95',
    'nm_benchmark',
    'pct_gap_worse_vs_nm',
    'state_rank_worst_first',
    'total_counties_reported',
    'standing',
    'unstable_flag',
    'official_ibis_url',
  ];
  const rows = scoredRows.value.map((r) => [
    cname,
    selectedFips.value,
    r.name,
    r.title,
    r.period,
    r.unit_label,
    r.higher_is_better ? 'TRUE' : 'FALSE',
    r.value,
    r.lcl ?? '',
    r.ucl ?? '',
    r.benchmark ?? '',
    r.relGapPct.toFixed(1),
    r.worseRank,
    r.nCounties,
    r.standing,
    r.isUnstable ? 'Unstable (#)' : '',
    r.summary_url,
  ]);
  triggerDownload(`${cname.toLowerCase().replace(/\s+/g, '_')}_county_health_profile.csv`, serializeCsv(headers, rows));
  emit('toast', `Exported ${rows.length}-indicator health scorecard for ${cname} County.`);
}
</script>
