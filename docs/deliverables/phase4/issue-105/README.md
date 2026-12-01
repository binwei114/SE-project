# P4-09 最小管理员审核后台（`/admin/review`）验证说明

> 关联 Issue：#105  
> 分支：`feature/issue-105-admin-review`  
> 说明：以下截图与回归结果均为**脱敏后的前端契约/模拟接口验证证据**（不含真实 `ADMIN_TOKEN`、真实账号凭证或生产数据）；真实部署环境下的“提交 → 审核 → 重提 → 再审”全链路验收将在 `ADMIN_TOKEN` 就绪并与 #99、#103 联调时补充。

## 关键状态截图清单

| 截图 | 场景 | 验证要点 |
|---|---|---|
| [01-unlock-403.png](./screenshots/01-unlock-403.png) | 凭证解锁失败（`403`） | 仅登录态无正确 `X-Admin-Token` 时阻断进入并提示“无审核权限” |
| [02-queue-detail.png](./screenshots/02-queue-detail.png) | 待审队列与详情工作台 | 双栏展示待审条目、来源外链（`source_url`/`homepage_url`/`papers`）、`embedding_status` 与 `review_records` |
| [03-self-review-disabled.png](./screenshots/03-self-review-disabled.png) | 本人提交限制 | 识别 `created_by === 'user:' + currentUser.id`，标注“本人提交”并禁用通过/驳回按钮 |
| [04-conflict-refreshed.png](./screenshots/04-conflict-refreshed.png) | 版本/状态冲突（`409`） | 提交携带 `expected_updated_at`，触发 `409` 后提示冲突并自动刷新最新详情与审核记录 |
| [05-approve-embedding-failed.png](./screenshots/05-approve-embedding-failed.png) | 通过但索引失败警示 | `approve` 返回 `embedding_status: "failed"` 时右侧保留回执并显示显眼警示横幅 |
| [06-reject-receipt.png](./screenshots/06-reject-receipt.png) | 附理由驳回与队列刷新 | 驳回后条目移出待审队列，右侧保留驳回理由回执与新增 `reject` 审核记录 |

## 本地验证记录

```sh
cd frontend
npm run type-check
npx vitest run tests/unit/admin-review.spec.ts tests/unit/auth-guard.spec.ts
npm run build
PW_CHANNEL=chrome npx playwright test tests/admin-review.spec.ts tests/login.spec.ts
```

- `vue-tsc --noEmit`：通过
- `vitest`（`admin-review.spec.ts` + `auth-guard.spec.ts`）：2 个文件、13 个用例全部通过
- `vite build`：构建成功
- `playwright`（`tests/admin-review.spec.ts` + `tests/login.spec.ts`，mock 后端接口响应）：7 个用例全部通过
