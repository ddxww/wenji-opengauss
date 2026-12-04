-- F07 恢复历史版本。两条语句和提示词行锁由 Flask 在同一 JDBC 事务执行。
-- 先执行 prompt_core.sql 的语句 4，锁定当前用户的有效提示词。
-- 核对目标版本属于该提示词，基准版本等于当前版本，且两版正文不同。
-- 错误依次返回 RESOURCE_NOT_FOUND、VERSION_CONFLICT、VERSION_UNCHANGED。

-- 1. 从历史版本复制正文，新增下一个版本，返回新版本的 ID、版本号和时间。
-- 参数 1 user_id (INTEGER)，2 prompt_id (INTEGER)，3 source_version_id (INTEGER)，
-- 4 base_version_no (INTEGER)。以下条件在插入时再次校验。
INSERT INTO public.prompt_version (prompt_id, version_no, content, change_note)
SELECT prompt.id,
       current_version.version_no + 1,
       source.content,
       '恢复自 V' || CAST(source.version_no AS VARCHAR)
FROM public.prompt AS prompt
JOIN public.prompt_version AS source
    ON source.prompt_id = prompt.id
JOIN public.prompt_version AS current_version
    ON current_version.prompt_id = prompt.id
   AND current_version.version_no = (
       SELECT MAX(previous.version_no)
       FROM public.prompt_version AS previous
       WHERE previous.prompt_id = prompt.id
   )
WHERE prompt.user_id = ?
  AND prompt.id = ?
  AND prompt.deleted_at IS NULL
  AND source.id = ?
  AND current_version.version_no = ?
  AND source.content <> current_version.content
RETURNING id, version_no, created_at;

-- 2. 新版本插入成功后刷新内容更新时间，返回提示词 ID 和更新时间。
-- 参数 1 user_id (INTEGER)，2 prompt_id (INTEGER)。任一步骤异常或缺行均回滚。
-- 使用 prompt_core.sql 的语句 3 回读详情，提交成功后返回 HTTP 201。
UPDATE public.prompt
SET updated_at = CURRENT_TIMESTAMP
WHERE user_id = ?
  AND id = ?
  AND deleted_at IS NULL
RETURNING id, updated_at;
