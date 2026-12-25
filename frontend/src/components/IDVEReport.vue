
<script setup lang="ts">
import { computed, ref } from 'vue'

type IDVECheck = {
  name?: string
  field?: string
  status: string
  message?: string
  details?: Record<string, any>
  confidence?: number
  page?: number
}

type IDVEModule = {
  overall_status?: string
  checks?: IDVECheck[]
  pages?: Array<{
    page: number
    checks: IDVECheck[]
  }>
  quality_score?: number
  completeness_score?: number
  missing_fields?: string[]
  warnings?: string[]
  total_checks?: number
  passed_checks?: number
}

const props = defineProps<{
  report: any
  loading: boolean
  error: string
  documentId: string
}>()

const emit = defineEmits<{
  refresh: [documentId: string]
}>()

const expandedModules = ref<string[]>(['file_integrity'])

const moduleNames: Record<string, string> = {
  file_integrity: 'File Integrity',
  document_quality: 'Document Quality',
  completeness: 'Document Completeness',
  field_validation: 'Field Validation',
  tampering: 'Tampering Detection',
  qr_verification: 'QR Verification',
  digital_signature: 'Digital Signature'
}

const modules = computed(() =>
  Object.entries(
    props.report?.results?.modules || {}
  ) as [string, IDVEModule][]
)

function moduleChecks(module: IDVEModule): IDVECheck[] {
  const direct = module.checks || []

  const pages = (module.pages || []).flatMap(page =>
    (page.checks || []).map(check => ({
      ...check,
      page: page.page
    }))
  )

  return [...direct, ...pages]
}

const allChecks = computed(() =>
  modules.value.flatMap(([, module]) => moduleChecks(module))
)

const summary = computed(() => {
  const statuses = allChecks.value.map(check => check.status)

  return {
    total: statuses.length,
    passed: statuses.filter(s => s === 'passed').length,
    warning: statuses.filter(s => s === 'warning').length,
    failed: statuses.filter(s => ['failed', 'error'].includes(s)).length,
    notPerformed: statuses.filter(s => ['not_performed', 'not_applicable'].includes(s)).length,
    notDetected: statuses.filter(s => s === 'not_detected').length,
    present: statuses.filter(s => s === 'present').length,
    missing: statuses.filter(s => s === 'missing').length,
    uncertain: statuses.filter(s => s === 'uncertain').length
  }
})

function statusLabel(status?: string) {
  const labels: Record<string, string> = {
    passed: 'Passed',
    warning: 'Warning',
    failed: 'Failed',
    error: 'Error',
    not_performed: 'Not performed',
    not_applicable: 'Not applicable',
    not_detected: 'Not detected',
    present: 'Present',
    missing: 'Missing',
    uncertain: 'Needs review',
    incomplete: 'Incomplete'
  }

  return labels[status || ''] || status || 'Unknown'
}

function statusClass(status?: string) {
  if (['passed', 'present'].includes(status || '')) return 'success'
  if (['warning', 'uncertain', 'incomplete'].includes(status || '')) return 'warning'
  if (['failed', 'error', 'missing'].includes(status || '')) return 'danger'
  return 'neutral'
}

function moduleLabel(key: string) {
  return moduleNames[key] || key.replace(/_/g, ' ')
}

function checkLabel(check: IDVECheck) {
  return (check.name || check.field || 'Verification check')
    .replace(/_/g, ' ')
}

function moduleCount(module: IDVEModule) {
  const checks = moduleChecks(module)
  return {
    total: checks.length,
    passed: checks.filter(c => ['passed', 'present'].includes(c.status)).length,
    attention: checks.filter(c =>
      ['warning', 'failed', 'error', 'missing', 'uncertain'].includes(c.status)
    ).length
  }
}

function toggleModule(key: string) {
  expandedModules.value = expandedModules.value.includes(key)
    ? expandedModules.value.filter(item => item !== key)
    : [...expandedModules.value, key]
}

function detailLabel(value: string) {
  return value.replace(/_/g, ' ')
}

