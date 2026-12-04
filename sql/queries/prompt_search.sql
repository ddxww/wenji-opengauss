-- F05 提示词组合检索与分页总数。表结构依据 02_prompt_tables.sql。
-- 两条语句分别交给 JDBC PreparedStatement 执行，下列位置从 1 开始。
-- 1 user_id（INTEGER，必填，从会话取得）。
-- 2 q（VARCHAR，可空，去除首尾空白后传入）。
-- 3 category_id（INTEGER，可空），4 uncategorized（BOOLEAN，缺省为 FALSE）。
-- 5 is_favorite（BOOLEAN，可空），6 tag_ids（VARCHAR，可空，示例 '1,2'）。
-- 后端按接口约定校验参数。指定分类与未分类互斥，标签 ID 需为合法正整数。
-- 关键词在标题、描述、当前版本正文中作不区分大小写的字面子串匹配。
-- 列表和总数须传入相同的 1–6 号参数。

-- 1. 查询当前页，返回提示词元数据、分类和版本摘要。
-- 参数 7 sort（VARCHAR，可空，默认 updated_desc），8 page_size（INTEGER），9 offset（BIGINT）。
-- offset 按 (page - 1) * page_size 计算。同一时间按同方向的提示词 ID 排序。
-- 本页完整标签沿用 prompt_core.sql 的共用标签查询。
WITH request_params AS (
    SELECT CAST(? AS INTEGER) AS user_id,
           NULLIF(BTRIM(CAST(? AS TEXT)), '') AS keyword,
           CAST(? AS INTEGER) AS category_id,
           COALESCE(CAST(? AS BOOLEAN), FALSE) AS uncategorized,
           CAST(? AS BOOLEAN) AS is_favorite,
           NULLIF(BTRIM(CAST(? AS TEXT)), '') AS tag_ids
),
requested_tags AS (
    SELECT DISTINCT CAST(item.tag_id AS INTEGER) AS tag_id
    FROM (
        SELECT UNNEST(STRING_TO_ARRAY(tag_ids, ',')) AS tag_id
        FROM request_params
    ) AS item
),
matched_prompts AS (
    SELECT prompt.id,
           prompt.title,
           COALESCE(prompt.description, '') AS description,
           category.id AS category_id,
           category.name AS category_name,
           prompt.favorited_at IS NOT NULL AS is_favorite,
           prompt.favorited_at,
           prompt.created_at,
           prompt.updated_at,
           version.id AS version_id,
           version.version_no,
           version.created_at AS version_created_at,
           SUBSTRING(version.content FROM 1 FOR 160) AS content_preview
    FROM public.prompt AS prompt
    CROSS JOIN request_params AS params
    LEFT JOIN public.category AS category
        ON category.id = prompt.category_id
       AND category.user_id = prompt.user_id
    JOIN public.prompt_version AS version
        ON version.prompt_id = prompt.id
       AND version.version_no = (
           SELECT MAX(previous.version_no)
           FROM public.prompt_version AS previous
           WHERE previous.prompt_id = prompt.id
       )
    WHERE prompt.user_id = params.user_id
      AND prompt.deleted_at IS NULL
      AND (params.category_id IS NULL OR category.id = params.category_id)
      AND (params.uncategorized = FALSE OR prompt.category_id IS NULL)
      AND (params.is_favorite IS NULL
           OR (prompt.favorited_at IS NOT NULL) = params.is_favorite)
      AND (
          params.keyword IS NULL
          OR STRPOS(LOWER(prompt.title), LOWER(params.keyword)) > 0
          OR STRPOS(LOWER(COALESCE(prompt.description, '')), LOWER(params.keyword)) > 0
          OR STRPOS(LOWER(version.content), LOWER(params.keyword)) > 0
      )
      AND NOT EXISTS (
          SELECT 1
          FROM requested_tags AS requested
          WHERE NOT EXISTS (
              SELECT 1
              FROM public.prompt_tag AS relation
              JOIN public.tag AS tag
                  ON tag.id = relation.tag_id
                 AND tag.user_id = prompt.user_id
              WHERE relation.prompt_id = prompt.id
                AND relation.tag_id = requested.tag_id
          )
      )
),
sort_params AS (
    SELECT COALESCE(CAST(? AS VARCHAR), 'updated_desc') AS sort
)
SELECT matched.id,
       matched.title,
       matched.description,
       matched.category_id,
       matched.category_name,
       matched.is_favorite,
       matched.favorited_at,
       matched.created_at,
       matched.updated_at,
       matched.version_id,
       matched.version_no,
       matched.version_created_at,
       matched.content_preview
