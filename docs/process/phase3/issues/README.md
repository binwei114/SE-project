# 第三阶段 Issue 草案

> 状态：**全部为草案，尚未创建 GitHub issue**。  
> 用途：先统一任务边界、依赖和验收标准；组内审核后再逐条创建。  
> 落盘日期：2026-11-13。

## 任务清单

| ID | 文件 | 负责人 | 建议截止 | 依赖 |
|---|---|---|---|---|
| T1 | [T1-auth-login-contract.md](T1-auth-login-contract.md) | 孙天宇 | 11/14 | 无 |
| B1 | [B1-backend-email-auth.md](B1-backend-email-auth.md) | 王尧 | 11/17 | T1 |
| B2 | [B2-backend-authorization.md](B2-backend-authorization.md) | 孙铭泽 | 11/18 | B1 |
| F1 | [F1-frontend-login-page.md](F1-frontend-login-page.md) | 汪奕成 | 11/17 | T1 |
| F2 | [F2-frontend-auth-state.md](F2-frontend-auth-state.md) | 刘思睿 | 11/18 | F1、B1；联调需 B2 |
| Q1 | [Q1-auth-acceptance.md](Q1-auth-acceptance.md) | 温昊麟 | 11/19 | B1、B2、F1、F2 |
| R1 | [R1-report-and-docs.md](R1-report-and-docs.md) | 杨须濡 | 11/19 / 11/26 | 全部 |
| L1 | [L1-real-mentor-data.md](L1-real-mentor-data.md) | 王愉博 | 长期，首批待定 | 无硬依赖 |

## 依赖关系

```text
T1
 ├→ B1
 │   ├→ B2
 │   └→ F2
 └→ F1
      └→ F2

Q1 依赖 B1、B2、F1、F2
R1 依赖 T1、B1、B2、F1、F2、Q1、L1 进展
L1 独立长期
```

## 范围备注

- 本批 8 个任务**不包含兴趣模块**；如果仍要做，需要另开任务。
- 课程信息读取不单列；当前登录只做北大邮箱验证码。
- L1 为长期任务，不阻塞 11/19 课堂汇报。

## 使用方式

1. 先审核各文件里的范围、验收和未决项；
2. 确认负责人和截止时间；
3. 再按文件正文创建 GitHub issue；
4. 创建后把 issue 编号回填到本表。
