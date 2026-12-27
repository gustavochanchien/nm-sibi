<template>
  <div class="app-shell">
    <!-- Single-Row Enterprise Top Application Bar -->
    <header class="top-bar">
      <div class="brand-block">
        <div class="brand-mark" aria-hidden="true">
          <img src="/favicon.svg" alt="" class="brand-logo" width="30" height="30" />
        </div>
        <div>
          <div class="brand-title">NM-SIBI</div>
          <div class="brand-sub">NM Public Health Analytics</div>
        </div>
      </div>

      <nav class="workspace-tabs desktop-tabs" role="tablist" aria-label="Analytical Workspaces">
        <button
          v-for="tab in NAV_TABS"
          :key="tab.id"
          role="tab"
          :aria-selected="activeNav === tab.id"
          class="tab-btn"
          :class="activeNav === tab.id ? 'active' : ''"
          :data-testid="`nav-tab-${tab.id}`"
          @click="activeNav = tab.id"
        >
          <component :is="tab.icon" :size="14" :stroke-width="2" />
          <span>{{ tab.label }}</span>
        </button>
      </nav>

      <div class="top-actions">
        <button
          v-if="showCatalogForTab"
          class="btn btn-ghost btn-sm desktop-only"
          @click="sidebarCollapsed = !sidebarCollapsed"
          :title="sidebarCollapsed ? 'Show Indicator Catalog' : 'Hide Catalog for Full Width'"
        >
          <PanelLeftOpen v-if="sidebarCollapsed" :size="15" />
          <PanelLeftClose v-else :size="15" />
          <span class="hide-md">{{ sidebarCollapsed ? 'Catalog' : 'Focus' }}</span>
        </button>

        <button
          class="btn btn-sm"
          data-testid="theme-toggle"
          style="padding:5px 8px;"
          @click="toggleTheme"
          :title="isDark ? 'Switch to Light Mode' : 'Switch to Slate Dark Mode'"
          :aria-label="isDark ? 'Switch to Light Mode' : 'Switch to Slate Dark Mode'"
        >
          <Sun v-if="isDark" :size="15" />
          <Moon v-else :size="15" />
        </button>

        <button
          class="btn btn-sm"
          data-testid="copy-share-link"
          @click="copyShareLink"
          title="Copy shareable link with current view, indicator, and county"
        >
          <Link2 :size="14" />
          <span class="hide-md">Share</span>
        </button>

        <button
          v-if="Object.keys(countyMatrix).length"
          class="btn btn-sm"
          data-testid="export-matrix-csv"
          @click="exportCountyMatrixCsv"
          title="Export 33-county × all harvested county indicators raw CSV matrix"
        >
          <Download :size="14" />
          <span class="hide-md">Matrix CSV</span>
        </button>

        <button
          class="btn btn-sm desktop-only"
          @click="printBrief"
          title="Print or save 1-page cited PDF brief"
        >
          <Printer :size="14" />
          <span class="hide-md">Print</span>
        </button>

        <a
          class="btn btn-sm"
          href="https://github.com/gustavochanchien/nm-sibi"
          target="_blank"
          rel="noopener"
          data-testid="github-repo-link"
          title="View open-source code on GitHub (MIT License)"
          aria-label="View open-source code on GitHub"
          style="text-decoration:none;"
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <path d="M12 .5C5.65.5.5 5.65.5 12c0 5.08 3.29 9.39 7.86 10.91.57.1.78-.25.78-.55 0-.27-.01-1.17-.02-2.12-3.2.7-3.87-1.36-3.87-1.36-.52-1.33-1.28-1.69-1.28-1.69-1.05-.72.08-.7.08-.7 1.16.08 1.77 1.19 1.77 1.19 1.03 1.77 2.7 1.26 3.36.96.1-.75.4-1.26.73-1.55-2.55-.29-5.24-1.28-5.24-5.69 0-1.26.45-2.28 1.19-3.09-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.18 1.18a11.1 11.1 0 0 1 5.79 0c2.21-1.49 3.18-1.18 3.18-1.18.63 1.59.23 2.76.11 3.05.74.81 1.19 1.83 1.19 3.09 0 4.42-2.69 5.39-5.25 5.68.41.36.78 1.06.78 2.14 0 1.55-.01 2.8-.01 3.18 0 .31.21.66.79.55A11.51 11.51 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5Z" />
          </svg>
          <span class="hide-md">Code</span>
        </a>
      </div>
    </header>

    <!-- Mobile Workspace Tabs (only 3 clean tabs — fits without scrolling!) -->
    <nav class="mobile-nav-strip" role="tablist" aria-label="Workspaces">
      <button
        v-for="tab in NAV_TABS"
        :key="tab.id"
        role="tab"
        :aria-selected="activeNav === tab.id"
        class="tab-btn"
        :class="activeNav === tab.id ? 'active' : ''"
        @click="activeNav = tab.id"
      >
        <component :is="tab.icon" :size="14" />
        <span>{{ tab.label }}</span>
      </button>
    </nav>

    <!-- Mobile Compact Active Indicator Bar (opens slide-over catalog sheet) -->
    <div v-if="showCatalogForTab && activeIndicator" class="mobile-indicator-bar">
      <div style="min-width:0;overflow:hidden;">
        <div style="font-size:10px;font-weight:700;text-transform:uppercase;color:var(--accent);letter-spacing:0.05em;">
          Active Indicator
        </div>
        <div style="font-size:13px;font-weight:700;color:var(--ink-primary);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">
          {{ activeIndicator.title }}
        </div>
      </div>
      <button
        class="btn btn-primary btn-sm"
        data-testid="mobile-catalog-trigger"
        @click="mobileCatalogOpen = true"
      >
        Change ▾
      </button>
    </div>

    <!-- Print-Only Executive Provenance Header -->
    <div class="print-only-header">
      <div style="font-size:18px;font-weight:800;">NM-SIBI — New Mexico Public Health Brief</div>
      <div style="font-size:11.5px;color:#475569;margin-top:2px;">
        Source: New Mexico Department of Health (NM-IBIS, https://ibis.doh.nm.gov/) · Generated {{ new Date().toISOString().slice(0, 10) }}
        <span v-if="activeIndicator"> · Indicator: {{ activeIndicator.title }} ({{ activeIndicator.name }})</span>
      </div>
    </div>

    <!-- Main Contextual Workbench Grid -->
    <div
      class="workbench-layout"
      :class="!showCatalogForTab || sidebarCollapsed ? 'sidebar-collapsed' : ''"
    >
      <!-- Desktop Contextual Indicator Catalog Sidebar (hidden on Profile / Correlation / IBIS-Q Cubes) -->
      <aside v-if="showCatalogForTab && !sidebarCollapsed" class="sidebar-pane">
        <div v-if="activeIndicator" class="active-ind-pill">
          <div style="font-size:10px;font-weight:700;text-transform:uppercase;color:var(--accent);letter-spacing:0.05em;">
            Selected Indicator
          </div>
          <div style="font-weight:700;color:var(--ink-primary);margin-top:1px;">
            {{ activeIndicator.title }}
          </div>
          <div style="font-size:11px;color:var(--ink-muted);margin-top:1px;">
            {{ activeIndicator.unit_label || activeIndicator.measure_title }}
          </div>
        </div>

        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <span class="kpi-label" style="color:var(--ink-secondary);">Indicator Catalog</span>
            <label style="font-size:11.5px;color:var(--ink-muted);display:inline-flex;align-items:center;gap:4px;cursor:pointer;font-weight:500;">
              <input type="checkbox" v-model="readyOnly" />
              Ready only
            </label>
          </div>
          <div class="search-wrap">
            <Search :size="14" class="search-icon" />
            <input
              v-model="searchQuery"
              type="search"
              class="search-input"
              placeholder="Search indicators, conditions..."
            />
          </div>
        </div>

        <div class="topic-pills">
          <button
            v-for="topic in TOPICS"
            :key="topic.id"
            class="pill"
            :class="selectedTopic === topic.id ? 'active' : ''"
            @click="selectedTopic = topic.id"
          >
            {{ topic.label }}
          </button>
        </div>

        <div style="font-size:11px;color:var(--ink-muted);display:flex;justify-content:space-between;padding:0 2px;">
          <span>Showing {{ filteredCatalog.length }} of {{ catalog?.total_indicators || 0 }}</span>
        </div>

        <div ref="indListEl" class="ind-list">
          <button
            v-for="item in filteredCatalog"
            :key="item.name"
            :data-ind="item.name"
            class="ind-item"
            :class="{ selected: activeIndicatorName === item.name, pending: !item.is_ready }"
            @click="selectIndicator(item)"
          >
            <div class="ind-item-title">{{ item.title }}</div>
            <div class="ind-item-meta">
              <span
                v-if="!item.is_ready"
                class="badge"
                :title="item.upstream_unavailable ? 'NM-IBIS indicator page currently returns truncated HTML upstream' : 'Queued for polite harvest'"
              >
                {{ item.upstream_unavailable ? 'Unavailable on NM-IBIS ↗' : 'Queued ↗' }}
              </span>
              <span v-if="item.dimensions?.includes('county')" class="badge badge-accent">County</span>
              <span v-if="item.dimensions?.includes('year')" class="badge">Trend</span>
              <span
                v-if="item.dimensions?.some((d) => ['raceth', 'urban_rural', 'sex'].includes(d))"
                class="badge badge-warn"
              >
                Equity
              </span>
            </div>
          </button>
        </div>
      </aside>

      <!-- Right Analytical Workspace -->
      <main class="main-pane">
        <div v-if="loadingError" class="banner banner-warn">
          {{ loadingError }}
        </div>

        <div
          v-else-if="!activeIndicator && showCatalogForTab"
          class="card"
        >
          <p style="margin:0;color:var(--ink-muted);">Loading verified NM-IBIS static data shards...</p>
        </div>

        <template v-else>
          <!-- Contextual Sub-View Bar for Indicators (Map / Compare / Trend / Equity) -->
          <div
            v-if="activeNav === 'indicators'"
            class="subtab-bar no-print"
            role="tablist"
            aria-label="Indicator Analytical Lenses"
          >
            <button
              v-for="sub in INDICATOR_SUBTABS"
              :key="sub.id"
              role="tab"
              :aria-selected="indicatorSubTab === sub.id"
              class="subtab-btn"
              :class="indicatorSubTab === sub.id ? 'active' : ''"
              :data-testid="`subtab-${sub.id}`"
              @click="indicatorSubTab = sub.id"
            >
              <component :is="sub.icon" :size="14" :stroke-width="2" />
              <span>{{ sub.label }}</span>
            </button>
          </div>

          <!-- Contextual Sub-View Bar for Counties (Report Card / Correlation Lab) -->
          <div
            v-else-if="activeNav === 'counties'"
            class="subtab-bar no-print"
            role="tablist"
            aria-label="County Views"
          >
            <button
              v-for="sub in COUNTY_SUBTABS"
              :key="sub.id"
              role="tab"
              :aria-selected="countySubTab === sub.id"
              class="subtab-btn"
              :class="countySubTab === sub.id ? 'active' : ''"
              :data-testid="`subtab-${sub.id}`"
              @click="countySubTab = sub.id"
            >
              <component :is="sub.icon" :size="14" :stroke-width="2" />
              <span>{{ sub.label }}</span>
            </button>
          </div>

          <Transition name="view-fade" mode="out-in">
            <QueryStudioView
              v-if="activeViewId === 'studio'"
              key="studio"
              :schemaIndex="schemaIndex"
              :geo="geo"
              @toast="showToast"
            />

            <CountyProfileView
              v-else-if="activeViewId === 'profile'"
              key="profile"
              :countyMatrix="countyMatrix"
              :geo="geo"
              :initialFips="selectedCountyFips"
              @selectCounty="onCountySelect"
              @openIndicator="jumpFromProfile"
              @toast="showToast"
            />

            <ExploreMapView
              v-else-if="activeViewId === 'map'"
              key="map"
              :indicator="activeIndicator"
              :geo="geo"
              :initialFips="selectedCountyFips"
              @selectCounty="onCountySelect"
              @verify="openVerifyDrawer"
              @compareCounty="jumpToCompare"
              @toast="showToast"
            />

            <ComparePoolView
              v-else-if="activeViewId === 'compare'"
              key="compare"
              :indicator="activeIndicator"
              :geo="geo"
              :initialCountyFips="selectedCountyFips"
              @verify="openVerifyDrawer"
              @toast="showToast"
            />

            <TrendPolicyView
              v-else-if="activeViewId === 'trend'"
              key="trend"
              :indicator="activeIndicator"
              @verify="openVerifyDrawer"
              @toast="showToast"
            />

            <CorrelationLabView
              v-else-if="activeViewId === 'correlate'"
              key="correlate"
              :countyMatrix="countyMatrix"
              :geo="geo"
              :activeIndicatorName="activeIndicatorName"
              @toast="showToast"
            />

            <EquityDisparityView
              v-else-if="activeViewId === 'equity'"
              key="equity"
              :indicator="activeIndicator"
              @verify="openVerifyDrawer"
              @toast="showToast"
            />
          </Transition>

          <!-- Governance, Archive Status & Data Provenance Footer -->
          <footer
            class="card no-print"
            style="padding:11px 15px;font-size:12px;color:var(--ink-muted);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;"
          >
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <ShieldCheck :size="15" style="color:var(--verify);flex-shrink:0;" />
              <span>
                <strong style="color:var(--ink-primary);">NM-SIBI</strong> (MIT Open Source) mirrors public datasets from
                <a href="https://ibis.doh.nm.gov/" target="_blank" rel="noopener">NMDOH NM-IBIS</a>.
                Every statistic and generated query is directly reproducible against official NMDOH tables.
              </span>
            </div>
            <div style="display:flex;align-items:center;gap:10px;font-family:var(--font-mono);font-size:11.5px;flex-wrap:wrap;">
              <span>L1: <strong>{{ catalog?.ready_indicators || 0 }}</strong>/{{ catalog?.total_indicators || 0 }} indicators ({{ catalog?.harvested_views || 0 }}/{{ catalog?.total_views || 0 }} views)</span>
              <span v-if="schemaIndex">· Query Studio: <strong>{{ schemaIndex.total_builders }}</strong> datasets ({{ schemaIndex.inspected_schemas }} verified)</span>
            </div>
          </footer>
        </template>
      </main>
    </div>

    <!-- Mobile Slide-Over Indicator Catalog Sheet -->
    <Transition name="drawer-fade">
      <div
        v-if="mobileCatalogOpen"
        class="drawer-backdrop left"
        @click.self="mobileCatalogOpen = false"
      >
      <aside class="drawer-panel left" role="dialog" aria-modal="true" aria-label="Select Health Indicator">
        <div style="display:flex;justify-content:space-between;align-items:center;padding-bottom:8px;border-bottom:1px solid var(--border-subtle);">
          <strong style="font-size:15px;">Select Health Indicator</strong>
          <button class="btn btn-ghost btn-sm" @click="mobileCatalogOpen = false">Close ✕</button>
        </div>

        <div class="search-wrap">
          <Search :size="14" class="search-icon" />
          <input
            v-model="searchQuery"
            type="search"
            class="search-input"
            placeholder="Search indicators..."
          />
        </div>

        <div class="topic-pills">
          <button
            v-for="topic in TOPICS"
            :key="topic.id"
            class="pill"
            :class="selectedTopic === topic.id ? 'active' : ''"
            @click="selectedTopic = topic.id"
          >
            {{ topic.label }}
          </button>
        </div>

        <div class="ind-list" style="max-height:none;">
          <button
            v-for="item in filteredCatalog"
            :key="item.name"
            class="ind-item"
            :class="{ selected: activeIndicatorName === item.name, pending: !item.is_ready }"
            @click="selectIndicator(item); mobileCatalogOpen = false;"
          >
            <div class="ind-item-title">{{ item.title }}</div>
            <div class="ind-item-meta">
              <span
                v-if="!item.is_ready"
                class="badge"
                :title="item.upstream_unavailable ? 'NM-IBIS indicator page currently returns truncated HTML upstream' : 'Queued for polite harvest'"
              >
                {{ item.upstream_unavailable ? 'Unavailable on NM-IBIS ↗' : 'Queued ↗' }}
              </span>
              <span v-if="item.dimensions?.includes('county')" class="badge badge-accent">County</span>
              <span v-if="item.dimensions?.includes('year')" class="badge">Trend</span>
              <span
                v-if="item.dimensions?.some((d) => ['raceth', 'urban_rural', 'sex'].includes(d))"
                class="badge badge-warn"
              >
                Equity
              </span>
            </div>
          </button>
        </div>
      </aside>
      </div>
    </Transition>

    <!-- Universal Official NM-IBIS Verification Drawer -->
    <VerifyIbisDrawer
      :open="verifyOpen"
      :indicator="activeIndicator"
      :activeView="verifyView"
      @close="verifyOpen = false"
      @toast="showToast"
    />

    <!-- Non-blocking Enterprise Toast -->
    <Transition name="toast-slide">
      <div v-if="toastMessage" class="toast-msg" role="status">
        <CheckCircle2 :size="15" style="color:#34d399;flex-shrink:0;" />
        <span>{{ toastMessage }}</span>
      </div>
    </Transition>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import {
  CheckCircle2,
  ClipboardList,
  Download,
  FlaskConical,
  Link2,
  Map as MapIcon,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Printer,
  Scale,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Sun,
  Target,
  TrendingUp,
} from 'lucide-vue-next';
import { initTheme, isDark, toggleTheme } from './utils/theme.js';
import { countyMatrixToCsv, triggerDownload } from './utils/ibisVerify.js';
import VerifyIbisDrawer from './components/VerifyIbisDrawer.vue';
import CountyProfileView from './views/CountyProfileView.vue';
import ExploreMapView from './views/ExploreMapView.vue';
import ComparePoolView from './views/ComparePoolView.vue';
import TrendPolicyView from './views/TrendPolicyView.vue';
import CorrelationLabView from './views/CorrelationLabView.vue';
import EquityDisparityView from './views/EquityDisparityView.vue';
import QueryStudioView from './views/QueryStudioView.vue';

const NAV_TABS = [
  { id: 'studio', icon: SlidersHorizontal, label: 'Query Studio' },
  { id: 'indicators', icon: MapIcon, label: 'Indicators' },
  { id: 'counties', icon: ClipboardList, label: 'Counties' },
];

const INDICATOR_SUBTABS = [
  { id: 'map', icon: MapIcon, label: 'Map & Rankings' },
  { id: 'compare', icon: Scale, label: 'Compare & Pool' },
  { id: 'trend', icon: TrendingUp, label: 'Trend & Policy' },
  { id: 'equity', icon: Target, label: 'Equity Lens' },
];

const COUNTY_SUBTABS = [
  { id: 'profile', icon: ClipboardList, label: 'County Profile' },
  { id: 'correlate', icon: FlaskConical, label: 'Correlation Lab' },
];

const INDICATOR_SUB_IDS = new Set(INDICATOR_SUBTABS.map((t) => t.id));
const COUNTY_SUB_IDS = new Set(COUNTY_SUBTABS.map((t) => t.id));

const TOPICS = [
  { id: 'all', label: 'All' },
  { id: 'behavioral', label: 'Behavioral & Injury' },
  { id: 'chronic', label: 'Chronic' },
  { id: 'cancer', label: 'Cancer' },
  { id: 'care', label: 'ED & Hospital' },
  { id: 'sdoh', label: 'Socioeconomic' },
  { id: 'infectious', label: 'Infectious' },
];

const activeNav = ref('studio');
const indicatorSubTab = ref('map');
const countySubTab = ref('profile');

const activeViewId = computed(() => {
  if (activeNav.value === 'indicators') return indicatorSubTab.value;
  if (activeNav.value === 'counties') return countySubTab.value;
  return 'studio';
});

function navigateToView(viewId) {
  if (viewId === 'studio') {
    activeNav.value = 'studio';
  } else if (INDICATOR_SUB_IDS.has(viewId)) {
    activeNav.value = 'indicators';
    indicatorSubTab.value = viewId;
  } else if (COUNTY_SUB_IDS.has(viewId)) {
    activeNav.value = 'counties';
    countySubTab.value = viewId;
  }
}

const sidebarCollapsed = ref(false);
const mobileCatalogOpen = ref(false);
const readyOnly = ref(true);
const searchQuery = ref('');
const selectedTopic = ref('all');

const catalog = ref(null);
const geo = ref(null);
const countyMatrix = ref({});
const schemaIndex = ref(null);
const activeIndicatorName = ref('');
const activeIndicator = ref(null);
const indicatorCache = new Map();
const loadingError = ref('');

const selectedCountyFips = ref('35001');
const verifyOpen = ref(false);
const verifyView = ref(null);
const toastMessage = ref('');
const indListEl = ref(null);
let toastTimer = null;

const showCatalogForTab = computed(() => activeNav.value === 'indicators');

function showToast(msg) {
  toastMessage.value = msg;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toastMessage.value = '';
  }, 3200);
}

