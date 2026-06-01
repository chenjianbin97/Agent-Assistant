<template>
  <div class="admin-view">
    <h2>后台管理</h2>

    <!-- System Stats -->
    <div class="section">
      <h3>系统概览</h3>
      <div class="stats-grid">
        <el-card class="stat-card">
          <div class="stat-value">{{ stats.users?.total || 0 }}</div>
          <div class="stat-label">用户总数</div>
        </el-card>
        <el-card class="stat-card">
          <div class="stat-value">{{ stats.users?.active || 0 }}</div>
          <div class="stat-label">活跃用户</div>
        </el-card>
        <el-card class="stat-card">
          <div class="stat-value">{{ stats.knowledge_bases?.total || 0 }}</div>
          <div class="stat-label">知识库</div>
        </el-card>
        <el-card class="stat-card">
          <div class="stat-value">{{ stats.documents?.completed || 0 }}</div>
          <div class="stat-label">已处理文档</div>
        </el-card>
        <el-card class="stat-card">
          <div class="stat-value">{{ stats.documents?.pending || 0 }}</div>
          <div class="stat-label">待处理文档</div>
        </el-card>
        <el-card class="stat-card">
          <div class="stat-value">{{ stats.chunks?.total || 0 }}</div>
          <div class="stat-label">文档块</div>
        </el-card>
        <el-card class="stat-card">
          <div class="stat-value">{{ stats.conversations?.total || 0 }}</div>
          <div class="stat-label">对话数</div>
        </el-card>
        <el-card class="stat-card">
          <div class="stat-value">{{ stats.conversations?.total_messages || 0 }}</div>
          <div class="stat-label">消息数</div>
        </el-card>
      </div>
    </div>

    <!-- Services Status -->
    <div class="section">
      <h3>服务状态</h3>
      <div class="stats-grid">
        <el-card class="stat-card">
          <template #header>
            <span>Qdrant 向量数据库</span>
          </template>
          <div class="service-info">
            <el-tag :type="isQdrantHealthy ? 'success' : 'danger'">
              {{ isQdrantHealthy ? '正常' : '异常' }}
            </el-tag>
            <div v-if="isQdrantHealthy" class="service-detail">
              <p>Collection: {{ qdrantStats.collection }}</p>
              <p>向量数量: {{ qdrantStats.vectors_count }}</p>
              <p>Points: {{ qdrantStats.points_count }}</p>
            </div>
            <div v-else class="service-detail">
              <p class="error">{{ qdrantStats.error }}</p>
            </div>
          </div>
        </el-card>
        <el-card class="stat-card">
          <template #header>
            <span>Celery 任务队列</span>
          </template>
          <div class="service-info">
            <el-tag :type="isCeleryHealthy ? 'success' : 'danger'">
              {{ isCeleryHealthy ? '正常' : '异常' }}
            </el-tag>
            <div v-if="isCeleryHealthy" class="service-detail">
              <p>Workers: {{ celeryStats.workers?.length || 0 }}</p>
              <p>活跃任务: {{ celeryStats.active_tasks }}</p>
            </div>
            <div v-else class="service-detail">
              <p class="error">{{ celeryStats.error }}</p>
            </div>
          </div>
        </el-card>
      </div>
    </div>

    <!-- Document Management -->
    <div class="section">
      <h3>
        文档管理
        <el-button type="primary" size="small" @click="fetchDocuments" :loading="loadingDocs">
          刷新
        </el-button>
      </h3>
      <el-card>
        <el-table :data="documents" style="width: 100%" v-loading="loadingDocs">
          <el-table-column prop="original_filename" label="文件名" width="200" />
          <el-table-column prop="file_type" label="类型" width="80" />
          <el-table-column prop="status" label="状态" width="100">
            <template #default="{ row }">
              <el-tag :type="getStatusType(row.status)" size="small">
                {{ getStatusText(row.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="chunk_count" label="块数" width="80" />
          <el-table-column prop="file_size" label="大小" width="100">
            <template #default="{ row }">
              {{ formatFileSize(row.file_size) }}
            </template>
          </el-table-column>
          <el-table-column prop="created_at" label="创建时间" width="180">
            <template #default="{ row }">
              {{ formatDate(row.created_at) }}
            </template>
          </el-table-column>
          <el-table-column prop="processed_at" label="处理时间" width="180">
            <template #default="{ row }">
              {{ formatDate(row.processed_at) }}
            </template>
          </el-table-column>
          <el-table-column label="操作" width="150">
            <template #default="{ row }">
              <el-button
                v-if="row.status !== 'processing'"
                type="warning"
                size="small"
                @click="reprocessDocument(row)"
              >
                重新处理
              </el-button>
              <span v-else class="processing-text">处理中...</span>
            </template>
          </el-table-column>
          <el-table-column prop="error_message" label="错误信息" min-width="150" show-overflow-tooltip />
        </el-table>
      </el-card>
    </div>

    <!-- Knowledge Bases Overview -->
    <div class="section">
      <h3>知识库概览</h3>
      <el-card>
        <el-table :data="knowledgeBases" style="width: 100%" v-loading="loadingKBs">
          <el-table-column prop="name" label="名称" width="200" />
          <el-table-column prop="document_count" label="文档数" width="100" />
          <el-table-column prop="total_chunks" label="块数" width="100" />
          <el-table-column prop="is_public" label="可见性" width="80">
            <template #default="{ row }">
              <el-tag :type="row.is_public ? 'success' : 'info'" size="small">
                {{ row.is_public ? '公开' : '私有' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="status" label="状态" width="100">
            <template #default="{ row }">
              <el-tag :type="row.status === 'active' ? 'success' : 'info'" size="small">
                {{ row.status === 'active' ? '活跃' : row.status }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="created_at" label="创建时间" width="180">
            <template #default="{ row }">
              {{ formatDate(row.created_at) }}
            </template>
          </el-table-column>
        </el-table>
      </el-card>
    </div>

    <!-- Messages View -->
    <div class="section">
      <h3>
        消息记录
        <el-input
          v-model="conversationIdFilter"
          placeholder="按会话ID筛选（可选）"
          style="width: 300px; margin-left: 12px"
          clearable
        />
        <el-button type="primary" size="small" @click="fetchMessages" :loading="loadingMessages">
          查询
        </el-button>
      </h3>
      <el-card>
        <el-table :data="messages" style="width: 100%" v-loading="loadingMessages" :max-height="500">
          <el-table-column prop="id" label="ID" width="250" show-overflow-tooltip />
          <el-table-column prop="conversation_id" label="会话ID" width="250" show-overflow-tooltip />
          <el-table-column prop="role" label="角色" width="80">
            <template #default="{ row }">
              <el-tag :type="row.role === 'user' ? 'primary' : 'success'" size="small">
                {{ row.role === 'user' ? '用户' : '助手' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="content" label="内容" min-width="300" show-overflow-tooltip />
          <el-table-column prop="created_at" label="时间" width="180">
            <template #default="{ row }">
              {{ formatDate(row.created_at) }}
            </template>
          </el-table-column>
          <el-table-column label="操作" width="100">
            <template #default="{ row }">
              <el-button type="primary" size="small" @click="showMessageDetail(row)">
                详情
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-card>
    </div>

    <!-- Message Detail Dialog -->
    <el-dialog v-model="showMessageDialog" title="消息详情" width="800px">
      <div v-if="selectedMessage" class="message-detail">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="ID">{{ selectedMessage.id }}</el-descriptions-item>
          <el-descriptions-item label="会话ID">{{ selectedMessage.conversation_id }}</el-descriptions-item>
          <el-descriptions-item label="角色">
            <el-tag :type="selectedMessage.role === 'user' ? 'primary' : 'success'" size="small">
              {{ selectedMessage.role === 'user' ? '用户' : '助手' }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="时间">{{ formatDate(selectedMessage.created_at) }}</el-descriptions-item>
        </el-descriptions>
        <div class="content-section">
          <h4>内容</h4>
          <el-input
            type="textarea"
            :model-value="selectedMessage.content"
            :rows="6"
            readonly
          />
        </div>
        <div v-if="selectedMessage.references" class="content-section">
          <h4>引用</h4>
          <pre style="background: #f5f7fa; padding: 12px; border-radius: 4px; overflow-x: auto">{{ JSON.stringify(selectedMessage.references, null, 2) }}</pre>
        </div>
        <div v-if="selectedMessage.message_metadata" class="content-section">
          <h4>元数据</h4>
          <pre style="background: #f5f7fa; padding: 12px; border-radius: 4px; overflow-x: auto">{{ JSON.stringify(selectedMessage.message_metadata, null, 2) }}</pre>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import axios from 'axios'

const stats = ref<any>({})
const documents = ref<any[]>([])
const knowledgeBases = ref<any[]>([])
const qdrantStats = ref<any>({})
const celeryStats = ref<any>({})
const messages = ref<any[]>([])
const conversationIdFilter = ref('')
const loadingDocs = ref(false)
const loadingKBs = ref(false)
const loadingMessages = ref(false)
const showMessageDialog = ref(false)
const selectedMessage = ref<any>(null)

const isQdrantHealthy = computed(() => {
  return qdrantStats.value.status === 'healthy' || qdrantStats.value.status === 'green'
})

const isCeleryHealthy = computed(() => {
  return celeryStats.value.status === 'healthy'
})

const fetchStats = async () => {
  try {
    const response = await axios.get('/api/v1/admin/stats')
    stats.value = response.data
  } catch (error) {
    console.error('Failed to fetch stats:', error)
  }
}

const fetchQdrantStats = async () => {
  try {
    const response = await axios.get('/api/v1/admin/qdrant/stats')
    qdrantStats.value = response.data
  } catch (error) {
    qdrantStats.value = { status: 'error', error: 'Failed to fetch' }
  }
}

const fetchCeleryStats = async () => {
  try {
    const response = await axios.get('/api/v1/admin/redis/stats')
    celeryStats.value = response.data
  } catch (error) {
    celeryStats.value = { status: 'error', error: 'Failed to fetch' }
  }
}

const fetchDocuments = async () => {
  loadingDocs.value = true
  try {
    const response = await axios.get('/api/v1/admin/documents?limit=100')
    documents.value = response.data
  } catch (error) {
    ElMessage.error('获取文档列表失败')
  } finally {
    loadingDocs.value = false
  }
}

const fetchKnowledgeBases = async () => {
  loadingKBs.value = true
  try {
    const response = await axios.get('/api/v1/admin/knowledge-bases?limit=100')
    knowledgeBases.value = response.data
  } catch (error) {
    ElMessage.error('获取知识库列表失败')
  } finally {
    loadingKBs.value = false
  }
}

const reprocessDocument = async (doc: any) => {
  try {
    await ElMessageBox.confirm(
      `确定要重新处理文档 "${doc.original_filename}" 吗？这将删除现有分块并重新提取、分割、向量化。`,
      '警告',
      { type: 'warning' }
    )
    await axios.post(`/api/v1/admin/documents/${doc.id}/reprocess`)
    ElMessage.success('重新处理已启动')
    setTimeout(() => fetchDocuments(), 2000)
  } catch (error: any) {
    if (error !== 'cancel') {
      ElMessage.error(error.response?.data?.detail || '重新处理失败')
    }
  }
}

const getStatusType = (status: string) => {
  switch (status) {
    case 'completed': return 'success'
    case 'processing': return 'warning'
    case 'error': return 'danger'
    case 'pending': return 'info'
    default: return 'info'
  }
}

const getStatusText = (status: string) => {
  switch (status) {
    case 'completed': return '已完成'
    case 'processing': return '处理中'
    case 'error': return '错误'
    case 'pending': return '待处理'
    default: return status
  }
}

const formatFileSize = (bytes: number) => {
  if (!bytes) return '0 B'
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

const formatDate = (dateStr: string) => {
  if (!dateStr) return '-'
  return new Date(dateStr).toLocaleString('zh-CN')
}

const fetchMessages = async () => {
  loadingMessages.value = true
  try {
    const params: any = { limit: 100 }
    if (conversationIdFilter.value) {
      params.conversation_id = conversationIdFilter.value
    }
    const response = await axios.get('/api/v1/admin/messages', { params })
    messages.value = response.data
  } catch (error) {
    ElMessage.error('获取消息列表失败')
  } finally {
    loadingMessages.value = false
  }
}

const showMessageDetail = (msg: any) => {
  selectedMessage.value = msg
  showMessageDialog.value = true
}

onMounted(() => {
  fetchStats()
  fetchQdrantStats()
  fetchCeleryStats()
  fetchDocuments()
  fetchKnowledgeBases()
})
</script>

<style scoped lang="scss">
.admin-view {
  padding: 24px;
  height: 100%;
  overflow-y: auto;
  background: linear-gradient(180deg, #f5f7fa 0%, #ffffff 100%);

  h2 {
    margin: 0 0 24px;
    color: #333;
    display: flex;
    align-items: center;
    gap: 8px;

    .el-icon {
      color: #4f46e5;
    }
  }

  h3 {
    margin: 0 0 16px;
    display: flex;
    align-items: center;
    gap: 12px;
    color: #333;
  }

  .section {
    margin-bottom: 32px;
  }

  .stats-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
    gap: 16px;

    .stat-card {
      text-align: center;
      border-radius: 12px;
      border: none;
      box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08);
      transition: all 0.3s;

      &:hover {
        transform: translateY(-4px);
        box-shadow: 0 8px 24px rgba(16, 185, 129, 0.15);
      }

      .stat-value {
        font-size: 28px;
        font-weight: 600;
        background: linear-gradient(135deg, #4f46e5 0%, #4338ca 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        background-clip: text;
        margin-bottom: 8px;
      }

      .stat-label {
        color: #666;
        font-size: 14px;
      }

      :deep(.el-card__header) {
        background: linear-gradient(135deg, #4f46e510 0%, #4338ca10 100%);
        border-bottom: none;
        font-weight: 600;
        color: #333;
      }

      .service-info {
        text-align: left;

        .service-detail {
          margin-top: 12px;

          p {
            margin: 4px 0;
            font-size: 13px;
            color: #666;
          }

          .error {
            color: #f56c6c;
          }
        }
      }
    }
  }

  .processing-text {
    color: #e6a23c;
    font-size: 12px;
  }

  .message-detail {
    .content-section {
      margin-top: 16px;

      h4 {
        margin: 0 0 8px;
        font-size: 14px;
        color: #333;
      }
    }
  }
}
</style>