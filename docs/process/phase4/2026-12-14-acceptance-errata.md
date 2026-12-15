# 2026-12-14 第四阶段验收标准文字勘误记录（v1.0 → v1.1）

> 版本：v1.1（2026-12-14）
> 性质：勘误记录，**只增不改**。记录验收标准文字勘误的改动前后原文与依据，不复制验收标准正文。
> 范围：`docs/process/phase4/acceptance.md` §3.5（A4）；判据语义不变，只对齐 `docs/spec/api.md` v1.13 的字段取值。
> 依据：`docs/spec/api.md` v1.13（2026-12-09，#132 后端部分）§3「`answer_basis` 四值」与 `no_relevant_info` 语义；A4 首轮执行与复验记录见 `docs/process/phase4/2026-12-14-acceptance-record.md` §4、§8。
> 确认：Q1 于 2026-12-14 确认直接修改并升至 v1.1；签字后补。

## 1. 勘误清单

| # | 位置 | 改动前（v1.0） | 改动后（v1.1） | 依据 |
|---|---|---|---|---|
| 1 | §3.5 第 1 条 | 三类输入分别得到正确路径：知识库可答（`knowledge_base`）、与知识库无关（`general_reply`）、零信息/短输入（`clarify`）；`mixed` 按契约展示且标记正确。 | 四类输入分别得到正确证据基础（`answer_basis`，取值以 `docs/spec/api.md` v1.13 §3 为准）：知识库可答（`knowledge_base`）、与知识库无关（`general`）、零信息/短输入（`clarification`）、知识库加通用建议（`mixed`）；`mixed` 正文带「（以下为通用建议，非知识库内容）」标记。 | `api.md` v1.13 §3：对外响应与 `done` 事件的 `answer_basis` 取值为 `knowledge_base`/`general`/`mixed`/`clarification`；`general_reply`/`clarify` 是后端 `reply_decision` 内部决策路径名，不是响应字段值 |
| 2 | §3.5 第 3 条 | 无相关资料：`no_relevant_info` 仅在执行检索且无命中时为 true；正文不清空；给出下一步建议或澄清。 | 无相关资料：`no_relevant_info` 仅在执行检索且检索无相关资料时为 true（未执行检索恒为 false，`references=[]` 不推出该标志）；正文不清空；给出下一步建议或澄清。 | `api.md` v1.13 §3：「仅当本轮执行了导师检索且检索结果中没有与当前问题相关的资料时为 true；未执行导师检索（通用/澄清轮）恒为 false」 |

## 2. 不变部分

- §1 判定口径、§2 前置条件 P1–P10、§3 其余判据 A1–A3 与 A5–A12、§4 一票否决、§5 验收方式与记录均未改动。
- A4 判据语义与证据要求不变：仍要求四类输入得到正确证据基础、引用可点击且与答案一致、无相关资料时 `no_relevant_info` 语义正确。
- 2026-12-14 首轮验收记录按 v1.0 措辞编写的断言差异（`A4_general_reply`/`A4_clarify` 按脚本原断言标失败、实际返回 `general`/`clarification`）保留在验收记录 §8.2 存档；结论以复验为准，不改写历史记录。

## 3. 后续变更

- 本勘误不改变验收结论（A1–A11 通过、A4 复验通过、P4 通过（带说明））。
- 验收标准后续改动仍须评审并升版本号，另建按日期命名的记录；`docs/process/` 只增不改。
