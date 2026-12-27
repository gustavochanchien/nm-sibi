<template>
  <div class="card">
    <div class="card-header">
      <div>
        <h2 class="card-title">Multi-Database Public Health Query Studio</h2>
        <p class="card-subtitle">
          Build live county queries visually across <strong>NM-IBIS (594)</strong>, <strong>U.S. Census ACS</strong>, <strong>CDC PLACES</strong>, <strong>CDC SVI</strong>, <strong>HRSA / NPPES</strong>, and <strong>EPA</strong> — auto-visualize, download CSV/JSON, or copy <strong>Python / R / SAS / cURL</strong>.
        </p>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button
          class="btn btn-primary btn-sm"
          data-testid="run-live-query"
          style="min-width:132px;"
          :disabled="!canRunQuery || runningLive"
          @click="runLiveQuery"
        >
          <Play :size="13" />
          <span>{{ runningLive ? 'Querying Live...' : 'Run Live Query' }}</span>
        </button>
        <a
          v-if="officialSourceLink"
          :href="officialSourceLink"
          target="_blank"
          rel="noopener"
          class="btn btn-verify btn-sm"
        >
          {{ activeSourceId === 'nmibis' ? 'Open Official Builder ↗' : 'Official API Docs ↗' }}
        </a>
      </div>
    </div>

    <!-- Compact Editorial Summary Strip (Zero KPI Cards) -->
    <div v-if="canRunQuery" class="stat-strip">
      <div class="stat-cell">
        <div class="stat-label">Selected Dataset</div>
        <div class="stat-main">
          <span class="stat-val accent" style="font-size:14.5px;">{{ activeDatasetTitle }}</span>
        </div>
        <div class="stat-meta">
          Source: <code>{{ activeSourceObj.short }}</code>
          <template v-if="activeSourceId === 'nmibis' && selectedBuilder">
            · Module: <code>{{ selectedBuilder.module }}</code>
          </template>
          <template v-else-if="selectedExtMetric">
            · Metric: <code>{{ selectedExtMetric.id }}</code>
          </template>
        </div>
      </div>

      <div class="stat-cell">
        <div class="stat-label">Query Scope</div>
        <div class="stat-main">
          <span class="stat-val" style="font-size:14.5px;">
            {{ activeSourceId === 'nmibis' ? `${rowDimLabel} × ${colDimLabel}` : '33 NM Counties' }}
          </span>
        </div>
        <div class="stat-meta">{{ selectionSummaryText }}</div>
      </div>

      <div class="stat-cell">
        <div class="stat-label">Access &amp; Caching</div>
        <div class="stat-main">
          <span
            class="stat-val"
            :class="activeKeyMode === 'required' && !hasValidByok ? 'warn' : 'good'"
            style="font-size:14.5px;"
          >
            {{
              activeKeyMode === 'required'
                ? hasValidByok ? 'BYOK Key Ready' : 'Free API Key Required'
                : activeKeyMode === 'optional'
                  ? 'Free (Optional Key)'
                  : 'Free · No Key Needed'
            }}
          </span>
        </div>
        <div class="stat-meta">
          {{ activeSourceObj.agency }} · Cached Relay
        </div>
      </div>
    </div>

    <!-- Local Query History Strip (capped at 12 queries in localStorage) -->
    <div
      v-if="queryHistory.length"
      class="query-history-bar"
      data-testid="query-history-section"
    >
      <div class="query-history-head">
        <button
          type="button"
          class="query-history-toggle"
          data-testid="toggle-query-history-btn"
          :aria-expanded="historyExpanded"
          @click="historyExpanded = !historyExpanded"
        >
          <History :size="14" />
          <strong>Query History</strong>
          <span class="badge">{{ queryHistory.length }} / {{ MAX_QUERY_HISTORY }} saved locally</span>
          <ChevronDown
            :size="14"
            class="download-chevron"
            :class="{ open: historyExpanded }"
          />
        </button>

        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
          <button
            v-if="canGoToPreviousQuery"
            type="button"
            class="btn btn-sm"
            data-testid="history-previous-query-btn"
            @click="goToPreviousQuery"
          >
            <RotateCcw :size="13" />
            <span>Go to Previous Query</span>
          </button>
          <button
            type="button"
            class="btn btn-ghost btn-sm"
            data-testid="clear-query-history-btn"
            @click="clearQueryHistory"
          >
            <Trash2 :size="13" />
            <span>Clear Query History</span>
          </button>
        </div>
      </div>

      <div v-if="historyExpanded" class="query-history-list" data-testid="query-history-list">
        <button
          v-for="item in queryHistory"
          :key="item.id"
          type="button"
          class="query-history-item"
          :class="{ active: item.signature === lastExecutedSignature && !isResultOutdated }"
          data-testid="query-history-item"
          @click="restoreHistoryEntry(item)"
        >
          <div class="query-history-item-top">
            <span class="badge badge-accent">{{ item.sourceShort }}</span>
            <strong class="query-history-item-title">{{ item.title }}</strong>
            <span class="badge badge-ready" style="margin-left:auto;">{{ item.recordCount }} rows</span>
          </div>
          <div class="query-history-item-meta">
            <span>{{ item.summary }}</span>
            <span class="query-history-item-time">{{ formatHistoryTime(item.ranAt) }}</span>
          </div>
        </button>
      </div>
    </div>

    <!-- Side-by-Side Visual Query Builder (Left) + Live Results / Code Output (Right) -->
    <div class="split-2" style="align-items:start;">
      <!-- LEFT: Point-and-Click Visual Query Builder -->
      <div style="display:flex;flex-direction:column;gap:14px;">
        <!-- Step 1: Pick Database & Measure -->
        <section class="studio-step">
          <div class="studio-step-head">
            <span class="studio-step-num">1</span>
            <strong>Choose Database &amp; Measure</strong>
          </div>

          <!-- Database Selector Pills -->
          <div class="topic-pills" style="margin-bottom:10px;" role="tablist" aria-label="Data Source">
            <button
              v-for="src in DATA_SOURCES"
              :key="src.id"
              role="tab"
              :aria-selected="activeSourceId === src.id"
              class="pill"
              :class="activeSourceId === src.id ? 'active' : ''"
              :data-testid="`source-pill-${src.id}`"
              @click="selectDataSource(src.id)"
            >
              {{ src.short }}
            </button>
          </div>

          <div style="font-size:11.5px;color:var(--ink-muted);margin-bottom:10px;line-height:1.4;">
            <strong style="color:var(--ink-secondary);">{{ activeSourceObj.label }}:</strong> {{ activeSourceObj.description }}
          </div>

          <!-- Bring Your Own Key (BYOK) Panel (shown whenever source/metric uses or supports an API key) -->
          <div
            v-if="activeKeyMode !== 'none' && activeSourceObj.keyConfig"
            data-testid="byok-panel"
            style="border:1px solid var(--border-strong);border-radius:8px;padding:10px 11px;background:var(--bg-page);margin-bottom:10px;"
          >
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                <KeyRound :size="13" style="color:var(--accent);" />
                <strong style="font-size:12px;">{{ activeSourceObj.keyConfig.label }}</strong>
                <span class="badge" :class="activeKeyMode === 'required' ? 'badge-warn' : ''">
                  {{ activeKeyMode === 'required' ? 'Free Key Required' : 'Optional' }}
                </span>
              </div>
              <button
                type="button"
                class="btn btn-ghost btn-sm"
                data-testid="byok-info-btn"
                style="padding:2px 7px;font-size:11.5px;"
                :aria-expanded="showByokInfo"
                @click="showByokInfo = !showByokInfo"
              >
                <Info :size="13" />
                <span>{{ showByokInfo ? 'Hide Guide' : 'How to get a free key?' }}</span>
              </button>
            </div>

            <!-- Smooth Accordion Info Callout with Direct Signup Link & Docs -->
            <div class="smooth-collapse" :class="showByokInfo ? 'open' : ''">
              <div>
                <div class="banner banner-info" data-testid="byok-info-callout" style="font-size:11.5px;padding:8px 10px;">
                  <div style="font-weight:700;margin-bottom:3px;">{{ activeSourceObj.keyConfig.helpTitle }}</div>
                  <div style="margin-bottom:6px;">{{ activeSourceObj.keyConfig.helpBody }}</div>
                  <div style="display:flex;gap:8px;flex-wrap:wrap;">
                    <a
                      :href="activeSourceObj.keyConfig.signupUrl"
                      target="_blank"
                      rel="noopener"
                      class="btn btn-primary btn-sm"
                      style="font-size:11.5px;padding:4px 9px;"
                    >
                      Get Free API Key ↗
                    </a>
                    <a
                      :href="activeSourceObj.keyConfig.docsUrl"
                      target="_blank"
                      rel="noopener"
                      class="btn btn-sm"
                      style="font-size:11.5px;padding:4px 9px;"
                    >
                      Official API Docs ↗
                    </a>
                  </div>
                </div>
              </div>
            </div>

            <!-- Email field (for EPA AQS) -->
            <div v-if="activeSourceObj.keyConfig.needsEmail" class="field-group" style="margin-bottom:7px;">
              <label for="byok-email">Registered Email (Required by EPA AQS)</label>
              <input
                id="byok-email"
                v-model="byokEmail"
                type="email"
                data-testid="byok-email-input"
                placeholder="you@organization.org"
                @input="persistByokIfChecked"
              />
            </div>

            <!-- API Key input -->
            <div style="display:flex;gap:6px;align-items:center;">
              <input
                v-model="byokKey"
                :type="showByokSecret ? 'text' : 'password'"
                data-testid="byok-key-input"
                class="search-input"
                style="padding-left:10px;flex:1;font-family:var(--font-mono);font-size:12px;"
                :placeholder="activeSourceObj.keyConfig.placeholder"
                autocomplete="off"
                @input="persistByokIfChecked"
              />
              <button
                type="button"
                class="btn btn-sm"
                @click="showByokSecret = !showByokSecret"
                :title="showByokSecret ? 'Hide key' : 'Show key'"
              >
                <EyeOff v-if="showByokSecret" :size="13" />
                <Eye v-else :size="13" />
              </button>
            </div>

            <div style="display:flex;gap:14px;flex-wrap:wrap;margin-top:7px;font-size:11.5px;color:var(--ink-muted);">
              <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;">
                <input type="checkbox" v-model="rememberByok" @change="persistByokIfChecked" />
                <span>Remember in this browser only</span>
              </label>
              <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;">
                <input type="checkbox" v-model="embedByokInCode" data-testid="byok-embed-code" />
                <span>Include key directly in Python/R/SAS/cURL code</span>
              </label>
            </div>
          </div>

          <!-- NM-IBIS Measure Picker -->
          <template v-if="activeSourceId === 'nmibis'">
            <div class="topic-pills" style="margin-bottom:8px;">
              <button
                class="pill"
                :class="selectedModule === 'all' ? 'active' : ''"
                @click="selectedModule = 'all'"
              >
                All ({{ schemaIndex?.total_builders || 0 }})
              </button>
              <button
                v-for="m in schemaIndex?.modules || []"
                :key="m.key"
                class="pill"
                :class="selectedModule === m.key ? 'active' : ''"
                @click="selectedModule = m.key"
              >
                {{ shortModuleTitle(m.key, m.title) }} ({{ m.builder_count }})
              </button>
            </div>

            <div class="search-wrap" style="margin-bottom:8px;">
              <Search :size="14" class="search-icon" />
              <input
                v-model="builderSearch"
                type="search"
                class="search-input"
                data-testid="studio-builder-search"
                placeholder="Search 590+ NM-IBIS measures (e.g. alcohol, birth, diabetes, ED, population)..."
              />
            </div>

            <div class="field-group">
              <label for="studio-builder-select">Official NM-IBIS Query Measure ({{ filteredBuilders.length }} matching)</label>
              <select
                id="studio-builder-select"
                v-model="selectedPath"
                data-testid="studio-builder-select"
                style="width:100%;"
              >
                <option v-for="b in filteredBuilders.slice(0, 200)" :key="b.path" :value="b.path">
                  [{{ b.module.toUpperCase() }}] {{ b.title }}{{ b.verified_schema ? ' ✓' : '' }}
                </option>
              </select>
            </div>

            <!-- Multi-Measure & Composite Scale Builder -->
            <div
              data-testid="multi-measure-panel"
              style="margin-top:10px;border:1px solid var(--border-subtle);border-radius:8px;padding:9px 10px;background:var(--bg-page);"
            >
              <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;margin-bottom:6px;">
                <span style="display:inline-flex;align-items:center;gap:5px;font-size:11.5px;font-weight:700;color:var(--ink-secondary);">
                  <Layers :size="13" style="color:var(--accent);" />
                  Multi-Measure / Scale
                  <span v-if="isMultiMeasureMode" class="badge badge-accent">{{ scaleMeasures.length }} active</span>
                </span>
                <div style="display:flex;gap:5px;flex-wrap:wrap;">
                  <button
                    type="button"
                    class="btn btn-sm"
                    data-testid="add-scale-measure-btn"
                    style="padding:3px 8px;font-size:11px;"
                    :disabled="!selectedBuilder || scaleMeasures.length >= 6 || scaleMeasures.some((m) => m.path === selectedPath)"
                    @click="addCurrentMeasureToScale"
                  >
                    <Plus :size="12" />
                    <span>Add to Scale</span>
                  </button>
                  <button
                    v-if="scaleMeasures.length"
                    type="button"
                    class="btn btn-ghost btn-sm"
                    data-testid="clear-scale-btn"
                    style="padding:3px 7px;font-size:11px;"
                    @click="clearScaleMeasures"
                  >
                    Single Mode
                  </button>
                </div>
              </div>

              <div style="display:flex;gap:4px;flex-wrap:wrap;align-items:center;">
                <span style="font-size:10.5px;color:var(--ink-muted);font-weight:600;">Scale Presets:</span>
                <button
                  v-for="preset in SCALE_PRESETS"
                  :key="preset.id"
                  type="button"
                  class="pill"
                  :data-testid="`preset-${preset.id}`"
                  :class="activePresetId === preset.id ? 'active' : ''"
                  style="font-size:10.5px;padding:2px 7px;"
                  @click="applyScalePreset(preset)"
                >
                  {{ preset.label }}
                </button>
              </div>

              <div v-if="scaleMeasures.length" style="margin-top:8px;display:flex;flex-direction:column;gap:5px;">
                <div
                  v-for="(m, idx) in scaleMeasures"
                  :key="m.path"
                  data-testid="scale-measure-row"
                  style="display:flex;align-items:center;gap:6px;padding:5px 7px;border-radius:6px;background:var(--bg-surface);border:1px solid var(--border-subtle);font-size:11.5px;"
                >
                  <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" :title="m.title">
                    <strong>{{ idx + 1 }}.</strong> {{ m.shortLabel }}
                  </span>
                  <label
                    style="display:inline-flex;align-items:center;gap:3px;font-size:10.5px;color:var(--ink-muted);white-space:nowrap;"
                    title="Relative weight in composite scale"
                  >
                    w
                    <input
                      v-model.number="m.weight"
                      type="number"
                      min="0.1"
                      max="10"
                      step="0.5"
                      style="width:44px;padding:2px 4px;font-size:11px;font-family:var(--font-mono);border:1px solid var(--border-strong);border-radius:4px;background:var(--bg-page);color:var(--ink-primary);"
                    />
                  </label>
                  <button
                    v-if="scaleMethod === 'minmax' || scaleMethod === 'zscore'"
                    type="button"
                    class="pill"
                    :class="m.reverse ? 'active' : ''"
                    style="font-size:10px;padding:2px 6px;"
                    :title="m.reverse ? 'Reversed: lower raw values increase the composite scale' : 'Normal: higher raw values increase the composite scale'"
                    @click="m.reverse = !m.reverse"
                  >
                    {{ m.reverse ? 'Rev ↓' : 'Dir ↑' }}
                  </button>
                  <button
                    type="button"
                    class="btn btn-ghost btn-sm"
                    style="padding:2px 4px;"
                    :aria-label="`Remove ${m.shortLabel}`"
                    @click="removeScaleMeasure(m.path)"
                  >
                    <X :size="12" />
                  </button>
                </div>

                <div style="display:flex;align-items:center;gap:5px;flex-wrap:wrap;margin-top:3px;">
                  <span style="font-size:10.5px;font-weight:600;color:var(--ink-muted);">SCALE METHOD:</span>
                  <button
                    v-for="sm in SCALE_METHODS"
                    :key="sm.id"
                    type="button"
                    class="pill"
                    :data-testid="`scale-method-${sm.id}`"
                    :class="scaleMethod === sm.id ? 'active' : ''"
                    style="font-size:10.5px;padding:2px 7px;"
                    :title="sm.tip"
                    @click="scaleMethod = sm.id"
                  >
                    {{ sm.label }}
                  </button>
                </div>
                <div v-if="scaleMeasures.length === 1" style="font-size:11px;color:var(--ink-muted);">
                  Select another measure above and click <strong>Add to Scale</strong> to query them side-by-side.
                </div>
              </div>
            </div>
          </template>

          <!-- External Database Measure Picker -->
          <template v-else>
            <div class="search-wrap" style="margin-bottom:8px;">
              <Search :size="14" class="search-icon" />
              <input
                v-model="extMetricSearch"
                type="search"
                class="search-input"
                data-testid="ext-metric-search"
                :placeholder="`Search ${activeSourceObj.short} measures...`"
              />
            </div>

            <div class="field-group">
              <label for="ext-metric-select">{{ activeSourceObj.label }} Measure ({{ filteredExtMetrics.length }} available)</label>
              <select
                id="ext-metric-select"
                v-model="selectedExtMetricId"
                data-testid="ext-metric-select"
                style="width:100%;"
              >
                <option v-for="m in filteredExtMetrics" :key="m.id" :value="m.id">
                  [{{ m.group }}] {{ m.title }}
                </option>
              </select>
            </div>

            <!-- CDC PLACES Age-Adjusted vs Crude Selector -->
            <div v-if="activeSourceObj.supportsValueType" style="display:flex;gap:6px;align-items:center;margin-top:8px;">
              <span style="font-size:11px;font-weight:600;color:var(--ink-muted);">ESTIMATE TYPE:</span>
              <button class="pill" :class="placesValueType === 'age_adj' ? 'active' : ''" @click="placesValueType = 'age_adj'">
                Age-Adjusted Prevalence
              </button>
              <button class="pill" :class="placesValueType === 'crude' ? 'active' : ''" @click="placesValueType = 'crude'">
                Crude Prevalence
              </button>
            </div>
          </template>
        </section>

        <!-- Step 2: Geography -->
        <section class="studio-step">
          <div class="studio-step-head">
            <span class="studio-step-num">2</span>
            <strong>Geography</strong>
          </div>

          <div v-if="activeSourceId === 'nmibis'" class="topic-pills" style="margin-bottom:8px;">
            <button
              v-for="g in geoChoices"
              :key="g.id"
              class="pill"
              :class="geoMode === g.id ? 'active' : ''"
              @click="geoMode = g.id"
            >
              {{ g.label }}
            </button>
          </div>

          <template v-if="activeSourceId !== 'nmibis' || geoMode === 'GeoCnty'">
            <div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center;margin-bottom:7px;">
              <span style="font-size:11px;color:var(--ink-muted);font-weight:600;">Counties:</span>
              <button class="pill" :class="selectedCountyFips.length === 0 ? 'active' : ''" @click="selectedCountyFips = []">
                All 33 Counties
              </button>
              <button class="pill" @click="applyRegionPreset('frontier')">Frontier Only</button>
              <button class="pill" @click="applyRegionPreset('nw')">Northwest</button>
              <button class="pill" @click="applyRegionPreset('ne')">Northeast</button>
              <button class="pill" @click="applyRegionPreset('se')">Southeast</button>
              <button class="pill" @click="applyRegionPreset('metro')">Metro</button>
            </div>

            <div class="county-chips" style="max-height:140px;">
              <button
                v-for="c in sortedCounties"
                :key="c.fips"
                class="county-chip"
                :class="selectedCountyFips.includes(c.fips) ? 'active' : ''"
                @click="toggleCounty(c.fips)"
              >
                {{ c.name }}
              </button>
            </div>
            <div style="font-size:11px;color:var(--ink-muted);margin-top:4px;">
              {{ selectedCountyFips.length === 0 ? 'All 33 New Mexico counties included (leave none highlighted for all).' : `${selectedCountyFips.length} specific counties selected.` }}
            </div>
          </template>
        </section>

        <!-- Step 3: Years (>= 2000) -->
        <section v-if="activeSourceId === 'nmibis' || showExternalYears" class="studio-step">
          <div class="studio-step-head">
            <span class="studio-step-num">3</span>
            <strong>Years (2000–Present)</strong>
          </div>

          <div v-if="activeSourceId === 'nmibis'" style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:8px;">
            <button class="pill" @click="selectYearPreset(5)">Latest 5 Years</button>
            <button class="pill" @click="selectYearPreset(10)">Latest 10 Years</button>
            <button class="pill" @click="selectYearPreset('post2020')">2020–Present</button>
            <button class="pill" @click="selectYearPreset('all')">All Available (≥2000)</button>
          </div>

          <div v-if="activeSourceId === 'nmibis'" style="display:flex;flex-wrap:wrap;gap:5px;">
            <button
              v-for="[yVal, yLbl] in availableYears"
              :key="yVal"
              class="county-chip"
              :class="selectedYears.includes(yVal) ? 'active' : ''"
              @click="toggleYear(yVal)"
            >
              {{ yLbl }}
            </button>
          </div>
          <div v-else style="display:flex;flex-wrap:wrap;gap:5px;">
            <button
              v-for="yVal in activeSourceObj.years || []"
              :key="yVal"
              class="county-chip"
              :class="extSelectedYears.includes(yVal) ? 'active' : ''"
              @click="toggleExtYear(yVal)"
            >
              {{ yVal }}
            </button>
          </div>
        </section>

        <!-- Step 4: Cross-Tab Layout & Optional Demographic Filters (NM-IBIS only) -->
        <section v-if="activeSourceId === 'nmibis'" class="studio-step">
          <div class="studio-step-head">
            <span class="studio-step-num">4</span>
            <strong>Cross-Tab Layout &amp; Optional Filters</strong>
          </div>

          <div style="display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:10px;margin-bottom:10px;">
            <div class="field-group" style="min-width:0;">
              <label for="studio-row-dim">Rows (Category)</label>
              <select id="studio-row-dim" v-model="rowDim" style="width:100%;max-width:100%;">
                <option v-for="[val, lbl] in availableCatDims" :key="val" :value="val">{{ lbl }}</option>
              </select>
            </div>

            <div class="field-group" style="min-width:0;">
              <label for="studio-col-dim">Columns (Series)</label>
              <select id="studio-col-dim" v-model="colDim" style="width:100%;max-width:100%;">
                <option value="None">None (1D Table)</option>
                <option v-for="[val, lbl] in availableSerDims" :key="val" :value="val">{{ lbl }}</option>
              </select>
            </div>
          </div>

          <div v-if="builderDemographics.length" style="display:flex;flex-direction:column;gap:9px;">
            <div v-for="demo in builderDemographics.slice(0, 3)" :key="demo.name">
              <div style="font-size:11px;font-weight:600;color:var(--ink-muted);margin-bottom:4px;">
                Filter {{ demo.label }} <span style="font-weight:400;">(optional — leave unselected for All)</span>
              </div>
              <div style="display:flex;flex-wrap:wrap;gap:4px;">
                <button
                  v-for="[ov, ol] in demo.options.slice(0, 8)"
                  :key="ov"
                  class="county-chip"
                  style="font-size:11.5px;padding:3px 7px;"
                  :class="(demoFilters[demo.name] || []).includes(ov) ? 'active' : ''"
                  @click="toggleDemoFilter(demo.name, ov)"
                >
                  {{ ol }}
                </button>
              </div>
            </div>
          </div>
        </section>
      </div>

      <!-- RIGHT: Sticky Live Results + Reproducible Code Switcher -->
      <div class="code-pane">
        <!-- Mode Switcher Bar -->
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap;">
          <div class="workspace-tabs" role="tablist" aria-label="Studio Output Mode">
            <button
              role="tab"
              :aria-selected="outputMode === 'results'"
              class="tab-btn"
              :class="outputMode === 'results' ? 'active' : ''"
              data-testid="studio-mode-results"
              @click="outputMode = 'results'"
            >
              Live Results
              <span
                v-if="liveResult"
                class="badge"
                :class="isResultOutdated ? 'badge-warn' : 'badge-ready'"
                style="margin-left:3px;"
              >
                {{ isResultOutdated ? 'Outdated' : liveResult.record_count }}
              </span>
            </button>
            <button
              role="tab"
              :aria-selected="outputMode === 'code'"
              class="tab-btn"
              :class="outputMode === 'code' ? 'active' : ''"
              data-testid="studio-mode-code"
              @click="outputMode = 'code'"
            >
              Code (Python / R / SAS / cURL)
            </button>
          </div>

          <button
            class="btn btn-primary btn-sm"
            data-testid="run-live-query-btn"
            style="min-width:130px;"
            :disabled="!canRunQuery || runningLive"
            @click="runLiveQuery"
          >
            <Play :size="13" />
            <span>{{ runningLive ? (multiProgressText || 'Running...') : (isMultiMeasureMode ? `Run Scale (${scaleMeasures.length})` : 'Run Live Query') }}</span>
          </button>
        </div>

        <Transition name="view-fade" mode="out-in">
        <!-- ── LIVE RESULTS PANE ── -->
        <div v-if="outputMode === 'results'" key="results" style="display:flex;flex-direction:column;gap:12px;">
          <!-- Sleek Top Progress Rail (never collapses existing results!) -->
          <div v-if="runningLive" class="loading-rail" aria-label="Loading live query"></div>

          <div v-if="liveError && !runningLive" class="banner banner-warn">
            <div style="font-weight:700;margin-bottom:4px;">Live Relay Notice</div>
            <div>{{ liveError }}</div>
            <div style="margin-top:8px;display:flex;gap:8px;flex-wrap:wrap;">
              <button class="btn btn-sm" @click="outputMode = 'code'">Switch to Python / R / SAS Script</button>
              <a v-if="officialSourceLink" :href="officialSourceLink" target="_blank" rel="noopener" class="btn btn-verify btn-sm">
                Open Official Source ↗
              </a>
            </div>
          </div>

          <!-- Initial Skeleton Placeholder (fixed height prevents layout jump on first fetch) -->
          <div v-else-if="runningLive && !liveResult && !multiResult" class="studio-step" style="min-height:440px;display:flex;flex-direction:column;gap:12px;padding:16px;">
            <div style="font-size:12.5px;color:var(--ink-muted);font-weight:500;">
              {{ multiProgressText || `Querying official ${activeSourceObj.short} via cached relay...` }}
            </div>
            <div class="skeleton-box" style="height:260px;width:100%;"></div>
            <div class="skeleton-box" style="height:24px;width:72%;"></div>
            <div class="skeleton-box" style="height:24px;width:90%;"></div>
            <div class="skeleton-box" style="height:24px;width:82%;"></div>
          </div>

          <!-- ── MULTI-MEASURE & COMPOSITE SCALE RESULTS ── -->
          <div
            v-else-if="multiResult && isMultiMeasureMode"
            data-testid="multi-measure-results"
            style="display:flex;flex-direction:column;gap:12px;"
          >
            <div class="studio-step" style="padding:11px 13px;">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
                <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                  <span class="badge badge-accent">{{ multiResult.measures.length }} measures combined</span>
                  <span class="badge badge-ready">{{ multiScale?.unitLabel || 'Composite Scale' }}</span>
                  <span class="badge">{{ multiMergedRows.length }} rows</span>
                </div>
                <div style="display:flex;gap:6px;flex-wrap:wrap;">
                  <button type="button" class="btn btn-primary btn-sm" data-testid="export-scale-csv" @click="exportMultiScaleCsv">
                    <Download :size="13" />
                    <span>Download Scale CSV</span>
                  </button>
                  <button type="button" class="btn btn-sm" data-testid="export-scale-json" @click="exportMultiScaleJson">
                    JSON
                  </button>
                  <button type="button" class="btn btn-ghost btn-sm" @click="outputMode = 'code'">
                    Combined Script →
                  </button>
                </div>
              </div>
              <div style="font-size:11.5px;color:var(--ink-muted);">
                Weights, polarity, and scale method (<strong>Sum / Mean / 0–100 / Z-Score</strong>) recalculate live in your browser with zero extra NM-IBIS requests.
              </div>
            </div>

            <!-- Multi-Measure / Composite Scale Choropleth Map -->
            <div v-if="multiHasCountyFips" class="map-stage">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
                <strong style="font-size:12.5px;">
                  {{ multiMapLayer === '__scale__' ? `${multiScale?.unitLabel || 'Composite Scale'} Map` : multiLayerLabel(multiMapLayer) }}
                </strong>
                <div style="display:flex;align-items:center;gap:6px;">
                  <label for="multi-map-layer" style="font-size:11px;font-weight:600;color:var(--ink-muted);">MAP LAYER:</label>
                  <select id="multi-map-layer" v-model="multiMapLayer" data-testid="multi-map-layer-select" style="padding:4px 8px;border-radius:6px;border:1px solid var(--border-strong);">
                    <option value="__scale__">★ Composite Scale ({{ multiScale?.unitLabel }})</option>
                    <option v-for="m in multiResult.measures" :key="m.path" :value="m.path">{{ m.shortLabel }}</option>
                  </select>
                </div>
              </div>

              <svg
                v-if="geo?.counties?.length"
                :viewBox="mapViewBox"
                data-testid="multi-result-map"
                style="width:100%;height:auto;max-height:400px;display:block;"
                role="img"
                aria-label="Multi-measure composite scale choropleth"
              >
                <g v-for="c in geo.counties" :key="c.fips">
                  <title>{{ multiCountyTitle(c.fips, c.name) }}</title>
                  <path
                    :d="c.path"
                    :fill="multiCountyFill(c.fips)"
                    :stroke="effectiveDark ? '#0f172a' : '#ffffff'"
                    stroke-width="1.2"
                    stroke-linejoin="round"
                  />
                  <text
                    v-if="c.fips !== '35028' && multiCountyVal(c.fips) != null"
                    :x="c.cx"
                    :y="c.cy"
                    text-anchor="middle"
                    dominant-baseline="central"
                    class="map-label-halo"
                    :fill="multiLabelColor(c.fips)"
                    :stroke="multiHaloColor(c.fips)"
                    font-size="11"
                    font-weight="700"
                    pointer-events="none"
                  >
                    {{ shortNum(multiCountyVal(c.fips)) }}
                  </text>
                </g>
              </svg>

              <div class="legend-bar">
                <span v-for="(bin, i) in multiColorBins" :key="i" class="legend-swatch">
                  <span class="swatch-box" :style="{ background: bin.color }"></span>
                  <span>{{ bin.label }}</span>
                </span>
              </div>
            </div>

            <!-- Wide Side-by-Side Comparison & Scale Table -->
            <div class="data-table-wrap" style="max-height:440px;overflow:auto;">
              <table class="data-table" data-testid="multi-measure-table">
                <thead>
                  <tr>
                    <th class="num">#</th>
                    <th>Area / Category</th>
                    <th class="num" style="color:var(--accent);">{{ multiScale?.unitLabel || 'Scale' }}</th>
                    <th v-for="m in multiResult.measures" :key="m.path" class="num" :title="m.title">
                      {{ m.shortLabel }}
                    </th>
                    <th class="num">Cov.</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in multiMergedRows" :key="row.key">
                    <td class="num" style="color:var(--ink-muted);">{{ row.rank ?? '—' }}</td>
                    <td><strong>{{ row.label }}</strong></td>
                    <td class="num" style="font-weight:700;color:var(--accent);">
                      {{ row.score != null ? (scaleMethod === 'zscore' ? row.score.toFixed(2) : fmtNum(row.score)) : '—' }}
                    </td>
                    <td v-for="m in multiResult.measures" :key="m.path" class="num">
                      {{ row.components[m.path] != null ? fmtNum(row.components[m.path]) : '—' }}
                    </td>
                    <td class="num" style="color:var(--ink-muted);">{{ row.coverage }}/{{ row.totalMeasures }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div v-else-if="!liveResult" class="studio-step" style="text-align:center;padding:38px 18px;min-height:240px;display:flex;flex-direction:column;align-items:center;justify-content:center;">
            <div style="font-weight:700;font-size:14.5px;margin-bottom:6px;color:var(--ink-primary);">
              Ready to Query {{ activeSourceObj.label }} Live
            </div>
            <p style="margin:0 0 14px;font-size:12.5px;color:var(--ink-muted);max-width:440px;">
              Configure your database, measure, and counties on the left, then click <strong>Run Live Query</strong>
              to fetch structured data via our cached relay, auto-visualize it, and download as CSV or JSON.
            </p>
            <button class="btn btn-primary" @click="runLiveQuery">
              <Play :size="14" />
              <span>Run Live Query Now</span>
            </button>
          </div>

          <div
            v-else
            style="display:flex;flex-direction:column;gap:12px;"
          >
            <!-- Outdated Query Banner (shown whenever query controls diverge from displayed results) -->
            <div
              v-if="isResultOutdated && !runningLive"
              class="outdated-query-banner"
              role="status"
              data-testid="live-outdated-banner"
            >
              <div class="outdated-query-banner-text">
                <div class="outdated-query-banner-title">
                  <AlertTriangle :size="15" />
                  <strong>Query results are outdated</strong>
                </div>
                <p>
                  You modified the query on the left. Results below are from:
                  <strong>{{ lastExecutedMeta?.title || liveResult.title }}</strong>
                  <span v-if="lastExecutedMeta?.summary"> ({{ lastExecutedMeta.summary }})</span>.
                </p>
              </div>
              <div class="outdated-query-banner-actions">
                <button
                  type="button"
                  class="btn btn-primary btn-sm"
                  data-testid="outdated-rerun-btn"
                  :disabled="!canRunQuery || runningLive"
                  @click="runLiveQuery"
                >
                  <Play :size="13" />
                  <span>Run Updated Query</span>
                </button>
                <button
                  type="button"
                  class="btn btn-sm"
                  data-testid="revert-previous-query-btn"
                  @click="goToPreviousQuery"
                >
                  <RotateCcw :size="13" />
                  <span>Go to Previous Query</span>
                </button>
              </div>
            </div>

            <div
              :class="{ 'results-outdated': isResultOutdated && !runningLive }"
              :data-outdated="isResultOutdated && !runningLive ? 'true' : 'false'"
              data-testid="live-results-body"
              :style="{
                display: 'flex',
                flexDirection: 'column',
                gap: '12px',
                opacity: runningLive ? 0.55 : undefined,
                transition: 'opacity 0.2s ease, border-color 0.2s ease',
                pointerEvents: runningLive ? 'none' : 'auto',
              }"
            >
            <!-- Result Provenance & Multi-Format Export Strip -->
            <div class="studio-step" style="padding:11px 13px;">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
                <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                  <span v-if="isResultOutdated && !runningLive" class="badge badge-warn">Outdated</span>
                  <span class="badge badge-ready">{{ liveResult.record_count }} rows</span>
                  <span class="badge badge-accent">{{ measureTypeLabel(liveResult.measure_type) }}</span>
                  <span
                    class="badge"
                    :class="liveResult.cache_status === 'STALE' ? 'badge-warn' : 'badge-ready'"
                  >
                    Cache: {{ liveResult.cache_status }}
                  </span>
                </div>
                <span style="font-size:11px;color:var(--ink-muted);font-family:var(--font-mono);">
                  {{ liveResult.fetched_at?.slice(0, 19).replace('T', ' ') }} UTC
                </span>
              </div>

              <!-- Primary Download Data Callout Menu -->
              <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
                <div ref="downloadMenuRef" class="download-menu-wrap">
                  <button
                    type="button"
                    class="btn btn-download-data"
                    data-testid="live-download-menu-btn"
                    aria-haspopup="menu"
                    :aria-expanded="downloadMenuOpen"
                    @click="downloadMenuOpen = !downloadMenuOpen"
                  >
                    <Download :size="16" :stroke-width="2.4" />
                    <span>Download Data</span>
                    <ChevronDown
                      :size="15"
                      :stroke-width="2.4"
                      class="download-chevron"
                      :class="{ open: downloadMenuOpen }"
                    />
                  </button>

                  <div
                    v-if="downloadMenuOpen"
                    class="download-callout"
                    role="menu"
                    data-testid="live-download-callout"
                  >
                    <div class="download-callout-head">
                      Choose export format ({{ liveResult.record_count }} rows)
                    </div>
                    <button
                      type="button"
                      class="download-option"
                      role="menuitem"
                      data-testid="live-export-raw-csv"
                      @click="exportLiveRawCsv(); downloadMenuOpen = false"
                    >
                      <span class="download-fmt-pill fmt-csv">CSV</span>
                      <span class="download-option-copy">
                        <strong>Raw CSV</strong>
                        <small>Full table with provenance URL &amp; suppression flags</small>
                      </span>
                    </button>
                    <button
                      type="button"
                      class="download-option"
                      role="menuitem"
                      data-testid="live-export-tidy-csv"
                      @click="exportLiveTidyCsv(); downloadMenuOpen = false"
                    >
                      <span class="download-fmt-pill fmt-tidy">TIDY</span>
                      <span class="download-option-copy">
                        <strong>Tidy CSV (R / Python)</strong>
                        <small>Clean analysis-ready columns for pandas, R, or Excel</small>
                      </span>
                    </button>
                    <button
                      type="button"
                      class="download-option"
                      role="menuitem"
                      data-testid="live-export-json"
                      @click="exportLiveJson(); downloadMenuOpen = false"
                    >
                      <span class="download-fmt-pill fmt-json">JSON</span>
                      <span class="download-option-copy">
                        <strong>Clean JSON</strong>
                        <small>Structured records plus query &amp; source metadata</small>
                      </span>
                    </button>
                  </div>
                </div>

                <button class="btn btn-ghost btn-sm" @click="outputMode = 'code'">
                  View Python/R/SAS Script →
                </button>
              </div>
            </div>

            <!-- Strict Statistical Integrity Guardrail Banner -->
            <div v-if="statGuardrailNote" class="banner banner-info" style="font-size:12px;">
              <strong>Statistical Note:</strong> {{ statGuardrailNote }}
            </div>

            <!-- Auto-Visualizer A: Dimensionality-Aware 33-County Choropleth (with Slice Picker for 2D!) -->
            <div v-if="liveCountyRows.length >= 2" class="map-stage">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
                <strong style="font-size:12.5px;">Live 33-County Choropleth Map</strong>
                <div v-if="liveSliceChoices.length > 1" style="display:flex;align-items:center;gap:6px;">
                  <label for="live-slice-sel" style="font-size:11px;font-weight:600;color:var(--ink-muted);">SLICE:</label>
                  <select id="live-slice-sel" v-model="activeLiveSlice" style="padding:4px 8px;border-radius:6px;border:1px solid var(--border-strong);">
                    <option v-for="s in liveSliceChoices" :key="s" :value="s">{{ s }}</option>
                  </select>
                </div>
              </div>

              <svg
                v-if="geo?.counties?.length"
                :viewBox="mapViewBox"
                data-testid="live-result-map"
                style="width:100%;height:auto;max-height:400px;display:block;"
                role="img"
                :aria-label="`Live NM-IBIS choropleth of ${liveResult.title}`"
              >
                <defs>
                  <pattern id="liveSuppressedHatch" width="6" height="6" patternTransform="rotate(-45 0 0)" patternUnits="userSpaceOnUse">
                    <line x1="0" y1="0" x2="0" y2="6" stroke="#94a3b8" stroke-width="1.6" />
                  </pattern>
                  <pattern id="liveUnstableHatch" width="8" height="8" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">
                    <line x1="0" y1="0" x2="0" y2="8" stroke="rgba(180,83,9,0.5)" stroke-width="2" />
                  </pattern>
                </defs>
                <g v-for="c in geo.counties" :key="c.fips">
                  <title>{{ liveCountyTitle(c.fips, c.name) }}</title>
                  <path
                    :d="c.path"
                    :fill="liveCountyFill(c.fips)"
                    :stroke="effectiveDark ? '#0f172a' : '#ffffff'"
                    stroke-width="1.2"
                    stroke-linejoin="round"
                  />
                  <path
                    v-if="liveCountyByFips[c.fips]?.suppression_state === 'suppressed'"
                    :d="c.path"
                    fill="url(#liveSuppressedHatch)"
                    pointer-events="none"
                  />
                  <path
                    v-else-if="liveCountyByFips[c.fips]?.suppression_state === 'unstable'"
                    :d="c.path"
                    fill="url(#liveUnstableHatch)"
                    pointer-events="none"
                  />
                  <text
                    v-if="c.fips !== '35028' && liveCountyByFips[c.fips]?.value != null"
                    :x="c.cx"
                    :y="c.cy"
                    text-anchor="middle"
                    dominant-baseline="central"
                    class="map-label-halo"
                    :fill="liveLabelColor(c.fips)"
                    :stroke="liveHaloColor(c.fips)"
                    font-size="11"
                    font-weight="700"
                    pointer-events="none"
                  >
                    {{ shortNum(liveCountyByFips[c.fips].value) }}{{ liveCountyByFips[c.fips].suppression_state === 'unstable' ? '#' : '' }}
                  </text>
                </g>
              </svg>

              <div class="legend-bar">
                <span v-for="(bin, i) in liveColorBins" :key="i" class="legend-swatch">
                  <span class="swatch-box" :style="{ background: bin.color }"></span>
                  <span>{{ bin.label }}</span>
                </span>
                <span class="legend-swatch">
                  <span class="swatch-box" style="background:repeating-linear-gradient(-45deg,#f1f5f9,#f1f5f9 3px,#94a3b8 3px,#94a3b8 4.5px);"></span>
                  <span>Suppressed (**)</span>
                </span>
                <span class="legend-swatch">
                  <span class="swatch-box" style="background:repeating-linear-gradient(45deg,#fef3c7,#fef3c7 3px,#d97706 3px,#d97706 4.5px);"></span>
                  <span>Unstable (#)</span>
                </span>
              </div>
            </div>

            <!-- Interactive Results Table -->
            <div class="data-table-wrap" style="max-height:420px;overflow-y:auto;">
              <table class="data-table">
                <thead>
                  <tr>
                    <th>Category</th>
                    <th v-if="hasSeriesCol">Series</th>
                    <th class="num">Value</th>
                    <th class="num">95% CI</th>
                    <th class="num">Num.</th>
                    <th class="num">Denom.</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(r, idx) in liveResult.records.slice(0, 300)" :key="idx">
                    <td><strong>{{ r.category_title || r.category_code }}</strong></td>
                    <td v-if="hasSeriesCol">{{ r.series_title || r.series_code || '—' }}</td>
                    <td class="num">
                      <strong v-if="r.value != null">{{ fmtNum(r.value) }}</strong>
                      <span v-else style="color:var(--ink-muted);">{{ r.value_title || '—' }}</span>
                    </td>
                    <td class="num">{{ r.lcl != null ? `${fmtNum(r.lcl)}–${fmtNum(r.ucl)}` : '—' }}</td>
                    <td class="num">{{ r.numerator != null ? Math.round(r.numerator).toLocaleString() : '—' }}</td>
                    <td class="num">{{ r.denominator != null ? Math.round(r.denominator).toLocaleString() : '—' }}</td>
                    <td>
                      <span v-if="r.suppression_state === 'suppressed'" class="badge">Suppressed</span>
                      <span v-else-if="r.suppression_state === 'unstable'" class="badge badge-warn">Unstable #</span>
                      <span v-else-if="r.value != null" class="badge badge-ready">OK</span>
                      <span v-else class="badge">NA</span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            </div>
          </div>
        </div>

        <!-- ── REPRODUCIBLE CODE PANE (Python / R / SAS / cURL) ── -->
        <div v-else key="code">
          <div class="code-pane-header">
            <div class="code-lang-tabs" role="tablist" aria-label="Target Language">
              <button
                v-for="lang in LANGS"
                :key="lang.id"
                role="tab"
                :aria-selected="activeLang === lang.id"
                class="code-lang-btn"
                :class="activeLang === lang.id ? 'active' : ''"
                :data-testid="`lang-tab-${lang.id}`"
                @click="activeLang = lang.id"
              >
                {{ lang.label }}
              </button>
            </div>

            <div style="display:flex;gap:6px;">
              <button class="btn btn-primary btn-sm" data-testid="copy-query-code" @click="copyCode">
                Copy Code
              </button>
              <button class="btn btn-sm" data-testid="download-query-code" @click="downloadCode">
                Download {{ activeLangMeta.ext }}
              </button>
            </div>
          </div>

          <pre class="code-canvas" data-testid="generated-query-code"><code>{{ generatedCode }}</code></pre>

          <div v-if="activeSourceId === 'nmibis'" class="banner banner-info" style="margin-top:10px;font-size:12px;">
            <div style="font-weight:700;margin-bottom:4px;">Want to double-check visually in NM-IBIS?</div>
            <ol style="margin:0;padding-left:18px;display:flex;flex-direction:column;gap:2px;">
              <li>
                Open <a :href="selectedBuilder?.builder_url" target="_blank" rel="noopener">{{ selectedBuilder?.title }} ↗</a> on official <code>ibis.doh.nm.gov</code>.
              </li>
              <li>Select <strong>Geography:</strong> {{ geoLabelText }} · <strong>Years:</strong> {{ yearsLabelText }}.</li>
              <li>Set <strong>Rows = {{ rowDimLabel }}</strong> and <strong>Columns = {{ colDimLabel }}</strong>, then click <strong>Submit</strong>.</li>
            </ol>
          </div>
          <div v-else class="banner banner-info" style="margin-top:10px;font-size:12px;">
            <div style="font-weight:700;margin-bottom:3px;">Direct Official Federal API Query</div>
            <div>
              This script queries <strong>{{ activeSourceObj.agency }}</strong> directly without going through NM-SIBI.
              <template v-if="activeKeyMode !== 'none' && activeSourceObj.keyConfig">
                Set <code>{{ activeSourceObj.keyConfig.envVar }}</code> in your environment (or check <em>Include key directly</em> above).
              </template>
            </div>
          </div>
        </div>
        </Transition>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import {
  AlertTriangle,
  ChevronDown,
  Download,
  Eye,
  EyeOff,
  History,
  Info,
  KeyRound,
  Layers,
  Play,
  Plus,
  RotateCcw,
  Search,
  Trash2,
  X,
} from 'lucide-vue-next';
import {
  buildRelayQueryUrl,
  generateCurlCode,
  generateMultiMeasureCode,
  generatePythonCode,
  generateRCode,
  generateSasCode,
} from '../utils/queryCodegen.js';
import { computeCompositeScale } from '../stats/biostats.js';
import {
  DATA_SOURCES,
  buildExternalRelayUrl,
  generateExternalCode,
  getSourceById,
  metricNeedsKey,
} from '../utils/externalSources.js';
import { serializeCsv, triggerDownload } from '../utils/ibisVerify.js';
import { effectiveDark } from '../utils/theme.js';

const props = defineProps({
  schemaIndex: { type: Object, default: null },
  geo: { type: Object, default: null },
});
const emit = defineEmits(['toast']);

const LANGS = [
  { id: 'python', label: 'Python', ext: '.py', mime: 'text/x-python;charset=utf-8;' },
  { id: 'r', label: 'R', ext: '.R', mime: 'text/plain;charset=utf-8;' },
  { id: 'sas', label: 'SAS', ext: '.sas', mime: 'text/plain;charset=utf-8;' },
  { id: 'curl', label: 'cURL', ext: '.sh', mime: 'text/x-shellscript;charset=utf-8;' },
];

const DEFAULT_YEARS = Array.from({ length: 16 }, (_, i) => {
  const y = String(2025 - i);
  return [y, y];
});

const GEO_LABELS = {
  GeoCnty: 'Counties (33)',
  GeoRegion: '5 Health Regions',
  GeoUrbanRur: 'Urban vs. Rural',
  GeoSarea: '108 Small Areas',
  GeoState: 'NM Statewide',
};

const MODULE_SHORT = {
  mort: 'Mortality',
  birth: 'Births',
  infmort: 'Infant Mort.',
  matMorb: 'Maternal Morb.',
  ed: 'ED Visits',
  hidd: 'Hospital',
  brfss: 'BRFSS Adult',
  yrrs: 'YRRS Youth',
  cancer: 'Cancer',
  pop: 'Population',
  prams: 'PRAMS',
  acs: 'ACS Census',
};

const selectedModule = ref('all');
const builderSearch = ref('');
const selectedPath = ref('');
const geoMode = ref('GeoCnty');
const selectedCountyFips = ref([]);
const selectedYears = ref(['2025', '2024', '2023', '2022', '2021']);
const rowDim = ref('GeoProxy');
const colDim = ref('YearProxy');
const demoFilters = ref({});
const activeLang = ref('python');
const outputMode = ref('code');

// Multi-Database & BYOK State
const BYOK_STORAGE_KEY = 'nm-sibi-byok-keys';
const activeSourceId = ref('nmibis');
const extMetricSearch = ref('');
const selectedExtMetricId = ref('');
const extSelectedYears = ref(['2023', '2022', '2021']);
const placesValueType = ref('age_adj');
const byokKeysMap = ref({});
const byokKey = ref('');
const byokEmail = ref('');
const showByokSecret = ref(false);
const showByokInfo = ref(false);
const rememberByok = ref(true);
const embedByokInCode = ref(false);

const activeSourceObj = computed(() => getSourceById(activeSourceId.value));
const filteredExtMetrics = computed(() => {
  const list = activeSourceObj.value?.metrics || [];
  const q = extMetricSearch.value.trim().toLowerCase();
  if (!q) return list;
  return list.filter((m) => `${m.title} ${m.id} ${m.group}`.toLowerCase().includes(q));
});
const selectedExtMetric = computed(
  () => (activeSourceObj.value?.metrics || []).find((m) => m.id === selectedExtMetricId.value) || null
);
const activeKeyMode = computed(() => metricNeedsKey(activeSourceObj.value, selectedExtMetric.value));
const hasValidByok = computed(() => {
  if (activeKeyMode.value !== 'required') return true;
  if (!byokKey.value.trim()) return false;
  if (activeSourceObj.value?.keyConfig?.needsEmail && !byokEmail.value.trim()) return false;
  return true;
});
const showExternalYears = computed(() => {
  if (activeSourceId.value === 'census') return true;
  if (activeSourceId.value === 'epa' && selectedExtMetric.value?.needsKey) return true;
  return false;
});
const canRunQuery = computed(() =>
  activeSourceId.value === 'nmibis' ? Boolean(selectedBuilder.value) : Boolean(selectedExtMetric.value)
);
const activeDatasetTitle = computed(() =>
  activeSourceId.value === 'nmibis'
    ? selectedBuilder.value?.title || ''
    : `${activeSourceObj.value.short} — ${selectedExtMetric.value?.title || ''}`
);
const officialSourceLink = computed(() => {
  if (activeSourceId.value === 'nmibis') return selectedBuilder.value?.builder_url || '';
  return activeSourceObj.value?.keyConfig?.docsUrl || 'https://data.cdc.gov/';
});

function loadStoredByok() {
  try {
    const raw = localStorage.getItem(BYOK_STORAGE_KEY);
    if (raw) byokKeysMap.value = JSON.parse(raw) || {};
  } catch {
    byokKeysMap.value = {};
  }
}

function syncByokInputsForSource(sid) {
  const entry = byokKeysMap.value[sid] || {};
  byokKey.value = entry.key || '';
  byokEmail.value = entry.email || '';
  // Auto-open the friendly signup guide if this source/metric requires a key and none is entered yet
  showByokInfo.value = activeKeyMode.value === 'required' && !byokKey.value.trim();
}

function persistByokIfChecked() {
  const sid = activeSourceId.value;
  byokKeysMap.value = {
    ...byokKeysMap.value,
    [sid]: { key: byokKey.value.trim(), email: byokEmail.value.trim() },
  };
  try {
    if (rememberByok.value) {
      localStorage.setItem(BYOK_STORAGE_KEY, JSON.stringify(byokKeysMap.value));
    } else {
      const cleaned = { ...byokKeysMap.value };
      delete cleaned[sid];
      localStorage.setItem(BYOK_STORAGE_KEY, JSON.stringify(cleaned));
    }
  } catch {
    // Ignore storage limits
  }
}

function selectDataSource(sid) {
  activeSourceId.value = sid;
  extMetricSearch.value = '';
  liveError.value = '';
  const src = getSourceById(sid);
  if (sid !== 'nmibis') {
    selectedExtMetricId.value = src.metrics?.[0]?.id || '';
    if (src.defaultYears?.length) extSelectedYears.value = [...src.defaultYears];
    syncByokInputsForSource(sid);
  }
}

function toggleExtYear(yVal) {
  if (extSelectedYears.value.includes(yVal)) {
    if (extSelectedYears.value.length > 1) {
      extSelectedYears.value = extSelectedYears.value.filter((y) => y !== yVal);
    }
  } else {
    extSelectedYears.value = [...extSelectedYears.value, yVal].sort().reverse().slice(0, 5);
  }
}

watch(selectedExtMetric, () => {
  if (activeSourceId.value !== 'nmibis') {
    showByokInfo.value = activeKeyMode.value === 'required' && !byokKey.value.trim();
  }
});

const downloadMenuOpen = ref(false);
const downloadMenuRef = ref(null);

function handleDownloadOutsideClick(e) {
  if (!downloadMenuOpen.value) return;
  if (downloadMenuRef.value && !downloadMenuRef.value.contains(e.target)) {
    downloadMenuOpen.value = false;
  }
}

function handleDownloadKeydown(e) {
  if (e.key === 'Escape' && downloadMenuOpen.value) {
    downloadMenuOpen.value = false;
  }
}

watch(outputMode, () => {
  downloadMenuOpen.value = false;
});

onMounted(() => {
  loadStoredByok();
  loadQueryHistory();
  document.addEventListener('pointerdown', handleDownloadOutsideClick);
  document.addEventListener('keydown', handleDownloadKeydown);
});

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', handleDownloadOutsideClick);
  document.removeEventListener('keydown', handleDownloadKeydown);
});

