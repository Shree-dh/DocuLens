<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'

type FieldLocation = { page: number; box: [number, number, number, number] }

const props = defineProps<{
  documentId: string
  pageCount: number
  fields: Record<string, any>
  activeField: string | null
}>()

const emit = defineEmits<{ select: [key: string] }>()

const page = ref(1)
const loading = ref(true)
const failed = ref(false)
const scroller = ref<HTMLElement | null>(null)

const imageUrl = computed(
  () => `/api/documents/${encodeURIComponent(props.documentId)}/pages/${page.value}/image`
)

function locationOf(value: any): FieldLocation | null {
  const location = value && typeof value === 'object' ? value.location : null
  return location && Array.isArray(location.box) && location.box.length === 4 ? location : null
}

// Fields located on the current page. Fields that share a box (e.g. a date and
// date of birth) collapse into one highlight with both labels.
const highlights = computed(() => {
  const byBox = new Map<string, { keys: string[]; box: number[] }>()
  for (const [key, value] of Object.entries(props.fields || {})) {
    const location = locationOf(value)
    if (!location || location.page !== page.value) continue
    const id = location.box.join(',')
    const entry = byBox.get(id) || { keys: [], box: location.box }
    entry.keys.push(key)
    byBox.set(id, entry)
  }
  return [...byBox.values()]
})

const locatedCount = computed(
  () => Object.values(props.fields || {}).filter(value => locationOf(value)).length
)

function label(key: string) {
  return key.replace(/_/g, ' ')
}

function boxStyle(box: number[]) {
  const [x0, y0, x1, y1] = box
  const pad = 0.004
  return {
    left: `${Math.max(0, x0 - pad) * 100}%`,
    top: `${Math.max(0, y0 - pad) * 100}%`,
    width: `${(x1 - x0 + pad * 2) * 100}%`,
    height: `${(y1 - y0 + pad * 2) * 100}%`
  }
}

function goTo(target: number) {
  if (target < 1 || target > props.pageCount || target === page.value) return
  page.value = target
}

watch(imageUrl, () => {
  loading.value = true
  failed.value = false
})

watch(() => props.documentId, () => {
  page.value = 1
})

// Selecting a field elsewhere jumps to its page and scrolls its box into view.
watch(
  () => props.activeField,
  async key => {
    const location = key ? locationOf(props.fields?.[key]) : null
    if (!location) return
    goTo(location.page)
    await nextTick()
    const element = scroller.value?.querySelector('.sv-box.active') as HTMLElement | null
    element?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  }
)
</script>

<template>
  <div class="sv">
    <div class="sv-toolbar">
      <span class="sv-hint">
        {{ locatedCount ? 'Click a highlight or a field to match them up' : 'No field positions saved for this document' }}
      </span>
      <div v-if="pageCount > 1" class="sv-pages">
        <button :disabled="page <= 1" @click="goTo(page - 1)" aria-label="Previous page">‹</button>
        <span>Page {{ page }} / {{ pageCount }}</span>
        <button :disabled="page >= pageCount" @click="goTo(page + 1)" aria-label="Next page">›</button>
      </div>
    </div>

    <div ref="scroller" class="sv-scroll">
      <div v-if="failed" class="sv-message">Could not load this page of the original document.</div>
      <div v-else class="sv-page">
        <img
          :src="imageUrl"
          :alt="`Page ${page} of the original document`"
          @load="loading = false"
          @error="loading = false; failed = true"
        />
        <template v-if="!loading">
          <button
            v-for="h in highlights"
            :key="h.box.join(',')"
            class="sv-box"
            :class="{ active: activeField && h.keys.includes(activeField) }"
            :style="boxStyle(h.box)"
            :title="h.keys.map(label).join(', ')"
            @click="emit('select', h.keys[0])"
          >
            <span class="sv-tag">{{ h.keys.map(label).join(' · ') }}</span>
          </button>
        </template>
        <div v-if="loading" class="sv-message sv-loading">Loading page…</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.sv { display: flex; flex-direction: column; height: 100%; min-height: 0; }
.sv-toolbar {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 8px 12px; border-bottom: 1px solid #e5e9f1; color: #606876; font-size: 9px;
}
.sv-pages { display: flex; align-items: center; gap: 8px; white-space: nowrap; }
.sv-pages button {
  width: 24px; height: 24px; border: 1px solid #dfe1e7; border-radius: 6px;
  background: #f2f4f9; color: #222938; cursor: pointer; font-size: 14px; line-height: 1;
}
.sv-pages button:disabled { opacity: .4; cursor: default; }
.sv-scroll { flex: 1; min-height: 0; overflow: auto; background: #fcfcfe; padding: 10px; }
.sv-page { position: relative; width: 100%; line-height: 0; background: white; }
.sv-page img { width: 100%; height: auto; display: block; }
.sv-box {
  position: absolute; padding: 0; border: 2px solid rgba(60, 35, 213, .75);
  border-radius: 3px; background: rgba(60, 35, 213, .12); cursor: pointer;
  transition: background .15s, border-color .15s, box-shadow .15s;
}
.sv-box:hover { background: rgba(60, 35, 213, .25); }
.sv-box.active {
  border-color: #c68120; background: rgba(198, 129, 32, .28);
  box-shadow: 0 0 0 3px rgba(198, 129, 32, .35);
}
.sv-tag {
  position: absolute; left: -2px; bottom: 100%; margin-bottom: 2px; padding: 2px 5px;
  border-radius: 3px; background: #5b3fe0; color: white; font-size: 9px; line-height: 1.3;
  white-space: nowrap; text-transform: capitalize; opacity: 0; pointer-events: none;
}
.sv-box:hover .sv-tag, .sv-box.active .sv-tag { opacity: 1; }
.sv-box.active .sv-tag { background: #a86b14; }
.sv-message { padding: 30px; color: #606876; font-size: 11px; line-height: 1.5; text-align: center; }
.sv-loading { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; background: #fcfcfe; }
</style>
