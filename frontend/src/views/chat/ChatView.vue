<template>
  <div class="chat-view">
    <div class="messages-area" ref="messagesContainer">
      <div class="messages-wrapper">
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

        <!-- Messages -->
        <div v-else class="messages-list">
          <ChatMessage
            v-for="message in chatStore.messages"
            :key="message.id"
            :message="message"
          />
        </div>

        <div ref="bottomAnchor" class="bottom-anchor"></div>
      </div>
    </div>

    <!-- Floating Input (only when messages exist) -->
    <div v-if="chatStore.messages.length > 0" class="input-area">
      <div class="input-wrapper">
        <ChatInput
          v-model="inputMessage"
          v-model:attachedFiles="attachedFiles"
          v-model:selectedImage="selectedImage"
          :loading="isSending || chatStore.loading"
          placeholder="输入消息..."
          @send="sendMessage"
        />
      </div>
      <div class="input-hint">
        <span>按 Enter 发送，Shift+Enter 换行</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import { useChatStore } from '@/stores/chat'
import ChatMessage from '@/components/ChatMessage.vue'
import ChatInput from '@/components/ChatInput.vue'

const chatStore = useChatStore()
const inputMessage = ref('')
const attachedFiles = ref<File[]>([])
const selectedImage = ref<File | null>(null)
const messagesContainer = ref<HTMLElement>()
const bottomAnchor = ref<HTMLElement>()
const heroInputRef = ref<InstanceType<typeof ChatInput>>()

let isUserScrolledUp = false

onMounted(() => {
  messagesContainer.value?.addEventListener('scroll', handleScroll)
})

onUnmounted(() => {
  messagesContainer.value?.removeEventListener('scroll', handleScroll)
})

const scrollToBottom = () => {
  nextTick(() => {
    if (!isUserScrolledUp) {
      bottomAnchor.value?.scrollIntoView({ behavior: 'smooth' })
    }
  })
}

const handleScroll = () => {
  const container = messagesContainer.value
  if (!container) return
  const threshold = 100
  isUserScrolledUp = container.scrollHeight - container.scrollTop - container.clientHeight > threshold
}

const isSending = ref(false)

const sendMessage = async () => {
  const content = inputMessage.value.trim()
  const files = attachedFiles.value
  const image = selectedImage.value
  if ((!content && files.length === 0 && !image) || isSending.value) return

  // 清空 UI
  inputMessage.value = ''
  attachedFiles.value = []
  selectedImage.value = null
  isSending.value = true

  let imageId: string | undefined
  let imageUrl: string | undefined

  // 上传图片
  if (image) {
    try {
      const result = await chatStore.uploadImage(image)
      imageId = result.image_id
      imageUrl = result.url
    } catch (e: any) {
      console.error('Image upload failed:', e)
      ElMessage.error(`图片上传失败：${e.message || '请检查后端服务状态'}`)
      isSending.value = false
      return
    }
  }

  // 上传文档附件（原有逻辑）
  let docIds: string[] = []
  if (files.length > 0) {
    try {
      for (const file of files) {
        const result = await chatStore.uploadAttachment(
          file,
          chatStore.currentConversation?.id
        )
        if (result?.doc_id) {
          docIds.push(result.doc_id)
        }
      }
    } catch (e: any) {
      console.error('Upload failed:', e)
      ElMessage.error(`文件上传失败：${e.message || '请检查后端服务状态'}`)
      isSending.value = false
      return
    }
  }

  await chatStore.sendMessage(content, docIds, imageId, imageUrl)
  isSending.value = false
}

watch(
  () => chatStore.messages.length,
  () => scrollToBottom()
)

watch(
  () => chatStore.messages[chatStore.messages.length - 1]?.content,
  () => scrollToBottom()
)
</script>

<style scoped lang="scss">
.chat-view {
  height: 100%;
  display: flex;
  flex-direction: column;
  position: relative;

  .messages-area {
    flex: 1;
    overflow-y: auto;
    scroll-behavior: smooth;

    &::-webkit-scrollbar {
      width: 6px;
    }

    &::-webkit-scrollbar-track {
      background: transparent;
    }

    &::-webkit-scrollbar-thumb {
      background: #e2e8f0;
      border-radius: 3px;
    }

    .messages-wrapper {
      max-width: var(--content-max-width);
      margin: 0 auto;
      padding: 0 24px;
      min-height: 100%;
      display: flex;
      flex-direction: column;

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

      .messages-list {
        flex: 1;
        padding: 24px 0;
      }

      .bottom-anchor {
        height: 1px;
      }
    }
  }

  .input-area {
    flex-shrink: 0;
    padding: 0 24px 20px;
    background: linear-gradient(to top, var(--color-bg-main) 60%, transparent);

    .input-wrapper {
      max-width: var(--content-max-width);
      margin: 0 auto;
    }

    .input-hint {
      text-align: center;
      font-size: 12px;
      color: var(--color-text-tertiary);
      margin-top: 8px;
    }
  }
}
</style>