// Live Relay State
const runningLive = ref(false);
const liveResult = ref(null);
const liveError = ref('');
const activeLiveSlice = ref('');

// Multi-Measure & Composite Scale State
const SCALE_METHODS = [
  { id: 'sum', label: 'Sum', tip: 'Weighted sum across selected measures (best for additive sub-groups like language categories)' },
  { id: 'mean', label: 'Mean', tip: 'Weighted average across selected measures' },
  { id: 'minmax', label: '0–100 Scale', tip: 'Normalize each measure 0–100 across counties, then take weighted average' },
  { id: 'zscore', label: 'Z-Score', tip: 'Standardize each measure (mean=0, SD=1) before averaging — ideal for mixed units' },
];

const SCALE_PRESETS = [
  {
    id: 'english-scale',
    label: 'English < Very Well (4 Languages)',
    method: 'sum',
    items: [
      { path: 'acs/ACSSocial/SpanNoEn.html', shortLabel: 'Spanish (< Very Well)', weight: 1, reverse: false },
      { path: 'acs/ACSSocial/OthrNoEn.html', shortLabel: 'Other / Indigenous (< Very Well)', weight: 1, reverse: false },
      { path: 'acs/ACSSocial/AsiaNoEn.html', shortLabel: 'Asian / Pacific Isl. (< Very Well)', weight: 1, reverse: false },
      { path: 'acs/ACSSocial/EuroNoEn.html', shortLabel: 'Indo-European (< Very Well)', weight: 1, reverse: false },
    ],
  },
  {
    id: 'youth-activity',
    label: 'Youth Activity Scale (0/5/7d)',
    method: 'minmax',
    items: [
      { path: 'yrrs/PhysPA0/PhysPA0.html', shortLabel: 'Active 0 Days/Wk', weight: 1, reverse: true },
      { path: 'yrrs/PhysPA5/PhysPA5.html', shortLabel: 'Active 5+ Days/Wk', weight: 1, reverse: false },
      { path: 'yrrs/PhysPA7/PhysPA7.html', shortLabel: 'Active 7 Days/Wk', weight: 1, reverse: false },
    ],
  },
  {
    id: 'birthweight-scale',
    label: 'Birthweight Scale',
    method: 'mean',
    items: [
      { path: 'birth/BirthCntyBrthWt/BirthWtLowVLow.html', shortLabel: 'Low Birthweight (<2,500g)', weight: 1, reverse: false },
      { path: 'birth/BirthCntyBrthWt/BirthWtVeryLow.html', shortLabel: 'Very Low (<1,500g)', weight: 1, reverse: false },
    ],
  },
];

