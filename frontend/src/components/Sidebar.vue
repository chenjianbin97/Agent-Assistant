<template>
  <aside
    class="sidebar"
    :class="{ expanded: isExpanded }"
    @mouseenter="isExpanded = true"
    @mouseleave="isExpanded = false"
  >
    <!-- Logo -->
    <div class="logo">
      <div class="logo-icon">
        <el-icon size="22"><Trophy /></el-icon>
      </div>
      <span v-if="isExpanded" class="logo-text">智能助手</span>
    </div>

    <!-- New Chat Button -->
    <div class="new-chat">
      <button class="new-chat-btn" @click="createNewChat">
        <el-icon size="18"><Plus /></el-icon>
        <span v-if="isExpanded">新对话</span>
      </button>
    </div>

    <!-- Search (expanded only) -->
    <div v-if="isExpanded" class="search-box">
      <el-icon size="14"><Search /></el-icon>
      <input type="text" placeholder="搜索对话..." disabled />
    </div>

    <!-- Conversation List -->
    <div v-if="isExpanded" class="conversation-list">
      <div class="list-header">
        <span>历史对话</span>
        <span class="count">{{ chatStore.conversations.length }}</span>
      </div>
      <div class="list-scroll">
        <div
          v-for="conv in chatStore.conversations"
          :key="conv.id"
          class="conversation-item"
          :class="{ active: chatStore.currentConversation?.id === conv.id }"
          @click="selectConversation(conv)"
        >
          <el-icon size="14"><ChatLineRound /></el-icon>
          <span class="title">{{ conv.title }}</span>
          <el-button
            v-if="chatStore.currentConversation?.id === conv.id"
            text
            size="small"
            class="trace-btn"
            @click.stop="traceStore.openPanel(conv.id)"
          >
            调
          </el-button>
          <el-icon
            size="12"
            class="delete-btn"
            @click.stop="deleteConversation(conv.id)"
          >
            <Close />
          </el-icon>
        </div>
        <div v-if="chatStore.conversations.length === 0" class="list-empty">
          暂无历史对话
        </div>
      </div>
    </div>

    <!-- Collapsed: conversation dots -->
    <div v-else class="conversation-dots">
      <div
        v-for="conv in chatStore.conversations.slice(0, 8)"
        :key="conv.id"
        class="dot"
        :class="{ active: chatStore.currentConversation?.id === conv.id }"
        :title="conv.title"
        @click="selectConversation(conv)"
      />
      <div v-if="chatStore.conversations.length === 0" class="dots-empty">
        <el-icon size="14" color="#475569"><ChatLineRound /></el-icon>
      </div>
    </div>

    <!-- Navigation -->
    <nav class="nav-menu">
      <router-link
        v-for="item in navItems"
        :key="item.path"
        :to="item.path"
        class="nav-item"
        :class="{ active: $route.path === item.path }"
      >
        <el-icon size="18">
          <component :is="item.icon" />
        </el-icon>
        <span v-if="isExpanded">{{ item.label }}</span>
      </router-link>
    </nav>

    <!-- User -->
    <div class="user-section">
      <div class="user-info" @click="handleLogout">
        <el-avatar :size="28" :src="authStore.user?.avatar_url">
          {{ authStore.user?.username?.[0]?.toUpperCase() || 'U' }}
        </el-avatar>
        <span v-if="isExpanded" class="username">{{ authStore.user?.username || '用户' }}</span>
        <el-icon v-if="isExpanded" size="12" class="logout-icon"><ArrowRight /></el-icon>
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import {
  Trophy, Plus, ChatLineRound, Close, Search,
  ChatDotRound, Document, Link, Setting, ArrowRight,
} from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { useChatStore } from '@/stores/chat'
import { useTraceStore } from '@/stores/trace'

const authStore = useAuthStore()
const chatStore = useChatStore()
const traceStore = useTraceStore()

const isExpanded = ref(false)

const navItems = [
  { path: '/', icon: ChatDotRound, label: '对话' },
  { path: '/knowledge', icon: Document, label: '知识库' },
  { path: '/web_pages', icon: Link, label: '网页库' },
  ...(authStore.user?.is_superuser ? [{ path: '/admin', icon: Setting, label: '管理' }] : []),
]

onMounted(() => {
  chatStore.fetchConversations()
})

const createNewChat = () => {
  chatStore.createConversation()
  traceStore.reset()
}

const selectConversation = (conv: any) => {
  chatStore.selectConversation(conv)
  // 自动预加载 trace 数据，避免右侧面板显示"暂无交互记录"
  traceStore.fetchTurns(conv.id)
}

const deleteConversation = async (id: string) => {
  await chatStore.deleteConversation(id)
}

const handleLogout = () => {
  authStore.logout()
}
</script>

<style scoped lang="scss">
.sidebar {
  width: var(--sidebar-width);
  height: 100vh;
  background: var(--color-bg-sidebar);
  display: flex;
  flex-direction: column;
  position: relative;
  flex-shrink: 0;
  transition: width var(--transition-normal);
  overflow: hidden;

  &.expanded {
    width: var(--sidebar-expanded);
  }
}

.logo {
  height: 56px;
  display: flex;
  align-items: center;
  padding: 0 18px;
  gap: 12px;
  flex-shrink: 0;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);

  .logo-icon {
    width: 32px;
    height: 32px;
    border-radius: var(--radius-sm);
    background: linear-gradient(135deg, var(--color-primary) 0%, var(--color-primary-hover) 100%);
    display: flex;
    align-items: center;
    justify-content: center;
    color: #fff;
    flex-shrink: 0;
  }

  .logo-text {
    color: #e2e8f0;
    font-size: 15px;
    font-weight: 600;
    white-space: nowrap;
    opacity: 0;
    transform: translateX(-8px);
    transition: all var(--transition-normal);
  }

  .sidebar.expanded & .logo-text {
    opacity: 1;
    transform: translateX(0);
  }
}

