# 零 DDL 受控批次直导与审核审计状态机对齐

第四阶段首批真实导师入库（P4-L1）取消逐条人工复核与管理员逐条审批，同时数据库契约（`docs/spec/database_schema.md` v1.1）与审核接口（`/api/review/**`）已冻结。我们决定不新增批次表或修改 `mentors` 表结构，而是由受控导入器直接写入 `mentors(status='approved', created_by='batch:<batch_id>')`，并在同一事务向 `review_records` 追加批次直导审计记录，导入后调用既有 `indexer` 生成 `mentor_embeddings`；同时提供可选 `--mode pending` 供审核流联调，并通过将 `created_by='seed'` 条目置为 `withdrawn` 实现虚构演示数据的可逆隔离。这样既避免把数百条记录塞入 `pending` 队列阻塞管理后台，又完整保留按批次核对、下架恢复与整批回滚能力。
