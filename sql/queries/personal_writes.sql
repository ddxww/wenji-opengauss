-- 当次会话注册下列预备语句。事务顺序和参数见 sql/README.md。

-- (user_id, prompt_id) 恢复、编辑和删除操作都先锁定所属提示词。
PREPARE wenji_lock_prompt (integer, integer) AS
SELECT id, title
FROM public.prompt
WHERE user_id = $1 AND id = $2 AND deleted_at IS NULL
FOR UPDATE;

-- (user_id, prompt_id, source_version_id, base_version_no)
-- 返回一行标明能否恢复。提示词缺失时返回零行。
PREPARE wenji_restore_check (integer, integer, integer, integer) AS
SELECT CASE
           WHEN current_version.version_no IS DISTINCT FROM $4 THEN 'VERSION_CONFLICT'
           WHEN source_version.id IS NULL THEN 'RESOURCE_NOT_FOUND'
           WHEN source_version.content = current_version.content THEN 'VERSION_UNCHANGED'
           ELSE 'OK'
       END AS code
FROM public.prompt AS p
JOIN public.prompt_version AS current_version ON current_version.prompt_id = p.id
LEFT JOIN public.prompt_version AS source_version
    ON source_version.id = $3 AND source_version.prompt_id = p.id
WHERE p.user_id = $1 AND p.id = $2 AND p.deleted_at IS NULL
ORDER BY current_version.version_no DESC
LIMIT 1;

-- 参数同上。仅当基准版本仍是最新版、正文有变化时追加一个版本。
PREPARE wenji_restore_insert (integer, integer, integer, integer) AS
INSERT INTO public.prompt_version (prompt_id, version_no, content, change_note)
SELECT p.id, current_version.version_no + 1, source_version.content,
       '恢复自 V' || CAST(source_version.version_no AS text)
FROM public.prompt AS p
JOIN public.prompt_version AS current_version
    ON current_version.prompt_id = p.id AND current_version.version_no = $4
JOIN public.prompt_version AS source_version
    ON source_version.prompt_id = p.id AND source_version.id = $3
WHERE p.user_id = $1 AND p.id = $2 AND p.deleted_at IS NULL
  AND source_version.content <> current_version.content
  AND NOT EXISTS (
      SELECT 1 FROM public.prompt_version AS newer
      WHERE newer.prompt_id = p.id AND newer.version_no > current_version.version_no
  )
RETURNING id, prompt_id, version_no, content, change_note, created_at;

-- (user_id, prompt_id) 上一步插入成功后更新提示词的更新时间。
PREPARE wenji_restore_touch (integer, integer) AS
UPDATE public.prompt
SET updated_at = CURRENT_TIMESTAMP
WHERE user_id = $1 AND id = $2 AND deleted_at IS NULL
RETURNING id, updated_at;

-- (user_id, model_id) 和登记、换模型、改模型名称共用同一行锁。
PREPARE wenji_lock_model (integer, integer) AS
SELECT id, is_active
FROM public.ai_model
WHERE user_id = $1 AND id = $2
FOR UPDATE;

-- (user_id, model_id) 统计所有物理引用，包括已软删除提示词的历史记录。
PREPARE wenji_model_references (integer, integer) AS
SELECT EXISTS (
    SELECT 1 FROM public.generation_result AS r WHERE r.model_id = m.id
) AS has_references
FROM public.ai_model AS m
WHERE m.user_id = $1 AND m.id = $2;

-- (user_id, model_id) 锁定并确认无引用后删除。
PREPARE wenji_model_delete (integer, integer) AS
DELETE FROM public.ai_model AS m
WHERE m.user_id = $1 AND m.id = $2
  AND NOT EXISTS (
      SELECT 1 FROM public.generation_result AS r WHERE r.model_id = m.id
  )
RETURNING m.id;

