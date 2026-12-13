<script setup>
import { onMounted, ref } from 'vue'

const API = 'http://localhost:8000'

const apiStatus = ref('Checking backend...')
const candidates = ref([])
const jobs = ref([])

const resumeForm = ref({ name: '', email: '', file: null })
const resumeState = ref({ loading: false, error: '', result: null })

const jobForm = ref({ title: '', company: '', description: '' })
const jobState = ref({ loading: false, error: '', result: null })

const searchForm = ref({ query: '' })
const searchState = ref({ loading: false, error: '', result: null, progress: [] })

const reverseForm = ref({ candidateId: '' })
const reverseState = ref({ loading: false, error: '', result: null })

const evalForm = ref({ candidateId: '', jobId: '' })
const evalState = ref({ loading: false, error: '', result: null })

async function api(path, options = {}) {
  const response = await fetch(`${API}${path}`, options)
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail = data.detail
    const message = typeof detail === 'string'
      ? detail
      : Array.isArray(detail)
        ? detail.map((item) => item.msg).join(' ')
        : 'Request failed'
    throw new Error(message)
  }
  return data
}

async function refreshLists() {
  const [candidateRows, jobRows] = await Promise.all([
    api('/candidates'),
    api('/jobs'),
  ])
  candidates.value = candidateRows
  jobs.value = jobRows
}

onMounted(async () => {
  try {
    const health = await api('/health')
    apiStatus.value = health.application
  } catch {
    apiStatus.value = 'Backend unavailable'
    return
  }
  try {
    await refreshLists()
  } catch (error) {
    apiStatus.value = `API is up, but saved records could not be loaded. ${error.message}`
  }
})

function onFile(event) {
  resumeForm.value.file = event.target.files?.[0] ?? null
}

async function submitResume() {
  resumeState.value = { loading: true, error: '', result: null }
  try {
    const body = new FormData()
    body.append('name', resumeForm.value.name)
    body.append('email', resumeForm.value.email)
    body.append('file', resumeForm.value.file)
    resumeState.value.result = await api('/resumes', { method: 'POST', body })
    await refreshLists()
  } catch (error) {
    resumeState.value.error = error.message
  } finally {
    resumeState.value.loading = false
  }
}

async function submitJob() {
  jobState.value = { loading: true, error: '', result: null }
  try {
    jobState.value.result = await api('/jobs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(jobForm.value),
    })
    await refreshLists()
  } catch (error) {
    jobState.value.error = error.message
  } finally {
    jobState.value.loading = false
  }
}

function readSseChunk(chunk) {
  let event = 'message'
  let data = ''
  for (const line of chunk.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    if (line.startsWith('data:')) data += line.slice(5).trim()
  }
  return { event, data }
}