const scaleMeasures = ref([]);
const scaleMethod = ref('sum');
const activePresetId = ref('');
const multiResult = ref(null);
const multiProgressText = ref('');
const multiMapLayer = ref('__scale__');

const isMultiMeasureMode = computed(
  () => activeSourceId.value === 'nmibis' && scaleMeasures.value.length >= 2
);

function shortenMeasureTitle(title) {
  return String(title || '')
    .replace(/^American Community Survey\s*-\s*/i, '')
    .replace(/^New Mexico's Behavioral Risk Factor Surveillance System \(BRFSS\) Data\s*-\s*/i, '')
    .replace(/^YRRS Data Queries \(Odd-Numbered Years\)\s*-\s*/i, '')
    .replace(/^Birth Data\s*-\s*/i, '')
    .replace(/^Mortality Indicators\s*-\s*/i, '')
    .replace(/^Estimated Population Counts by County\s*-\s*/i, '')
    .slice(0, 44);
}

function addCurrentMeasureToScale() {
  const b = selectedBuilder.value;
  if (!b || scaleMeasures.value.length >= 6) return;
  if (scaleMeasures.value.some((m) => m.path === b.path)) return;
  activePresetId.value = '';
  scaleMeasures.value.push({
    path: b.path,
    title: b.title,
    shortLabel: shortenMeasureTitle(b.title),
    weight: 1,
    reverse: false,
  });
}

function removeScaleMeasure(path) {
  activePresetId.value = '';
  scaleMeasures.value = scaleMeasures.value.filter((m) => m.path !== path);
  if (scaleMeasures.value.length < 2) {
    multiResult.value = null;
  }
}

function clearScaleMeasures() {
  activePresetId.value = '';
  scaleMeasures.value = [];
  multiResult.value = null;
  multiMapLayer.value = '__scale__';
}

function applyScalePreset(preset) {
  const builders = props.schemaIndex?.builders || [];
  const resolved = preset.items
    .map((it) => {
      const b = builders.find((x) => x.path === it.path);
      if (!b) return null;
      return {
        path: b.path,
        title: b.title,
        shortLabel: it.shortLabel || shortenMeasureTitle(b.title),
        weight: it.weight ?? 1,
        reverse: Boolean(it.reverse),
      };
    })
    .filter(Boolean);
  if (resolved.length < 2) {
    emit('toast', 'Preset builders are not indexed in this schema.');
    return;
  }
  activePresetId.value = preset.id;
  scaleMethod.value = preset.method || 'sum';
  scaleMeasures.value = resolved;
  selectedPath.value = resolved[0].path;
  geoMode.value = 'GeoCnty';
  rowDim.value = 'GeoProxy';
  colDim.value = 'None';
  multiResult.value = null;
  multiMapLayer.value = '__scale__';
  emit('toast', `Loaded ${resolved.length}-measure scale: ${preset.label}`);
}

const scaleMeasureEntries = computed(() => {
  const builders = props.schemaIndex?.builders || [];
  return scaleMeasures.value
    .map((m) => {
      const builder = builders.find((b) => b.path === m.path);
      return builder ? { ...m, builder, label: m.shortLabel } : null;
    })
    .filter(Boolean);
});

// Query History & Outdated State (capped in localStorage)
const QUERY_HISTORY_KEY = 'nm-sibi-query-history-v1';
const MAX_QUERY_HISTORY = 12;
const MAX_CACHED_RESULT_BYTES = 120_000;
const MAX_TOTAL_HISTORY_BYTES = 900_000;

const queryHistory = ref([]);
const historyExpanded = ref(false);
const lastExecutedSnapshot = ref(null);
const lastExecutedSignature = ref('');
const lastExecutedMeta = ref(null);
let restoringSnapshot = false;

function buildQuerySnapshot() {
  const isIbis = activeSourceId.value === 'nmibis';
  const sortedCounties = [...selectedCountyFips.value].sort();
  const sortedDemo = {};
  for (const k of Object.keys(demoFilters.value || {}).sort()) {
    const vals = [...(demoFilters.value[k] || [])].sort();
    if (vals.length) sortedDemo[k] = vals;
  }
  return {
    sourceId: activeSourceId.value,
    module: isIbis ? selectedModule.value : '',
    path: isIbis ? selectedPath.value : '',
    extMetricId: isIbis ? '' : selectedExtMetricId.value,
    placesValueType: activeSourceId.value === 'places' ? placesValueType.value : '',
    geoMode: isIbis ? geoMode.value : 'GeoCnty',
    selectedCountyFips: sortedCounties,
    years: isIbis
      ? [...selectedYears.value]
      : showExternalYears.value
        ? [...extSelectedYears.value]
        : [],
    rowDim: isIbis ? rowDim.value : '',
    colDim: isIbis ? colDim.value : '',
    demoFilters: isIbis ? sortedDemo : {},
  };
}

const currentQuerySignature = computed(() => JSON.stringify(buildQuerySnapshot()));

const isResultOutdated = computed(() =>
  Boolean(
    liveResult.value &&
      lastExecutedSignature.value &&
      currentQuerySignature.value !== lastExecutedSignature.value
  )
);

const canGoToPreviousQuery = computed(() => {
  if (isResultOutdated.value && lastExecutedSnapshot.value) return true;
  return queryHistory.value.some((item) => item.signature !== lastExecutedSignature.value);
});

function loadQueryHistory() {
  try {
    const raw = localStorage.getItem(QUERY_HISTORY_KEY);
    if (!raw) return;
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) {
      queryHistory.value = parsed
        .filter((item) => item && item.snapshot && item.signature)
        .slice(0, MAX_QUERY_HISTORY);
    }
  } catch {
    queryHistory.value = [];
  }
}

