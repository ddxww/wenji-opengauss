# 问迹 V1.0 提示词与目录 SQL

适用环境为 openGauss 5.0.1，表位于 `public` 模式。本目录按 [V1.0 开发计划](../../问迹_V1.0_开发计划.md) 和接口规范 v1.2.0 整理。

## 建表依赖

[02_prompt_tables.sql](02_prompt_tables.sql) 是团队交接原件，包含吴诗莹负责的 `category`、`tag`、`prompt`、`prompt_tag`，以及丁晓炜负责的 `prompt_version`。空库先执行队友维护的 `01_auth_tables.sql`，再执行 02。共享库按团队迁移记录执行，已经应用 02 的库直接使用查询文件。 [四表数据字典](../../实验报告记录材料/F02-07/实验报告第三部分_提示词相关四表说明.md)

## 查询与写入

| 功能 | SQL |
| --- | --- |
| F02、F06 提示词 | [prompt_core.sql](queries/prompt_core.sql) 提供创建、基础读取、元数据更新、软删除、加星和取消星标。创建副本沿用新建事务，由后端为新 ID 写入独立 V1。 |
| F03、F04 分类和标签 | [prompt_directory.sql](queries/prompt_directory.sql) 提供目录分页、详情、增改删、分类迁移、标签解绑及全量替换。目录计数同时返回有效引用数和包含软删除数据的全部引用数。 |
| F05 检索和分页 | [prompt_search.sql](queries/prompt_search.sql) 提供同一筛选口径的当前页、总数与排序。 |
| F07 恢复历史版本 | [prompt_restore.sql](queries/prompt_restore.sql) 提供恢复事务的版本插入及更新时间语句，供 Flask 恢复接口接入。 |
| F10 统计 | [prompt_stats.sql](queries/prompt_stats.sql) 提供分类分布、标签 TOP 10。分类使用接口规定的计数返回字段，占比可用各组计数除以有效提示词总数计算。 |

各语句按注释顺序通过 JDBC 独立绑定，`user_id` 取自登录会话。DBeaver 手测时可按注释将 `?` 替换成对应的测试值。写入操作使用测试环境或团队约定的测试数据。

创建提示词时，在同一连接和事务内锁定指定分类和标签，再写入提示词、V1 和标签关联。编辑时先锁表示新增或替换目标的目录项，分类在前，标签按 ID 升序，再锁提示词、校验当前版本并应用变更。删除分类和标签分别先锁定本人目录行，再迁移或解绑，最后删除目录。任一步骤失败时由后端回滚。分类自动迁移只清空分类外码。