async function submitSearch() {
  searchState.value = { loading: true, error: '', result: null, progress: [] }
  try {
    const response = await fetch(`${API}/search/candidates/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query: searchForm.value.query, limit: 5 }),
    })
    if (!response.ok || !response.body) {
      const data = await response.json().catch(() => ({}))
      const detail = data.detail
      throw new Error(typeof detail === 'string' ? detail : 'Request failed')
    }
    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const chunks = buffer.split('\n\n')
      buffer = chunks.pop() ?? ''
      for (const chunk of chunks) {
        const { event, data } = readSseChunk(chunk)
        if (!data) continue
        const payload = JSON.parse(data)
        if (event === 'progress') searchState.value.progress.push(payload.message)
        if (event === 'error') throw new Error(payload.detail)
        if (event === 'result') searchState.value.result = payload
      }
    }
  } catch (error) {
    searchState.value.error = error.message
  } finally {
    searchState.value.loading = false
  }
}

async function submitReverse() {
  reverseState.value = { loading: true, error: '', result: null }
  try {
    reverseState.value.result = await api('/search/jobs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        candidate_id: Number(reverseForm.value.candidateId),
        limit: 5,
      }),
    })
  } catch (error) {
    reverseState.value.error = error.message
  } finally {
    reverseState.value.loading = false
  }
}

async function submitEvaluation() {
  evalState.value = { loading: true, error: '', result: null }
  try {
    evalState.value.result = await api('/evaluate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        candidate_id: Number(evalForm.value.candidateId),
        job_id: Number(evalForm.value.jobId),
      }),
    })
  } catch (error) {
    evalState.value.error = error.message
  } finally {
    evalState.value.loading = false
  }
}

function percent(value) {
  return `${Math.round(value * 100)}%`
}
</script>

<template>
  <main>
    <header>
      <p class="status">{{ apiStatus }}</p>
      <h1>Semantic job and candidate search</h1>
      <p class="lede">
        Upload a resume or a job description. Search uses the meaning of each extracted line, and each result shows the evidence that matched.
      </p>
    </header>

    <section>
      <h2>Upload a resume</h2>
      <form @submit.prevent="submitResume">
        <label>
          Name
          <input v-model="resumeForm.name" required />
        </label>
        <label>
          Email
          <input v-model="resumeForm.email" type="email" required />
        </label>
        <label>
          PDF or DOCX
          <input type="file" accept=".pdf,.docx" required @change="onFile" />
        </label>
        <button :disabled="resumeState.loading">
          {{ resumeState.loading ? 'Extracting...' : 'Extract and store' }}
        </button>
      </form>
      <p v-if="resumeState.error" class="error">{{ resumeState.error }}</p>
      <div v-if="resumeState.result" class="result">
        <p>{{ resumeState.result.name }} · {{ resumeState.result.items.length }} evidence items</p>
        <ul>
          <li v-for="item in resumeState.result.items" :key="item.text">
            <span>{{ item.category }}</span> {{ item.text }}
          </li>
        </ul>
      </div>
    </section>

    <section>
      <h2>Submit a job</h2>
      <form @submit.prevent="submitJob">
        <label>
          Title
          <input v-model="jobForm.title" required />
        </label>
        <label>
          Company
          <input v-model="jobForm.company" required />
        </label>
        <label>
          Description
          <textarea v-model="jobForm.description" rows="6" required />
        </label>
        <button :disabled="jobState.loading">
          {{ jobState.loading ? 'Extracting...' : 'Extract requirements' }}
        </button>
      </form>
      <p v-if="jobState.error" class="error">{{ jobState.error }}</p>
      <div v-if="jobState.result" class="result">
        <p>{{ jobState.result.title }} · {{ jobState.result.requirements.length }} requirements</p>
        <ul>
          <li v-for="item in jobState.result.requirements" :key="item.text">
            <span>{{ item.category }}</span> {{ item.text }}
          </li>
        </ul>
      </div>
    </section>

    <section>
      <h2>Search candidates</h2>
      <form @submit.prevent="submitSearch">
        <label>
          Natural-language query
          <textarea v-model="searchForm.query" rows="3" required placeholder="Find people who can build backend systems and work with databases" />
        </label>
        <button :disabled="searchState.loading">
          {{ searchState.loading ? 'Searching...' : 'Search' }}
        </button>
      </form>
      <ol v-if="searchState.progress.length" class="progress">
        <li
          v-for="(step, index) in searchState.progress"
          :key="`${index}-${step}`"
          :class="{ current: searchState.loading && index === searchState.progress.length - 1 }"
        >
          {{ step }}
        </li>
      </ol>
      <p v-if="searchState.error" class="error">{{ searchState.error }}</p>
      <div v-if="searchState.result" class="result">
        <p class="note">{{ searchState.result.note }}</p>
        <p v-if="searchState.result.results.length === 0">No stored evidence was close enough to this query.</p>
        <article v-for="match in searchState.result.results" :key="match.candidate_id">
          <h3>{{ match.name }} <small>{{ percent(match.similarity) }} similarity</small></h3>
          <p :class="match.supports_query ? 'supports' : 'error'">
            {{ match.supports_query ? 'These lines support the query.' : 'These lines do not support the query.' }}
            {{ match.reason }}
          </p>
          <ul>
            <li v-for="item in match.evidence" :key="item.text">
              <span>{{ item.category }} · {{ percent(item.similarity) }}</span> {{ item.text }}
            </li>
          </ul>
        </article>
      </div>
    </section>

    <section>
      <h2>Find jobs for a candidate</h2>
      <form @submit.prevent="submitReverse">
        <label>
          Candidate
          <select v-model="reverseForm.candidateId" required>
            <option disabled value="">Choose a candidate</option>
            <option v-for="person in candidates" :key="person.candidate_id" :value="person.candidate_id">
              {{ person.name }}
            </option>
          </select>
        </label>
        <button :disabled="reverseState.loading || candidates.length === 0">
          {{ reverseState.loading ? 'Searching...' : 'Find jobs' }}
        </button>
      </form>
      <p v-if="candidates.length === 0" class="note">Upload a resume before running this search.</p>
      <p v-if="reverseState.error" class="error">{{ reverseState.error }}</p>
      <div v-if="reverseState.result" class="result">
        <p class="note">{{ reverseState.result.note }}</p>
        <p v-if="reverseState.result.results.length === 0">No job requirements were close enough to this candidate.</p>
        <article v-for="match in reverseState.result.results" :key="match.job_id">
          <h3>{{ match.title }} <small>{{ match.company }} · {{ percent(match.similarity) }} similarity</small></h3>
          <ul>
            <li v-for="item in match.evidence" :key="item.text">
              <span>{{ item.category }} · {{ percent(item.similarity) }}</span> {{ item.text }}
            </li>
          </ul>
        </article>
      </div>
    </section>

    <section>
      <h2>Evaluate evidence</h2>
      <p class="note">This asks the language model whether the retrieved resume lines support a job's requirements. The score is separate from similarity.</p>
      <form @submit.prevent="submitEvaluation">
        <label>
          Candidate
          <select v-model="evalForm.candidateId" required>
            <option disabled value="">Choose a candidate</option>
            <option v-for="person in candidates" :key="person.candidate_id" :value="person.candidate_id">
              {{ person.name }}
            </option>
          </select>
        </label>
        <label>
          Job
          <select v-model="evalForm.jobId" required>
            <option disabled value="">Choose a job</option>
            <option v-for="job in jobs" :key="job.job_id" :value="job.job_id">
              {{ job.title }} · {{ job.company }}
            </option>
          </select>
        </label>
        <button :disabled="evalState.loading || candidates.length === 0 || jobs.length === 0">
          {{ evalState.loading ? 'Evaluating...' : 'Evaluate' }}
        </button>
      </form>
      <p v-if="evalState.error" class="error">{{ evalState.error }}</p>
      <div v-if="evalState.result" class="result">
        <h3>Evidence score {{ evalState.result.overall_score }}/100</h3>
        <p>{{ evalState.result.explanation }}</p>
        <p class="note">{{ evalState.result.note }}</p>
        <h3>Supported</h3>
        <ul>
          <li v-for="item in evalState.result.supported" :key="item.requirement">
            {{ item.requirement }} — {{ item.reason }}
          </li>
        </ul>
        <p v-if="!evalState.result.supported?.length">None reported.</p>
        <h3>No supporting evidence</h3>
        <ul>
          <li v-for="item in evalState.result.unsupported" :key="item.requirement">
            {{ item.requirement }} — {{ item.reason }}
          </li>
        </ul>
        <p v-if="!evalState.result.unsupported?.length">None reported.</p>
      </div>
    </section>
  </main>
</template>