function saveQueryHistory(entries) {
  const trimmed = entries.slice(0, MAX_QUERY_HISTORY).map((item) => {
    const copy = { ...item };
    if (copy.result) {
      try {
        if (JSON.stringify(copy.result).length > MAX_CACHED_RESULT_BYTES) {
          copy.result = null;
        }
      } catch {
        copy.result = null;
      }
    }
    return copy;
  });

  // Enforce a total localStorage byte budget by shedding oldest cached payloads first
  let serialized = JSON.stringify(trimmed);
  for (let i = trimmed.length - 1; i >= 0 && serialized.length > MAX_TOTAL_HISTORY_BYTES; i -= 1) {
    if (trimmed[i].result) {
      trimmed[i] = { ...trimmed[i], result: null };
      serialized = JSON.stringify(trimmed);
    }
  }

  try {
    localStorage.setItem(QUERY_HISTORY_KEY, serialized);
  } catch {
    // Quota fallback: persist lightweight query parameters only (no result payloads)
    try {
      const lite = trimmed.map((item) => ({ ...item, result: null }));
      localStorage.setItem(QUERY_HISTORY_KEY, JSON.stringify(lite));
    } catch {
      // Ignore if storage is disabled
    }
  }
}

function recordQueryHistory(snapshot, signature, data, meta) {
  const entry = {
    id: `${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
    signature,
    snapshot,
    sourceShort: activeSourceObj.value.short,
    title: meta.title || data.title || 'Query',
    summary: meta.summary || '',
    recordCount: data.record_count ?? (data.records?.length || 0),
    ranAt: new Date().toISOString(),
    result: data,
  };
  const next = [entry, ...queryHistory.value.filter((item) => item.signature !== signature)].slice(
    0,
    MAX_QUERY_HISTORY
  );
  queryHistory.value = next;
  saveQueryHistory(next);
}

async function applyQuerySnapshot(snap) {
  if (!snap) return;
  restoringSnapshot = true;
  try {
    activeSourceId.value = snap.sourceId || 'nmibis';
    builderSearch.value = '';
    extMetricSearch.value = '';
    if (activeSourceId.value === 'nmibis') {
      selectedModule.value = snap.module || 'all';
      selectedPath.value = snap.path || selectedPath.value;
    } else {
      selectedExtMetricId.value = snap.extMetricId || '';
      if (snap.placesValueType) placesValueType.value = snap.placesValueType;
      syncByokInputsForSource(activeSourceId.value);
    }
    await nextTick();

    selectedCountyFips.value = Array.isArray(snap.selectedCountyFips) ? [...snap.selectedCountyFips] : [];
    if (activeSourceId.value === 'nmibis') {
      geoMode.value = snap.geoMode || 'GeoCnty';
      if (Array.isArray(snap.years) && snap.years.length) {
        selectedYears.value = [...snap.years];
      }
      if (snap.rowDim) rowDim.value = snap.rowDim;
      if (snap.colDim) colDim.value = snap.colDim;
      demoFilters.value = snap.demoFilters ? JSON.parse(JSON.stringify(snap.demoFilters)) : {};
    } else if (Array.isArray(snap.years) && snap.years.length) {
      extSelectedYears.value = [...snap.years];
    }
    await nextTick();
  } finally {
    restoringSnapshot = false;
  }
}

async function restoreHistoryEntry(item) {
  if (!item?.snapshot) return;
  downloadMenuOpen.value = false;
  liveError.value = '';
  outputMode.value = 'results';
  await applyQuerySnapshot(item.snapshot);
  if (item.result) {
    liveResult.value = item.result;
    lastExecutedSnapshot.value = item.snapshot;
    lastExecutedSignature.value = item.signature;
    lastExecutedMeta.value = { title: item.title, summary: item.summary };
    emit('toast', `Restored query: ${item.title}`);
  } else {
    await runLiveQuery();
  }
}

async function goToPreviousQuery() {
  if (isResultOutdated.value && lastExecutedSnapshot.value) {
    await applyQuerySnapshot(lastExecutedSnapshot.value);
    emit('toast', 'Returned to the previous query for these results.');
    return;
  }
  const prev = queryHistory.value.find((item) => item.signature !== lastExecutedSignature.value);
  if (prev) {
    await restoreHistoryEntry(prev);
  }
}

function clearQueryHistory() {
  queryHistory.value = [];
  historyExpanded.value = false;
  try {
    localStorage.removeItem(QUERY_HISTORY_KEY);
  } catch {
    // Ignore storage errors
  }
  emit('toast', 'Cleared local query history.');
}

function formatHistoryTime(iso) {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    return d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  } catch {
    return '';
  }
}

function shortModuleTitle(key, fallback) {
  return MODULE_SHORT[key] || fallback;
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

const sortedCounties = computed(() =>
  [...(props.geo?.counties || [])].sort((a, b) => a.name.localeCompare(b.name))
);

const filteredBuilders = computed(() => {
  const list = props.schemaIndex?.builders || [];
  const q = builderSearch.value.trim().toLowerCase();
  return list
    .filter((b) => {
      if (selectedModule.value !== 'all' && b.module !== selectedModule.value) return false;
      if (q && !`${b.title} ${b.path} ${b.module}`.toLowerCase().includes(q)) return false;
      return true;
    })
    .sort((a, b) => Number(b.verified_schema) - Number(a.verified_schema) || a.title.localeCompare(b.title));
});

watch(
  filteredBuilders,
  (list) => {
    if (restoringSnapshot || !list.length) return;
    if (!selectedPath.value || !list.some((b) => b.path === selectedPath.value)) {
      const pref =
        list.find((b) => b.path === 'mort/Indicator/Alcohol.html') ||
        list.find((b) => b.verified_schema) ||
        list[0];
      selectedPath.value = pref.path;
    }
  },
  { immediate: true }
);

const selectedBuilder = computed(
  () => (props.schemaIndex?.builders || []).find((b) => b.path === selectedPath.value) || null
);

const availableYears = computed(() => {
  const yrs = selectedBuilder.value?.years;
  return yrs?.length ? yrs : DEFAULT_YEARS;
});

const geoChoices = computed(() => {
  const proxies = selectedBuilder.value?.geo_proxies?.length
    ? selectedBuilder.value.geo_proxies
    : ['GeoCnty', 'GeoRegion', 'GeoUrbanRur', 'GeoState'];
  return proxies.filter((p) => GEO_LABELS[p]).map((p) => ({ id: p, label: GEO_LABELS[p] }));
});

const availableCatDims = computed(() => {
  const dims = selectedBuilder.value?.cat_dims;
  if (dims?.length) return dims;
  return [
    ['GeoProxy', 'Geographic Area(s)'],
    ['YearProxy', 'Year(s)'],
    ['RacEthDOH', 'Race / Ethnicity (NMDOH 5-Group)'],
    ['Sex', 'Sex'],
  ];
});

const availableSerDims = computed(() => {
  const dims = selectedBuilder.value?.ser_dims;
  if (dims?.length) return dims;
  return availableCatDims.value;
});

const builderDemographics = computed(() => selectedBuilder.value?.demographics || []);

watch(selectedBuilder, (b) => {
  if (restoringSnapshot || !b) return;
  demoFilters.value = {};
  const yrs = availableYears.value.map((y) => y[0]);
  selectedYears.value = yrs.slice(0, Math.min(5, yrs.length));
  if (!geoChoices.value.some((g) => g.id === geoMode.value)) {
    geoMode.value = geoChoices.value[0]?.id || 'GeoState';
  }
  const catIds = availableCatDims.value.map((d) => d[0]);
  if (!catIds.includes(rowDim.value)) rowDim.value = catIds[0] || 'GeoProxy';
  const serIds = availableSerDims.value.map((d) => d[0]);
  if (colDim.value !== 'None' && !serIds.includes(colDim.value)) {
    colDim.value = serIds.find((id) => id !== rowDim.value) || 'None';
  }
});

function toggleCounty(fips) {
  selectedCountyFips.value = selectedCountyFips.value.includes(fips)
    ? selectedCountyFips.value.filter((f) => f !== fips)
    : [...selectedCountyFips.value, fips];
}

function applyRegionPreset(preset) {
  const list = sortedCounties.value;
  if (preset === 'frontier') selectedCountyFips.value = list.filter((c) => c.is_frontier).map((c) => c.fips);
  else if (preset === 'metro') selectedCountyFips.value = list.filter((c) => c.is_metro).map((c) => c.fips);
  else if (preset === 'nw') selectedCountyFips.value = list.filter((c) => /northwest/i.test(c.region)).map((c) => c.fips);
  else if (preset === 'ne') selectedCountyFips.value = list.filter((c) => /northeast/i.test(c.region)).map((c) => c.fips);
  else if (preset === 'se') selectedCountyFips.value = list.filter((c) => /southeast/i.test(c.region)).map((c) => c.fips);
}

function toggleYear(yVal) {
  if (selectedYears.value.includes(yVal)) {
    if (selectedYears.value.length > 1) selectedYears.value = selectedYears.value.filter((y) => y !== yVal);
  } else {
    selectedYears.value = [...selectedYears.value, yVal];
  }
}

function selectYearPreset(mode) {
  const yrs = availableYears.value.map((y) => y[0]);
  if (mode === 'all') selectedYears.value = [...yrs];
  else if (mode === 'post2020') {
    const p = yrs.filter((y) => {
      const m = y.match(/(?:19|20)\d{2}/);
      return m && Number(m[0]) >= 2020;
    });
    selectedYears.value = p.length ? p : yrs.slice(0, 5);
  } else {
    selectedYears.value = yrs.slice(0, mode);
  }
}

function toggleDemoFilter(dimName, val) {
  const cur = demoFilters.value[dimName] || [];
  demoFilters.value = {
    ...demoFilters.value,
    [dimName]: cur.includes(val) ? cur.filter((v) => v !== val) : [...cur, val],
  };
}

const queryConfig = computed(() => ({
  geoMode: geoMode.value,
  selectedCountyFips: selectedCountyFips.value,
  yearDim: selectedBuilder.value?.year_dim || 'Year',
  years: selectedYears.value,
  demoFilters: demoFilters.value,
  rowDim: rowDim.value,
  colDim: colDim.value,
}));

const activeLangMeta = computed(() => LANGS.find((l) => l.id === activeLang.value) || LANGS[0]);

const generatedCode = computed(() => {
  if (activeSourceId.value !== 'nmibis') {
    return generateExternalCode(
      activeLang.value,
      activeSourceObj.value,
      selectedExtMetric.value,
      {
        metricId: selectedExtMetricId.value,
        years: extSelectedYears.value,
        selectedCountyFips: selectedCountyFips.value,
        valueType: placesValueType.value,
      },
      {
        includeKey: embedByokInCode.value,
        apiKey: byokKey.value,
        apiEmail: byokEmail.value,
      }
    );
  }
  if (!selectedBuilder.value) return '# Select an NM-IBIS dataset to generate code.';
  if (isMultiMeasureMode.value && scaleMeasureEntries.value.length >= 2) {
    const presetObj = SCALE_PRESETS.find((p) => p.id === activePresetId.value);
    return generateMultiMeasureCode(activeLang.value, scaleMeasureEntries.value, queryConfig.value, {
      method: scaleMethod.value,
      label: presetObj?.label || `Custom ${scaleMeasureEntries.value.length}-Measure Scale`,
    });
  }
  if (activeLang.value === 'python') return generatePythonCode(selectedBuilder.value, queryConfig.value);
  if (activeLang.value === 'r') return generateRCode(selectedBuilder.value, queryConfig.value);
  if (activeLang.value === 'sas') return generateSasCode(selectedBuilder.value, queryConfig.value);
  return generateCurlCode(selectedBuilder.value, queryConfig.value);
});

const rowDimLabel = computed(
  () => availableCatDims.value.find((d) => d[0] === rowDim.value)?.[1] || rowDim.value
);
const colDimLabel = computed(() =>
  colDim.value === 'None'
    ? 'None'
    : availableSerDims.value.find((d) => d[0] === colDim.value)?.[1] || colDim.value
);

const geoLabelText = computed(() => {
  if (geoMode.value === 'GeoCnty') {
    return selectedCountyFips.value.length ? `${selectedCountyFips.value.length} selected counties` : 'All 33 NM counties';
  }
  return GEO_LABELS[geoMode.value] || geoMode.value;
});

const yearsLabelText = computed(() => {
  const yrs = selectedYears.value;
  if (!yrs.length) return 'All';
  if (yrs.length <= 3) return yrs.join(', ');
  return `${yrs[yrs.length - 1]}–${yrs[0]} (${yrs.length} periods)`;
});

const selectionSummaryText = computed(() => {
  if (activeSourceId.value !== 'nmibis') {
    const cntyTxt = selectedCountyFips.value.length ? `${selectedCountyFips.value.length} selected counties` : 'All 33 NM counties';
    const yrTxt = showExternalYears.value ? extSelectedYears.value.join(', ') : 'Latest release';
    return `${cntyTxt} · ${yrTxt}`;
  }
  return `${geoLabelText.value} · ${yearsLabelText.value}`;
});

// ── Live Relay Execution (NM-IBIS + External Federal Databases) ──
async function runLiveQuery() {
  if (!canRunQuery.value) return;
  downloadMenuOpen.value = false;
  outputMode.value = 'results';
  runningLive.value = true;
  liveError.value = '';
  multiProgressText.value = '';

  // Multi-measure polite sequential execution
  if (isMultiMeasureMode.value && scaleMeasureEntries.value.length >= 2) {
    try {
      const fetched = [];
      const entries = scaleMeasureEntries.value;
      for (let i = 0; i < entries.length; i++) {
        const entry = entries[i];
        multiProgressText.value = `Fetching ${i + 1}/${entries.length}: ${entry.shortLabel}...`;
        const b = entry.builder;
        const bYears = b.years?.length ? b.years.map((y) => y[0]) : selectedYears.value;
        const useYears = selectedYears.value.filter((y) => bYears.includes(y));
        const cfg = {
          ...queryConfig.value,
          yearDim: b.year_dim || 'Year',
          years: useYears.length ? useYears : bYears.slice(0, Math.min(3, bYears.length)),
          colDim: 'None',
        };
        const url = buildRelayQueryUrl(b, cfg, '/api/query');
        const res = await fetch(url);
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          throw new Error(`${entry.shortLabel}: ${data.detail || `HTTP ${res.status}`}`);
        }
        fetched.push({
          path: b.path,
          title: b.title,
          shortLabel: entry.shortLabel,
          official_builder_url: data.official_builder_url || b.builder_url,
          cache_status: data.cache_status || 'OK',
          records: data.records || [],
        });
      }
      multiResult.value = {
        fetched_at: new Date().toISOString(),
        measures: fetched,
      };
      multiMapLayer.value = '__scale__';
      emit('toast', `Combined ${fetched.length} official NM-IBIS measures into live scale.`);
    } catch (err) {
      liveError.value = err.message || 'Could not complete multi-measure query.';
    } finally {
      runningLive.value = false;
      multiProgressText.value = '';
    }
    return;
  }

  multiResult.value = null;
  const snapshot = buildQuerySnapshot();
  const signature = JSON.stringify(snapshot);
  const meta = {
    title: activeDatasetTitle.value,
    summary: selectionSummaryText.value,
  };
  try {
    let url = '';
    const headers = {};
    if (activeSourceId.value === 'nmibis') {
      url = buildRelayQueryUrl(selectedBuilder.value, queryConfig.value, '/api/query');
    } else {
      url = buildExternalRelayUrl(
        activeSourceId.value,
        {
          metricId: selectedExtMetricId.value,
          years: showExternalYears.value ? extSelectedYears.value : [],
          selectedCountyFips: selectedCountyFips.value,
          valueType: placesValueType.value,
        },
        '/api/external/query'
      );
      if (byokKey.value.trim()) headers['X-Api-Key'] = byokKey.value.trim();
      if (byokEmail.value.trim()) headers['X-Api-Email'] = byokEmail.value.trim();
    }
    const res = await fetch(url, { headers });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (res.status === 401 && activeKeyMode.value === 'required') {
        showByokInfo.value = true;
      }
      throw new Error(data.detail || `Relay returned HTTP ${res.status}`);
    }
    liveResult.value = data;
    lastExecutedSnapshot.value = snapshot;
    lastExecutedSignature.value = signature;
    lastExecutedMeta.value = { title: meta.title || data.title, summary: meta.summary };
    recordQueryHistory(snapshot, signature, data, lastExecutedMeta.value);
    emit('toast', `Fetched ${data.record_count} official ${activeSourceObj.value.short} rows (${data.cache_status}).`);
  } catch (err) {
    liveError.value = err.message || 'Could not reach live query relay.';
  } finally {
    runningLive.value = false;
  }
}

// ── Live Result Visualization & Strict Statistical Guardrails ──
const hasSeriesCol = computed(() =>
  (liveResult.value?.records || []).some((r) => r.series_title || r.series_code)
);

const liveCountyRows = computed(() =>
  (liveResult.value?.records || []).filter((r) => Boolean(r.fips))
);

const liveSliceChoices = computed(() => {
  const set = new Set();
  for (const r of liveCountyRows.value) {
    const isCatCnty = String(r.category_code || '').startsWith('GeoCnty.');
    const slice = isCatCnty ? r.series_title || r.constant_title : r.category_title || r.constant_title;
    if (slice) set.add(slice);
  }
  return [...set].sort().reverse();
});

watch(liveSliceChoices, (choices) => {
  activeLiveSlice.value = choices[0] || '';
});

const liveCountyByFips = computed(() => {
  const map = {};
  for (const r of liveCountyRows.value) {
    const isCatCnty = String(r.category_code || '').startsWith('GeoCnty.');
    const slice = isCatCnty ? r.series_title || r.constant_title : r.category_title || r.constant_title;
    if (activeLiveSlice.value && slice && slice !== activeLiveSlice.value) continue;
    map[r.fips] = r;
  }
  return map;
});

const PALETTE = ['#eff6ff', '#bfdbfe', '#60a5fa', '#2563eb', '#1e3a8a'];

const liveColorBins = computed(() => {
  const vals = Object.values(liveCountyByFips.value)
    .map((r) => r.value)
    .filter((v) => v != null && Number.isFinite(v))
    .sort((a, b) => a - b);
  if (!vals.length) return [];
  const q = (p) => vals[Math.min(vals.length - 1, Math.floor(p * vals.length))];
  const b = [vals[0], q(0.2), q(0.4), q(0.6), q(0.8), vals[vals.length - 1]];
  return PALETTE.map((color, i) => ({
    color,
    max: b[i + 1],
    label: `${shortNum(b[i])}–${shortNum(b[i + 1])}`,
  }));
});

function liveCountyFill(fips) {
  const r = liveCountyByFips.value[fips];
  if (!r || r.value == null || !liveColorBins.value.length) return effectiveDark.value ? '#334155' : '#e2e8f0';
  for (let i = 0; i < liveColorBins.value.length; i++) {
    if (r.value <= liveColorBins.value[i].max || i === liveColorBins.value.length - 1) return liveColorBins.value[i].color;
  }
  return PALETTE[2];
}

function liveLabelColor(fips) {
  const f = liveCountyFill(fips);
  return f === '#2563eb' || f === '#1e3a8a' ? '#ffffff' : '#0f172a';
}

function liveHaloColor(fips) {
  const f = liveCountyFill(fips);
  return f === '#2563eb' || f === '#1e3a8a' ? 'rgba(15,23,42,0.72)' : 'rgba(255,255,255,0.88)';
}

function liveCountyTitle(fips, name) {
  const r = liveCountyByFips.value[fips];
  if (!r) return `${name} County: Not in query`;
  if (r.suppression_state === 'suppressed') return `${name} County: Suppressed (**) for confidentiality/small numbers`;
  if (r.value == null) return `${name} County: No Data`;
  return `${name} County: ${fmtNum(r.value)}${r.lcl != null ? ` (95% CI: ${fmtNum(r.lcl)}–${fmtNum(r.ucl)})` : ''}`;
}

function measureTypeLabel(mt) {
  const m = {
    age_adjusted: 'Age-Adjusted Rate',
    crude_rate: 'Crude Rate',
    survey_weighted: 'Survey-Weighted (BRFSS/YRRS/PRAMS)',
    count: 'Raw Count',
    acs: 'ACS Estimate',
  };
  return m[mt] || 'Official NM-IBIS Measure';
}

const statGuardrailNote = computed(() => {
  const mt = liveResult.value?.measure_type;
  if (mt === 'age_adjusted') {
    return 'Values are direct age-adjusted rates (US 2000 Standard). Auto-crude pooling is disabled to prevent mixing crude and age-adjusted estimators.';
  }
  if (mt === 'survey_weighted') {
    return 'Values are complex survey-weighted estimates (Taylor-series variance). Poisson pooling is disabled to preserve design-effect accuracy.';
  }
  if (mt === 'acs') {
    return 'ACS estimates carry 90% margins of error and cannot be pooled via Poisson counts.';
  }
  return '';
});

function fmtNum(v) {
  if (v == null || !Number.isFinite(v)) return '—';
  return Math.abs(v) >= 1000 ? Math.round(v).toLocaleString() : v.toFixed(1);
}

function shortNum(v) {
  if (v == null || !Number.isFinite(v)) return '';
  if (Math.abs(v) >= 100000) return `${(v / 1000).toFixed(0)}k`;
  if (Math.abs(v) >= 1000) return `${(v / 1000).toFixed(1)}k`;
  return Math.abs(v) >= 100 ? String(Math.round(v)) : v.toFixed(1);
}

// ── Multi-Format Exports ──
function slugBase() {
  if (activeSourceId.value !== 'nmibis') {
    return `${activeSourceId.value}_${selectedExtMetricId.value || 'query'}`
      .replace(/[^a-zA-Z0-9]+/g, '_')
      .toLowerCase();
  }
  return (selectedBuilder.value?.path || 'nm_ibis_query')
    .replace(/\.html$/i, '')
    .replace(/[^a-zA-Z0-9]+/g, '_')
    .toLowerCase();
}

function exportLiveRawCsv() {
  if (!liveResult.value) return;
  const headers = [
    'builder_path', 'title', 'measure_type', 'category_code', 'category_title', 'fips',
    'series_code', 'series_title', 'period', 'value', 'value_title', 'lcl_95', 'ucl_95',
    'numerator', 'denominator', 'suppression_state', 'official_builder_url',
  ];
  const rows = liveResult.value.records.map((r) => [
    liveResult.value.builder_path, liveResult.value.title, liveResult.value.measure_type,
    r.category_code, r.category_title, r.fips || '', r.series_code, r.series_title,
    r.constant_title || '', r.value ?? '', r.value_title || '', r.lcl ?? '', r.ucl ?? '',
    r.numerator ?? '', r.denominator ?? '', r.suppression_state, liveResult.value.official_builder_url,
  ]);
  triggerDownload(`${slugBase()}_raw.csv`, serializeCsv(headers, rows));
  emit('toast', `Exported ${rows.length} rows to Raw CSV.`);
}

function exportLiveTidyCsv() {
  if (!liveResult.value) return;
  const headers = ['category', 'fips', 'series', 'value', 'lcl_95', 'ucl_95', 'numerator', 'denominator', 'status'];
  const rows = liveResult.value.records.map((r) => [
    r.category_title || r.category_code, r.fips || '', r.series_title || r.constant_title || '',
    r.value ?? '', r.lcl ?? '', r.ucl ?? '', r.numerator ?? '', r.denominator ?? '', r.suppression_state,
  ]);
  triggerDownload(`${slugBase()}_tidy.csv`, serializeCsv(headers, rows));
  emit('toast', `Exported ${rows.length} rows to Tidy CSV (ready for R/Python).`);
}

function exportLiveJson() {
  if (!liveResult.value) return;
  triggerDownload(
    `${slugBase()}.json`,
    JSON.stringify(liveResult.value, null, 2),
    'application/json;charset=utf-8;'
  );
  emit('toast', 'Downloaded structured JSON with provenance metadata.');
}

async function copyCode() {
  try {
    await navigator.clipboard.writeText(generatedCode.value);
    emit('toast', `Copied reproducible ${activeLangMeta.value.label} script to clipboard.`);
  } catch {
    emit('toast', 'Select and copy the script from the code panel.');
  }
}

function downloadCode() {
  if (!selectedBuilder.value) return;
  const fname = isMultiMeasureMode.value
    ? `nm_ibis_multi_measure_scale${activeLangMeta.value.ext}`
    : `${slugBase()}_nm_ibis${activeLangMeta.value.ext}`;
  triggerDownload(fname, generatedCode.value, activeLangMeta.value.mime);
  emit('toast', `Downloaded ${fname}.`);
}

// ── Multi-Measure Composite Scale Computation & Map/Export Helpers ──
const multiRowLabels = computed(() => {
  const labels = {};
  for (const m of multiResult.value?.measures || []) {
    for (const r of m.records || []) {
      const k = r.fips || r.category_code || r.category_title;
      if (k && !labels[k]) labels[k] = r.category_title || r.category_code || k;
    }
  }
  return labels;
});

const multiHasCountyFips = computed(() =>
  (multiResult.value?.measures || []).some((m) => (m.records || []).some((r) => Boolean(r.fips)))
);

const multiScale = computed(() => {
  if (!multiResult.value?.measures?.length) return null;
  const weightMap = Object.fromEntries(scaleMeasures.value.map((m) => [m.path, m]));
  const seriesList = multiResult.value.measures.map((m) => {
    const cfg = weightMap[m.path] || {};
    const valuesByKey = {};
    for (const r of m.records || []) {
      const k = r.fips || r.category_code || r.category_title;
      if (!k) continue;
      if (valuesByKey[k] === undefined && r.value != null) {
        valuesByKey[k] = r.value;
      }
    }
    return {
      key: m.path,
      label: m.shortLabel,
      weight: cfg.weight ?? 1,
      reverse: Boolean(cfg.reverse),
      valuesByKey,
    };
  });
  return computeCompositeScale(seriesList, { method: scaleMethod.value, minCoverage: 1 });
});

const multiMergedRows = computed(() => {
  if (!multiScale.value) return [];
  const labels = multiRowLabels.value;
  return Object.values(multiScale.value.byKey)
    .map((entry) => ({
      ...entry,
      label: labels[entry.key] || entry.key,
    }))
    .sort((a, b) => {
      if (a.score == null && b.score == null) return a.label.localeCompare(b.label);
      if (a.score == null) return 1;
      if (b.score == null) return -1;
      return b.score - a.score;
    });
});

function multiLayerLabel(layerKey) {
  const found = (multiResult.value?.measures || []).find((m) => m.path === layerKey);
  return found ? found.shortLabel : layerKey;
}

function multiCountyVal(fips) {
  const entry = multiScale.value?.byKey?.[fips];
  if (!entry) return null;
  if (multiMapLayer.value === '__scale__') return entry.score;
  return entry.components?.[multiMapLayer.value] ?? null;
}

const multiColorBins = computed(() => {
  const vals = (props.geo?.counties || [])
    .map((c) => multiCountyVal(c.fips))
    .filter((v) => v != null && Number.isFinite(v))
    .sort((a, b) => a - b);
  if (!vals.length) return [];
  const q = (p) => vals[Math.min(vals.length - 1, Math.floor(p * vals.length))];
  const b = [vals[0], q(0.2), q(0.4), q(0.6), q(0.8), vals[vals.length - 1]];
  return PALETTE.map((color, i) => ({
    color,
    max: b[i + 1],
    label: `${shortNum(b[i])}–${shortNum(b[i + 1])}`,
  }));
});

function multiCountyFill(fips) {
  const v = multiCountyVal(fips);
  if (v == null || !multiColorBins.value.length) return effectiveDark.value ? '#334155' : '#e2e8f0';
  for (let i = 0; i < multiColorBins.value.length; i++) {
    if (v <= multiColorBins.value[i].max || i === multiColorBins.value.length - 1) return multiColorBins.value[i].color;
  }
  return PALETTE[2];
}

function multiLabelColor(fips) {
  const f = multiCountyFill(fips);
  return f === '#2563eb' || f === '#1e3a8a' ? '#ffffff' : '#0f172a';
}

function multiHaloColor(fips) {
  const f = multiCountyFill(fips);
  return f === '#2563eb' || f === '#1e3a8a' ? 'rgba(15,23,42,0.72)' : 'rgba(255,255,255,0.88)';
}

function multiCountyTitle(fips, name) {
  const entry = multiScale.value?.byKey?.[fips];
  if (!entry) return `${name} County: No data`;
  const parts = [`${name} County — ${multiScale.value?.unitLabel}: ${entry.score ?? 'N/A'}`];
  for (const m of multiResult.value?.measures || []) {
    const cv = entry.components?.[m.path];
    parts.push(`${m.shortLabel}: ${cv != null ? fmtNum(cv) : 'N/A'}`);
  }
  return parts.join(' | ');
}

function exportMultiScaleCsv() {
  if (!multiResult.value || !multiMergedRows.value.length) return;
  const measures = multiResult.value.measures;
  const headers = [
    'rank',
    'key',
    'area',
    `composite_scale_${scaleMethod.value}`,
    ...measures.map((m) => m.shortLabel),
    'coverage',
  ];
  const rows = multiMergedRows.value.map((r) => [
    r.rank ?? '',
    r.key,
    r.label,
    r.score ?? '',
    ...measures.map((m) => r.components[m.path] ?? ''),
    `${r.coverage}/${r.totalMeasures}`,
  ]);
  triggerDownload(`nm_ibis_scale_${scaleMethod.value}.csv`, serializeCsv(headers, rows));
  emit('toast', `Exported ${rows.length} rows (${measures.length} measures + composite scale) to CSV.`);
}

function exportMultiScaleJson() {
  if (!multiResult.value) return;
  const payload = {
    scale_method: scaleMethod.value,
    scale_label: multiScale.value?.unitLabel,
    fetched_at: multiResult.value.fetched_at,
    measures: multiResult.value.measures.map((m) => ({
      path: m.path,
      title: m.title,
      short_label: m.shortLabel,
      official_builder_url: m.official_builder_url,
    })),
    rows: multiMergedRows.value,
  };
  triggerDownload(
    `nm_ibis_scale_${scaleMethod.value}.json`,
    JSON.stringify(payload, null, 2),
    'application/json;charset=utf-8;'
  );
  emit('toast', 'Downloaded multi-measure composite scale JSON.');
}
</script>
