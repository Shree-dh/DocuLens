<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import axios from 'axios'
import { AlertTriangle, ArrowUpRight, Check, CheckCircle2, ChevronLeft, CloudUpload, FileText, LoaderCircle, Plus, RefreshCw, ShieldCheck, Trash2, XCircle } from 'lucide-vue-next'

const props = defineProps<{ documentTypes: string[] }>()
const emit = defineEmits<{
  (e: 'open-doc', id: string): void
  (e: 'changed'): void
  (e: 'notify', message: string): void
}>()

type Slot = {
  document_type: string
  state: 'missing' | 'verified' | 'warning' | 'failed'
  document: any | null
  blockers: string[]
  warnings: string[]
  verification_status?: string
}
type Readiness = {
  application: any
  stage: string
  slots: Slot[]
  documents: any[]
  blockers: string[]
  warnings: string[]
  cdv: any
  detail_checks: any[]
  can_confirm: boolean
  requires_acknowledgement: boolean
}

const DEFAULT_REQUIRED = ['Aadhaar Card', 'PAN Card', 'Bank Statement', 'Salary Slip']
const STAGE_LABEL: Record<string, string> = {
  awaiting_documents: 'Awaiting documents',
  action_required: 'Action required',
  review_warnings: 'Review warnings',
  ready: 'Ready to confirm',
  confirmed: 'Confirmed',
}
const STATE_LABEL: Record<string, string> = { missing: 'Not uploaded', verified: 'Verified', warning: 'Needs attention', failed: 'Failed' }

const view = ref<'list' | 'wizard'>('list')
const step = ref(1)
const applications = ref<any[]>([])
const listLoading = ref(false)

const DETAIL_FIELDS = [
  { key: 'date_of_birth', label: 'Date of birth', type: 'date', placeholder: '', hint: 'PAN, Aadhaar' },
  { key: 'pan_number', label: 'PAN', type: 'text', placeholder: 'ABCDE1234F', hint: 'PAN, Form 16, ITR' },
  { key: 'aadhaar_last4', label: 'Aadhaar (last 4 digits)', type: 'text', placeholder: '1234', hint: 'Aadhaar' },
  { key: 'employer_name', label: 'Employer', type: 'text', placeholder: 'Company name', hint: 'Salary slip, Form 16' },
  { key: 'net_salary', label: 'Monthly net salary (₹)', type: 'text', placeholder: '50000', hint: 'Salary slip' },
  { key: 'account_number', label: 'Bank account number', type: 'text', placeholder: 'Salary / primary account', hint: 'Bank statement' },
  { key: 'ifsc', label: 'IFSC', type: 'text', placeholder: 'HDFC0001234', hint: 'Bank statement' },
]
const emptyDetails = () => Object.fromEntries(DETAIL_FIELDS.map(f => [f.key, ''])) as Record<string, string>
const DETAIL_STATUS: Record<string, { label: string; cls: string }> = {
  verified: { label: 'Verified', cls: 'verified' },
  mismatch: { label: 'Mismatch', cls: 'failed' },
  not_found: { label: 'Not readable', cls: 'warning' },
  no_source: { label: 'No document', cls: 'missing' },
}
const form = ref({ applicant_name: '', required: [...DEFAULT_REQUIRED], details: emptyDetails() })
const savingDetails = ref(false)
const creating = ref(false)
const formError = ref('')

const readiness = ref<Readiness | null>(null)
const uploading = ref<Record<string, boolean>>({})
const slotErrors = ref<Record<string, string>>({})
const dragSlot = ref('')
const acknowledged = ref(false)
const confirmNotes = ref('')
const confirming = ref(false)

const app = computed(() => readiness.value?.application)
const isConfirmed = computed(() => app.value?.status === 'Confirmed')
const uploadedCount = computed(() => readiness.value?.slots.filter(s => s.state !== 'missing').length || 0)
const allUploaded = computed(() => !!readiness.value && uploadedCount.value === readiness.value.slots.length)
const cdvRows = computed(() => (readiness.value?.cdv?.comparisons || []).filter((c: any) => c.status !== 'insufficient_documents'))

