<template>
  <div class="app-shell">
    <header class="site-header">
      <div class="header-content">
        <RouterLink class="brand" to="/">科研方向与导师规划</RouterLink>
        <nav aria-label="主导航">
          <RouterLink to="/">AI 对话</RouterLink>
          <RouterLink to="/mentors">导师库</RouterLink>
          <RouterLink to="/test/hello">Hello demo</RouterLink>
        </nav>
      </div>
    </header>
    <main>
      <RouterView />
    </main>
  </div>
</template>
