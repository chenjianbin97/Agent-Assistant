<template>
  <div class="chat-message" :class="message.role">
    <!-- User message -->
    <template v-if="message.role === 'user'">
      <div class="message-row user-row">
        <div class="user-bubble">
          <div class="content-text">{{ message.content }}</div>
          <div v-if="message.images?.length" class="image-attachment">
            <img
              v-for="(img, idx) in message.images"
              :key="idx"
              :src="img.url || ''"
              alt="用户上传的图片"
              class="message-image"
              @click="previewImage(img.url || '')"
            />
          </div>
        </div>
        <span class="message-time">{{ formatTime(message.created_at) }}</span>
      </div>
    </template>

    <!-- Assistant message -->
    <template v-else>
      <div class="message-row assistant-row">
        <div class="assistant-avatar">
          <el-avatar :size="32">
            <el-icon><MagicStick /></el-icon>
          </el-avatar>
        </div>
        <div class="assistant-body">
          <AgentThinkingPanel
            v-if="message.thinking"
            :thinking="message.thinking"
            :is-streaming="message.isStreaming"
          />
          <div
            v-if="message.content"
            ref="contentRef"
            class="message-content"
            v-html="renderedContent"
          />
          <div v-else-if="message.isStreaming && !message.content" class="connecting-hint">
            <span class="pulse-dot" />
            <span>正在思考...</span>
          </div>
          <div v-if="message.isStreaming && message.content" class="typing-cursor" />
          <div v-if="message.references?.length" class="references">
            <span
              v-for="(ref, index) in message.references"
              :key="index"
              class="ref-tag"
            >
              [{{ index + 1 }}] {{ ref.document_name }}
            </span>
          </div>
          <span class="message-time">{{ formatTime(message.created_at) }}</span>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { MagicStick } from '@element-plus/icons-vue'
import { marked } from 'marked'
import AgentThinkingPanel from './AgentThinkingPanel.vue'
import type { ThinkingProcess } from '@/types/agent'
import { Typewriter } from '@/composables/typewriter'

interface Reference {
  document_name: string
}

interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  references?: Reference[]
  images?: Array<{ url?: string; media_type?: string }>  // 新增
  created_at: string
  thinking?: ThinkingProcess
  isStreaming?: boolean
}

interface Props {
  message: Message
}

const props = defineProps<Props>()
const contentRef = ref<HTMLElement>()

// ── Typewriter ────────────────────────────────────────────────

const typewriter = ref<Typewriter | null>(null)
const displayedText = ref('')

watch(
  () => props.message.isStreaming,
  (streaming) => {
    if (streaming && !typewriter.value) {
      typewriter.value = new Typewriter()
      typewriter.value.onChange = () => {
        displayedText.value = typewriter.value!.displayedText
      }
    }
    if (!streaming && typewriter.value) {
      typewriter.value.flush()
      typewriter.value.destroy()
      typewriter.value = null
    }
  },
)

watch(
  () => props.message.content,
  (content) => {
    if (typewriter.value) {
      typewriter.value.push(content)
    }
  },
)

onUnmounted(() => {
  typewriter.value?.destroy()
})

const formatTime = (time: string | Date | undefined) => {
  if (!time) return ''
  const date = new Date(time)
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

function previewImage(url: string) {
  window.open(url, '_blank')
}

// ── Render ────────────────────────────────────────────────────

const renderedContent = computed(() => {
  // Streaming: use typewriter output; history: use full content
  const source = props.message.isStreaming ? displayedText.value : props.message.content
  if (!source) return ''
  return marked(source)
})

onMounted(() => {
  enhanceCodeBlocks()
})

watch(renderedContent, () => {
  nextTick(() => {
    enhanceCodeBlocks()
  })
})

function enhanceCodeBlocks() {
  const container = contentRef.value
  if (!container) return

  const pres = container.querySelectorAll('pre')
  pres.forEach(pre => {
    if (pre.querySelector('.code-block-header')) return

    const code = pre.querySelector('code')
    const lang = code ? detectLanguage(code.className) : 'text'

    const header = document.createElement('div')
    header.className = 'code-block-header'
    header.innerHTML = `
      <span class="code-lang">${lang}</span>
      <button class="copy-btn">复制</button>
    `

    const btn = header.querySelector('.copy-btn') as HTMLButtonElement
    btn.addEventListener('click', () => {
      const text = code ? code.textContent || '' : pre.textContent || ''
      navigator.clipboard.writeText(text).then(() => {
        btn.textContent = '已复制'
        btn.classList.add('copied')
        setTimeout(() => {
          btn.textContent = '复制'
          btn.classList.remove('copied')
        }, 1500)
      })
    })

    pre.style.position = 'relative'
    pre.insertBefore(header, pre.firstChild)
  })
}

function detectLanguage(className: string): string {
  const match = className.match(/language-(\w+)/)
  return match ? match[1] : 'text'
}
</script>

<style scoped lang="scss">
.chat-message {
  padding: 16px 0;
  animation: fadeIn 0.3s ease;

  @keyframes fadeIn {
    from { opacity: 0; transform: translateY(6px); }
    to { opacity: 1; transform: translateY(0); }
  }
}

.message-row {
  display: flex;
  gap: 12px;
}

/* User message */
.user-row {
  flex-direction: column;
  align-items: flex-end;

  .user-bubble {
    max-width: 80%;
    background: var(--color-primary-light);
    padding: 10px 16px;
    border-radius: 16px 16px 4px 16px;
    color: var(--color-text-primary);
    font-size: 15px;
    line-height: 1.6;
  }

  .image-attachment {
    margin-top: 8px;

    .message-image {
      max-width: 240px;
      max-height: 200px;
      border-radius: 8px;
      cursor: pointer;
      object-fit: cover;
      border: 1px solid var(--color-border);

      &:hover {
        opacity: 0.9;
      }
    }
  }

  .message-time {
    font-size: 11px;
    color: var(--color-text-tertiary);
    margin-top: 4px;
  }
}

/* Assistant message */
.assistant-row {
  align-items: flex-start;

  .assistant-avatar {
    flex-shrink: 0;
    margin-top: 2px;

    :deep(.el-avatar) {
      background: linear-gradient(135deg, var(--color-primary) 0%, var(--color-primary-hover) 100%);
      color: #fff;
    }
  }

  .assistant-body {
    flex: 1;
    min-width: 0;

    .message-content {
      color: var(--color-text-primary);
      font-size: 15px;
      line-height: 1.7;
    }

    .message-time {
      display: block;
      font-size: 11px;
      color: var(--color-text-tertiary);
      margin-top: 6px;
    }

    .typing-cursor {
      display: inline-block;
      width: 2px;
      height: 1.2em;
      background: var(--color-primary);
      margin-left: 2px;
      vertical-align: text-bottom;
      animation: blink 1s step-end infinite;
    }

    .connecting-hint {
      display: flex;
      align-items: center;
      gap: 8px;
      color: var(--color-text-tertiary);
      font-size: 14px;
      padding: 4px 0;

      .pulse-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background: var(--color-primary);
        animation: pulse 1.5s ease-in-out infinite;
      }
    }

    .references {
      margin-top: 10px;
      display: flex;
      flex-wrap: wrap;
      gap: 8px;

      .ref-tag {
        font-size: 12px;
        color: var(--color-primary);
        background: var(--color-primary-light);
        padding: 4px 10px;
        border-radius: var(--radius-full);
        border: 1px solid var(--color-primary-lighter);
      }
    }
  }
}

@keyframes blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0; }
}
</style>