function downloadJson() {
  if (!props.report) return

  const json = JSON.stringify(props.report, null, 2)

  const blob = new Blob([json], {
    type: 'application/json;charset=utf-8'
  })

  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')

  const documentId = String(
    props.report.document_id || props.documentId || 'document'
  ).replace(/[^a-zA-Z0-9_-]/g, '_')

  const date = new Date().toISOString().slice(0, 10)

  link.href = url
  link.download = `DocuLens_IDVE_${documentId}_${date}.json`

  document.body.appendChild(link)
  link.click()
  link.remove()

  URL.revokeObjectURL(url)
}


async function downloadPdf() {
  if (!props.documentId || !props.report) return

  try {
    const response = await fetch(
      `/api/documents/${encodeURIComponent(props.documentId)}/report/pdf`
    )

    if (!response.ok) {
      const error = await response.json().catch(() => null)
      throw new Error(error?.detail || 'PDF download failed')
    }

    const blob = await response.blob()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')

    const documentId = String(props.documentId)
      .replace(/[^a-zA-Z0-9_-]/g, '_')

    const date = new Date().toISOString().slice(0, 10)

    link.href = url
    link.download = `DocuLens_Report_${documentId}_${date}.pdf`

    document.body.appendChild(link)
    link.click()
    link.remove()

    URL.revokeObjectURL(url)
  } catch (error) {
    console.error('PDF download error:', error)
    alert(error instanceof Error ? error.message : 'PDF download failed')
  }
}


</script>


<template>
  <section class="idve-report">
    <header class="idve-header">
      <div>
        <div class="idve-eyebrow">INTELLIGENT DOCUMENT VERIFICATION</div>
        <h3>IDVE Verification Report</h3>
        <p>Detailed results of every document verification test</p>
      </div>

      <div style="display: flex; gap: 8px; flex-wrap: wrap;">
<button
  class="idve-refresh"
  :disabled="!report || !documentId"
  @click="downloadPdf"
>
  Download PDF