function errMessage(e: any, fallback: string) {
  const d = e?.response?.data?.detail
  if (!d) return fallback
  if (typeof d === 'string') return d
  return d.message || fallback
}
const cls = (s: string) => String(s || '').toLowerCase().replace(/[ _]/g, '-')
const initials = (name: string) => (name || '?').split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0].toUpperCase()).join('') || '?'
const formatDate = (s: string) => (s ? new Date(s).toLocaleDateString() : '—')

async function loadList() {
  listLoading.value = true
  try {
    const r = await axios.get('/api/applications')
    applications.value = r.data.items
  } catch {
    emit('notify', 'Could not load applications')
  } finally {
    listLoading.value = false
  }
}
onMounted(loadList)

function startNew() {
  form.value = { applicant_name: '', required: [...DEFAULT_REQUIRED], details: emptyDetails() }
  formError.value = ''
  readiness.value = null
  step.value = 1
  view.value = 'wizard'
}

function toggleRequired(type: string) {
  const list = form.value.required
  form.value.required = list.includes(type) ? list.filter(t => t !== type) : [...list, type]
}

async function createApplication() {
  formError.value = ''
  if (!form.value.applicant_name.trim()) return (formError.value = 'Enter the applicant name.')
  if (!form.value.required.length) return (formError.value = 'Select at least one required document.')
  const problem = detailProblem()
  if (problem) return (formError.value = problem)
  creating.value = true
  try {
    const ordered = props.documentTypes.filter(t => form.value.required.includes(t))
    const r = await axios.post('/api/applications', {
      applicant_name: form.value.applicant_name.trim(),
      required_documents: ordered,
      applicant_details: form.value.details,
    })
    await openApplication(r.data.id, 2)
    emit('notify', 'Application created — now upload the documents')
    loadList()
  } catch (e) {
    formError.value = errMessage(e, 'Could not create the application.')
  } finally {
    creating.value = false
  }
}

function detailProblem() {
  const d = form.value.details
  if (d.pan_number && !/^[A-Z]{5}[0-9]{4}[A-Z]$/i.test(d.pan_number.trim())) return 'PAN must look like ABCDE1234F.'
  if (d.aadhaar_last4 && !/^\d{4}$/.test(d.aadhaar_last4.trim())) return 'Enter exactly the last 4 digits of the Aadhaar number.'
  if (d.ifsc && !/^[A-Z]{4}0[A-Z0-9]{6}$/i.test(d.ifsc.trim())) return 'IFSC must look like HDFC0001234.'
  if (d.net_salary && !/^[\d,]+(\.\d{1,2})?$/.test(d.net_salary.trim())) return 'Monthly salary must be a number.'
  if (d.date_of_birth) {
    const year = Number(d.date_of_birth.slice(0, 4))
    const today = new Date().toISOString().slice(0, 10)
    if (!/^\d{4}-\d{2}-\d{2}$/.test(d.date_of_birth) || year < 1900 || d.date_of_birth > today)
      return 'Enter a valid date of birth (year 1900 or later, not in the future).'
  }
  return ''
}

function editDetails() {
  if (!app.value) return
  form.value = {
    applicant_name: app.value.applicant_name,
    required: [...app.value.required_documents],
    details: { ...emptyDetails(), ...(app.value.applicant_details || {}) },
  }
  formError.value = ''
  step.value = 1
}

async function saveDetails() {
  if (!app.value) return
  formError.value = ''
  if (!form.value.applicant_name.trim()) return (formError.value = 'Enter the applicant name.')
  const problem = detailProblem()
  if (problem) return (formError.value = problem)
  savingDetails.value = true
  try {
    await axios.patch(`/api/applications/${app.value.id}`, {
      applicant_name: form.value.applicant_name.trim(),
      applicant_details: form.value.details,
    })
    await goToVerify()
    emit('notify', 'Applicant details saved and re-verified')
    loadList()
  } catch (e) {
    formError.value = errMessage(e, 'Could not save the details.')
  } finally {
    savingDetails.value = false
  }
}

