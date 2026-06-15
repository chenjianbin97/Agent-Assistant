<template>
  <div class="chat-input">
    <!-- File list -->
    <div v-if="attachedFiles.length > 0" class="file-list">
      <div v-for="file in attachedFiles" :key="file.name" class="file-tag">
        <el-icon size="12"><Document /></el-icon>
        <span>{{ file.name }}</span>
        <el-icon size="12" class="remove" @click="removeFile(file)"><Close /></el-icon>
      </div>
    </div>

    <!-- Image preview -->
    <div v-if="props.selectedImage" class="image-preview">
      <img :src="imagePreviewUrl" alt="预览" />
      <button class="remove-image" @click="removeImage">
        <el-icon size="12"><Close /></el-icon>
      </button>
    </div>

    <div
      class="input-capsule"
      :class="{ focused: isFocused, dragover: isDragOver, loading: loading, hero: props.mode === 'hero' }"
      @dragover.prevent="isDragOver = true"
      @dragleave="isDragOver = false"
      @drop.prevent="handleDrop"
    >
      <input
        ref="imageInput"
        type="file"
        accept=".jpg,.jpeg,.png,.gif,.webp"
        style="display: none"
        @change="handleImageSelect"
      />
      <input
        ref="fileInput"
        type="file"
        multiple
        accept=".pdf,.docx,.doc,.md,.txt,.json"
        style="display: none"
        @change="handleFileSelect"
      />
      <button v-if="props.mode !== 'hero' && !props.selectedImage" class="attach-btn" :disabled="loading" @click="imageInput?.click()">
        <el-icon size="18"><Picture /></el-icon>
      </button>
      <button v-if="props.mode !== 'hero'" class="attach-btn" :disabled="loading" @click="fileInput?.click()">
        <el-icon size="18"><Paperclip /></el-icon>
      </button>
      <textarea
        ref="textareaRef"
        v-model="inputValue"
        :placeholder="placeholder"
        rows="1"
        :disabled="loading"
        @keydown="handleKeydown"
        @focus="isFocused = true"
        @blur="isFocused = false"
        @input="autoResize"
      />
      <button
        class="send-btn"
        :class="{ active: canSend, loading: loading }"
        :disabled="!canSend || loading"
        @click="send"
      >
        <el-icon v-if="loading" class="spin" size="16"><Loading /></el-icon>
        <el-icon v-else size="16"><Promotion /></el-icon>
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, nextTick, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Promotion, Paperclip, Loading, Document, Close, Picture } from '@element-plus/icons-vue'

interface Props {
  modelValue: string
  loading?: boolean
  placeholder?: string
  attachedFiles?: File[]
  selectedImage?: File | null
  mode?: 'compact' | 'hero'
}

const props = withDefaults(defineProps<Props>(), {
  loading: false,
  placeholder: '输入消息...',
  attachedFiles: () => [],
  selectedImage: null,
  mode: 'compact',
})

const emit = defineEmits<{
  'update:modelValue': [value: string]
  'update:attachedFiles': [files: File[]]
  'update:selectedImage': [file: File | null]  // 新增
  send: []
}>()

const inputValue = computed({
  get: () => props.modelValue,
  set: (val) => emit('update:modelValue', val),
})

const textareaRef = ref<HTMLTextAreaElement>()
const fileInput = ref<HTMLInputElement>()
const imageInput = ref<HTMLInputElement>()
const imagePreviewUrl = ref<string>('')
const isFocused = ref(false)
const isDragOver = ref(false)

const canSend = computed(() => inputValue.value.trim().length > 0 || props.attachedFiles.length > 0)

function autoResize() {
  nextTick(() => {
    const el = textareaRef.value
    if (!el) return
    el.style.height = 'auto'
    const newHeight = Math.min(el.scrollHeight, 200)
    el.style.height = newHeight + 'px'
  })
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    if (canSend.value && !props.loading) {
      send()
    }
  }
}

function handleFileSelect(e: Event) {
  const files = Array.from((e.target as HTMLInputElement).files || [])
  const newFiles = [...props.attachedFiles, ...files]
  emit('update:attachedFiles', newFiles)
  if (fileInput.value) {
    fileInput.value.value = ''
  }
}

function handleImageSelect(e: Event) {
  const files = (e.target as HTMLInputElement).files
  if (files && files.length > 0) {
    const file = files[0]
    if (file.size > 10 * 1024 * 1024) {
      ElMessage.error('图片大小不能超过 10MB')
      return
    }
    emit('update:selectedImage', file)
    const reader = new FileReader()
    reader.onload = (ev) => {
      imagePreviewUrl.value = ev.target?.result as string
    }
    reader.readAsDataURL(file)
  }
  if (imageInput.value) {
    imageInput.value.value = ''
  }
}

