<template>
  <div class="chat-view">
    <div class="messages-area" ref="messagesContainer">
      <div class="messages-wrapper">
        <!-- Welcome screen -->
        <div v-if="chatStore.messages.length === 0" class="welcome">
          <div class="welcome-content">
            <div class="welcome-icon">
              <el-icon size="40" color="#ffffff"><Trophy /></el-icon>
            </div>
            <h1>今天想聊点什么？</h1>
            <p class="subtitle">智能助手随时为您解答问题</p>
            <div class="quick-questions">
              <button
                v-for="q in quickQuestions"
                :key="q.text"
                class="quick-btn"
                @click="selectQuestion(q.text)"
              >
                <el-icon size="16"><component :is="q.icon" /></el-icon>
                <span>{{ q.text }}</span>
              </button>
            </div>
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

    <!-- Floating Input -->
    <div class="input-area">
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
import { Trophy, Key, Coin, Present, Help } from '@element-plus/icons-vue'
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

const quickQuestions = [
  { text: '我账号登录不了了', icon: Key },
  { text: '充值没到账怎么办？', icon: Coin },
  { text: '现在有什么活动？', icon: Present },
  { text: '这个关卡怎么过？', icon: Help },
]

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

const selectQuestion = (question: string) => {
  inputMessage.value = question
  sendMessage()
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
          max-width: 560px;

          .welcome-icon {
            width: 72px;
            height: 72px;
            border-radius: var(--radius-lg);
            background: linear-gradient(135deg, var(--color-primary) 0%, var(--color-primary-hover) 100%);
            display: flex;
            align-items: center;
            justify-content: center;
            margin: 0 auto 24px;
            box-shadow: 0 8px 24px rgba(79, 70, 229, 0.25);
          }

          h1 {
            margin: 0 0 8px;
            font-size: 28px;
            font-weight: 600;
            color: var(--color-text-primary);
          }

          .subtitle {
            margin: 0 0 32px;
            color: var(--color-text-secondary);
            font-size: 15px;
          }

          .quick-questions {
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 12px;

            .quick-btn {
              display: flex;
              align-items: center;
              gap: 10px;
              padding: 14px 16px;
              border-radius: var(--radius-md);
              border: 1px solid var(--color-border);
              background: var(--color-bg-card);
              color: var(--color-text-primary);
              font-size: 14px;
              cursor: pointer;
              transition: all var(--transition-fast);
              text-align: left;

              .el-icon {
                color: var(--color-primary);
                flex-shrink: 0;
              }

              &:hover {
                border-color: var(--color-primary);
                box-shadow: var(--shadow-md);
                transform: translateY(-1px);
              }
            }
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
