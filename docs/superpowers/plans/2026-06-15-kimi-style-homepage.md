# KIMI 风格主页改造 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 ChatView 空状态页面改造为 KIMI 风格：大品牌名 + 居中大输入框 + 功能标签胶囊

**Architecture:** 修改 ChatInput 组件新增 `hero` 模式（更大的输入框、卡片风格），修改 ChatView 的 welcome 区域嵌入 hero 输入框。发送第一条消息后自动切回底部 compact 输入框。

**Tech Stack:** Vue 3 Composition API, TypeScript, SCSS, Element Plus

---

### Task 1: ChatInput — 新增 hero 模式 + expose 方法

**Files:**
- Modify: `frontend/src/components/ChatInput.vue`

- [ ] **Step 1: 添加 `mode` prop 和 `defineExpose`**

在 `<script setup>` 中，Props 接口新增 `mode` 字段，并在末尾添加 `defineExpose`：

```typescript
interface Props {
  modelValue: string
  loading?: boolean
  placeholder?: string
  attachedFiles?: File[]
  selectedImage?: File | null
  mode?: 'compact' | 'hero'  // 新增
}

const props = withDefaults(defineProps<Props>(), {
  loading: false,
  placeholder: '输入消息...',
  attachedFiles: () => [],
  selectedImage: null,
  mode: 'compact',  // 新增
})
```

在 `</script>` 前添加 expose：

```typescript
// 暴露方法给父组件，用于功能标签触发文件/图片选择
defineExpose({
  triggerFileInput: () => fileInput.value?.click(),
  triggerImageInput: () => imageInput.value?.click(),
})
```

- [ ] **Step 2: 模板 — hero 模式下隐藏附件按钮**

将两个 attach-btn 用 `v-if="props.mode !== 'hero'"` 包裹：

```html
<button v-if="props.mode !== 'hero' && !props.selectedImage" class="attach-btn" :disabled="loading" @click="imageInput?.click()">
  <el-icon size="18"><Picture /></el-icon>
</button>
<button v-if="props.mode !== 'hero'" class="attach-btn" :disabled="loading" @click="fileInput?.click()">
  <el-icon size="18"><Paperclip /></el-icon>
</button>
```

- [ ] **Step 3: 模板 — input-capsule 绑定 mode class**

```html
<div
  class="input-capsule"
  :class="{ focused: isFocused, dragover: isDragOver, loading: loading, hero: props.mode === 'hero' }"
  ...
>
```

- [ ] **Step 4: 样式 — 新增 hero 模式样式**

在 `<style scoped lang="scss">` 的 `.input-capsule` 块末尾，添加 hero 覆写样式：

```scss
// hero 模式：大输入框卡片风格
.input-capsule.hero {
  border-radius: 16px;
  padding: 16px 20px;
  box-shadow: 0 4px 24px rgba(0, 0, 0, 0.06);
  border-color: #e8ecf1;
  background: #ffffff;
  min-height: 140px;
  align-items: flex-start;

  &.focused {
    border-color: var(--color-primary-lighter);
    box-shadow: 0 4px 28px rgba(79, 70, 229, 0.1);
  }

  textarea {
    font-size: 16px;
    min-height: 100px;
    line-height: 1.6;

    &::placeholder {
      color: #a0aec0;
    }
  }

  .send-btn {
    width: 36px;
    height: 36px;
    align-self: flex-end;

    &.active {
      background: var(--color-primary);
    }
  }
}
```

- [ ] **Step 5: 验证 — 检查页面无报错**

启动前端并确认 ChatInput compact 模式不受影响：

```bash
cd frontend && npm run dev
# 打开 http://localhost:3000，确认输入框正常显示和交互
```

---

### Task 2: ChatView — 重写 welcome 区域

**Files:**
- Modify: `frontend/src/views/chat/ChatView.vue`

- [ ] **Step 1: 模板 — 重写 welcome 区域**

将现有 welcome 模板块（第 6-25 行）替换为：

