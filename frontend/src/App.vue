<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import axios from 'axios'
import IDVEReport from './components/IDVEReport.vue'
import SourceViewer from './components/SourceViewer.vue'
import LoanApplications from './components/LoanApplications.vue'
import { Activity, Archive, ArrowDownToLine, ArrowUpRight, Bell, Check, CheckCircle2, ChevronDown, ChevronLeft, ChevronRight, CircleHelp, ClipboardCheck, Clock3, CloudUpload, FileCheck2, FileImage, FileSearch, FileText, Files, Filter, Gauge, LayoutDashboard, LoaderCircle, Menu, MoreHorizontal, Search, Settings, ShieldCheck, Sparkles, Trash2, Upload, X, Zap } from 'lucide-vue-next'
type IDVECheck = {
  name?: string
  field?: string
  status: string
  message: string
  details?: Record<string, any>
  confidence?: number
  page?: number
}

type IDVEModule = {
  overall_status?: string
  quality_score?: number
  completeness_score?: number
  missing_fields?: string[]
  warnings?: string[]
  checks?: IDVECheck[]
  pages?: Array<{
    page: number
    checks: IDVECheck[]
  }>
  signatures_found?: number
  qr_codes_found?: number
}
type Doc={id:string;filename:string;document_type:string;status:string;confidence:number;page_count:number;created_at:string;fields?:Record<string,any>;warnings?:string[];raw_text?:string;reviewer_notes?:string;ocr_engines?:string[];ocr_confidence?:number;average_confidence?:number;has_original_file?:boolean;application_id?:string|null;applicant_name?:string|null;application_number?:string|null;expected_type?:string|null}
const nav=[
  {label:'Overview',icon:LayoutDashboard},
  {label:'Process Documents',icon:CloudUpload},
  {label:'Document Library',icon:Files},
  {label:'Review Queue',icon:ClipboardCheck},
  {label:'Analytics',icon:Activity},
  {label:'Settings',icon:Settings}
]
const activeField=ref<string|null>(null)
const active=ref('Overview'), previewUrl=ref(''), previewMime=ref(''), showRawText=ref(true), docs=ref<Doc[]>([]), selected=ref<Doc|null>(null), loading=ref(false), health=ref(false), error=ref(''), search=ref(''), statusFilter=ref('All'), fileInput=ref<HTMLInputElement|null>(null), drag=ref(false), uploadQueue=ref<File[]>([]), editing=ref(false), notes=ref(''), toast=ref(''), toastTimer=ref<number|undefined>()

const uploadPreviewUrl = ref('')
const uploadPreviewMime = ref('')
const uploadPreviewName = ref('')
const filtered=computed(()=>docs.value.filter(d=>(d.filename.toLowerCase().includes(search.value.toLowerCase())||d.document_type.toLowerCase().includes(search.value.toLowerCase()))&&(statusFilter.value==='All'||d.status===statusFilter.value)))
const metrics=computed(()=>({total:docs.value.length,approved:docs.value.filter(d=>d.status==='Approved').length,review:docs.value.filter(d=>d.status==='Needs review').length,rejected:docs.value.filter(d=>d.status==='Rejected').length}))
const pct=(n:number)=>`${Math.round((n||0)*100)}%`
function notify(message:string){toast.value=message;window.clearTimeout(toastTimer.value);toastTimer.value=window.setTimeout(()=>toast.value='',3200)}
async function load(){try{const [d,h]=await Promise.all([axios.get('/api/documents'),axios.get('/api/health')]);docs.value=d.data.items;health.value=h.data.status==='healthy'}catch{health.value=false};await loadApplications()}
onMounted(load)
function choose(){fileInput.value?.click()}
function setUploadPreview(file: File) {
  if (uploadPreviewUrl.value) {
    URL.revokeObjectURL(uploadPreviewUrl.value)
  }

  uploadPreviewUrl.value = URL.createObjectURL(file)
  uploadPreviewMime.value = file.type
  uploadPreviewName.value = file.name
}

