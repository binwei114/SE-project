<script setup lang="ts">
import { ElButton } from 'element-plus'
import 'element-plus/es/components/button/style/css'
</script>

<template>
  <section aria-labelledby="hello-title">
    <h1 id="hello-title">hello world</h1>
    <p class="description">科研方向与导师规划平台，前端已启动。</p>
    <el-button type="primary" @click="$router.push('/')">返回首页</el-button>
  </section>
</template>