async function refreshReadiness() {
  if (!app.value) return
  const r = await axios.get(`/api/applications/${app.value.id}/readiness`)
  readiness.value = r.data
}

async function openApplication(id: string, forceStep?: number) {
  try {
    const r = await axios.get(`/api/applications/${id}/readiness`)
    readiness.value = r.data
    acknowledged.value = false
    confirmNotes.value = ''
    slotErrors.value = {}
    view.value = 'wizard'
    step.value = forceStep ?? (r.data.stage === 'awaiting_documents' ? 2 : 3)
  } catch {
    emit('notify', 'Could not open the application')
  }
}

function pickFile(type: string) {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = '.pdf,.png,.jpg,.jpeg,.webp'
  input.onchange = () => input.files?.[0] && uploadForSlot(type, input.files[0])
  input.click()
}

function dropOnSlot(type: string, e: DragEvent) {
  dragSlot.value = ''
  const file = e.dataTransfer?.files?.[0]
  if (file) uploadForSlot(type, file)
}

async function uploadForSlot(type: string, file: File) {
  if (!app.value) return
  if (!/\.(pdf|png|jpe?g|webp)$/i.test(file.name)) {
    slotErrors.value = { ...slotErrors.value, [type]: 'Only PDF, PNG, JPG and WEBP files are supported.' }
    return
  }
  slotErrors.value = { ...slotErrors.value, [type]: '' }
  uploading.value = { ...uploading.value, [type]: true }
  const existing = readiness.value?.slots.find(s => s.document_type === type)?.document
  try {
    const formData = new FormData()
    formData.append('application_id', app.value.id)
    formData.append('expected_type', type)
    formData.append('file', file)
    const r = await axios.post('/api/documents/process', formData, { headers: { 'Content-Type': 'multipart/form-data' } })
    // A replacement supersedes the previous file for this slot.
    if (existing && existing.id !== r.data.id) await axios.delete(`/api/documents/${existing.id}`).catch(() => {})
    await refreshReadiness()
    const slot = readiness.value?.slots.find(s => s.document_type === type)
    emit('notify', slot?.state === 'verified' ? `${type} verified` : `${type} uploaded — ${STATE_LABEL[slot?.state || 'warning'].toLowerCase()}`)
    emit('changed')
  } catch (e) {
    slotErrors.value = { ...slotErrors.value, [type]: errMessage(e, `Could not process ${file.name}.`) }
  } finally {
    uploading.value = { ...uploading.value, [type]: false }
  }
}

async function removeSlotDocument(slot: Slot) {
  if (!slot.document || !confirm(`Remove ${slot.document.filename} from this application?`)) return
  try {
    await axios.delete(`/api/documents/${slot.document.id}`)
    await refreshReadiness()
    emit('changed')
  } catch {
    emit('notify', 'Could not remove the document')
  }
}

async function goToVerify() {
  await refreshReadiness()
  acknowledged.value = false
  step.value = 3
}

async function confirmApplication() {
  if (!app.value) return
  confirming.value = true
  try {
    const r = await axios.post(`/api/applications/${app.value.id}/confirm`, {
      acknowledge_warnings: acknowledged.value,
      notes: confirmNotes.value,
    })
    readiness.value = r.data
    emit('notify', 'Application confirmed')
    emit('changed')
    loadList()
  } catch (e) {
    emit('notify', errMessage(e, 'Confirmation failed'))
    await refreshReadiness()
  } finally {
    confirming.value = false
  }
}

function backToList() {
  view.value = 'list'
  loadList()
}

async function refresh() {
  await loadList()
  if (view.value === 'wizard' && app.value) await refreshReadiness().catch(() => {})
}