function syncUrlState() {
  if (typeof window === 'undefined') return;
  try {
    const params = new URLSearchParams();
    params.set('tab', activeViewId.value);
    if (activeIndicatorName.value) params.set('ind', activeIndicatorName.value);
    if (selectedCountyFips.value) params.set('fips', selectedCountyFips.value);
    const nextUrl = `${window.location.pathname}?${params.toString()}`;
    window.history.replaceState(null, '', nextUrl);
  } catch {
    // Ignore history API restrictions
  }
}

watch([activeViewId, activeIndicatorName, selectedCountyFips], syncUrlState);

const filteredCatalog = computed(() => {
  const list = catalog.value?.indicators || [];
  const q = searchQuery.value.trim().toLowerCase();
  return list.filter((it) => {
    if (readyOnly.value && !it.is_ready) return false;
    if (selectedTopic.value !== 'all') {
      const text = `${it.name} ${it.title} ${it.keywords}`.toLowerCase();
      if (selectedTopic.value === 'behavioral' && !/(alcohol|drug|overdose|suicide|firearm|opioid|mental)/.test(text)) return false;
      if (selectedTopic.value === 'chronic' && !/(diab|obesity|heart|stroke|asthma)/.test(text)) return false;
      if (selectedTopic.value === 'cancer' && !/cancer|mammo|pap/.test(text)) return false;
      if (selectedTopic.value === 'care' && !/(acscond|hosp|ed|emergency|unins)/.test(text)) return false;
      if (selectedTopic.value === 'sdoh' && !/(pov|lifeexpect|income|demo)/.test(text)) return false;
      if (selectedTopic.value === 'infectious' && !/(syphilis|hiv|hep|chlam|gonorr|covid|flu|std)/.test(text)) return false;
    }
    if (q) {
      const hay = `${it.name} ${it.title} ${it.org_unit} ${it.keywords}`.toLowerCase();
      return q.split(/\s+/).every((tok) => hay.includes(tok));
    }
    return true;
  });
});