.new-chat {
  padding: 12px 14px;
  flex-shrink: 0;

  .new-chat-btn {
    width: 100%;
    height: 36px;
    border-radius: var(--radius-sm);
    border: 1px dashed rgba(255, 255, 255, 0.15);
    background: transparent;
    color: #94a3b8;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    cursor: pointer;
    transition: all var(--transition-fast);
    font-size: 13px;
    white-space: nowrap;

    &:hover {
      border-color: var(--color-primary);
      color: var(--color-primary);
      background: rgba(79, 70, 229, 0.08);
    }

    span {
      opacity: 0;
      transform: translateX(-4px);
      transition: all var(--transition-normal);
    }

    .sidebar.expanded & span {
      opacity: 1;
      transform: translateX(0);
    }
  }
}

.search-box {
  margin: 0 14px 8px;
  padding: 0 10px;
  height: 32px;
  border-radius: var(--radius-sm);
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.08);
  display: flex;
  align-items: center;
  gap: 8px;
  color: #64748b;
  flex-shrink: 0;

  input {
    background: transparent;
    border: none;
    outline: none;
    color: #e2e8f0;
    font-size: 13px;
    flex: 1;

    &::placeholder {
      color: #475569;
    }
  }
}

.conversation-list {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  padding: 0 10px;
  overflow: hidden;

  .list-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 8px 6px;
    font-size: 11px;
    color: #475569;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    flex-shrink: 0;

    .count {
      background: rgba(255, 255, 255, 0.06);
      padding: 1px 6px;
      border-radius: var(--radius-full);
      font-size: 10px;
    }
  }

  .list-scroll {
    flex: 1;
    overflow-y: auto;
    min-height: 0;
  }

  .conversation-item {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 7px 8px;
    margin: 1px 0;
    border-radius: var(--radius-sm);
    cursor: pointer;
    transition: all var(--transition-fast);
    color: #94a3b8;
    font-size: 13px;
    position: relative;

    &::before {
      content: '';
      position: absolute;
      left: 0;
      top: 50%;
      transform: translateY(-50%);
      width: 3px;
      height: 0;
      border-radius: 0 2px 2px 0;
      background: var(--color-primary);
      transition: height var(--transition-fast);
    }

    &:hover {
      background: rgba(255, 255, 255, 0.04);
      color: #e2e8f0;

      .delete-btn {
        opacity: 1;
      }
    }

    &.active {
      background: rgba(79, 70, 229, 0.1);
      color: var(--color-primary);

      &::before {
        height: 16px;
      }
    }

    .el-icon {
      flex-shrink: 0;
    }

    .title {
      flex: 1;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .delete-btn {
      opacity: 0;
      transition: opacity var(--transition-fast);
      cursor: pointer;

      &:hover {
        color: var(--color-danger);
      }
    }
  }

  .list-empty {
    text-align: center;
    padding: 20px 0;
    color: #475569;
    font-size: 12px;
  }
}

.conversation-dots {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 16px 0;
  min-height: 0;
  overflow-y: auto;

  .dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: #334155;
    cursor: pointer;
    transition: all var(--transition-fast);

    &:hover {
      background: #64748b;
      transform: scale(1.2);
    }

    &.active {
      background: var(--color-primary);
      box-shadow: 0 0 6px rgba(79, 70, 229, 0.4);
    }
  }

  .dots-empty {
    margin-top: 8px;
  }
}

.nav-menu {
  padding: 8px;
  flex-shrink: 0;
  border-top: 1px solid rgba(255, 255, 255, 0.06);

  .nav-item {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 10px;
    margin: 2px 0;
    border-radius: var(--radius-sm);
    color: #64748b;
    text-decoration: none;
    font-size: 14px;
    transition: all var(--transition-fast);
    cursor: pointer;
    white-space: nowrap;

    &:hover {
      background: rgba(255, 255, 255, 0.04);
      color: #e2e8f0;
    }

    &.active {
      background: rgba(79, 70, 229, 0.12);
      color: var(--color-primary);
    }

    .el-icon {
      flex-shrink: 0;
    }

    span {
      opacity: 0;
      transform: translateX(-4px);
      transition: all var(--transition-normal);
    }

    .sidebar.expanded & span {
      opacity: 1;
      transform: translateX(0);
    }
  }
}

.user-section {
  padding: 10px;
  flex-shrink: 0;
  border-top: 1px solid rgba(255, 255, 255, 0.06);

  .user-info {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 6px 8px;
    border-radius: var(--radius-sm);
    cursor: pointer;
    transition: all var(--transition-fast);
    color: #94a3b8;

    &:hover {
      background: rgba(255, 255, 255, 0.04);
    }

    :deep(.el-avatar) {
      background: linear-gradient(135deg, var(--color-primary) 0%, var(--color-primary-hover) 100%);
      color: #fff;
      font-size: 12px;
      flex-shrink: 0;
    }

    .username {
      font-size: 13px;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      flex: 1;
      opacity: 0;
      transform: translateX(-4px);
      transition: all var(--transition-normal);
    }

    .logout-icon {
      opacity: 0;
      transition: all var(--transition-normal);
      color: #475569;
    }

    .sidebar.expanded & .username,
    .sidebar.expanded & .logout-icon {
      opacity: 1;
      transform: translateX(0);
    }

    &:hover .logout-icon {
      color: #94a3b8;
    }
  }
}
</style>
