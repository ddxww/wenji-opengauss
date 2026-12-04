# 问迹 SQL 执行顺序

`01_auth_tables.sql` 创建 `public.app_user` 和 `public.ai_model`，用于注册和预置个人模型。适用于尚未创建这两张表的 `wenji` 库。使用 `wenji_app` 执行，已有表时先核对列和约束，使用后续编号的脚本处理变更。

用 DBeaver 手动执行时，将两条建表语句放在同一个事务中。也可从项目根目录执行 `python -m flask --app backend.app init-auth-db`，由后端连接配置执行并提交。

`02_prompt_tables.sql` 依赖 `01_auth_tables.sql` 中的 `public.app_user`，依次创建 `category`、`tag`、`prompt`、`prompt_version`、`prompt_tag`。适用于这五张表尚未创建的共享库。从项目根目录执行 `python -m flask --app backend.app init-prompt-db`，或由负责同步共享库的一人用 DBeaver 在一个事务中执行整个文件。若共享库已有同名表，先用 `information_schema.columns` 和约束定义核对，由两人确认迁移方案。

`03_generation_results.sql` 在前两份脚本执行后创建 `public.generation_result`。模型沿用 `01` 中的 `public.ai_model`。在 `wenji` 库尚无生成记录表时，从项目根目录执行 `python -m flask --app backend.app init-result-db`，或用 DBeaver 在事务中执行该文件。已有同名表时先核对 `rating`、可空输出、时间列和完整性约束。可以运行 `python -m backend.smoke_prompts --extended` 验证 6 条分页、历史版本、模型启停及登记结果，脚本只清理它自己创建的测试数据。

## 丁晓炜负责的业务 SQL

[写入 SQL](queries/personal_writes.sql) 覆盖历史版本恢复、模型删除及生成记录的更正和删除。[统计 SQL](queries/personal_statistics.sql) 覆盖总览与覆盖率、模型分布和迭代排行。两份文件使用上述八张表，可在同一 `wenji` 会话中执行 `PREPARE` 后用 `EXECUTE` 验证。预备语句只在当前连接中有效。业务接入时取 `AS` 之后的语句，把每处 `$n` 替换为 JDBC 的 `?`，按它在语句中出现的次序绑定。同一个 `$n` 出现多次时，绑定同一个值。`user_id` 来自登录会话。

写入操作在同一个连接和事务中执行，沿用后端的 `READ COMMITTED`。提前结束或任一语句失败时回滚，成功时核对返回行再提交。

| 操作 | 执行顺序 |
|---|---|
| 恢复历史版本 | 用 `wenji_lock_prompt` 锁定有效提示词。再用 `wenji_restore_check` 区分 `VERSION_CONFLICT`、`VERSION_UNCHANGED` 和 `RESOURCE_NOT_FOUND`。返回 `OK` 后执行 `wenji_restore_insert`，确认插入一行后执行 `wenji_restore_touch`。新版本使用旧正文和「恢复自 Vn」说明，已有版本、标签和生成记录继续保留。 |
| 删除模型 | 用 `wenji_lock_model` 锁定本人模型。`wenji_model_references` 为真时返回 `409 RESOURCE_IN_USE`。无引用时执行 `wenji_model_delete`，由外键兜底。软删除提示词留下的生成记录也会阻止删除。 |
| 更正生成记录 | `wenji_result_prompt` 取所属提示词，`wenji_lock_prompt` 和 `wenji_lock_result` 依次加锁。把 PATCH 字段与锁定行合并，按规范验证字段类型与评分。用 `wenji_result_version` 查目标版本，查不到返回 404，同一用户其他提示词的版本返回 400。换模型时用 `wenji_lock_model` 核对归属和启用状态，停用返回 `409 MODEL_INACTIVE`。保留原模型时允许它已停用。省略标题保留原值，空白标题由后端按更正后的版本与北京时间生成，再把完整字段传给 `wenji_result_update`。仅清空最后一项输出、评分或备注时，返回 400 并回滚。 |
| 物理删除生成记录 | `wenji_result_prompt` 定位提示词，`wenji_lock_prompt` 加锁后执行 `wenji_result_delete`。成功只删除该结果，零行按 `404 RESOURCE_NOT_FOUND` 处理。 |

统计在 DBeaver 中可使用下面三条，示例中的 `1` 要换成网页测试账号的 `app_user.id`。

```sql
EXECUTE wenji_stats_overview(1);
EXECUTE wenji_stats_models(1);
EXECUTE wenji_stats_iterations(1);
```

统计排除软删除提示词及其关联结果。仅登记评分或备注的结果仍参与统计，停用模型仍显示，零结果模型保留。无提示词时覆盖率返回 `NULL`。分类与标签的分布查询按组内分工由吴诗莹提供。
