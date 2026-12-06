
<script setup>
import { ref, onMounted } from 'vue'

const apiStatus = ref('Checking backend...')
const apiMessage = ref('')

onMounted(async () => {
  try {
    const response = await fetch(
      'http://localhost:8000/health'
    )

    const data = await response.json()

    apiStatus.value = data.status
    apiMessage.value = data.application

  } catch (error) {
    apiStatus.value = 'Backend unavailable'
  }
})
</script>

<template>
  <main>
    <h1>AI Resume Matcher</h1>

    <h2>Backend Connection</h2>

    <p>Status: {{ apiStatus }}</p>
    <p>{{ apiMessage }}</p>
  </main>
</template>
