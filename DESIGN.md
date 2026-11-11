---
version: alpha
name: 未名科研
description: 面向本科生的科研方向与导师规划选择平台，沿用现有深红导航与轻量聊天气泡。
colors:
  primary: "#94070A"
  accent: "#B44A4D"
  background: "#F7F8FA"
  text: "#20242A"
  secondary: "#6B7280"
  border: "#E2E6EA"
typography:
  sans:
    fontFamily: "Inter, PingFang SC, Microsoft YaHei, system-ui, sans-serif"
  mono:
    fontFamily: "ui-monospace, SFMono-Regular, Consolas, monospace"
omitted:
  - section: spacing
    reason: 既有页面和组件分别维护尺寸，本次不建立新的全局间距表。
  - section: rounded
    reason: 气泡与卡片沿用既有组件圆角，本次不修改全局形状约定。
---

# 未名科研展示约定

## Overview

中文 Web 工具，主要帮助本科生通过对话和导师资料判断科研方向。以已有聊天界面和导师详情页为视觉依据；阅读和核对资料优先，避免把答案做成大幅宣传标题。

## Colors

运行时唯一颜色来源为 `frontend/src/style.css` 的 `--color-*` 变量；本文件镜像现值，不生成另一套主题。以上 primary、accent、background、text、secondary、border 分别对应 `--color-primary`、`--color-accent`、`--color-background`、`--color-text`、`--color-text-secondary`、`--color-border`。Markdown 正文沿用这些变量。

## Typography

正文沿用全局中文字体栈和 14px 基线。AI Markdown 行高 1.7，标题限制为 16–18px；代码使用 mono 字体。标题只建立回答内部层级，不能压过页面导航。

## Layout

Markdown 展示由 `frontend/src/components/ChatMessage.vue` 负责。沿用现有气泡宽度；长词可折行，宽表格和代码在具名、可聚焦的区域内横向滚动。来源卡片继续放在气泡下方。

## Components

解析与净化统一由 `frontend/src/utils/markdown.ts` 负责。仅 AI 正文按 Markdown 展示；用户消息、错误提示、加载和取消状态保持文本语义。原始 HTML 显示为文字，外部图片显示说明文字。正文链接在新标签页打开并使用 `noopener noreferrer`，避免离开当前内存会话。引用编号保持普通文本，来源跳转以现有出处卡片为准。

表格和代码滚动区提供中文名称、键盘焦点和可见焦点框。链接沿用全局主色、悬停和焦点样式，并持续显示下划线。

## Do's and Don'ts

- 使用现有颜色变量和气泡结构；展示变化限定在 Markdown 正文。
- 通过单元测试、浏览器语义与溢出断言验证展示，并保留桌面和窄屏截图。
- 不把模型文本作为未经净化的 HTML 插入页面，不自动加载回答中的远程图片。