function removeImage() {
  emit('update:selectedImage', null)
  imagePreviewUrl.value = ''
}

function handleDrop(e: DragEvent) {
  isDragOver.value = false
  const files = Array.from(e.dataTransfer?.files || []).filter(f =>
    ['.pdf','.docx','.doc','.md','.txt','.json'].some(ext =>
      f.name.toLowerCase().endsWith(ext)
    )
  )
  if (files.length > 0) {
    const newFiles = [...props.attachedFiles, ...files]
    emit('update:attachedFiles', newFiles)
  }
}

function removeFile(file: File) {
  const newFiles = props.attachedFiles.filter((f) => f !== file)
  emit('update:attachedFiles', newFiles)
}

function send() {
  if (!canSend.value || props.loading) return
  emit('send')
  nextTick(() => {
    const el = textareaRef.value
    if (el) {
      el.style.height = 'auto'
    }
  })
}

watch(
  () => props.modelValue,
  (val) => {
    if (!val) {
      nextTick(() => {
        const el = textareaRef.value
        if (el) {
          el.style.height = 'auto'
        }
      })
    }
  }
)

// 暴露方法给父组件，用于功能标签触发文件/图片选择
defineExpose({
  triggerFileInput: () => fileInput.value?.click(),
  triggerImageInput: () => imageInput.value?.click(),
})
</script>

<style scoped lang="scss">
.chat-input {
  .file-list {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 8px;
    padding: 0 4px;

    .file-tag {
      display: flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      background: var(--color-primary-light);
      border: 1px solid var(--color-primary-lighter);
      border-radius: var(--radius-full);
      font-size: 12px;
      color: var(--color-primary);
      max-width: 200px;

      span {
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
        flex: 1;
      }

      .remove {
        cursor: pointer;
        opacity: 0.6;
        transition: opacity var(--transition-fast);

        &:hover {
          opacity: 1;
          color: var(--color-danger);
        }
      }
    }
  }

  .image-preview {
    position: relative;
    display: inline-block;
    margin-bottom: 8px;

    img {
      max-height: 120px;
      max-width: 200px;
      border-radius: 8px;
      border: 1px solid var(--color-border);
      object-fit: cover;
    }

    .remove-image {
      position: absolute;
      top: -6px;
      right: -6px;
      width: 20px;
      height: 20px;
      border-radius: 50%;
      border: none;
      background: var(--color-danger);
      color: #fff;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 0;
    }
  }

  .input-capsule {
    display: flex;
    align-items: flex-end;
    gap: 8px;
    background: var(--color-bg-card);
    border-radius: var(--radius-full);
    padding: 10px 14px;
    border: 1px solid var(--color-border);
    box-shadow: var(--shadow-input);
    transition: all var(--transition-fast);

    &.focused {
      border-color: var(--color-primary-lighter);
      box-shadow: var(--shadow-input-focus);
    }

    &.dragover {
      border-color: var(--color-primary);
      background: var(--color-primary-light);
    }

    &.loading {
      opacity: 0.7;
      pointer-events: none;
    }

    textarea {
      flex: 1;
      background: transparent;
      border: none;
      outline: none;
      resize: none;
      font-size: 15px;
      line-height: 1.5;
      color: var(--color-text-primary);
      min-height: 32px;
      max-height: 200px;
      font-family: inherit;
      padding: 5px 0;

      &::placeholder {
        color: var(--color-text-tertiary);
      }

      &:disabled {
        opacity: 0.6;
      }

      overflow: hidden;
    }

    .attach-btn {
      width: 32px;
      height: 32px;
      border-radius: 50%;
      border: none;
      background: transparent;
      color: var(--color-text-tertiary);
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      transition: all var(--transition-fast);
      flex-shrink: 0;

      &:disabled {
        cursor: not-allowed;
        opacity: 0.4;
      }

      &:not(:disabled):hover {
        background: var(--color-bg-input);
        color: var(--color-text-secondary);
      }
    }

    .send-btn {
      width: 32px;
      height: 32px;
      border-radius: 50%;
      border: none;
      background: var(--color-border);
      color: #fff;
      cursor: not-allowed;
      display: flex;
      align-items: center;
      justify-content: center;
      transition: all var(--transition-fast);
      flex-shrink: 0;

      &.active {
        background: var(--color-primary);
        cursor: pointer;

        &:hover {
          background: var(--color-primary-hover);
          transform: scale(1.05);
        }
      }

      .spin {
        animation: spin 1s linear infinite;
      }
    }

    // hero 模式：大输入框卡片风格
    &.hero {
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
  }
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
