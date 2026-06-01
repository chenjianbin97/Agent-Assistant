# Typewriter Streaming 设计文档

**日期:** 2026-06-01
**状态:** Draft

## 1. 概述

将当前 SSE 流式输出从"chunk 直接追加"改为"逐字打字机效果"。新增纯 TypeScript 类 `Typewriter`，在 `ChatMessage.vue` 组件层集成，自适应速度避免积压。

## 2. 组件

### 2.1 新增：Typewriter 类

**文件:** `frontend/src/composables/typewriter.ts`

纯 TypeScript 类，不依赖 Vue。

```typescript
interface TypewriterOptions {
  minInterval: number   // 默认 80（最慢，ms/字）
  maxInterval: number   // 默认 10（最快，ms/字）
  queueThreshold: number // 默认 30（队列超此长度开始加速）
}

class Typewriter {
  private queue: string[] = []
  private timer: ReturnType<typeof setInterval> | null = null
  private consumedLength = 0     // 已输出的源文本长度
  private opts: Required<TypewriterOptions>

  // 外部可读：当前显示的文本
  displayedText: string = ''
  onChange: (() => void) | null = null  // 回调，组件用它触发响应式更新

  constructor(opts?: Partial<TypewriterOptions>)
  push(rawText: string): void         // 外部喂入完整源文本
  flush(): void                        // 立即输出剩余
  destroy(): void                      // 清理定时器
}
```

**push() 逻辑：**
1. 计算增量：`delta = rawText.slice(consumedLength)`
2. `consumedLength = rawText.length`
3. 将 `delta` 拆分为单字符数组追加到 queue
4. 根据 `queue.length` 重算间隔并重启定时器

**定时器逻辑：**
1. 从 queue 头部取一个字符，追加到 `displayedText`
2. 调用 `onChange?.()` 通知组件更新
3. 队列空时恢复 `minInterval`

**间隔计算：**
```
ratio = min(1, queue.length / queueThreshold)
interval = maxInterval + (minInterval - maxInterval) * (1 - ratio)
```

### 2.2 修改：ChatMessage.vue

- 为 `isStreaming` 的 assistant 消息创建 `Typewriter` 实例
- `watch` 监听 `props.message.content` 变化，调用 `typewriter.push(newContent)`
- 渲染用本地 `displayedText` ref，非流式消息直接用 `props.message.content`
- `onUnmounted` 时 `typewriter.destroy()`

### 2.3 不变

- `chat.ts`（store）不动 — SSE 解析、事件处理逻辑完全不变
- 其他组件不动

## 3. 行为

| 场景 | 行为 |
|------|------|
| 流式消息 | 逐字输出，队列积压时自动加速 |
| 历史消息 | 直接显示全文，不走 typewriter |
| 流式完成 | `isStreaming` 变为 false，组件切换到直接渲染 `content`（全文立即显示） |
| 组件销毁 | `onUnmounted` 清理定时器 |

## 4. 兼容性

- Store 层零改动
- SSE 事件处理逻辑不变
- 现有 `parseSSEStream` 不变
