# Right Trace Panel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move trace/debug from a separate route page into a permanent collapsible right panel alongside the chat view, with real-time streaming indicator.

**Architecture:** New Pinia `traceStore` manages trace data and panel state; new `RightPanel` component reuses existing StatsCards/TurnList/TurnPanel/InteractionItem; MainLayout adds third column; Sidebar "调" button triggers panel instead of route navigation; chatStore notifies traceStore on streaming start/end.

**Tech Stack:** Vue 3 Composition API, Pinia, TypeScript, SCSS, Element Plus

---

### Task 1: Create traceStore

**Files:**
- Create: `frontend/src/stores/trace.ts`

- [ ] **Step 1: Write the store file**

```typescript
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { Turn, TraceSummary } from '@/types/agent'
import { getConversationTurns } from '@/api/trace'

export const useTraceStore = defineStore('trace', () => {
  const conversationId = ref<string | null>(null)
  const turns = ref<Turn[]>([])
  const summary = ref<TraceSummary | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const isStreaming = ref(false)
  const panelExpanded = ref(false)

  const hasActiveTurn = computed(() => isStreaming.value)

  async function fetchTurns(convId: string) {
    conversationId.value = convId
    loading.value = true
    error.value = null
    try {
      const data = await getConversationTurns(convId)
      turns.value = data.turns
      summary.value = data.summary
    } catch (e: any) {
      error.value = e?.response?.data?.detail || e?.message || '加载失败'
      turns.value = []
      summary.value = null
    } finally {
      loading.value = false
    }
  }

  function startStreaming() {
    isStreaming.value = true
  }

  function finishStreaming() {
    isStreaming.value = false
    if (conversationId.value) {
      fetchTurns(conversationId.value)
    }
  }

  function openPanel(convId: string) {
    panelExpanded.value = true
    fetchTurns(convId)
  }

  function closePanel() {
    panelExpanded.value = false
  }

  function reset() {
    conversationId.value = null
    turns.value = []
    summary.value = null
    loading.value = false
    error.value = null
    isStreaming.value = false
  }

  return {
    conversationId,
    turns,
    summary,
    loading,
    error,
    isStreaming,
    panelExpanded,
    hasActiveTurn,
    fetchTurns,
    startStreaming,
    finishStreaming,
    openPanel,
    closePanel,
    reset,
  }
})
```

- [ ] **Step 2: Verify type-check**

```bash
cd frontend && npx vue-tsc --noEmit 2>&1 | grep "trace.ts" || echo "No errors in trace.ts"
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/stores/trace.ts
git commit -m "feat: add traceStore for right panel trace management"
```

---

### Task 2: Create RightPanel component

**Files:**
- Create: `frontend/src/components/RightPanel.vue`

- [ ] **Step 1: Write the RightPanel component**