</button>


        <button
          class="idve-refresh"
          :disabled="!report"
          @click="downloadJson"
        >
          Download JSON
        </button>

        <button
          class="idve-refresh"
          :disabled="loading"
          @click="emit('refresh', documentId)"
        >
          {{ loading ? 'Refreshing...' : 'Refresh IDVE' }}
        </button>
      </div>
    </header>

    <div v-if="loading" class="idve-empty">
      Loading verification results...
    </div>

    <div v-else-if="error" class="idve-error">
      {{ error }}
    </div>

    <div v-else-if="report">
      <div class="idve-overview">
        <div class="idve-overall">
          <span>Overall verification status</span>
          <strong :class="'idve-text-' + statusClass(report.overall_status)">
            {{ statusLabel(report.overall_status) }}
          </strong>
          <small>Recommendation: {{ report.results?.recommendation || '—' }}</small>
        </div>

        <div class="idve-stat">
          <strong>{{ summary.total }}</strong>
          <span>Total checks</span>
        </div>

        <div class="idve-stat success">
          <strong>{{ summary.passed }}</strong>
          <span>Passed</span>
        </div>

        <div class="idve-stat warning">
          <strong>{{ summary.warning }}</strong>
          <span>Warnings</span>
        </div>

        <div class="idve-stat danger">
          <strong>{{ summary.failed }}</strong>
          <span>Failed</span>
        </div>
      </div>

      <div class="idve-extra-stats">
        <span v-if="summary.present">✓ {{ summary.present }} fields present</span>
        <span v-if="summary.missing">! {{ summary.missing }} missing</span>
        <span v-if="summary.uncertain">! {{ summary.uncertain }} need review</span>
        <span v-if="summary.notPerformed">— {{ summary.notPerformed }} not performed</span>
        <span v-if="summary.notDetected">○ {{ summary.notDetected }} not detected</span>
      </div>

      <div class="idve-section-title">
        VERIFICATION MODULES
        <span>{{ modules.length }} modules</span>
      </div>

      <div class="idve-modules">
        <article
          v-for="[key, module] in modules"
          :key="key"
          class="idve-module"
        >
          <button
            class="idve-module-head"
            @click="toggleModule(key)"
          >
            <div class="idve-module-info">
              <strong>{{ moduleLabel(key) }}</strong>
              <small>
                {{ moduleCount(module).passed }}/{{ moduleCount(module).total }}
                checks passed or fields present
              </small>
            </div>

            <div class="idve-module-right">
              <span :class="'idve-badge ' + statusClass(module.overall_status)">
                {{ statusLabel(module.overall_status) }}
              </span>
              <span class="idve-chevron">
                {{ expandedModules.includes(key) ? '−' : '+' }}
              </span>
            </div>
          </button>

          <div v-if="expandedModules.includes(key)" class="idve-checks">
            <div
              v-for="(check, index) in moduleChecks(module)"
              :key="`${key}-${check.name || check.field}-${index}`"
              class="idve-check"
            >
              <div class="idve-check-top">
                <strong>{{ checkLabel(check) }}</strong>
                <span :class="'idve-badge ' + statusClass(check.status)">
                  {{ statusLabel(check.status) }}
                </span>
              </div>

              <p>{{ check.message || 'No additional explanation provided.' }}</p>

              <small v-if="check.page">
                Page {{ check.page }}
              </small>

              <small v-if="check.confidence != null">
                Confidence: {{ (check.confidence * 100).toFixed(1) }}%
              </small>

              <div
                v-if="check.details && Object.keys(check.details).length"
                class="idve-details"
              >
                <div
                  v-for="(value, detailKey) in check.details"
                  :key="detailKey"
                >
                  <span>{{ detailLabel(String(detailKey)) }}</span>
                  <b>{{ value }}</b>
                </div>
              </div>
            </div>

            <div v-if="!moduleChecks(module).length" class="idve-no-checks">
              No individual checks were performed for this module.
            </div>

            <div v-if="module.missing_fields?.length" class="idve-module-note">
              Missing fields: {{ module.missing_fields.join(', ') }}
            </div>

            <div v-if="module.warnings?.length" class="idve-module-note">
              {{ module.warnings.join(' · ') }}
            </div>

            <div v-if="module.quality_score != null" class="idve-score">
              Quality score: <strong>{{ module.quality_score }}%</strong>
            </div>

            <div v-if="module.completeness_score != null" class="idve-score">
              Completeness score: <strong>{{ module.completeness_score }}%</strong>
            </div>
          </div>
        </article>
      </div>

      <footer class="idve-footer">
        Engine version: {{ report.engine_version || report.results?.engine_version || '—' }}
        · Report ID: {{ report.id || '—' }}
      </footer>
    </div>

    <div v-else class="idve-empty">
      <strong>No IDVE report loaded</strong>
      <p>Refresh the report to load document verification results.</p>
      <button
        class="idve-refresh"
        @click="emit('refresh', documentId)"
      >
        Load verification report
      </button>
    </div>
  </section>
</template>


