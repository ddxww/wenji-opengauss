-- F10 分类分布与标签排行，接口规范 v1.2.0。
-- 两条语句独立执行，参数 1 均为当前会话 user_id (INTEGER)。
-- prompt_count 为 BIGINT，JDBC 使用 getLong 读取。

-- 1. 分类分布，对应 GET /api/v1/stats/categories。
-- 本人分类按名称、ID 升序，保留零值。未分类使用 NULL ID，置于末尾。
WITH input AS (
    SELECT CAST(? AS INTEGER) AS user_id
),
active_prompt_counts AS (
    SELECT prompt.category_id, COUNT(*) AS prompt_count
    FROM public.prompt AS prompt
    CROSS JOIN input
    WHERE prompt.user_id = input.user_id
      AND prompt.deleted_at IS NULL
    GROUP BY prompt.category_id
),
distribution AS (
    SELECT category.id AS category_id,
           category.name AS category_name,
           COALESCE(counts.prompt_count, 0) AS prompt_count
    FROM public.category AS category
    CROSS JOIN input
    LEFT JOIN active_prompt_counts AS counts
        ON counts.category_id = category.id
    WHERE category.user_id = input.user_id

    UNION ALL

    SELECT CAST(NULL AS INTEGER) AS category_id,
           CAST('未分类' AS VARCHAR(40)) AS category_name,
           COALESCE((
               SELECT counts.prompt_count
               FROM active_prompt_counts AS counts
               WHERE counts.category_id IS NULL
           ), 0) AS prompt_count
)
SELECT category_id, category_name, prompt_count
FROM distribution
ORDER BY CASE WHEN category_id IS NULL THEN 1 ELSE 0 END,
         category_name, category_id;

-- 2. 标签 TOP 10，对应 GET /api/v1/stats/tags。
-- 统计本人标签关联的本人有效提示词。同一提示词可计入多个标签。
-- 联合主码 (prompt_id, tag_id) 保证同一提示词在同一标签下只计一次。
-- 按数量降序、ID 升序排列，零关联标签没有结果行。
SELECT tag.id AS tag_id,
       tag.name AS tag_name,
       COUNT(*) AS prompt_count
FROM public.tag AS tag
JOIN public.prompt_tag AS relation
    ON relation.tag_id = tag.id
JOIN public.prompt AS prompt
    ON prompt.id = relation.prompt_id
   AND prompt.user_id = tag.user_id
WHERE tag.user_id = ?
  AND prompt.deleted_at IS NULL
GROUP BY tag.id, tag.name
ORDER BY prompt_count DESC, tag.id
LIMIT 10;