-- (user_id, result_id) 先找到所属提示词，随后用 wenji_lock_prompt 加锁。
PREPARE wenji_result_prompt (integer, integer) AS
SELECT p.id AS prompt_id
FROM public.generation_result AS r
JOIN public.prompt_version AS v ON v.id = r.version_id
JOIN public.prompt AS p ON p.id = v.prompt_id
JOIN public.ai_model AS m ON m.id = r.model_id AND m.user_id = p.user_id
WHERE p.user_id = $1 AND r.id = $2 AND p.deleted_at IS NULL;

-- (user_id, result_id, prompt_id) 锁住当前结果，并读取 PATCH 要合并的原值。
PREPARE wenji_lock_result (integer, integer, integer) AS
SELECT r.id, r.version_id, r.model_id, r.title, r.input_text,
       r.output_text, r.rating, r.remark, r.generated_at, r.created_at, r.suggestion
FROM public.generation_result AS r
WHERE r.id = $2
  AND EXISTS (
      SELECT 1 FROM public.prompt_version AS v
      JOIN public.prompt AS p ON p.id = v.prompt_id
      WHERE v.id = r.version_id AND p.id = $3
        AND p.user_id = $1 AND p.deleted_at IS NULL
  )
  AND EXISTS (
      SELECT 1 FROM public.ai_model AS m WHERE m.id = r.model_id AND m.user_id = $1
  )
FOR UPDATE;

-- (user_id, version_id) 确认目标版本归属并取版本号，供检查所属提示词和生成标题。
PREPARE wenji_result_version (integer, integer) AS
SELECT p.id AS prompt_id, v.version_no
FROM public.prompt_version AS v
JOIN public.prompt AS p ON p.id = v.prompt_id
WHERE p.user_id = $1 AND v.id = $2 AND p.deleted_at IS NULL;

-- (user_id, result_id, prompt_id, version_id, model_id, title,
--  input_text, output_text, rating, remark, generated_at, suggestion)
-- 传入合并后的字段。0 星保留，空白输出和备注转成 NULL，created_at 保持原值。
PREPARE wenji_result_update (
    integer, integer, integer, integer, integer, text,
    text, text, numeric, text, timestamp with time zone, text
) AS
UPDATE public.generation_result AS r
SET version_id = $4,
    model_id = $5,
    title = $6,
    input_text = $7,
    output_text = CASE WHEN $8 ~ '[^[:space:]]' THEN $8 END,
    rating = CAST($9 AS numeric),
    remark = CASE WHEN $10 ~ '[^[:space:]]' THEN $10 END,
    generated_at = CAST($11 AS timestamp with time zone),
    suggestion = $12
WHERE r.id = $2
  AND EXISTS (
      SELECT 1 FROM public.prompt AS p
      JOIN public.prompt_version AS old_version ON old_version.prompt_id = p.id
      JOIN public.prompt_version AS new_version ON new_version.prompt_id = p.id
      WHERE p.id = $3 AND p.user_id = $1 AND p.deleted_at IS NULL
        AND old_version.id = r.version_id AND new_version.id = $4
  )
  AND EXISTS (
      SELECT 1 FROM public.ai_model AS old_model
      WHERE old_model.id = r.model_id AND old_model.user_id = $1
  )
  AND EXISTS (
      SELECT 1 FROM public.ai_model AS new_model
      WHERE new_model.id = $5 AND new_model.user_id = $1
        AND (new_model.id = r.model_id OR new_model.is_active)
  )
RETURNING r.id, r.version_id, r.model_id, r.title, r.input_text, r.output_text,
          r.rating, r.remark, r.generated_at, r.created_at, r.suggestion;

-- (user_id, result_id, prompt_id) 按结果主键物理删除，返回实际删除的 ID。
PREPARE wenji_result_delete (integer, integer, integer) AS
DELETE FROM public.generation_result AS r
WHERE r.id = $2
  AND EXISTS (
      SELECT 1 FROM public.prompt_version AS v
      JOIN public.prompt AS p ON p.id = v.prompt_id
      WHERE v.id = r.version_id AND p.id = $3
        AND p.user_id = $1 AND p.deleted_at IS NULL
  )
  AND EXISTS (
      SELECT 1 FROM public.ai_model AS m WHERE m.id = r.model_id AND m.user_id = $1
  )
RETURNING r.id;
