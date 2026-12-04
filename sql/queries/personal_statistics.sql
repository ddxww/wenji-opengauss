-- 三条统计查询均以登录用户的 app_user.id 为参数。

-- GET /stats/overview
PREPARE wenji_stats_overview (integer) AS
WITH active_prompts AS (
    SELECT id, favorited_at FROM public.prompt WHERE user_id = $1 AND deleted_at IS NULL
), active_versions AS (
    SELECT v.id, v.prompt_id
    FROM public.prompt_version AS v
    JOIN active_prompts AS p ON p.id = v.prompt_id
), active_results AS (
    SELECT v.prompt_id
    FROM public.generation_result AS r
    JOIN active_versions AS v ON v.id = r.version_id
    JOIN public.ai_model AS m ON m.id = r.model_id AND m.user_id = $1
), prompt_counts AS (
    SELECT COUNT(*) AS prompt_count, COUNT(favorited_at) AS favorite_count
    FROM active_prompts
), result_counts AS (
    SELECT COUNT(*) AS result_count, COUNT(DISTINCT prompt_id) AS covered_prompt_count
    FROM active_results
), version_counts AS (
    SELECT COUNT(*) AS version_count FROM active_versions
)
SELECT p.prompt_count, v.version_count,
       v.version_count - p.prompt_count AS iteration_count,
       r.result_count, r.covered_prompt_count,
       p.prompt_count - r.covered_prompt_count AS uncovered_prompt_count,
       ROUND(100.0 * r.covered_prompt_count / NULLIF(p.prompt_count, 0), 2) AS coverage_percent,
       (SELECT COUNT(*) FROM public.category WHERE user_id = $1) AS category_count,
       (SELECT COUNT(*) FROM public.tag WHERE user_id = $1) AS tag_count,
       p.favorite_count
FROM prompt_counts AS p CROSS JOIN result_counts AS r CROSS JOIN version_counts AS v;

-- GET /stats/models
-- 留下所有个人模型。结果的有效性只看其所属提示词，停用和无输出也正常计数。
PREPARE wenji_stats_models (integer) AS
SELECT m.id AS model_id, m.name AS model_name, m.provider, m.is_active,
       COALESCE(model_counts.result_count, 0) AS result_count
FROM public.ai_model AS m
LEFT JOIN (
    SELECT r.model_id, COUNT(*) AS result_count
    FROM public.generation_result AS r
    JOIN public.prompt_version AS v ON v.id = r.version_id
    JOIN public.prompt AS p ON p.id = v.prompt_id
    WHERE p.user_id = $1 AND p.deleted_at IS NULL
    GROUP BY r.model_id
) AS model_counts ON model_counts.model_id = m.id
WHERE m.user_id = $1
ORDER BY result_count DESC, m.id ASC;

-- GET /stats/iterations
PREPARE wenji_stats_iterations (integer) AS
SELECT p.id AS prompt_id, p.title, COUNT(*) - 1 AS iteration_count,
       MAX(v.version_no) AS current_version_no
FROM public.prompt AS p
JOIN public.prompt_version AS v ON v.prompt_id = p.id
WHERE p.user_id = $1 AND p.deleted_at IS NULL
GROUP BY p.id, p.title
HAVING COUNT(*) > 1
ORDER BY iteration_count DESC, p.id ASC
LIMIT 5;