```vue
<template>
  <aside
    class="right-panel"
    :class="{ expanded: isExpanded || traceStore.panelExpanded }"
    @mouseenter="isExpanded = true"
    @mouseleave="isExpanded = false"
  >
    <!-- Collapsed state -->
    <div v-if="!isExpanded && !traceStore.panelExpanded" class="collapsed-label">
      <span class="collapsed-text">调</span>
      <span class="collapsed-text">试</span>
      <span v-if="traceStore.hasActiveTurn" class="streaming-dot" />
    </div>

    <!-- Expanded state -->
    <template v-else>
      <div class="panel-header">
        <span class="panel-title">会话追踪</span>
        <div class="panel-actions">
          <span v-if="traceStore.hasActiveTurn" class="streaming-indicator">
            <span class="pulse-dot" /> 进行中
          </span>
          <el-button
            :icon="Refresh"
            :loading="traceStore.loading"
            circle
            size="small"
            @click="handleRefresh"
          />
        </div>
      </div>

      <div class="panel-body">
        <!-- Loading -->
        <el-skeleton v-if="traceStore.loading && traceStore.turns.length === 0" :rows="6" animated />

        <!-- Error -->
        <el-result
          v-else-if="traceStore.error"
          status="error"
          sub-description="加载失败"
        >
          <template #extra>
            <el-button size="small" @click="handleRefresh">重试</el-button>
          </template>
        </el-result>

        <!-- Empty -->
        <el-empty
          v-else-if="!traceStore.summary || traceStore.turns.length === 0"
          description="暂无交互记录"
          :image-size="60"
        />

        <!-- Data -->
        <template v-else>
          <StatsCards :summary="traceStore.summary" />
          <TurnList :turns="traceStore.turns" />
        </template>
      </div>
    </template>
  </aside>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { Refresh } from '@element-plus/icons-vue'
import { useTraceStore } from '@/stores/trace'
import StatsCards from '@/views/trace/StatsCards.vue'
import TurnList from '@/views/trace/TurnList.vue'

const traceStore = useTraceStore()
const isExpanded = ref(false)

function handleRefresh() {
  if (traceStore.conversationId) {
    traceStore.fetchTurns(traceStore.conversationId)
  }
}
</script>

<style scoped lang="scss">
.right-panel {
  width: 48px;
  height: 100vh;
  background: var(--color-bg-sidebar);
  display: flex;
  flex-direction: column;
  position: relative;
  flex-shrink: 0;
  transition: width var(--transition-normal);
  overflow: hidden;
  border-left: 1px solid rgba(255, 255, 255, 0.06);

  &.expanded {
    width: 360px;
  }

  .collapsed-label {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 4px;
    position: relative;

    .collapsed-text {
      font-size: 13px;
      color: #64748b;
      writing-mode: vertical-rl;
      letter-spacing: 2px;
    }

    .streaming-dot {
      position: absolute;
      top: 12px;
      right: 12px;
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: #10b981;
      box-shadow: 0 0 6px rgba(16, 185, 129, 0.5);
      animation: pulse 1.5s ease-in-out infinite;
    }
  }

  .panel-header {
    height: 56px;
    display: flex;
    align-items: center;
    padding: 0 16px;
    gap: 8px;
    flex-shrink: 0;
    border-bottom: 1px solid rgba(255, 255, 255, 0.06);

    .panel-title {
      color: #e2e8f0;
      font-size: 15px;
      font-weight: 600;
      flex: 1;
      white-space: nowrap;
    }

    .panel-actions {
      display: flex;
      align-items: center;
      gap: 8px;

      .streaming-indicator {
        display: flex;
        align-items: center;
        gap: 4px;
        font-size: 11px;
        color: #10b981;
        white-space: nowrap;

        .pulse-dot {
          width: 6px;
          height: 6px;
          border-radius: 50%;
          background: #10b981;
          animation: pulse 1.5s ease-in-out infinite;
        }
      }
    }
  }

  .panel-body {
    flex: 1;
    overflow-y: auto;
    padding: 12px;
    min-height: 0;
    color: #94a3b8;
    font-size: 13px;

    &::-webkit-scrollbar {
      width: 4px;
    }

    &::-webkit-scrollbar-track {
      background: transparent;
    }

    &::-webkit-scrollbar-thumb {
      background: rgba(255, 255, 255, 0.08);
      border-radius: 2px;
    }
  }
}

@keyframes pulse {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: 0.5; transform: scale(1.3); }
}
</style>
```

- [ ] **Step 2: Verify type-check**

```bash
cd frontend && npx vue-tsc --noEmit 2>&1 | grep "RightPanel" || echo "No errors in RightPanel"
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/components/RightPanel.vue
git commit -m "feat: add RightPanel component for trace debugging"
```

---

### Task 3: Modify MainLayout — add right panel

**Files:**
- Modify: `frontend/src/layouts/MainLayout.vue`

- [ ] **Step 1: Update template to include RightPanel**

Replace the entire file content:

```vue
<template>
  <div class="main-layout">
    <Sidebar />
    <main class="main-content">
      <router-view />
    </main>
    <RightPanel />
  </div>
</template>

<script setup lang="ts">
import Sidebar from '@/components/Sidebar.vue'
import RightPanel from '@/components/RightPanel.vue'
</script>

<style scoped lang="scss">
.main-layout {
  display: flex;
  height: 100vh;
  width: 100vw;
  overflow: hidden;
  background: var(--color-bg-main);

  .main-content {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    background: var(--color-bg-main);
    display: flex;
    flex-direction: column;
  }
}
</style>
```

- [ ] **Step 2: Verify the page loads**