async function loadIndicatorShard(name) {
  if (!name) return;
  if (indicatorCache.has(name)) {
    activeIndicatorName.value = name;
    activeIndicator.value = indicatorCache.get(name);
    scrollSelectedIntoView(name);
    return;
  }
  try {
    const res = await fetch(`./data/indicators/${name}.json`);
    if (!res.ok) throw new Error(`Shard not found for ${name}`);
    const data = await res.json();
    indicatorCache.set(name, data);
    activeIndicatorName.value = name;
    activeIndicator.value = data;
    scrollSelectedIntoView(name);
  } catch (e) {
    showToast(`Could not load ${name}: ${e.message}`);
  }
}

function scrollSelectedIntoView(name) {
  nextTick(() => {
    const el = indListEl.value?.querySelector(`[data-ind="${name}"]`);
    if (el && typeof el.scrollIntoView === 'function') {
      el.scrollIntoView({ block: 'nearest' });
    }
  });
}

function selectIndicator(item) {
  if (!item.is_ready) {
    window.open(item.summary_url, '_blank', 'noopener');
    showToast(
      item.upstream_unavailable
        ? `${item.title} is currently unavailable on NM-IBIS — opened official page.`
        : `${item.title} is queued for polite harvest — opened official NM-IBIS page.`,
    );
    return;
  }
  loadIndicatorShard(item.name);
}

