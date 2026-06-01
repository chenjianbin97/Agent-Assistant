<template>
  <div class="code-block">
    <div class="code-header">
      <span class="code-lang">{{ language }}</span>
      <button class="copy-btn" @click="copyCode">
        <el-icon v-if="copied"><Check /></el-icon>
        <el-icon v-else><DocumentCopy /></el-icon>
        <span>{{ copied ? '已复制' : '复制' }}</span>
      </button>
    </div>
    <pre><code ref="codeRef" :class="`language-${language}`">{{ code }}</code></pre>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { DocumentCopy, Check } from '@element-plus/icons-vue'
import hljs from 'highlight.js'
import 'highlight.js/styles/github-dark.css'

interface Props {
  code: string
  language?: string
}

const props = withDefaults(defineProps<Props>(), {
  language: 'text',
})

const codeRef = ref<HTMLElement>()
const copied = ref(false)

onMounted(() => {
  if (codeRef.value && props.language !== 'text') {
    hljs.highlightElement(codeRef.value)
  }
})

function copyCode() {
  navigator.clipboard.writeText(props.code).then(() => {
    copied.value = true
    setTimeout(() => {
      copied.value = false
    }, 1500)
  })
}
</script>

<style scoped lang="scss">
.code-block {
  background: #1e1e1e;
  border-radius: 10px;
  overflow: hidden;
  margin: 12px 0;

  .code-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 8px 16px;
    background: #2d2d2d;
    border-bottom: 1px solid #3a3a3a;

    .code-lang {
      font-size: 12px;
      color: #888;
      font-family: 'Monaco', 'Menlo', 'Consolas', monospace;
      text-transform: uppercase;
    }

    .copy-btn {
      display: flex;
      align-items: center;
      gap: 4px;
      background: transparent;
      border: 1px solid #555;
      color: #aaa;
      font-size: 11px;
      padding: 3px 10px;
      border-radius: 4px;
      cursor: pointer;
      transition: all 0.2s;

      &:hover {
        border-color: #10b981;
        color: #10b981;
      }
    }
  }

  pre {
    margin: 0;
    padding: 14px 16px;
    overflow-x: auto;

    code {
      font-family: 'Monaco', 'Menlo', 'Consolas', monospace;
      font-size: 13px;
      line-height: 1.6;
      color: #d4d4d4;
    }
  }
}
</style>