function clearUploadPreview() {
  if (uploadPreviewUrl.value) {
    URL.revokeObjectURL(uploadPreviewUrl.value)
  }

  uploadPreviewUrl.value = ''
  uploadPreviewMime.value = ''
  uploadPreviewName.value = ''
}
function onFiles(list: FileList | null) {
  if (!list) return

  const incoming = Array.from(list)

  const allowed = incoming.filter(file =>
    /\.(pdf|png|jpe?g|webp)$/i.test(file.name)
  )

  if (allowed.length !== incoming.length) {
    error.value = 'Some files were skipped. Only PDF, PNG, JPG and WEBP are supported.'
  } else {
    error.value = ''
  }

  uploadQueue.value = [...uploadQueue.value, ...allowed].slice(0, 20)

  if (allowed.length) {
    setUploadPreview(allowed[0])
  }
}
function drop(e:DragEvent){drag.value=false;onFiles(e.dataTransfer?.files||null)}
async function processQueue(){if(!uploadQueue.value.length)return;loading.value=true;error.value='';const queue=[...uploadQueue.value];for(const file of queue){const form=new FormData();
form.append('file',file);try{const r=await axios.post('/api/documents/process',form,{headers:{'Content-Type':'multipart/form-data'}});selected.value=r.data;activeField.value=null;if(previewUrl.value)URL.revokeObjectURL(previewUrl.value);previewUrl.value=URL.createObjectURL(file);previewMime.value=file.type;showRawText.value=true;notify(`${file.name} processed`)}catch(e:any){error.value=e.response?.data?.detail||`Could not process ${file.name}`} }uploadQueue.value=[];await load();active.value='Process Documents';loading.value=false}

async function openDoc(id: string) {
  try {
    const r = await axios.get(`/api/documents/${id}`)
    selected.value = r.data
    activeField.value = null
    notes.value = r.data.reviewer_notes || ''
    editing.value = false

    if (previewUrl.value) {
      URL.revokeObjectURL(previewUrl.value)
      previewUrl.value = ''
    }

    previewMime.value = ''
    await loadIDVE(id)
    if (active.value !== 'Document Details') returnTo.value = active.value
    active.value = 'Document Details'
  } catch {
    notify('Could not load document details')
  }
}