const defaultVerifyView = computed(() => activeIndicator.value?.views?.[0] || null);

function openVerifyDrawer(view) {
  verifyView.value = view || defaultVerifyView.value;
  verifyOpen.value = true;
}

function onCountySelect(fips) {
  if (fips) selectedCountyFips.value = fips;
}

function jumpToCompare(fips) {
  selectedCountyFips.value = fips;
  navigateToView('compare');
}

async function jumpFromProfile({ name, tab, fips }) {
  if (fips) selectedCountyFips.value = fips;
  if (name) await loadIndicatorShard(name);
  navigateToView(tab || 'map');
}

function exportCountyMatrixCsv() {
  const n = Object.keys(countyMatrix.value || {}).length;
  if (!n) return;
  const csv = countyMatrixToCsv(countyMatrix.value, geo.value);
  triggerDownload(`nm_sibi_33county_matrix_${n}indicators.csv`, csv);
  showToast(`Exported 33-county × ${n}-indicator raw CSV matrix.`);
}

async function copyShareLink() {
  syncUrlState();
  try {
    await navigator.clipboard.writeText(window.location.href);
    showToast('Copied shareable NM-SIBI link to clipboard.');
  } catch {
    showToast('Copy the URL from your browser address bar.');
  }
}

function printBrief() {
  window.print();
}