FROM matched_prompts AS matched
CROSS JOIN sort_params AS ordering
ORDER BY CASE WHEN ordering.sort = 'updated_asc' THEN matched.updated_at END ASC,
         CASE WHEN ordering.sort = 'created_asc' THEN matched.created_at END ASC,
         CASE WHEN ordering.sort = 'created_desc' THEN matched.created_at END DESC,
         CASE WHEN ordering.sort NOT IN ('updated_asc', 'created_asc', 'created_desc')
              THEN matched.updated_at END DESC,
         CASE WHEN ordering.sort IN ('updated_asc', 'created_asc') THEN matched.id END ASC,
         matched.id DESC
LIMIT ?
OFFSET ?;

-- 2. 查询满足相同条件的提示词总数，返回一行 total（BIGINT）。
-- 参数仅用 1–6。翻到空页不影响总数，无匹配时返回 0。
WITH request_params AS (
    SELECT CAST(? AS INTEGER) AS user_id,
           NULLIF(BTRIM(CAST(? AS TEXT)), '') AS keyword,
           CAST(? AS INTEGER) AS category_id,
           COALESCE(CAST(? AS BOOLEAN), FALSE) AS uncategorized,
           CAST(? AS BOOLEAN) AS is_favorite,
           NULLIF(BTRIM(CAST(? AS TEXT)), '') AS tag_ids
),
requested_tags AS (
    SELECT DISTINCT CAST(item.tag_id AS INTEGER) AS tag_id
    FROM (
        SELECT UNNEST(STRING_TO_ARRAY(tag_ids, ',')) AS tag_id
        FROM request_params
    ) AS item
),
matched_prompts AS (
    SELECT prompt.id,
           prompt.title,
           COALESCE(prompt.description, '') AS description,
           category.id AS category_id,
           category.name AS category_name,
           prompt.favorited_at IS NOT NULL AS is_favorite,
           prompt.favorited_at,
           prompt.created_at,
           prompt.updated_at,
           version.id AS version_id,
           version.version_no,
           version.created_at AS version_created_at,
           SUBSTRING(version.content FROM 1 FOR 160) AS content_preview
    FROM public.prompt AS prompt
    CROSS JOIN request_params AS params
    LEFT JOIN public.category AS category
        ON category.id = prompt.category_id
       AND category.user_id = prompt.user_id
    JOIN public.prompt_version AS version
        ON version.prompt_id = prompt.id
       AND version.version_no = (
           SELECT MAX(previous.version_no)
           FROM public.prompt_version AS previous
           WHERE previous.prompt_id = prompt.id
       )
    WHERE prompt.user_id = params.user_id
      AND prompt.deleted_at IS NULL
      AND (params.category_id IS NULL OR category.id = params.category_id)
      AND (params.uncategorized = FALSE OR prompt.category_id IS NULL)
      AND (params.is_favorite IS NULL
           OR (prompt.favorited_at IS NOT NULL) = params.is_favorite)
      AND (
          params.keyword IS NULL
          OR STRPOS(LOWER(prompt.title), LOWER(params.keyword)) > 0
          OR STRPOS(LOWER(COALESCE(prompt.description, '')), LOWER(params.keyword)) > 0
          OR STRPOS(LOWER(version.content), LOWER(params.keyword)) > 0
      )
      AND NOT EXISTS (
          SELECT 1
          FROM requested_tags AS requested
          WHERE NOT EXISTS (
              SELECT 1
              FROM public.prompt_tag AS relation
              JOIN public.tag AS tag
                  ON tag.id = relation.tag_id
                 AND tag.user_id = prompt.user_id
              WHERE relation.prompt_id = prompt.id
                AND relation.tag_id = requested.tag_id
          )
      )
)
SELECT COUNT(*) AS total
FROM matched_prompts;
