<template>
  <Transition name="drawer-fade">
    <div v-if="open" class="drawer-backdrop" @click.self="$emit('close')">
    <aside class="drawer-panel" role="dialog" aria-modal="true" aria-label="Verify on Official NM-IBIS">
      <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:12px;padding-bottom:12px;border-bottom:1px solid var(--border-subtle);">
        <div>
          <span class="badge badge-ready">
            <ShieldCheck :size="12" />
            Verifiable Audit Trail
          </span>
          <h2 style="margin:8px 0 3px;font-size:17px;letter-spacing:-0.02em;">Verify on Official NM-IBIS</h2>
          <p style="margin:0;font-size:12.5px;color:var(--ink-muted);">
            Audit every rate, 95% confidence interval, numerator, and denominator directly against
            NMDOH’s official <code>ibis.doh.nm.gov</code> server.
          </p>
        </div>
        <button class="btn btn-ghost btn-sm" @click="$emit('close')" aria-label="Close drawer">
          <X :size="16" />
        </button>
      </div>

      <div v-if="indicator" class="banner banner-info">
        <div style="font-weight:700;margin-bottom:5px;color:var(--ink-primary);">{{ indicator.title }}</div>
        <div style="font-size:12px;display:flex;flex-wrap:wrap;gap:8px;">
          <span><strong>Indicator:</strong> <code>{{ indicator.name }}</code></span>
          <span v-if="activeView"><strong>View:</strong> <code>{{ activeView.view_name }}</code></span>
        </div>
        <div style="font-size:12px;margin-top:4px;">
          <strong>Source Unit:</strong> {{ indicator.org_unit || 'New Mexico Department of Health' }}
          <span v-if="indicator.published_date"> · <strong>Published:</strong> {{ indicator.published_date }}</span>
        </div>
        <div v-if="activeView?.fetched_at" style="font-size:11.5px;margin-top:3px;color:var(--ink-secondary);font-family:var(--font-mono);">
          Mirrored: {{ activeView.fetched_at.slice(0, 19).replace('T', ' ') }} UTC
        </div>
      </div>

      <!-- Direct Official Links -->
      <div class="card" style="padding:14px;">
        <div class="kpi-label" style="margin-bottom:10px;">Official NM-IBIS Reproduction Links</div>
        <div style="display:flex;flex-direction:column;gap:8px;">
          <a
            v-if="activeView?.source_url"
            :href="activeView.source_url"
            target="_blank"
            rel="noopener"
            class="btn btn-verify"
            style="justify-content:space-between;"
          >
            <span>Open Exact NM-IBIS View ({{ activeView.view_name }})</span>
            <ExternalLink :size="14" />
          </a>
          <a
            v-if="indicator?.summary_url"
            :href="indicator.summary_url"
            target="_blank"
            rel="noopener"
            class="btn"
            style="justify-content:space-between;"
          >
            <span>Open Official Indicator Summary &amp; Metadata</span>
            <ExternalLink :size="14" />
          </a>
          <a
            :href="queryHelper.url"
            target="_blank"
            rel="noopener"
            class="btn"
            style="justify-content:space-between;"
          >
            <span>{{ queryHelper.label }}</span>
            <ExternalLink :size="14" />
          </a>
        </div>
      </div>

      <!-- Reproducibility Protocol -->
      <div class="card" style="padding:14px;">
        <div class="kpi-label" style="margin-bottom:8px;">Verification Protocol</div>
        <ol style="margin:0;padding-left:18px;font-size:12.5px;color:var(--ink-secondary);display:flex;flex-direction:column;gap:6px;">
          <li>
            Open the exact NM-IBIS view URL above to inspect NMDOH’s live
            <code>{{ activeView?.view_name || indicator?.name }}</code> table directly on <code>ibis.doh.nm.gov</code>.
          </li>
          <li>
            Cross-check <strong>Measure Value</strong>, <strong>95% CI (LCL/UCL)</strong>,
            <strong>Numerator</strong>, and <strong>Denominator</strong> — NM-SIBI renders exact mirrored values without imputation.
          </li>
          <li>
            For custom multi-county aggregations or custom year windows, launch <strong>{{ queryHelper.label }}</strong>
            to reproduce direct age-adjusted queries.
          </li>
        </ol>
      </div>

      <!-- Data Sources & Official NMDOH Notes -->
      <div v-if="indicator?.data_sources?.length" class="card" style="padding:14px;">
        <div class="kpi-label" style="margin-bottom:6px;">Official NMDOH Data Sources</div>
        <ul style="margin:0;padding-left:18px;font-size:12px;color:var(--ink-secondary);display:flex;flex-direction:column;gap:3px;">
          <li v-for="src in indicator.data_sources" :key="src">{{ src }}</li>
        </ul>
      </div>

      <div v-if="indicator?.data_notes" class="banner banner-warn">
        <div style="font-weight:700;margin-bottom:5px;">NMDOH Data Notes &amp; Population-Estimate Vintage</div>
        <div style="font-size:12px;white-space:pre-line;">{{ formattedNotes }}</div>
      </div>

      <!-- Export & Citation -->
      <div class="card" style="padding:14px;">
        <div class="kpi-label" style="margin-bottom:8px;">Data Export &amp; Citation</div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
          <button class="btn btn-primary btn-sm" :disabled="!activeView?.rows?.length" @click="downloadCsv">
            <Download :size="13" />
            <span>Download CSV ({{ activeView?.rows?.length || 0 }} rows)</span>
          </button>
          <button class="btn btn-sm" @click="copyCitation">
            <Copy :size="13" />
            <span>Copy Citation</span>
          </button>
        </div>
        <div
          style="font-size:11.5px;background:var(--bg-page);border:1px solid var(--border-subtle);padding:9px 11px;border-radius:7px;color:var(--ink-secondary);font-family:var(--font-mono);word-break:break-word;line-height:1.45;"
        >
          {{ citationText }}
        </div>
      </div>
    </aside>
    </div>
  </Transition>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted } from 'vue';
import { Copy, Download, ExternalLink, ShieldCheck, X } from 'lucide-vue-next';
import { buildCitation, buildIbisQueryHelperUrl, rowsToCsv, triggerDownload } from '../utils/ibisVerify.js';

const props = defineProps({
  open: Boolean,
  indicator: Object,
  activeView: Object,
});
const emit = defineEmits(['close', 'toast']);

function onKeyDown(e) {
  if (e.key === 'Escape' && props.open) emit('close');
}
onMounted(() => window.addEventListener('keydown', onKeyDown));
onBeforeUnmount(() => window.removeEventListener('keydown', onKeyDown));

const queryHelper = computed(() => buildIbisQueryHelperUrl(props.indicator?.data_sources || []));
const citationText = computed(() => buildCitation(props.indicator, props.activeView));
const formattedNotes = computed(() =>
  String(props.indicator?.data_notes || '')
    .split(' | ')
    .join('\n\n')
);

function downloadCsv() {
  if (!props.activeView?.rows?.length) return;
  const csv = rowsToCsv(props.activeView.rows, props.indicator, props.activeView);
  triggerDownload(`${props.activeView.view_name || props.indicator?.name || 'nm-ibis'}.csv`, csv);
  emit('toast', 'Downloaded CSV with official NM-IBIS provenance URL.');
}

async function copyCitation() {
  try {
    await navigator.clipboard.writeText(citationText.value);
    emit('toast', 'Copied official NM-IBIS citation to clipboard.');
  } catch {
    emit('toast', 'Select and copy the citation text manually.');
  }
}
</script>
