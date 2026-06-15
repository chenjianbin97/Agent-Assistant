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
