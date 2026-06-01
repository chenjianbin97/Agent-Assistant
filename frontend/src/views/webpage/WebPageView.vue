<template>
  <div class="webpage-view">
    <div class="header">
      <h2>网页库</h2>
      <el-button type="primary" :icon="Plus" @click="showFetchDialog = true">
        抓取网页
      </el-button>
    </div>

    <!-- Filter bar -->
    <div class="filter-bar">
      <el-input
        v-model="domainFilter"
        placeholder="按域名筛选"
        style="width: 200px"
        clearable
        @change="fetchWebPages"
      />
      <el-select
        v-model="statusFilter"
        placeholder="状态筛选"
        style="width: 140px"
        clearable
        @change="fetchWebPages"
      >
        <el-option label="进行中" value="pending" />
        <el-option label="已完成" value="completed" />
        <el-option label="错误" value="error" />
      </el-select>
      <el-button @click="resetFilters">重置</el-button>
    </div>

    <!-- Web page list -->
    <div v-if="webPages.length === 0 && !loading" class="empty-state">
      <el-icon size="64" color="#ccc"><Document /></el-icon>
      <p>暂无网页，请点击上方按钮抓取</p>
    </div>

    <div v-else class="webpage-list">
      <el-card
        v-for="wp in webPages"
        :key="wp.id"
        class="webpage-card"
        shadow="hover"
      >
        <div class="wp-header">
          <div class="wp-info">
            <h3>{{ wp.title || '无标题' }}</h3>
            <a :href="wp.url" target="_blank" class="wp-url">{{ wp.url }}</a>
          </div>
          <el-tag :type="getStatusType(wp.status)">
            {{ getStatusText(wp.status) }}
          </el-tag>
        </div>

        <div class="wp-meta">
          <div class="meta-item">
            <el-icon><Link /></el-icon>
            <span>{{ wp.domain }}</span>
          </div>
          <div class="meta-item">
            <el-icon><Document /></el-icon>
            <span>{{ wp.chunk_count }} 个块</span>
          </div>
          <div class="meta-item">
            <el-icon><Clock /></el-icon>
            <span>{{ formatDate(wp.last_fetched_at || wp.created_at) }}</span>
          </div>
        </div>

        <div v-if="wp.content_preview" class="wp-preview">
          {{ wp.content_preview }}
        </div>

        <div v-if="wp.error_message" class="wp-error">
          <el-icon><Warning /></el-icon>
          {{ wp.error_message }}
        </div>

        <div class="wp-actions">
          <el-button type="primary" text @click="viewDetail(wp)">
            <el-icon><View /></el-icon>
            查看
          </el-button>
          <el-button type="success" text :loading="refreshing[wp.id]" @click="refreshWP(wp)">
            <el-icon><Refresh /></el-icon>
            刷新
          </el-button>
          <el-button type="danger" text @click="deleteWP(wp)">
            <el-icon><Delete /></el-icon>
            删除
          </el-button>
        </div>
      </el-card>
    </div>

    <!-- Pagination -->
    <div v-if="total > pageSize" class="pagination">
      <el-pagination
        v-model:current-page="currentPage"
        :page-size="pageSize"
        :total="total"
        layout="prev, pager, next"
        @current-change="handlePageChange"
      />
    </div>

    <!-- Fetch URL Dialog -->
    <el-dialog v-model="showFetchDialog" title="抓取网页" width="500px">
      <el-form :model="fetchForm" label-width="80px">
        <el-form-item label="URL">
          <el-input
            v-model="fetchForm.url"
            placeholder="请输入网页 URL，如 https://example.com/article"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showFetchDialog = false">取消</el-button>
        <el-button type="primary" :loading="fetching" @click="fetchWebPage">抓取</el-button>
      </template>
    </el-dialog>

    <!-- Detail Dialog -->
    <el-dialog
      v-model="showDetailDialog"
      :title="currentWP?.title || '网页详情'"
      width="900px"
    >
      <div v-if="currentWP" class="detail-content">
        <div class="detail-meta">
          <a :href="currentWP.url" target="_blank" class="detail-url">
            <el-icon><Link /></el-icon>
            {{ currentWP.url }}
          </a>
          <div class="detail-tags">
            <el-tag size="small">{{ currentWP.domain }}</el-tag>
            <el-tag size="small" :type="getStatusType(currentWP.status)">
              {{ getStatusText(currentWP.status) }}
            </el-tag>
            <el-tag size="small">{{ currentWP.chunk_count }} 个块</el-tag>
          </div>
        </div>

        <div v-if="currentWP.content" class="detail-body">
          <h4>正文内容</h4>
          <pre>{{ currentWP.content }}</pre>
        </div>

        <div v-if="currentWP.error_message" class="detail-error">
          <h4>错误信息</h4>
          <p>{{ currentWP.error_message }}</p>
        </div>
      </div>
      <template #footer>
        <el-button @click="showDetailDialog = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { Plus, Document, Link, Clock, Warning, View, Refresh, Delete } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import axios from 'axios'