```bash
curl -s -o /dev/null -w "HTTP %{http_code}" http://localhost:3000
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/layouts/MainLayout.vue
git commit -m "feat: add RightPanel to MainLayout three-column layout"
```

---

### Task 4: Modify Sidebar — trace button triggers right panel

**Files:**
- Modify: `frontend/src/components/Sidebar.vue`

- [ ] **Step 1: Import traceStore**

In `<script setup>`, add after `const chatStore = useChatStore()`:

```typescript
import { useTraceStore } from '@/stores/trace'
```

And after `const chatStore = useChatStore()`:

```typescript
const traceStore = useTraceStore()
```

- [ ] **Step 2: Replace trace button handler**

Find:
```html
<el-button
  v-if="chatStore.currentConversation?.id === conv.id"
  text
  size="small"
  class="trace-btn"
  @click.stop="$router.push(`/conversations/${conv.id}/trace`)"
>
  调
</el-button>
```

Replace with:
```html
<el-button
  v-if="chatStore.currentConversation?.id === conv.id"
  text
  size="small"
  class="trace-btn"
  @click.stop="traceStore.openPanel(conv.id)"
>
  调
</el-button>
```

- [ ] **Step 3: Remove router import if no longer needed**

Check if `useRouter` is used elsewhere in Sidebar. If only used for the trace button, remove `useRouter` import. (In the current code, `useRouter` is not imported in Sidebar — `$router` is used directly in the template. So no change needed.)

- [ ] **Step 4: Verify type-check**

```bash
cd frontend && npx vue-tsc --noEmit 2>&1 | grep "Sidebar" || echo "No errors in Sidebar"
```

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/Sidebar.vue
git commit -m "feat: sidebar trace button opens right panel"
```

---

### Task 5: Remove trace route + integrate streaming

**Files:**
- Modify: `frontend/src/router/index.ts`
- Modify: `frontend/src/stores/chat.ts`

- [ ] **Step 1: Remove trace route**

In `frontend/src/router/index.ts`, delete the trace route block (lines 45-49):

```typescript
// Delete these lines:
{
  path: 'conversations/:id/trace',
  name: 'Trace',
  component: () => import('@/views/trace/TraceView.vue'),
},
```

- [ ] **Step 2: Add traceStore streaming hooks to chatStore**

In `frontend/src/stores/chat.ts`, add import at top (after the existing `@/types/agent` import, line 4):

```typescript
import { useTraceStore } from '@/stores/trace'
```

Inside `defineStore('chat', () => {`, add after `const loading = ref(false)` (line 65):

```typescript
const traceStore = useTraceStore()
```

Find `loading.value = true` in `sendMessage` (line 115). Add after it:

```typescript
traceStore.startStreaming()
```

Find `loading.value = false` in the `finally` block (line 281). Add after it:

```typescript
traceStore.finishStreaming()
```

- [ ] **Step 3: Verify type-check**

```bash
cd frontend && npx vue-tsc --noEmit 2>&1 | grep -E "router/index|stores/chat" || echo "No errors in modified files"
```

- [ ] **Step 4: Commit**

```bash
git add frontend/src/router/index.ts frontend/src/stores/chat.ts
git commit -m "feat: remove trace route, integrate traceStore streaming into chatStore"
```

---

### Task 6: Final verification

- [ ] **Step 1: Full type-check (excluding pre-existing errors)**

```bash
cd frontend && npx vue-tsc --noEmit 2>&1 | grep -v "AgentThinkingPanel\|locale/zh-cn\|auth.ts.*fetchUser\|chat.ts.*PlanStep\|Register.vue.*rule\|WebPageView.vue.*response"
```

Expected: no output (all errors are pre-existing).

- [ ] **Step 2: Manual verification checklist**

- [ ] 页面加载正常，三栏布局正确
- [ ] 左侧边栏折叠/展开正常
- [ ] 右侧面板默认折叠（显示"调试"竖排文字）
- [ ] 鼠标悬停右侧面板 → 展开，移出 → 折叠
- [ ] 侧边栏点击"调"按钮 → 右侧面板展开并加载 trace 数据
- [ ] 发送消息时右侧面板显示绿色流式指示器
- [ ] 消息完成后右侧面板自动刷新数据
- [ ] 刷新按钮手动重新加载数据