<style scoped>
.idve-report {
  margin: 20px 0;
  padding: 20px;
  border: 1px solid #e0e0ed;
  border-radius: 12px;
  background: linear-gradient(145deg, #f4f5fa, #f3f3f9);
  color: #191c2a;
}

.idve-header,
.idve-module-head,
.idve-check-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.idve-header {
  margin-bottom: 20px;
}

.idve-eyebrow {
  color: #5538df;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 1.3px;
}

.idve-header h3 {
  margin: 7px 0 4px;
  font-size: 16px;
}

.idve-header p,
.idve-module-info small,
.idve-overall small {
  color: #5a616f;
  font-size: 10px;
}

.idve-refresh {
  border: 1px solid #c4bfde;
  border-radius: 7px;
  padding: 9px 12px;
  background: #e8e6f3;
  color: #7f64e6;
  font-size: 10px;
  font-weight: 700;
  cursor: pointer;
}

.idve-refresh:disabled {
  opacity: .5;
  cursor: wait;
}

.idve-overview {
  display: grid;
  grid-template-columns: 1.5fr repeat(4, 1fr);
  gap: 9px;
}

.idve-overall,
.idve-stat {
  min-width: 0;
  padding: 13px;
  border: 1px solid #e3e6f0;
  border-radius: 9px;
  background: #f6f8fc;
}

.idve-overall span,
.idve-stat span {
  display: block;
  color: #5b6271;
  font-size: 9px;
}

.idve-overall strong {
  display: block;
  margin: 8px 0 5px;
  font-size: 17px;
  text-transform: capitalize;
}

.idve-stat strong {
  display: block;
  margin-bottom: 5px;
  font-size: 22px;
}

.idve-stat.success strong,
.idve-text-success { color: #26996d; }
.idve-stat.warning strong,
.idve-text-warning { color: #c68120; }
.idve-stat.danger strong,
.idve-text-danger { color: #d9233e; }
.idve-text-neutral { color: #404959; }

.idve-extra-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  padding: 13px 2px;
  color: #424856;
  font-size: 9px;
}

.idve-section-title {
  display: flex;
  justify-content: space-between;
  margin: 13px 0 10px;
  color: #5538df;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 1.2px;
}

.idve-section-title span {
  color: #626a79;
  letter-spacing: 0;
  font-weight: 400;
}

.idve-modules {
  display: grid;
  gap: 9px;
}

.idve-module {
  overflow: hidden;
  border: 1px solid #e3e6f0;
  border-radius: 9px;
  background: #f6f7fb;
}

.idve-module-head {
  width: 100%;
  padding: 13px;
  border: 0;
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
}

.idve-module-head:hover {
  background: #eeeff7;
}

.idve-module-info strong {
  display: block;
  font-size: 11px;
  text-transform: capitalize;
}

.idve-module-info small {
  display: block;
  margin-top: 5px;
}

.idve-module-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.idve-badge {
  display: inline-flex;
  padding: 5px 8px;
  border-radius: 20px;
  font-size: 8px;
  font-weight: 700;
  white-space: nowrap;
}

.idve-badge.success {
  background: #ecf7f5;
  color: #27ab79;
}

.idve-badge.warning {
  background: #f3eee8;
  color: #cf8622;
}

.idve-badge.danger {
  background: #eee8eb;
  color: #dc2b49;
}

.idve-badge.neutral {
  background: #e8ebf3;
  color: #3b4351;
}

.idve-chevron {
  color: #5538df;
  font-size: 19px;
}

.idve-checks {
  padding: 0 13px 13px;
  border-top: 1px solid #e8ebf2;
}

.idve-check {
  padding: 12px 0;
  border-bottom: 1px solid #e9edf4;
}

.idve-check:last-child {
  border-bottom: 0;
}

.idve-check-top strong {
  color: #1c2130;
  font-size: 10px;
  text-transform: capitalize;
}

.idve-check p {
  margin: 7px 0;
  color: #4b5361;
  font-size: 10px;
  line-height: 1.6;
}

.idve-check > small {
  display: inline-block;
  margin: 3px 10px 3px 0;
  color: #5b6372;
  font-size: 9px;
}

.idve-details {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 7px;
  margin-top: 9px;
}

.idve-details > div {
  min-width: 0;
  padding: 8px;
  border-radius: 6px;
  background: #f0f2f8;
}

.idve-details span {
  display: block;
  color: #626a79;
  font-size: 8px;
  text-transform: capitalize;
}

.idve-details b {
  display: block;
  margin-top: 4px;
  color: #222938;
  font-size: 9px;
  overflow-wrap: anywhere;
}

.idve-module-note {
  margin-top: 10px;
  color: #d68d23;
  font-size: 9px;
}

.idve-score {
  margin-top: 9px;
  color: #484f5d;
  font-size: 9px;
}

.idve-score strong {
  color: #7257e4;
}

.idve-footer {
  margin-top: 15px;
  padding-top: 12px;
  border-top: 1px solid #e6e9f1;
  color: #626a78;
  font-size: 9px;
  overflow-wrap: anywhere;
}

.idve-empty {
  padding: 30px;
  color: #444b59;
  text-align: center;
  font-size: 11px;
}

.idve-error {
  padding: 12px;
  border: 1px solid #e4dcdf;
  border-radius: 8px;
  background: #f1edef;
  color: #d9233e;
  font-size: 10px;
}

.idve-empty p {
  color: #626a78;
}

@media (max-width: 850px) {
  .idve-overview {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .idve-overall {
    grid-column: span 2;
  }
}

@media (max-width: 480px) {
  .idve-report {
    padding: 13px;
  }

  .idve-header {
    align-items: flex-start;
    flex-direction: column;
  }

  .idve-details {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .idve-module-right {
    gap: 5px;
  }
}
</style>