import { useAuthStore } from '@/stores/auth'

interface WebPageResponse {
  id: string
  url: string
  domain: string
  title: string
  content_preview: string | null
  status: string
  chunk_count: number
  error_message: string | null
  last_fetched_at: string | null
  created_at: string
}

interface WebPageDetail {
  id: string
  url: string
  domain: string
  title: string
  content: string | null
  status: string
  chunk_count: number
  error_message: string | null
  last_fetched_at: string | null
  created_at: string
  updated_at: string
}

const authStore = useAuthStore()

const webPages = ref<WebPageResponse[]>([])
const total = ref(0)
const currentPage = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const fetching = ref(false)
const refreshing = ref<Record<string, boolean>>({})
const showFetchDialog = ref(false)
const showDetailDialog = ref(false)
const currentWP = ref<WebPageDetail | null>(null)

const domainFilter = ref('')
const statusFilter = ref('')

const fetchForm = reactive({
  url: '',
})

const authHeaders = () => ({
  Authorization: `Bearer ${authStore.token}`,
})

const fetchWebPages = async () => {
  loading.value = true
  try {
    const params: Record<string, any> = {
      limit: pageSize.value,
      offset: (currentPage.value - 1) * pageSize.value,
    }
    if (domainFilter.value) params.domain = domainFilter.value
    if (statusFilter.value) params.status = statusFilter.value

    const response = await axios.get('/api/v1/web_pages', {
      headers: authHeaders(),
      params,
    })
    webPages.value = response.data.web_pages
    total.value = response.data.total
  } catch (error) {
    ElMessage.error('获取网页列表失败')
  } finally {
    loading.value = false
  }
}

const fetchWebPage = async () => {
  if (!fetchForm.url) {
    ElMessage.warning('请输入 URL')
    return
  }
  fetching.value = true
  try {
    const response = await axios.post(
      '/api/v1/web_pages/fetch',
      { url: fetchForm.url },
      { headers: authHeaders() }
    )
    ElMessage.success('网页抓取成功')
    showFetchDialog.value = false
    fetchForm.url = ''
    currentPage.value = 1
    fetchWebPages()
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '抓取失败')
  } finally {
    fetching.value = false
  }
}

const refreshWP = async (wp: WebPageResponse) => {
  refreshing.value[wp.id] = true
  try {
    await axios.post(`/api/v1/web_pages/refresh/${wp.id}`, {}, { headers: authHeaders() })
    ElMessage.success('网页刷新成功')
    fetchWebPages()
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '刷新失败')
  } finally {
    refreshing.value[wp.id] = false
  }
}

const deleteWP = async (wp: WebPageResponse) => {
  try {
    await ElMessageBox.confirm('确定要删除此网页吗？', '警告', { type: 'warning' })
    await axios.delete(`/api/v1/web_pages/${wp.id}`, { headers: authHeaders() })
    ElMessage.success('网页已删除')
    fetchWebPages()
  } catch (error: any) {
    if (error !== 'cancel') {
      ElMessage.error(error.response?.data?.detail || '删除失败')
    }
  }
}

const viewDetail = async (wp: WebPageResponse) => {
  try {
    const response = await axios.get(`/api/v1/web_pages/${wp.id}`, {
      headers: authHeaders(),
    })
    currentWP.value = response.data
    showDetailDialog.value = true
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '获取详情失败')
  }
}