```html
<!-- Welcome screen — KIMI style -->
<div v-if="chatStore.messages.length === 0" class="welcome">
  <div class="welcome-content">
    <h1 class="brand-name">智能助手</h1>

    <div class="hero-input-area">
      <ChatInput
        ref="heroInputRef"
        v-model="inputMessage"
        v-model:attachedFiles="attachedFiles"
        v-model:selectedImage="selectedImage"
        :loading="isSending || chatStore.loading"
        placeholder="输入你的问题..."
        mode="hero"
        @send="sendMessage"
      />

      <!-- 功能标签 -->
      <div class="feature-tags">
        <button class="feature-tag" @click="heroInputRef?.triggerImageInput()">
          <span class="tag-icon">🖼</span>
          <span>上传图片</span>
        </button>
        <button class="feature-tag" @click="heroInputRef?.triggerFileInput()">
          <span class="tag-icon">📎</span>
          <span>上传文件</span>
        </button>
      </div>
    </div>

    <p class="welcome-hint">按 Enter 发送，Shift+Enter 换行</p>
  </div>
</div>
```

- [ ] **Step 2: 模板 — 底部 input-area 条件渲染**

将底部 input-area 用 `v-if` 包裹，仅在非空消息时显示：

```html
<!-- Floating Input (only when messages exist) -->
<div v-if="chatStore.messages.length > 0" class="input-area">
  ...
</div>
```

- [ ] **Step 3: Script — 添加 heroInputRef**

在 `<script setup>` 中，找到 `const bottomAnchor = ref<HTMLElement>()` 之后添加：

```typescript
const heroInputRef = ref<InstanceType<typeof ChatInput>>()
```

- [ ] **Step 4: Script — 移除旧图标导入，添加新图标**

将 `Trophy, Key, Coin, Present, Help` 替换为实际需要的图标（hero 模式不再需要这些快捷问题图标）。保留 `Trophy` 如果侧边栏仍使用它。检查引用后移除不再需要的导入：

```typescript
// 移除不再需要的图标导入（如果只用于 quickQuestions）
// Key, Coin, Present, Help 可移除
import { Trophy } from '@element-plus/icons-vue'
```

同时删除 `quickQuestions` 数组（第 74-79 行）。

- [ ] **Step 5: 样式 — 重写 welcome 样式**

将 `.welcome` 相关样式（第 211-278 行）替换为：

```scss
.welcome {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 60vh;

  .welcome-content {
    text-align: center;
    max-width: 720px;
    width: 100%;
    padding: 0 24px;

    .brand-name {
      margin: 0 0 40px;
      font-size: 32px;
      font-weight: 700;
      color: var(--color-text-primary);
      letter-spacing: -0.5px;
    }

    .hero-input-area {
      margin-bottom: 16px;
    }

    .feature-tags {
      display: flex;
      justify-content: center;
      gap: 10px;
      margin-top: 16px;

      .feature-tag {
        display: flex;
        align-items: center;
        gap: 6px;
        padding: 8px 16px;
        border-radius: 20px;
        border: 1px solid #e8ecf1;
        background: #f8fafc;
        color: #475569;
        font-size: 13px;
        cursor: pointer;
        transition: all 0.15s ease;
        font-family: inherit;

        .tag-icon {
          font-size: 15px;
          line-height: 1;
        }

        &:hover {
          border-color: var(--color-primary-lighter);
          background: var(--color-primary-light);
          color: var(--color-primary);
        }
      }
    }

    .welcome-hint {
      margin: 24px 0 0;
      color: var(--color-text-tertiary);
      font-size: 13px;
    }
  }
}
```

- [ ] **Step 6: 验证 — 端到端测试**

```bash
# 前端已在运行，打开 http://localhost:3000
# 1. 确认 welcome 页面显示"智能助手"品牌名 + 大输入框 + 功能标签
# 2. 点击"上传图片"标签，确认触发文件选择器
# 3. 点击"上传文件"标签，确认触发文件选择器
# 4. 输入文字，按 Enter 发送，确认切换到消息+底部输入框模式
```

---

### Task 3: 最终验证与提交

- [ ] **Step 1: 完整功能验证清单**

- [ ] Welcome 页面正确显示 KIMI 风格布局
- [ ] 品牌名"智能助手"居中显示
- [ ] 大输入框 placeholder "输入你的问题..."
- [ ] 功能标签"🖼 上传图片"和"📎 上传文件"点击正常
- [ ] 发送消息后切换到消息列表 + 底部 compact 输入框
- [ ] 侧边栏折叠/展开不受影响
- [ ] 知识库、网页库等其他页面不受影响

- [ ] **Step 2: 提交**

```bash
git add frontend/src/components/ChatInput.vue frontend/src/views/chat/ChatView.vue
git commit -m "feat: redesign welcome page with KIMI-style centered layout

- Add hero mode to ChatInput (larger textarea, card-style, expose methods)
- Rewrite ChatView welcome with brand name, hero input, and feature tags
- Keep sidebar and compact input mode unchanged"
```
