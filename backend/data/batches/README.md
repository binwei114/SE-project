# 受控导师批次清单目录（`backend/data/batches/`）

本目录存放**已完成清洗、去重与人工抽检定稿**的导师入库批次清单（`<batch_id>/manifest.json`），随 Git 仓库版本化管理，供团队成员在本地/测试/部署环境中**无需重跑爬虫即可直接导入数据库与验证功能**。

> 原始网页快照、单人中间抓取证据与 HTML 预览文件体积较大，统一保存在被 `.gitignore` 忽略的 `/collection_output/` 中；完整字段格式、展示说明与从零重建步骤见 [`docs/spec/phase4/mentor_batch_guide.md`](../../../docs/spec/phase4/mentor_batch_guide.md)。

## 已归档批次

| 批次目录 | `batch_id` | 合格导师数 | 暂缓未入库数 | 说明 |
| --- | --- | ---: | ---: | --- |
| `p4-l1-20261125/manifest.json` | `p4-l1-20261125` | 476 | 418 | P4-L1 首批八院系真实导师定稿清单（验收记录见 `docs/process/phase4/2026-11-25-p4-l1-mentor-batch-import.md`） |

## 快速使用（在 `backend/` 目录下执行）

```bash
# 1. 离线格式与枚举校验（不连接数据库、不调用外部模型）
python -m app.db.import_batch import \
  --manifest data/batches/p4-l1-20261125/manifest.json \
  --dry-run --offline

# 2. 本地无模型 Key 快速导入测试库/开发库（使用确定性 mock 向量，隔离 13 条虚构种子）
EMBEDDING_PROVIDER=mock python -m app.db.import_batch import \
  --manifest data/batches/p4-l1-20261125/manifest.json \
  --batch-id p4-l1-20261125 \
  --withdraw-seed

# 3. 查看库内批次状态 / 按批次一键回滚并恢复虚构种子
python -m app.db.import_batch status
python -m app.db.import_batch rollback --batch-id p4-l1-20261125 --restore-seed
```