const resetFilters = () => {
  domainFilter.value = ''
  statusFilter.value = ''
  currentPage.value = 1
  fetchWebPages()
}

const handlePageChange = (page: number) => {
  currentPage.value = page
  fetchWebPages()
}

const getStatusType = (status: string) => {
  switch (status) {
    case 'completed': return 'success'
    case 'pending': return 'warning'
    case 'error': return 'danger'
    default: return 'info'
  }
}

const getStatusText = (status: string) => {
  switch (status) {
    case 'completed': return '已完成'
    case 'pending': return '进行中'
    case 'error': return '错误'
    default: return status
  }
}

const formatDate = (dateStr: string | null) => {
  if (!dateStr) return '-'
  const date = new Date(dateStr)
  return date.toLocaleString('zh-CN', { hour12: false })
}

onMounted(() => {
  fetchWebPages()
})
</script>

<style scoped lang="scss">
.webpage-view {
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

  .filter-bar {
    display: flex;
    gap: 12px;
    margin-bottom: 20px;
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
      font-size: 16px;
    }
  }

  .webpage-list {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(400px, 1fr));
    gap: 20px;

    .webpage-card {
      border-radius: 12px;
      border: none;
      box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08);
      transition: all 0.3s;

      &:hover {
        transform: translateY(-4px);
        box-shadow: 0 8px 24px rgba(16, 185, 129, 0.15);
      }

      .wp-header {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        margin-bottom: 12px;

        .wp-info {
          flex: 1;
          min-width: 0;

          h3 {
            margin: 0 0 6px;
            font-size: 16px;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
            color: #333;
          }

          .wp-url {
            font-size: 12px;
            color: #4f46e5;
            text-decoration: none;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
            display: block;

            &:hover {
              text-decoration: underline;
            }
          }
        }
      }

      .wp-meta {
        display: flex;
        gap: 20px;
        margin-bottom: 12px;
        padding: 8px 0;
        border-top: 1px solid #eee;
        border-bottom: 1px solid #eee;

        .meta-item {
          display: flex;
          align-items: center;
          gap: 4px;
          font-size: 13px;
          color: #666;

          .el-icon {
            color: #4f46e5;
          }
        }
      }

      .wp-preview {
        font-size: 13px;
        color: #666;
        line-height: 1.5;
        margin-bottom: 12px;
        max-height: 60px;
        overflow: hidden;
        text-overflow: ellipsis;
        display: -webkit-box;
        -webkit-line-clamp: 2;
        -webkit-box-orient: vertical;
      }

      .wp-error {
        font-size: 13px;
        color: #f56c6c;
        margin-bottom: 12px;
        display: flex;
        align-items: center;
        gap: 4px;
      }

      .wp-actions {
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

  .pagination {
    display: flex;
    justify-content: center;
    margin-top: 24px;
  }

  .detail-content {
    .detail-meta {
      margin-bottom: 20px;
      padding-bottom: 16px;
      border-bottom: 1px solid #eee;

      .detail-url {
        display: flex;
        align-items: center;
        gap: 6px;
        color: #4f46e5;
        text-decoration: none;
        font-size: 14px;
        margin-bottom: 12px;

        &:hover {
          text-decoration: underline;
        }
      }

      .detail-tags {
        display: flex;
        gap: 8px;
      }
    }

    .detail-body {
      margin-bottom: 20px;

      h4 {
        margin: 0 0 12px;
        font-size: 14px;
        color: #333;
      }

      pre {
        background: #f5f7fa;
        padding: 16px;
        border-radius: 8px;
        font-size: 13px;
        line-height: 1.6;
        max-height: 50vh;
        overflow-y: auto;
        white-space: pre-wrap;
        word-wrap: break-word;
        margin: 0;
      }
    }

    .detail-error {
      h4 {
        margin: 0 0 8px;
        font-size: 14px;
        color: #f56c6c;
      }

      p {
        color: #f56c6c;
        font-size: 13px;
        background: #fef0f0;
        padding: 12px;
        border-radius: 4px;
        margin: 0;
      }
    }
  }
}
</style>
