<template>
  <div class="test-home">
    <h1>测试首页</h1>
    <p>如果你能看到这个页面，说明路由工作正常</p>
    <p>当前路由: {{ $route.path }}</p>
  </div>
</template>

<script setup lang="ts">
import { onMounted } from 'vue'

onMounted(() => {
  console.log('🎯 TestHomeView mounted')
})
</script>

<style scoped>
.test-home {
  padding: 20px;
  background: #f0f8ff;
  min-height: 100vh;
}
</style>