async function review(status:string){if(!selected.value)return;try{const fields=selected.value.fields||{};const r=await axios.patch(`/api/documents/${selected.value.id}/review`,{status,fields,notes:notes.value});selected.value=r.data;await load();notify(`Document marked ${status.toLowerCase()}`)}catch{notify('Review update failed')}}
async function remove(id:string){if(!confirm('Delete this document record, its extracted text and the stored original file?'))return;try{await axios.delete(`/api/documents/${id}`);docs.value=docs.value.filter(d=>d.id!==id);if(selected.value?.id===id)selected.value=null;notify('Document record deleted')}catch{notify('Delete failed')}}
function exportJson(){if(!selected.value)return;const blob=new Blob([JSON.stringify(selected.value,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=`${selected.value.filename}.json`;a.click();URL.revokeObjectURL(url)}
function formatDate(s:string){return s?new Date(s).toLocaleString(): '—'}
function fieldValue(v:any){return typeof v==='object'&&v!==null?String(v.value??JSON.stringify(v)):String(v??'—')}
function updateField(key:string,value:string){if(!selected.value)return;const old=selected.value.fields?.[key];selected.value.fields={...selected.value.fields,[key]:typeof old==='object'?{...old,value}:{value,confidence:0.5,source:'user-correction'}}}

// Loan applications (the workflow itself lives in LoanApplications.vue)
const loanApps = ref<InstanceType<typeof LoanApplications> | null>(null)
const applications = ref<any[]>([])
const returnTo = ref('Document Library')
const openGroups = ref<Record<string, boolean>>({})
watch(active, page => { if (page === 'Loan Applications') loanApps.value?.refresh() })

async function loadApplications() {
  try { applications.value = (await axios.get('/api/applications')).data.items } catch { applications.value = [] }
}

// Document library: one row per applicant, their documents in a dropdown.
const applicantGroups = computed(() => {
  const q = search.value.trim().toLowerCase()
  const groups = applications.value.map(a => ({
    key: a.id,
    name: a.applicant_name || 'Unnamed applicant',
    number: a.application_number,
    status: a.status,
    docs: [] as Doc[],
    matchesApplicant: !!q && `${a.applicant_name} ${a.application_number}`.toLowerCase().includes(q),
  }))
  const byId = new Map(groups.map(g => [g.key, g]))
  const unassigned = { key: '__none', name: 'Unassigned documents', number: 'Uploaded outside a loan application', status: '', docs: [] as Doc[], matchesApplicant: false }
  for (const d of docs.value) {
    if (statusFilter.value !== 'All' && d.status !== statusFilter.value) continue
    const g = (d.application_id && byId.get(d.application_id)) || unassigned
    const docMatch = !q || d.filename.toLowerCase().includes(q) || d.document_type.toLowerCase().includes(q)
    if (docMatch || g.matchesApplicant) g.docs.push(d)
  }
  const visible = groups.filter(g => g.docs.length || (statusFilter.value === 'All' && (!q || g.matchesApplicant)))
  if (unassigned.docs.length) visible.push(unassigned)
  return visible
})
function toggleGroup(key: string) { openGroups.value = { ...openGroups.value, [key]: !openGroups.value[key] } }
function initials(name: string) { return name.split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0].toUpperCase()).join('') || '?' }
function countBy(list: Doc[], status: string) { return list.filter(d => d.status === status).length }

const idveReport = ref<any>(null)
const idveLoading = ref(false)
const idveError = ref('')

async function loadIDVE(documentId: string) {
  idveReport.value = null
  idveError.value = ''
  idveLoading.value = true

  try {
    const r = await axios.get(
      `/api/documents/${documentId}/verification`
    )
    idveReport.value = r.data
  } catch (e: any) {
    idveError.value =
      e.response?.data?.detail || 'IDVE report unavailable'
  } finally {
    idveLoading.value = false
  }
}

function moduleChecks(module: IDVEModule): IDVECheck[] {
  const directChecks = module.checks || []

  const pageChecks = (module.pages || []).flatMap(page =>
    (page.checks || []).map(check => ({
      ...check,
      page: page.page
    }))
  )

  return [...directChecks, ...pageChecks]
}
const docTypes=['Aadhaar Card','PAN Card','Form 16','Salary Slip','Bank Statement','ITR','Electricity Bill']
</script>

<template>
<div class="app-shell">
  <aside class="sidebar" :class="{open:active==='__menu'}">
    <div class="brand"><div class="brand-mark"><span></span><span></span><span></span></div><div><b>Docu<span>Lens</span></b><small>DOCUMENT INTELLIGENCE</small></div><button class="icon-btn mobile-x" @click="active='Overview'"><X :size="18"/></button></div>
    <div class="workspace-label">WORKSPACE</div>
    <nav><button v-for="item in nav" :key="item.label" class="nav-item" :class="{active:active===item.label}" @click="active=item.label"><component :is="item.icon" :size="17"/><span>{{item.label}}</span><span v-if="item.label==='Review Queue'&&metrics.review" class="nav-count">{{metrics.review}}</span></button></nav>
    <div class="sidebar-bottom"><div class="secure-card"><div class="secure-icon"><ShieldCheck :size="17"/></div><b>Secure workspace</b><p>Local development mode. Do not process real customer documents until access controls and deployment security are configured.</p></div><div class="user-row"><div class="avatar">DL</div><div><b>DocuLens Admin</b><small>Local workspace</small></div><MoreHorizontal :size="17"/></div></div>
  </aside>
  <main class="main-area">
    <header class="topbar"><div class="top-left"><button class="icon-btn mobile-menu" @click="active='__menu'"><Menu :size="19"/></button><span class="crumb">Workspace</span><ChevronRight :size="14"/><b>{{active==='__menu'?'Overview':active}}</b></div><div class="top-actions"><div class="api-indicator"><i :class="health?'online':'offline'"></i>{{health?'API Connected':'API Offline'}}</div><button class="icon-btn" title="Help"><CircleHelp :size="18"/></button><button class="icon-btn" title="Notifications"><Bell :size="18"/></button><div class="avatar small">DL</div></div></header>
    <section class="content">
      <div v-show="active==='Loan Applications'"><LoanApplications ref="loanApps" :document-types="docTypes" @open-doc="openDoc" @changed="load" @notify="notify"/></div>
      <template v-if="active==='Overview'">
        <div class="page-head"><div><div class="eyebrow">WORKSPACE OVERVIEW</div><h1>Good to see you<span>.</span></h1><p>Monitor document processing, review activity and extraction quality.</p></div><button class="primary" @click="active='Process Documents'"><Upload :size="16"/> Process documents</button></div>
        <div class="hero"><div class="hero-copy"><div class="hero-tag"><Sparkles :size="13"/> DOCUMENT INTELLIGENCE</div><h2>Turn documents into<br/><em>structured intelligence.</em></h2><p>Extract, validate and review applicant documents in one secure workspace.</p><button class="hero-btn" @click="active='Process Documents'">Start processing <ArrowUpRight :size="16"/></button></div><div class="hero-art"><div class="orb orb-a"></div><div class="orb orb-b"></div><div class="doc-float"><FileText :size="28"/><div><b>Applicant file</b><small>Structured extraction</small></div><CheckCircle2 :size="19"/></div><div class="scan-line"></div><div class="mini-card"><span>FIELD CONFIDENCE</span><strong>Review required</strong><div class="confidence-bars"><i></i><i></i><i></i><i></i><i></i></div></div></div></div>
        <div class="section-label">PROCESSING SNAPSHOT <span>Live records</span></div>
        <div class="metric-grid"><div class="metric-card"><div class="metric-top"><span>Total documents</span><div class="metric-icon purple"><Files :size="17"/></div></div><strong>{{metrics.total}}</strong><small>Records processed</small></div><div class="metric-card"><div class="metric-top"><span>Approved</span><div class="metric-icon green"><CheckCircle2 :size="17"/></div></div><strong>{{metrics.approved}}</strong><small>Human-reviewed records</small></div><div class="metric-card"><div class="metric-top"><span>Needs review</span><div class="metric-icon amber"><Clock3 :size="17"/></div></div><strong>{{metrics.review}}</strong><small>Awaiting verification</small></div><div class="metric-card"><div class="metric-top"><span>Rejected</span><div class="metric-icon red"><X :size="17"/></div></div><strong>{{metrics.rejected}}</strong><small>Marked by reviewer</small></div></div>
        <div class="two-col"><div class="panel"><div class="panel-head"><div><h3>Recent documents</h3><p>Your latest processing activity</p></div><button class="text-btn" @click="active='Document Library'">View library <ArrowUpRight :size="14"/></button></div><div v-if="docs.length" class="table-wrap"><table><thead><tr><th>DOCUMENT</th><th>TYPE</th><th>STATUS</th><th>CONFIDENCE</th></tr></thead><tbody><tr v-for="d in docs.slice(0,5)" :key="d.id" @click="openDoc(d.id)"><td><div class="file-cell"><div class="file-icon"><FileText :size="16"/></div><div><b>{{d.filename}}</b><small>{{formatDate(d.created_at)}}</small></div></div></td><td>{{d.document_type}}</td><td><span class="status" :class="d.status.toLowerCase().replace(/ /g,'-')">{{d.status}}</span></td><td>{{pct(d.confidence)}}</td></tr></tbody></table></div><div v-else class="empty"><div class="empty-icon"><Files :size="23"/></div><b>No documents yet</b><p>Upload a document to see processing activity here.</p><button class="text-btn" @click="active='Process Documents'">Upload first document <ArrowUpRight :size="14"/></button></div></div><div class="panel quick-panel"><div class="panel-head"><div><h3>Quick actions</h3><p>Continue your workflow</p></div><Zap :size="18" class="muted"/></div><button class="quick-action" @click="active='Process Documents'"><div class="qa-icon purple"><CloudUpload :size="18"/></div><div><b>Process documents</b><small>Upload and extract fields</small></div><ChevronRight :size="17"/></button><button class="quick-action" @click="active='Review Queue'"><div class="qa-icon amber"><ClipboardCheck :size="18"/></div><div><b>Review queue</b><small>{{metrics.review}} documents awaiting review</small></div><ChevronRight :size="17"/></button><button class="quick-action" @click="active='Analytics'"><div class="qa-icon blue"><Gauge :size="18"/></div><div><b>View analytics</b><small>Inspect processing distribution</small></div><ChevronRight :size="17"/></button><div class="engine-note"><i :class="health?'online':'offline'"></i><span>Backend status: <b>{{health?'Operational':'Unavailable'}}</b></span></div></div></div>
      </template>

<template v-else-if="active==='Loan Applications'"></template>
	<template v-else-if="active==='Process Documents'">
        <div class="page-head"><div><div class="eyebrow">DOCUMENT WORKFLOW</div><h1>Process documents<span>.</span></h1><p>Upload applicant files and extract structured information for review.</p></div></div>
        <div class="process-grid"><div class="panel upload-panel"><div class="panel-head"><div><h3>Upload documents</h3><p>PDF, PNG, JPG or WEBP · Up to 20 MB each</p></div><span class="step-tag">01 / UPLOAD</span></div><div class="dropzone" :class="{drag}" @click="choose" @dragover.prevent="drag=true" @dragleave.prevent="drag=false" @drop.prevent="drop"><input ref="fileInput" type="file" multiple accept=".pdf,.png,.jpg,.jpeg,.webp" hidden @change="onFiles(($event.target as HTMLInputElement).files);($event.target as HTMLInputElement).value=''"/><div class="upload-symbol"><CloudUpload :size="27"/></div><b>Drag and drop files here</b><p>or <span>browse from your computer</span></p><small>Maximum 20 files per batch · 20 MB each</small></div><div v-if="uploadQueue.length" class="queue"><div class="queue-head"><b>Selected files ({{uploadQueue.length}})</b><button class="text-btn" @click="uploadQueue=[]">Clear all</button></div><div v-for="(f,i) in uploadQueue" :key="i" class="queue-file" @click="setUploadPreview(f)"><FileText :size="16"/><span>{{f.name}}</span><small>{{(f.size/1024/1024).toFixed(2)}} MB</small><button class="icon-btn" @click="uploadQueue.splice(i,1)"><X :size="15"/></button></div><button class="primary full" :disabled="loading" @click="processQueue"><LoaderCircle v-if="loading" class="spin" :size="16"/><Upload v-else :size="16"/> {{loading?'Processing…':'Start extraction'}}</button></div><div v-if="error" class="error-box"><X :size="16"/>{{error}}</div><div class="privacy-line"><ShieldCheck :size="16"/> Files are processed by your local API. Use synthetic or anonymised documents only.</div></div><div class="panel upload-preview-panel">
  <div class="panel-head">
    <div>
      <h3>Document Preview</h3>
      <p>{{uploadPreviewName || 'Select a document to preview'}}</p>
    </div>
    <span class="step-tag">LIVE PREVIEW</span>
  </div>

  <div v-if="uploadPreviewUrl" class="upload-preview-body">
    <iframe
      v-if="uploadPreviewMime === 'application/pdf' || uploadPreviewName.toLowerCase().endsWith('.pdf')"
      :src="uploadPreviewUrl"
      title="Selected PDF preview"
    ></iframe>

    <img
      v-else
      :src="uploadPreviewUrl"
      alt="Selected document preview"
    />
  </div>

  <div v-else class="upload-preview-empty">
    <FileImage :size="38"/>
    <b>No document selected</b>
    <p>Choose or drag a PDF or image into the upload area to see its preview here.</p>
  </div>

  <div v-if="uploadQueue.length" class="preview-file-list">
    <b>Selected files</b>
    <button
      v-for="(f,i) in uploadQueue"
      :key="i"
      class="preview-file-button"
      :class="{active:uploadPreviewName===f.name}"
      @click="setUploadPreview(f)"
    >
      <FileText :size="14"/>
      {{f.name}}
    </button>
  </div>
</div>

<div class="panel steps-panel"><div class="panel-head"><div><h3>Extraction pipeline</h3><p>How your documents are processed</p></div><span class="step-tag">AUTOMATED</span></div><div class="pipeline"><div v-for="(s,i) in [{t:'File validation',d:'Check type, content and size',ic:ShieldCheck},{t:'OCR & preprocessing',d:'Read text from PDF and images',ic:FileSearch},{t:'Document classification',d:'Identify one of seven document types',ic:FileText},{t:'Field extraction',d:'Apply document-specific rules',ic:Zap},{t:'Human review',d:'Verify and approve extracted values',ic:ClipboardCheck}]" :key="s.t" class="pipeline-row"><div class="pipeline-icon"><component :is="s.ic" :size="16"/></div><div><b>{{s.t}}</b><small>{{s.d}}</small></div><span class="pipeline-num">0{{i+1}}</span></div></div><div class="supported"><b>Supported categories</b><div class="type-chips"><span v-for="t in docTypes" :key="t">{{t}}</span></div></div></div></div>
        <div v-if="selected" class="panel result-panel"><div class="panel-head"><div><h3>Latest extraction result</h3><p>{{selected.filename}} · {{selected.document_type}}</p></div><button class="secondary" @click="exportJson"><ArrowDownToLine :size="15"/> Export JSON</button></div><div class="result-meta"><span class="status needs-review">{{selected.status}}</span><span>{{selected.page_count}} page(s)</span><span>Overall confidence {{pct(selected.confidence)}}</span></div><div class="extraction-workspace">
          <section class="preview-card"><div class="subpanel-head"><b>Original document preview</b><span>{{selected.filename}}</span></div><div v-if="selected.has_original_file" class="preview-body source-body"><SourceViewer :document-id="selected.id" :page-count="selected.page_count" :fields="selected.fields||{}" :active-field="activeField" @select="k=>activeField=k"/></div><div v-else-if="previewUrl" class="preview-body"><iframe v-if="previewMime==='application/pdf'||selected.filename.toLowerCase().endsWith('.pdf')" :src="previewUrl" title="Original PDF preview"></iframe><img v-else :src="previewUrl" alt="Uploaded document preview"/></div><div v-else class="preview-empty"><FileImage :size="26"/><b>Preview unavailable</b><small>Re-upload this document to view its original file. The current record stores extracted text, not the original bytes.</small></div></section>
          <section class="text-card"><div class="subpanel-head"><b>Complete extracted text</b><button class="text-btn" @click="showRawText=!showRawText">{{showRawText?'Hide text':'Show text'}}</button></div><pre v-if="showRawText">{{selected.raw_text || 'No text was extracted.'}}</pre><div v-if="selected.ocr_engines?.length" class="engine-line">OCR engine: <b>{{selected.ocr_engines.join(' + ')}}</b></div><div class="engine-line">Measured OCR confidence: <b>{{pct(selected.ocr_confidence ?? 0)}}</b> · Overall extraction score: <b>{{pct(selected.average_confidence ?? selected.confidence)}}</b></div></section>
        </div><div class="fields-grid"><div v-for="(value,key) in selected.fields" :key="key" class="field-item" :class="{located:value?.location, 'field-active':activeField===String(key)}" @click="value?.location&&(activeField=String(key))"><label>{{String(key).replace(/_/g,' ')}}<span v-if="value?.location" class="locate-pin" title="Show on the original">◎</span></label><input :disabled="!editing" :value="fieldValue(value)" @change="updateField(String(key),($event.target as HTMLInputElement).value)"/><small>{{typeof value==='object'?`Source: ${value.source||'unknown'} · ${pct(value.confidence||0)}`:'Extracted value'}}</small></div></div>

<!-- IDVE VERIFICATION DASHBOARD -->
<IDVEReport
  :report="idveReport"
  :loading="idveLoading"
  :error="idveError"
  :document-id="selected.id"
  @refresh="loadIDVE"
/>
<!-- END IDVE DASHBOARD -->
<div v-if="selected.warnings?.length" class="warning-list"><b>Review warnings</b><p v-for="w in selected.warnings" :key="w">• {{w}}</p></div><div class="review-actions"><button class="secondary" @click="editing=!editing">{{editing?'Stop editing':'Edit fields'}}</button><textarea v-model="notes" placeholder="Reviewer notes (optional)"></textarea><button class="secondary danger-text" @click="review('Rejected')">Reject</button><button class="primary" @click="review('Approved')"><Check :size="15"/> Approve</button></div></div>
      </template>
        <template v-else-if="active==='Document Library'||active==='Review Queue'||active==='Document Details'">
        <div v-if="active !== 'Document Details'" class="page-head"><div><div class="eyebrow">DOCUMENT MANAGEMENT</div><h1>{{active==='Review Queue'?'Review queue':'Document library'}}<span>.</span></h1><p>{{active==='Review Queue'?'Verify extracted information before approving records.':'Browse processed documents and review their extracted information.'}}</p></div><button class="primary" @click="active='Process Documents'"><Upload :size="16"/> Upload documents</button></div>
        <div v-if="active==='Document Library'" class="panel library-panel">
          <div class="toolbar"><div class="searchbox"><Search :size="16"/><input v-model="search" placeholder="Search applicant, filename or document type…"/></div><select v-model="statusFilter"><option>All</option><option>Needs review</option><option>Approved</option><option>Rejected</option></select><span class="result-count">{{applicantGroups.length}} applicants</span></div>
          <div class="applicant-groups">
            <div v-for="g in applicantGroups" :key="g.key" class="applicant-group" :class="{open:openGroups[g.key]}">
              <button class="applicant-row" @click="toggleGroup(g.key)">
                <div class="avatar">{{g.key==='__none'?'—':initials(g.name)}}</div>
                <div class="who"><b>{{g.name}}</b><small>{{g.number}} · {{g.docs.length}} document{{g.docs.length===1?'':'s'}}</small></div>
                <div class="counts">
                  <span v-if="g.status" class="status" :class="g.status==='Confirmed'?'confirmed':'open'">{{g.status==='Open'?'In progress':g.status}}</span>
                  <span v-if="countBy(g.docs,'Approved')" class="status approved">{{countBy(g.docs,'Approved')}} approved</span>
                  <span v-if="countBy(g.docs,'Needs review')" class="status needs-review">{{countBy(g.docs,'Needs review')}} to review</span>
                  <span v-if="countBy(g.docs,'Rejected')" class="status rejected">{{countBy(g.docs,'Rejected')}} rejected</span>
                </div>
                <ChevronDown :size="17" class="chev"/>
              </button>
              <div v-if="openGroups[g.key]" class="applicant-docs">
                <div v-if="g.docs.length" class="table-wrap"><table><thead><tr><th>DOCUMENT</th><th>TYPE</th><th>DATE ADDED</th><th>CONFIDENCE</th><th>STATUS</th><th></th></tr></thead><tbody>
                  <tr v-for="d in g.docs" :key="d.id" @click="openDoc(d.id)"><td><div class="file-cell"><div class="file-icon"><FileText :size="16"/></div><div><b>{{d.filename}}</b><small>{{d.page_count}} page(s)</small></div></div></td><td>{{d.document_type}}<small v-if="d.expected_type&&d.expected_type!==d.document_type" style="display:block;color:#b4233a;margin-top:3px">Uploaded as {{d.expected_type}}</small></td><td>{{formatDate(d.created_at)}}</td><td><div class="confidence-cell"><div class="bar"><i :style="{width:pct(d.confidence)}"></i></div>{{pct(d.confidence)}}</div></td><td><span class="status" :class="d.status.toLowerCase().replace(/ /g,'-')">{{d.status}}</span></td><td @click.stop><button class="icon-btn" title="Open record" @click="openDoc(d.id)"><ArrowUpRight :size="16"/></button><button class="icon-btn" title="Delete record" @click="remove(d.id)"><Trash2 :size="15"/></button></td></tr>
                </tbody></table></div>
                <div v-else class="empty"><b>No documents uploaded yet</b><p>Open the application under Loan Applications to upload them.</p></div>
              </div>
            </div>
            <div v-if="!applicantGroups.length" class="empty"><div class="empty-icon"><Archive :size="23"/></div><b>No matching records</b><p>Try another search or create a loan application.</p></div>
          </div>
        </div>
        <div v-if="active==='Review Queue'" class="panel library-panel"><div class="toolbar"><div class="searchbox"><Search :size="16"/><input v-model="search" placeholder="Search filename or document type…"/></div><select v-model="statusFilter"><option>All</option><option>Needs review</option><option>Approved</option><option>Rejected</option></select><span class="result-count">{{filtered.filter(d=>active!=='Review Queue'||d.status==='Needs review').length}} records</span></div><div class="table-wrap"><table><thead><tr><th>DOCUMENT</th><th>APPLICANT</th><th>TYPE</th><th>DATE ADDED</th><th>CONFIDENCE</th><th>STATUS</th><th></th></tr></thead><tbody><tr v-for="d in filtered.filter(d=>active!=='Review Queue'||d.status==='Needs review')" :key="d.id"><td><div class="file-cell"><div class="file-icon"><FileText :size="16"/></div><div><b>{{d.filename}}</b><small>{{d.page_count}} page(s)</small></div></div></td><td>{{d.applicant_name||'—'}}</td><td>{{d.document_type}}</td><td>{{formatDate(d.created_at)}}</td><td><div class="confidence-cell"><div class="bar"><i :style="{width:pct(d.confidence)}"></i></div>{{pct(d.confidence)}}</div></td><td><span class="status" :class="d.status.toLowerCase().replace(/ /g,'-')">{{d.status}}</span></td><td><button class="icon-btn" title="Open record" @click="openDoc(d.id)"><ArrowUpRight :size="16"/></button><button class="icon-btn" title="Delete record" @click="remove(d.id)"><Trash2 :size="15"/></button></td></tr></tbody></table><div v-if="!filtered.length" class="empty"><div class="empty-icon"><Archive :size="23"/></div><b>No matching records</b><p>Try another search or upload a document.</p></div></div></div>
        <div v-if="selected && active === 'Document Details'" class="panel detail-panel"><div class="panel-head"><div><h3>{{selected.filename}}</h3><p>{{selected.document_type}} · {{selected.id}}</p></div><button class="secondary" @click="active=returnTo">
  <ChevronLeft :size="15"/> Back to {{returnTo}}
</button></div><section v-if="selected.has_original_file" class="preview-card detail-source"><div class="subpanel-head"><b>Original document</b><span>{{selected.page_count}} page(s)</span></div><div class="preview-body source-body"><SourceViewer :document-id="selected.id" :page-count="selected.page_count" :fields="selected.fields||{}" :active-field="activeField" @select="k=>activeField=k"/></div></section><div v-else class="preview-empty detail-source"><b>Original file not stored</b><small>This document was uploaded before original files were kept. Re-upload it to see it here.</small></div><div class="fields-grid"><div v-for="(v,k) in selected.fields" :key="k" class="field-item" :class="{located:v?.location, 'field-active':activeField===String(k)}" @click="v?.location&&(activeField=String(k))"><label>{{String(k).replace(/_/g,' ')}}<span v-if="v?.location" class="locate-pin" title="Show on the original">◎</span></label><b>{{fieldValue(v)}}</b><small>{{typeof v==='object'?`Confidence ${pct(v.confidence||0)}`:''}}</small></div></div>
<!-- IDVE VERIFICATION DASHBOARD -->
<IDVEReport
  :report="idveReport"
  :loading="idveLoading"
  :error="idveError"
  :document-id="selected.id"
  @refresh="loadIDVE"
/>
<!-- END IDVE VERIFICATION DASHBOARD --><div class="review-actions"><textarea v-model="notes" placeholder="Reviewer notes"></textarea><button class="secondary danger-text" @click="review('Rejected')">Reject</button><button class="primary" @click="review('Approved')"><Check :size="15"/> Approve</button></div></div>
      </template>
      <template v-else-if="active==='Analytics'">
        <div class="page-head"><div><div class="eyebrow">WORKSPACE PERFORMANCE</div><h1>Analytics<span>.</span></h1><p>Insights calculated from persisted document records. No sample metrics are shown.</p></div></div><div class="metric-grid"><div class="metric-card"><div class="metric-top"><span>Total records</span><div class="metric-icon purple"><Files :size="17"/></div></div><strong>{{metrics.total}}</strong><small>All processed documents</small></div><div class="metric-card"><div class="metric-top"><span>Approved</span><div class="metric-icon green"><CheckCircle2 :size="17"/></div></div><strong>{{metrics.approved}}</strong><small>Approved records</small></div><div class="metric-card"><div class="metric-top"><span>Needs review</span><div class="metric-icon amber"><Clock3 :size="17"/></div></div><strong>{{metrics.review}}</strong><small>Pending verification</small></div><div class="metric-card"><div class="metric-top"><span>Rejected</span><div class="metric-icon red"><X :size="17"/></div></div><strong>{{metrics.rejected}}</strong><small>Rejected records</small></div></div><div class="panel analytics-panel"><div class="panel-head"><div><h3>Document distribution</h3><p>Based on saved records</p></div></div><div v-if="docs.length" class="distribution"><div v-for="type in [...new Set(docs.map(d=>d.document_type))]" :key="type" class="dist-row"><div><b>{{type}}</b><span>{{docs.filter(d=>d.document_type===type).length}} docs</span></div><div class="bar"><i :style="{width:(docs.filter(d=>d.document_type===type).length/docs.length*100)+'%'}"></i></div></div></div><div v-else class="empty"><b>No analytics available yet</b><p>Process documents to populate real workspace analytics.</p></div></div>
      </template>
      <template v-else-if="active==='AI Insights'">
        <div class="page-head"><div><div class="eyebrow">DOCUMENT INTELLIGENCE</div><h1>AI Insights<span>.</span></h1><p>Rule-based validation and quality indicators currently available in this release.</p></div></div><div class="insight-grid"><div class="panel insight-card"><div class="insight-icon purple"><Sparkles :size="20"/></div><h3>Extraction quality</h3><p>Field confidence and OCR quality are generated by heuristics. They are indicators for human review, not proof that a document is genuine.</p><span class="status needs-review">Human verification required</span></div><div class="panel insight-card"><div class="insight-icon blue"><ShieldCheck :size="20"/></div><h3>Cross-document checks</h3><p>Cross-document identity and income reconciliation is not yet implemented. No consistency result is inferred without comparing an applicant's complete document set.</p><span class="status">Not enabled</span></div><div class="panel insight-card"><div class="insight-icon amber"><Zap :size="20"/></div><h3>LLM engine</h3><p>No external LLM provider is connected. Current extraction uses local OCR and deterministic Python rules.</p><span class="status">Future integration</span></div></div>
      </template>
      <template v-else>
        <div class="page-head"><div><div class="eyebrow">CONFIGURATION</div><h1>Settings<span>.</span></h1><p>Runtime configuration and integration readiness.</p></div></div><div class="panel settings-panel"><div class="setting-row"><div><b>Backend API</b><small>FastAPI service endpoint</small></div><span class="setting-value">/api · localhost:8000</span><span class="status" :class="health?'approved':'rejected'">{{health?'Connected':'Offline'}}</span></div><div class="setting-row"><div><b>OCR engines</b><small>RapidOCR preferred in auto mode, Tesseract fallback</small></div><span class="setting-value">Auto selection</span></div><div class="setting-row"><div><b>Supported documents</b><small>Initial DSA applicant document set</small></div><span class="setting-value">7 categories</span></div><div class="setting-row"><div><b>Upload limit</b><small>Configured in backend environment</small></div><span class="setting-value">20 MB / file</span></div><div class="setting-row"><div><b>Frappe / ERPNext</b><small>Integration adapter is not configured</small></div><span class="status">Disabled</span></div><div class="setting-row"><div><b>LLM extraction</b><small>No provider credentials or external calls configured</small></div><span class="status">Disabled</span></div><div class="security-callout"><ShieldCheck :size="19"/><div><b>Development security notice</b><p>This build is intended for local evaluation with synthetic or anonymised files. Authentication, role-based access, encryption at rest, malware scanning and production retention controls must be completed before processing real applicant information.</p></div></div></div>
      </template>
    </section>
    <footer><b>DocuLens</b><span>INTELLIGENT DOCUMENT PROCESSING</span><span class="footer-right">LOCAL DEVELOPMENT BUILD · HUMAN REVIEW REQUIRED</span></footer>
  </main>
  <div v-if="toast" class="toast"><CheckCircle2 :size="17"/>{{toast}}</div>
</div>
</template>
