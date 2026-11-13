# B1 后端邮箱验证码与账号认证（issue 草案）

> 状态：**草案，尚未创建 GitHub issue**。  
> 负责人：王尧。建议截止：11/17。依赖：T1。  
> 下游：B2、F2。

## 标题

```text
[P3-B1] 后端邮箱验证码与账号认证
```

## 背景

T1 已确定登录只使用北大邮箱验证码，且需支持首次登录自动建号。当前后端没有用户表、验证码表和登录态，AI/提交接口也没有可用的用户身份。

本 issue 负责把认证基础设施做出来：邮箱验证码、账号、登录、登出、当前用户和登录态签发。**鉴权收口**由 B2 负责，不在本 issue 内完成。

## 目标

- 邮箱能收到验证码；
- 验证码可校验、过期、限制重试；
- 首次验证码登录自动创建账号；
- 已存在邮箱直接登录；
- 登录后可获得登录态；
- 登出后登录态失效；
- 为 B2/F2 提供稳定的接口和错误码。

## 已定口径

- 不做密码登录；
- 允许邮箱：
  - `@stu.pku.edu.cn`
  - `@pku.edu.cn`
- 首次登录自动建号；
- 验证码通过第三方 SMTP；
- 凭据只进环境变量；
- 验证码只存哈希，不存明文。

## 范围

### 1. 数据模型与迁移

```text
users
- id: bigint, primary key
- email: text, unique, not null
- display_name: text, not null
- role: text, not null, default 'student'
- email_verified_at: timestamptz, nullable
- created_at: timestamptz, not null
- updated_at: timestamptz, not null

email_verification_codes
- id: bigint, primary key
- email: text, not null
- code_hash: text, not null
- purpose: text, not null
- expires_at: timestamptz, not null
- consumed_at: timestamptz, nullable
- attempts: int, not null, default 0
- requested_ip: text, nullable
- created_at: timestamptz, not null
```

要求：

- `users.email` 唯一；
- 邮箱统一小写、去首尾空格；
- `role` 至少支持 `student` / `admin`，具体由 T1 定；
- 验证码按邮箱和 purpose 建索引；
- 迁移可回滚；
- 不保存任何北大邮箱密码。

### 2. 接口

| 方法 | 路径 | 用途 | 是否登录 |
|---|---|---|---|
| POST | `/api/auth/email-code` | 发送验证码 | 否 |
| POST | `/api/auth/login` | 验证码登录/自动建号 | 否 |
| POST | `/api/auth/logout` | 登出 | 是 |
| GET | `/api/auth/me` | 当前用户 | 是 |

每个接口需给出：

- 请求字段；
- 成功响应；
- 失败响应；
- HTTP 状态码；
- 统一错误信封；
- 前端可直接展示的中文错误信息。

### 3. 验证码

- 6 位数字；
- 有效期、最大尝试次数、重发间隔按 T1 定；
- 一次性使用；
- 只存哈希；
- 生产环境不打印验证码；
- 开发环境允许 `EMAIL_DELIVERY=console`；
- 同一邮箱/IP 限流；
- 发送失败返回可重试错误，不能假装已发送。

### 4. SMTP

- 第三方 SMTP；
- 配置项只从环境变量读取：
  - host；
  - port；
  - username；
  - password/API key；
  - from address；
  - TLS/SSL 开关；
- 邮件正文包含验证码和有效期；
- 发送失败记录结构化日志，但不记录验证码和凭据；
- 不在仓库里写真实配置。

### 5. 登录态

- 登录成功后签发登录态；
- 登出后失效；
- 登录态过期返回 401；
- 具体 cookie/token 方案由 T1 定；
- 不把验证码、密码写入日志。

## 失败分支

- 邮箱格式错误 → 400；
- 域名不允许 → 400；
- 发送太频繁 → 429；
- 验证码错误 → 400/401（按 T1）；
- 验证码过期 → 400/401；
- 验证码已使用 → 400/401；
- 邮箱不存在且自动建号失败 → 409/500；
- SMTP 发送失败 → 503；
- 登录态过期 → 401。

具体状态码必须在 T1 中统一，不在实现时临时决定。

## 交付物

- 迁移文件；
- 模型/服务/路由代码；
- SMTP 客户端与配置示例；
- 单元测试与接口测试；
- 测试命令和结果；
- 前端联调说明；
- 环境变量清单（不含真实值）。

## 验收标准

- [ ] 邮箱能收到验证码；
- [ ] 验证码过期、复用、错误次数、重发限流可测试；
- [ ] 首次登录自动建号；
- [ ] 已存在邮箱直接登录；
- [ ] 登录后可获得登录态；
- [ ] 登出后登录态失效；
- [ ] 未登录调用 `/me` 返回 401；
- [ ] 不保存密码/验证码明文；
- [ ] SMTP 凭据未入库、未提交；
- [ ] 失败分支返回统一错误信封。

## 不在本 issue 范围

- 前端登录页；
- AI/提交接口的权限收口；
- 管理员角色鉴权；
- 兴趣模块；
- 课程信息读取；
- 真实导师数据。

## 依赖与并行

- 依赖 T1 的接口、字段和错误码；
- 可与 F1 并行，F1 先用 mock；
- B2 依赖本 issue 的登录态和用户表；
- F2 依赖本 issue 的 `/me` 和 401 行为。

## 风险与待定

- 第三方 SMTP 可达性和发件域名；
- 开发环境 console 模式是否允许；
- 验证码具体 TTL、尝试次数、限流值；
- 登录态采用 cookie 还是 token；
- 自动建号时 `display_name` 默认值。

以上未决项以 T1 为准；T1 未定前不进入实现细节。