function onGlobalEsc(e) {
  if (e.key === 'Escape') mobileCatalogOpen.value = false;
}

onMounted(async () => {
  initTheme();
  window.addEventListener('keydown', onGlobalEsc);

  // Restore URL query state if provided (100% backwards-compatible with all 7 view IDs)
  const params = new URLSearchParams(window.location.search);
  const urlTab = params.get('tab');
  const urlInd = params.get('ind');
  const urlFips = params.get('fips');
  if (urlTab) {
    if (urlTab === 'indicators') activeNav.value = 'indicators';
    else if (urlTab === 'counties') activeNav.value = 'counties';
    else navigateToView(urlTab);
  }
  if (urlFips && /^35\d{3}$/.test(urlFips)) selectedCountyFips.value = urlFips;

  try {
    const [catRes, geoRes, matRes, schemaRes] = await Promise.all([
      fetch('./data/catalog.json'),
      fetch('./data/nm_geo.json'),
      fetch('./data/county_matrix.json'),
      fetch('./data/ibisq_schemas.json').catch(() => ({ ok: false })),
    ]);
    if (!catRes.ok) throw new Error('catalog.json not found — run harvester/build_web_shards.py');
    catalog.value = await catRes.json();
    if (geoRes.ok) geo.value = await geoRes.json();
    if (matRes.ok) countyMatrix.value = await matRes.json();
    if (schemaRes.ok) schemaIndex.value = await schemaRes.json();

    const ready = (catalog.value.indicators || []).filter((x) => x.is_ready);
    const preferred =
      (urlInd && ready.find((x) => x.name === urlInd)) ||
      ready.find((x) => x.name === 'DiabDeath') ||
      ready.find((x) => x.name === 'AlcoholRelatedDth') ||
      ready.find((x) => x.dimensions?.includes('county')) ||
      ready[0];
    if (preferred) {
      await loadIndicatorShard(preferred.name);
    }
  } catch (e) {
    loadingError.value = `Failed to load NM-SIBI static data shards: ${e.message}`;
  }
});

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onGlobalEsc);
});
</script>
