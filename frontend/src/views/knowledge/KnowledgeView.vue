<template>
  <div class="knowledge-view">
    <div class="header">
      <h2>知识库管理</h2>
      <el-button type="primary" :icon="Plus" @click="showCreateDialog = true">
        创建知识库
      </el-button>
    </div>

    <div class="kb-list">
      <el-card
        v-for="kb in knowledgeBases"
        :key="kb.id"
        class="kb-card"
        shadow="hover"
      >
        <div class="kb-header">
          <div class="kb-info">
            <h3>{{ kb.name }}</h3>
            <p class="description">{{ kb.description || '暂无描述' }}</p>
          </div>
          <el-tag :type="kb.is_public ? 'success' : 'info'">
            {{ kb.is_public ? '公开' : '私有' }}
          </el-tag>
        </div>

        <div class="kb-stats">
          <div class="stat">
            <el-icon><Document /></el-icon>
            <span>{{ kb.document_count }} 个文档</span>
          </div>
          <div class="stat">
            <el-icon><DataLine /></el-icon>
            <span>{{ kb.total_chunks }} 个块</span>
          </div>
        </div>

        <div class="kb-actions">
          <el-button type="primary" text @click="openUploadDialog(kb)">
            <el-icon><Upload /></el-icon>
            上传
          </el-button>
          <el-button type="primary" text @click="viewDocuments(kb)">
            <el-icon><View /></el-icon>
            查看
          </el-button>
          <el-button type="danger" text @click="deleteKB(kb)">
            <el-icon><Delete /></el-icon>
            删除
          </el-button>
        </div>
      </el-card>
    </div>

    <!-- Create KB Dialog -->
    <el-dialog v-model="showCreateDialog" title="创建知识库" width="500px">
      <el-form :model="createForm" label-width="100px">
        <el-form-item label="名称">
          <el-input v-model="createForm.name" placeholder="请输入知识库名称" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input
            v-model="createForm.description"
            type="textarea"
            placeholder="请输入描述"
          />
        </el-form-item>
        <el-form-item label="可见性">
          <el-radio-group v-model="createForm.is_public">
            <el-radio :label="false">私有</el-radio>
            <el-radio :label="true">公开</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showCreateDialog = false">取消</el-button>
        <el-button type="primary" @click="createKB">创建</el-button>
      </template>
    </el-dialog>

    <!-- Upload Dialog -->
    <el-dialog v-model="showUploadDialog" title="上传文档" width="500px">
      <el-upload
        drag
        action="/api/v1/documents/upload"
        :data="{ kb_id: selectedKB?.id }"
        :headers="uploadHeaders"
        :on-success="handleUploadSuccess"
        :on-error="handleUploadError"
        accept=".pdf,.docx,.doc,.md,.txt"
      >
        <el-icon class="el-icon--upload"><upload-filled /></el-icon>
        <div class="el-upload__text">
          拖拽文件到此处或<em>点击上传</em>
        </div>
        <template #tip>
          <div class="el-upload__tip">
            支持格式：PDF、Word、Markdown、TXT（最大100MB）
          </div>
        </template>
      </el-upload>
    </el-dialog>

    <!-- Document List Dialog -->
    <el-dialog v-model="showDocumentDialog" :title="`${selectedKB?.name || ''} - 文档列表`" width="800px">
      <div v-if="documents.length === 0" class="empty-state">
        <el-icon size="48" color="#ccc"><Document /></el-icon>
        <p>暂无文档，请先上传</p>
      </div>

      <el-table v-else :data="documents" style="width: 100%">
        <el-table-column prop="original_filename" label="文件名" />
        <el-table-column prop="file_type" label="类型" width="100">
          <template #default="{ row }">
            <el-tag size="small">{{ row.file_type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="file_size" label="大小" width="120">
          <template #default="{ row }">
            {{ formatFileSize(row.file_size) }}
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tooltip
              v-if="row.status === 'error' && row.error_message"
              :content="row.error_message"
              placement="top"
              effect="dark"
            >
              <el-tag :type="getStatusType(row.status)" size="small" class="error-tag">
                {{ getStatusText(row.status) }}
                <el-icon v-if="row.error_message"><Warning /></el-icon>
              </el-tag>
            </el-tooltip>
            <el-tag v-else :type="getStatusType(row.status)" size="small">
              {{ getStatusText(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="240">
          <template #default="{ row }">
            <el-button
              v-if="row.status === 'pending' || row.status === 'error'"
              type="success"
              text
              size="small"
              :loading="processingDocId === row.id"
              :disabled="!!processingDocId && processingDocId !== row.id"
              @click="processDocument(row)"
            >
              {{ processingDocId === row.id ? '处理中...' : '处理' }}
            </el-button>
            <el-button type="primary" text size="small" @click="viewDocumentChunks(row)">
              查看分块
            </el-button>
            <el-button type="primary" text size="small" @click="viewDocumentContent(row)">
              查看内容
            </el-button>
            <el-button type="danger" text size="small" @click="deleteDocument(row)">
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <!-- Document Content Dialog -->
    <el-dialog v-model="showContentDialog" :title="currentDocument?.original_filename || '文档内容'" width="900px">
      <div class="document-content" v-if="documentContent">
        <pre>{{ documentContent }}</pre>
      </div>
      <div v-else class="loading-content">
        <el-icon class="is-loading"><Loading /></el-icon>
        <p>加载中...</p>
      </div>
    </el-dialog>

    <!-- Document Chunks Dialog -->
    <el-dialog v-model="showChunksDialog" :title="`${currentDocument?.original_filename || ''} - 分块列表`" width="1000px">
      <div v-if="documentChunks.length === 0" class="empty-state">
        <el-icon size="48" color="#ccc"><Document /></el-icon>
        <p>暂无分块数据</p>
      </div>

      <div v-else class="chunks-info">
        <span>共 {{ documentChunks.length }} 个分块</span>
      </div>

      <div v-if="documentChunks.length > 0" class="chunks-list">
        <div v-for="(chunk, index) in documentChunks" :key="chunk.id" class="chunk-item">
          <div class="chunk-header">
            <span class="chunk-index">#{{ index + 1 }}</span>
            <span class="chunk-meta">
              <el-tag size="small" type="info">字数: {{ chunk.content.length }}</el-tag>
              <el-tag v-if="chunk.token_count" size="small" type="info">token: {{ chunk.token_count }}</el-tag>
            </span>
          </div>
          <div class="chunk-content">
            <pre>{{ chunk.content }}</pre>
          </div>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { Plus, Document, DataLine, Upload, View, Delete, UploadFilled, Loading, Warning } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import axios from 'axios'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()

const knowledgeBases = ref<any[]>([])
const showCreateDialog = ref(false)
const showUploadDialog = ref(false)
const showDocumentDialog = ref(false)
const showContentDialog = ref(false)
const showChunksDialog = ref(false)
const selectedKB = ref<any>(null)
const documents = ref<any[]>([])
const currentDocument = ref<any>(null)
const documentContent = ref('')
const documentChunks = ref<any[]>([])
const processingDocId = ref<string | null>(null)

const createForm = ref({
  name: '',
  description: '',
  is_public: false,
})

const uploadHeaders = computed(() => ({
  Authorization: `Bearer ${authStore.token}`,
}))

const fetchKnowledgeBases = async () => {
  try {
    const response = await axios.get('/api/v1/knowledge-bases')
    knowledgeBases.value = response.data
  } catch (error) {
    ElMessage.error('获取知识库列表失败')
  }
}

const createKB = async () => {
  try {
    await axios.post('/api/v1/knowledge-bases', createForm.value)
    ElMessage.success('知识库创建成功')
    showCreateDialog.value = false
    createForm.value = { name: '', description: '', is_public: false }
    fetchKnowledgeBases()
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '创建失败')
  }
}

const deleteKB = async (kb: any) => {
  try {
    await ElMessageBox.confirm('确定要删除此知识库吗？', '警告', {
      type: 'warning',
    })
    await axios.delete(`/api/v1/knowledge-bases/${kb.id}`)
    ElMessage.success('知识库已删除')
    fetchKnowledgeBases()
  } catch (error: any) {
    if (error !== 'cancel') {
      ElMessage.error(error.response?.data?.detail || '删除失败')
    }
  }
}

const openUploadDialog = (kb: any) => {
  selectedKB.value = kb
  showUploadDialog.value = true
}

const handleUploadSuccess = () => {
  ElMessage.success('文档上传成功')
  showUploadDialog.value = false
  fetchKnowledgeBases()
  // Refresh document list if dialog is open
  if (showDocumentDialog.value) {
    viewDocuments(selectedKB.value)
  }
}

const handleUploadError = (error: any) => {
  const detail = error.response?.data?.detail || error.message || '上传失败'
  ElMessage.error(detail)
}

const viewDocuments = async (kb: any) => {
  selectedKB.value = kb
  showDocumentDialog.value = true
  try {
    const response = await axios.get(`/api/v1/documents?kb_id=${kb.id}`)
    documents.value = response.data
  } catch (error) {
    ElMessage.error('获取文档列表失败')
  }
}

const processDocument = async (doc: any) => {
  if (processingDocId.value) {
    ElMessage.warning('已有文档正在处理中，请稍候')
    return
  }
  processingDocId.value = doc.id
  try {
    await axios.post(`/api/v1/documents/${doc.id}/process`)
    ElMessage.success('文档处理已启动')

    // Poll document status until processing is done
    let attempts = 0
    const maxAttempts = 30  // max 30 * 2s = 60s
    const poll = async () => {
      if (attempts >= maxAttempts) {
        ElMessage.warning('文档处理超时，请稍后手动刷新')
        viewDocuments(selectedKB.value)
        fetchKnowledgeBases()
        processingDocId.value = null
        return
      }
      attempts++
      try {
        const resp = await axios.get(`/api/v1/documents?kb_id=${selectedKB.value?.id}`)
        const updated = resp.data.find((d: any) => d.id === doc.id)
        if (updated && updated.status !== 'processing') {
          if (updated.status === 'completed') {
            ElMessage.success('文档处理完成')
          }
          viewDocuments(selectedKB.value)
          fetchKnowledgeBases()
          processingDocId.value = null
          return
        }
      } catch (e) {
        // ignore poll errors
      }
      setTimeout(poll, 2000)
    }
    setTimeout(poll, 2000)
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '处理启动失败')
    processingDocId.value = null
  }
}

const viewDocumentContent = async (doc: any) => {
  currentDocument.value = doc
  showContentDialog.value = true
  documentContent.value = ''

  try {
    const response = await axios.get(`/api/v1/documents/${doc.id}/content`)
    documentContent.value = response.data.content
  } catch (error: any) {
    documentContent.value = `无法读取文档内容: ${error.response?.data?.detail || '未知错误'}`
  }
}

const viewDocumentChunks = async (doc: any) => {
  currentDocument.value = doc
  showChunksDialog.value = true
  documentChunks.value = []

  try {
    const response = await axios.get(`/api/v1/documents/${doc.id}/chunks`)
    documentChunks.value = response.data
  } catch (error: any) {
    ElMessage.error(`获取分块失败: ${error.response?.data?.detail || '未知错误'}`)
  }
}

const deleteDocument = async (doc: any) => {
  try {
    await ElMessageBox.confirm('确定要删除此文档吗？', '警告', {
      type: 'warning',
    })
    await axios.delete(`/api/v1/documents/${doc.id}`)
    ElMessage.success('文档已删除')
    viewDocuments(selectedKB.value)
    fetchKnowledgeBases()
  } catch (error: any) {
    if (error !== 'cancel') {
      ElMessage.error(error.response?.data?.detail || '删除失败')
    }
  }
}

const formatFileSize = (bytes: number) => {
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

const getStatusType = (status: string) => {
  switch (status) {
    case 'completed':
      return 'success'
    case 'processing':
      return 'warning'
    case 'error':
      return 'danger'
    default:
      return 'info'
  }
}

const getStatusText = (status: string) => {
  switch (status) {
    case 'completed':
      return '已完成'
    case 'processing':
      return '处理中'
    case 'error':
      return '错误'
    case 'pending':
      return '待处理'
    default:
      return status
  }
}

onMounted(() => {
  fetchKnowledgeBases()
})
</script>

<style scoped lang="scss">
.knowledge-view {
  padding: 24px;
  height: 100%;
  overflow-y: auto;
  background: linear-gradient(180deg, #f5f7fa 0%, #ffffff 100%);

  .header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 24px;

    h2 {
      margin: 0;
      color: #333;
      display: flex;
      align-items: center;
      gap: 8px;

      .el-icon {
        color: #4f46e5;
      }
    }

    .el-button {
      background: linear-gradient(135deg, #4f46e5 0%, #4338ca 100%);
      border: none;

      &:hover {
        opacity: 0.9;
        transform: translateY(-1px);
      }
    }
  }

  .kb-list {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(350px, 1fr));
    gap: 20px;

    .kb-card {
      border-radius: 12px;
      border: none;
      box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08);
      transition: all 0.3s;

      &:hover {
        transform: translateY(-4px);
        box-shadow: 0 8px 24px rgba(16, 185, 129, 0.15);
      }

      .kb-header {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        margin-bottom: 16px;

        .kb-info {
          flex: 1;

          h3 {
            margin: 0 0 8px;
            font-size: 18px;
            color: #333;
          }

          .description {
            margin: 0;
            color: #666;
            font-size: 14px;
          }
        }

        .el-tag {
          background: linear-gradient(135deg, #4f46e515 0%, #4338ca15 100%);
          border: none;
          color: #4f46e5;
        }
      }

      .kb-stats {
        display: flex;
        gap: 24px;
        margin-bottom: 16px;
        padding: 12px 0;
        border-top: 1px solid #eee;
        border-bottom: 1px solid #eee;

        .stat {
          display: flex;
          align-items: center;
          gap: 8px;
          color: #666;
          font-size: 14px;

          .el-icon {
            color: #4f46e5;
          }
        }
      }

      .kb-actions {
        display: flex;
        justify-content: flex-end;
        gap: 8px;

        .el-button {
          color: #4f46e5;

          &:hover {
            background: linear-gradient(135deg, #4f46e515 0%, #4338ca15 100%);
          }
        }
      }
    }
  }

  .empty-state {
    text-align: center;
    padding: 80px 0;
    color: #999;

    .el-icon {
      color: #4f46e5;
      opacity: 0.5;
    }

    p {
      margin-top: 16px;
    }
  }

  .document-content {
    max-height: 60vh;
    overflow-y: auto;
    background: #f5f7fa;
    padding: 16px;
    border-radius: 8px;

    pre {
      white-space: pre-wrap;
      word-wrap: break-word;
      margin: 0;
      font-size: 14px;
      line-height: 1.6;
    }
  }

  .loading-content {
    text-align: center;
    padding: 48px 0;
    color: #999;

    .el-icon {
      font-size: 32px;
      margin-bottom: 16px;
      color: #4f46e5;
    }
  }

  .chunks-info {
    margin-bottom: 16px;
    color: #666;
  }

  .chunks-list {
    max-height: 60vh;
    overflow-y: auto;

    .chunk-item {
      margin-bottom: 16px;
      border: 1px solid #e8e8e8;
      border-radius: 8px;
      overflow: hidden;

      .chunk-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 8px 12px;
        background: linear-gradient(135deg, #4f46e510 0%, #4338ca10 100%);
        border-bottom: 1px solid #e8e8e8;

        .chunk-index {
          font-weight: bold;
          color: #4f46e5;
        }

        .chunk-meta {
          display: flex;
          gap: 8px;
        }
      }

      .chunk-content {
        padding: 12px;
        max-height: 300px;
        overflow-y: auto;
        background: #fff;

        pre {
          white-space: pre-wrap;
          word-wrap: break-word;
          margin: 0;
          font-size: 13px;
          line-height: 1.6;
        }
      }
    }
  }
}
</style>