# Typewriter Streaming Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add character-by-character typewriter effect to streaming assistant messages.

**Architecture:** Pure TypeScript `Typewriter` class (character queue + adaptive speed timer) in a new composable file, integrated into `ChatMessage.vue` via `ref` + `watch`. Store layer unchanged.

**Tech Stack:** Vue 3 + TypeScript, no new dependencies.

---

## File Structure

```
frontend/src/composables/
├── typewriter.ts      # CREATE: Typewriter class

frontend/src/components/
├── ChatMessage.vue    # MODIFY: integrate typewriter for streaming messages
```

---

### Task 1: Typewriter class

**Files:**
- Create: `frontend/src/composables/typewriter.ts`

- [ ] **Step 1: Write Typewriter class**

```typescript
/**
 * Typewriter — character-by-character text output with adaptive speed.
 *
 * Pure TypeScript (no Vue dependency). Call onChange callback to notify
 * the owning component when displayedText changes.
 */

export interface TypewriterOptions {
  minInterval: number     // slowest speed (ms/char), default 80
  maxInterval: number     // fastest speed (ms/char), default 10
  queueThreshold: number  // queue length at which speed maxes out, default 30
}

const DEFAULTS: Required<TypewriterOptions> = {
  minInterval: 80,
  maxInterval: 10,
  queueThreshold: 30,
}

export class Typewriter {
  private queue: string[] = []
  private timer: ReturnType<typeof setInterval> | null = null
  private consumedLength = 0
  private opts: Required<TypewriterOptions>

  displayedText = ''
  onChange: (() => void) | null = null

  constructor(opts?: Partial<TypewriterOptions>) {
    this.opts = { ...DEFAULTS, ...opts }
  }

  /** Feed the full source text. Only newly added characters are queued. */
  push(rawText: string): void {
    const delta = rawText.slice(this.consumedLength)
    this.consumedLength = rawText.length
    if (!delta) return

    for (const ch of delta) {
      this.queue.push(ch)
    }
    this._restartTimer()
  }

  /** Immediately output all queued characters. */
  flush(): void {
    while (this.queue.length > 0) {
      this.displayedText += this.queue.shift()!
    }
    this.onChange?.()
    this._clearTimer()
  }

  /** Stop the timer and release resources. */
  destroy(): void {
    this._clearTimer()
    this.onChange = null
  }

  // ── private ──

  private _restartTimer(): void {
    this._clearTimer()
    const interval = this._calcInterval()
    this.timer = setInterval(() => this._tick(), interval)
  }

  private _tick(): void {
    const ch = this.queue.shift()
    if (ch === undefined) {
      // queue drained — slow back down
      this._restartTimer()
      return
    }
    this.displayedText += ch
    this.onChange?.()
  }

  private _calcInterval(): number {
    if (this.queue.length === 0) return this.opts.minInterval
    const ratio = Math.min(1, this.queue.length / this.opts.queueThreshold)
    return this.opts.maxInterval + (this.opts.minInterval - this.opts.maxInterval) * (1 - ratio)
  }

  private _clearTimer(): void {
    if (this.timer !== null) {
      clearInterval(this.timer)
      this.timer = null
    }
  }
}
```

- [ ] **Step 2: Verify TypeScript compilation**

Run: `cd frontend && npx vue-tsc --noEmit src/composables/typewriter.ts`
Expected: no errors

- [ ] **Step 3: Commit**

```bash
git add frontend/src/composables/typewriter.ts
git commit -m "feat: add Typewriter class for character-by-character text output"
```

---

### Task 2: Integrate into ChatMessage.vue

**Files:**
- Modify: `frontend/src/components/ChatMessage.vue`

- [ ] **Step 1: Modify ChatMessage.vue**

The changes are in the `<script setup>` section. Add typewriter import, instance management, and a local `displayedText` ref.

Replace the existing script setup (lines 64-157) with the version below. The template stays the same except one change: `v-html="renderedContent"` becomes `v-html="renderedContent"` but computed from `displayedText` during streaming.

**Template change** (line 41): Change `v-html="renderedContent"` to reference the new computed property. Since the computed name stays the same (`renderedContent`), only its body changes.

**Script changes:**

```typescript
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
  images?: Array<{ url?: string; media_type?: string }>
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

// ── Render ────────────────────────────────────────────────────

const formatTime = (time: string | Date | undefined) => {
  if (!time) return ''
  const date = new Date(time)
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

function previewImage(url: string) {
  window.open(url, '_blank')
}

const renderedContent = computed(() => {
  // Streaming: use typewriter output; history: use full content
  const source = props.message.isStreaming ? displayedText.value : props.message.content
  if (!source) return ''
  return marked(source)
})

// ── Code blocks ───────────────────────────────────────────────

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
```

All imports at the top now include `onUnmounted` and `Typewriter`. The `renderedContent` computed now checks `isStreaming` — when streaming it uses `displayedText` (typewriter output), otherwise `message.content` directly.

- [ ] **Step 2: Verify TypeScript compilation**

Run: `cd frontend && npx vue-tsc --noEmit`
Expected: no errors

- [ ] **Step 3: Start dev server and do manual verification**

Run: `cd frontend && npm run dev`

1. Send a message in the chat UI
2. Verify the response appears character-by-character with typewriter effect
3. Refresh the page and select the same conversation — verify history messages appear instantly (no typewriter)

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/ChatMessage.vue
git commit -m "feat: add typewriter streaming effect to assistant messages"
```