defineExpose({ refresh })
</script>

<template>
  <!-- ===== Application list ===== -->
  <template v-if="view === 'list'">
    <div class="page-head">
      <div>
        <div class="eyebrow">APPLICATION MANAGEMENT</div>
        <h1>Loan Applications<span>.</span></h1>
        <p>Create an application, upload the applicant's documents, verify them and confirm.</p>
      </div>
      <button class="primary" @click="startNew"><Plus :size="16" /> New application</button>
    </div>

    <div class="panel library-panel">
      <div class="toolbar">
        <b style="font-size:12px">All applications</b>
        <span class="result-count" style="margin-left:auto">{{ applications.length }} applications</span>
        <button class="icon-btn" title="Refresh" @click="loadList"><RefreshCw :size="15" :class="{ spin: listLoading }" /></button>
      </div>
      <div class="table-wrap">
        <table v-if="applications.length">
          <thead>
            <tr><th>APPLICANT</th><th>APPLICATION NO.</th><th>DOCUMENTS</th><th>CREATED</th><th>STATUS</th><th></th></tr>
          </thead>
          <tbody>
            <tr v-for="a in applications" :key="a.id" class="app-list-row" @click="openApplication(a.id)">
              <td>
                <div class="file-cell">
                  <div class="file-icon">{{ initials(a.applicant_name) }}</div>
                  <div><b>{{ a.applicant_name || 'Unnamed applicant' }}</b><small>{{ a.required_documents.length }} documents required</small></div>
                </div>
              </td>
              <td>{{ a.application_number }}</td>
              <td>
                <span class="progress-pill">
                  <span class="bar"><i :style="{ width: Math.min(100, (a.document_count / a.required_documents.length) * 100) + '%' }"></i></span>
                  {{ a.document_count }} / {{ a.required_documents.length }}
                </span>
              </td>
              <td>{{ formatDate(a.created_at) }}</td>
              <td><span class="status" :class="cls(a.status)">{{ a.status === 'Open' ? 'In progress' : a.status }}</span></td>
              <td><ArrowUpRight :size="15" class="muted" /></td>
            </tr>
          </tbody>
        </table>
        <div v-else class="empty">
          <div class="empty-icon"><FileText :size="23" /></div>
          <b>No loan applications yet</b>
          <p>Create one to start collecting and verifying the applicant's documents.</p>
          <button class="text-btn" @click="startNew">Create the first application <ArrowUpRight :size="14" /></button>
        </div>
      </div>
    </div>
  </template>

  <!-- ===== Wizard ===== -->
  <template v-else>
    <div class="page-head">
      <div>
        <div class="eyebrow">{{ app ? app.application_number : 'NEW APPLICATION' }}</div>
        <h1>{{ app ? app.applicant_name || 'Unnamed applicant' : 'New loan application' }}<span>.</span></h1>
        <p v-if="!app">Enter the applicant's details and choose the documents they must provide.</p>
        <p v-else>{{ uploadedCount }} of {{ readiness?.slots.length }} required documents uploaded</p>
      </div>
      <div style="display:flex;gap:8px;align-items:center">
        <span v-if="readiness" class="status" :class="cls(readiness.stage)">{{ STAGE_LABEL[readiness.stage] }}</span>
        <button class="secondary" @click="backToList"><ChevronLeft :size="15" /> All applications</button>
      </div>
    </div>

    <div class="stepper">
      <button class="step" :class="{ current: step === 1, done: !!app && step !== 1 }" :disabled="!app || isConfirmed" @click="editDetails">
        <i><Check v-if="app && step !== 1" :size="12" /><template v-else>1</template></i> Applicant details
      </button>
      <span class="sep"></span>
      <button class="step" :class="{ current: step === 2, done: allUploaded && step > 2 }" :disabled="!app" @click="step = 2">
        <i><Check v-if="allUploaded && step > 2" :size="12" /><template v-else>2</template></i> Upload documents
      </button>
      <span class="sep"></span>
      <button class="step" :class="{ current: step === 3, done: isConfirmed }" :disabled="!app" @click="goToVerify">
        <i><Check v-if="isConfirmed" :size="12" /><template v-else>3</template></i> Verify &amp; confirm
      </button>
    </div>

    <!-- Step 1: details -->
    <div v-if="step === 1" class="panel">
      <div class="panel-head"><div><h3>Applicant details</h3><p>Everything entered here is cross-verified against the uploaded documents.</p></div></div>
      <div class="form-grid">
        <div class="form-field">
          <label>Applicant name</label>
          <input v-model="form.applicant_name" placeholder="Full name exactly as on the Aadhaar card (e.g. Rahul Kumar Sharma)" @keyup.enter="createApplication" />
        </div>
      </div>
      <div class="sub-title">Declared details <span class="muted" style="font:400 10px 'DM Sans',sans-serif">optional — fill in what the applicant declared</span></div>
      <div class="form-grid detail-grid">
        <div v-for="f in DETAIL_FIELDS" :key="f.key" class="form-field">
          <label>{{ f.label }} <small class="muted">· checked on {{ f.hint }}</small></label>
          <input v-model="form.details[f.key]" :type="f.type" :placeholder="f.placeholder" :min="f.type === 'date' ? '1900-01-01' : undefined" :max="f.type === 'date' ? new Date().toISOString().slice(0, 10) : undefined" />
        </div>
      </div>
      <div v-if="!app" class="form-field" style="margin-top:16px">
        <label>Required documents</label>
        <div class="doc-picker">
          <label v-for="t in documentTypes" :key="t" :class="{ on: form.required.includes(t) }">
            <input type="checkbox" :checked="form.required.includes(t)" @change="toggleRequired(t)" /> {{ t }}
          </label>
        </div>
      </div>
      <div v-if="formError" class="error-box"><XCircle :size="15" /> {{ formError }}</div>
      <div class="wizard-foot">
        <span></span>
        <button v-if="!app" class="primary" :disabled="creating" @click="createApplication">
          <LoaderCircle v-if="creating" class="spin" :size="15" /> Create application &amp; continue
        </button>
        <button v-else class="primary" :disabled="savingDetails" @click="saveDetails">
          <LoaderCircle v-if="savingDetails" class="spin" :size="15" /><ShieldCheck v-else :size="15" /> Save &amp; re-verify
        </button>
      </div>
    </div>

    <!-- Step 2: upload per document -->
    <div v-else-if="step === 2 && readiness" class="panel">
      <div class="panel-head">
        <div><h3>Upload &amp; verify documents</h3><p>Each file is read, classified and checked as soon as it is uploaded.</p></div>
        <span class="step-tag">{{ uploadedCount }} / {{ readiness.slots.length }} UPLOADED</span>
      </div>

      <div class="slot-grid">
        <div v-for="slot in readiness.slots" :key="slot.document_type" class="slot-card" :class="slot.state">
          <div class="slot-head">
            <b>{{ slot.document_type }}</b>
            <span class="status" :class="cls(slot.state)">{{ uploading[slot.document_type] ? 'Verifying…' : STATE_LABEL[slot.state] }}</span>
          </div>

          <template v-if="uploading[slot.document_type]">
            <div class="slot-upload" style="cursor:default"><LoaderCircle class="spin" :size="20" /><b>Reading and verifying…</b>OCR, classification and document checks</div>
          </template>

          <template v-else-if="slot.document">
            <div class="slot-file"><FileText :size="15" /><span>{{ slot.document.filename }}</span></div>
            <div class="slot-meta">
              <span>Read as <b>{{ slot.document.document_type }}</b></span>
              <span>Verification <b>{{ (slot.verification_status || '—').replace(/_/g, ' ') }}</b></span>
              <span>Confidence <b>{{ Math.round((slot.document.confidence || 0) * 100) }}%</b></span>
            </div>
            <ul v-if="slot.blockers.length || slot.warnings.length" class="issue-list">
              <li v-for="b in slot.blockers" :key="b" class="block"><XCircle :size="13" />{{ b }}</li>
              <li v-for="w in slot.warnings" :key="w" class="warn"><AlertTriangle :size="13" />{{ w }}</li>
            </ul>
            <ul v-else class="issue-list"><li style="color:#17714f"><CheckCircle2 :size="13" />All checks passed.</li></ul>
            <div v-if="!isConfirmed" class="slot-actions">
              <button class="secondary" @click="emit('open-doc', slot.document.id)"><ArrowUpRight :size="14" /> Review</button>
              <button class="secondary" @click="pickFile(slot.document_type)"><CloudUpload :size="14" /> Replace</button>
              <button class="icon-btn" title="Remove" @click="removeSlotDocument(slot)"><Trash2 :size="14" /></button>
            </div>
          </template>

          <div
            v-else
            class="slot-upload"
            :class="{ drag: dragSlot === slot.document_type }"
            @click="pickFile(slot.document_type)"
            @dragover.prevent="dragSlot = slot.document_type"
            @dragleave.prevent="dragSlot = ''"
            @drop.prevent="dropOnSlot(slot.document_type, $event)"
          >
            <CloudUpload :size="20" />
            <b>Upload {{ slot.document_type }}</b>
            Click or drop a PDF / image
          </div>

          <div v-if="slotErrors[slot.document_type]" class="error-box" style="margin-top:0"><XCircle :size="14" />{{ slotErrors[slot.document_type] }}</div>
        </div>
      </div>

      <div class="wizard-foot">
        <span class="muted" style="font-size:10px">{{ allUploaded ? 'All required documents are uploaded.' : 'Upload every required document to continue.' }}</span>
        <button class="primary" :disabled="!allUploaded" @click="goToVerify"><ShieldCheck :size="15" /> Continue to verification</button>
      </div>
    </div>

    <!-- Step 3: verify & confirm -->
    <div v-else-if="step === 3 && readiness" class="panel">
      <div v-if="isConfirmed" class="summary-banner done">
        <CheckCircle2 :size="22" />
        <div><b>Application confirmed</b>Confirmed on {{ new Date(app.confirmed_at).toLocaleString() }}. All its documents were approved.<template v-if="app.confirmation_notes"> Notes: {{ app.confirmation_notes }}</template></div>
      </div>
      <div v-else-if="readiness.blockers.length" class="summary-banner bad">
        <XCircle :size="22" />
        <div><b>Cannot be confirmed yet</b>Fix the {{ readiness.blockers.length }} issue(s) below, then come back to this step.</div>
      </div>
      <div v-else-if="readiness.warnings.length" class="summary-banner warn">
        <AlertTriangle :size="22" />
        <div><b>Verified with warnings</b>All documents are present and valid. Review the {{ readiness.warnings.length }} warning(s) before confirming.</div>
      </div>
      <div v-else class="summary-banner ok">
        <CheckCircle2 :size="22" />
        <div><b>All documents verified</b>Every check passed. The application is ready to confirm.</div>
      </div>

      <div class="sub-title" style="display:flex;justify-content:space-between;align-items:center">
        Application details vs documents
        <button v-if="!isConfirmed" class="text-btn" @click="editDetails">Edit details</button>
      </div>
      <div v-if="readiness.detail_checks?.length" class="table-wrap">
        <table class="cdv-table">
          <thead><tr><th>DETAIL</th><th>ENTERED ON APPLICATION</th><th>FOUND IN DOCUMENTS</th><th>RESULT</th></tr></thead>
          <tbody>
            <tr v-for="c in readiness.detail_checks" :key="c.field" style="cursor:default">
              <td><b>{{ c.label }}</b></td>
              <td>{{ c.entered }}</td>
              <td class="vals">
                <div v-for="o in c.observations" :key="o.document_id" :style="{ color: o.matches ? '' : '#b4233a' }">
                  <CheckCircle2 v-if="o.matches" :size="11" style="color:#17714f;vertical-align:-1px" /><XCircle v-else :size="11" style="vertical-align:-1px" />
                  {{ o.document_type }}: {{ o.value }}
                </div>
                <span v-if="!c.observations.length">{{ c.message }}</span>
              </td>
              <td><span class="status" :class="DETAIL_STATUS[c.status].cls">{{ DETAIL_STATUS[c.status].label }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="muted" style="font-size:10px">No details beyond the name were entered. <a href="#" @click.prevent="editDetails">Add the applicant's declared details</a> to verify them against the documents.</p>

      <div class="sub-title">Document checks</div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>REQUIRED DOCUMENT</th><th>FILE</th><th>READ AS</th><th>VERIFICATION</th><th>RESULT</th></tr></thead>
          <tbody>
            <tr v-for="slot in readiness.slots" :key="slot.document_type" @click="slot.document && emit('open-doc', slot.document.id)">
              <td><b>{{ slot.document_type }}</b></td>
              <td>{{ slot.document?.filename || '—' }}</td>
              <td>{{ slot.document?.document_type || '—' }}</td>
              <td>{{ (slot.verification_status || '—').replace(/_/g, ' ') }}</td>
              <td><span class="status" :class="cls(slot.state)">{{ STATE_LABEL[slot.state] }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="sub-title">Other cross-document checks <span class="muted" style="font:400 10px 'DM Sans',sans-serif">details not entered on the application, compared between documents</span></div>
      <div v-if="cdvRows.length" class="table-wrap">
        <table class="cdv-table">
          <thead><tr><th>FIELD</th><th>VALUES FOUND</th><th>RESULT</th></tr></thead>
          <tbody>
            <tr v-for="c in cdvRows" :key="c.field" style="cursor:default">
              <td><b>{{ c.label }}</b></td>
              <td class="vals"><div v-for="o in c.observations" :key="o.document_id">{{ o.document_type }}: {{ o.value }}</div></td>
              <td><span class="status" :class="c.status === 'match' ? 'verified' : 'failed'">{{ c.status === 'match' ? 'Match' : 'Mismatch' }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="muted" style="font-size:10px">No field appears on two or more documents yet, so there was nothing to compare.</p>

      <template v-if="readiness.blockers.length">
        <div class="sub-title">Issues to fix</div>
        <ul class="issue-list"><li v-for="b in readiness.blockers" :key="b" class="block"><XCircle :size="13" />{{ b }}</li></ul>
      </template>
      <template v-if="readiness.warnings.length">
        <div class="sub-title">Warnings</div>
        <ul class="issue-list"><li v-for="w in readiness.warnings" :key="w" class="warn"><AlertTriangle :size="13" />{{ w }}</li></ul>
      </template>

      <template v-if="!isConfirmed">
        <label v-if="readiness.requires_acknowledgement && !readiness.blockers.length" class="ack">
          <input v-model="acknowledged" type="checkbox" />
          I have reviewed these warnings against the original documents and want to confirm this application.
        </label>
        <div class="form-field" style="margin-top:12px">
          <label>Confirmation notes (optional)</label>
          <textarea v-model="confirmNotes" rows="2" placeholder="Anything the next reviewer should know"></textarea>
        </div>
        <div class="wizard-foot">
          <button class="secondary" @click="step = 2"><ChevronLeft :size="15" /> Back to documents</button>
          <button
            class="primary"
            :disabled="confirming || !readiness.can_confirm || (readiness.requires_acknowledgement && !acknowledged)"
            @click="confirmApplication"
          >
            <LoaderCircle v-if="confirming" class="spin" :size="15" /><Check v-else :size="15" /> Confirm application
          </button>
        </div>
      </template>
    </div>
  </template>
</template>
