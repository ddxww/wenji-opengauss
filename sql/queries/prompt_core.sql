-- 提示词基础 SQL，表结构依据 02_prompt_tables.sql。
-- 各语句分别交给 JDBC PreparedStatement 执行，参数从 1 开始绑定。
-- 用户 ID 取自会话。后端负责事务、分类与标签校验、V1 写入和响应组装。

-- 1. 插入提示词元数据并返回新 ID，供同一事务写入 V1 与标签关联。
-- 参数 1 user_id (INTEGER)，2 category_id (INTEGER，可空)，
-- 3 title (VARCHAR)，4 description (VARCHAR，可空)。
-- 分类为空时用 setNull(2, Types.INTEGER)。指定分类时，后端在同一事务先验证并锁定本人分类。
-- 此语句再核对分类归属，无返回行表示分类不可用，由后端中止本次创建。
INSERT
INTO public.prompt (user_id, category_id, title, description)
SELECT input.user_id, input.category_id, input.title, input.description
FROM (
    SELECT CAST(? AS INTEGER) AS user_id,
           CAST(? AS INTEGER) AS category_id,
           CAST(? AS VARCHAR) AS title,
           CAST(? AS VARCHAR) AS description
) AS input
WHERE input.category_id IS NULL
   OR EXISTS (
       SELECT 1
       FROM public.category AS category
       WHERE category.id = input.category_id
         AND category.user_id = input.user_id
   )
RETURNING id;

-- 2a. 基础列表，默认最近更新，时间相同按 ID 降序。
-- 参数 1 user_id (INTEGER)，2 page_size (INTEGER，默认 12)，
-- 3 offset (BIGINT，按 (page - 1) * page_size 计算)。
-- latest_version 取同一提示词下最大的版本号，不返回完整正文。
WITH page_prompts AS (
    SELECT id, user_id, category_id, title, description, favorited_at, created_at, updated_at
    FROM public.prompt
    WHERE user_id = ?
      AND deleted_at IS NULL
    ORDER BY updated_at DESC, id DESC
    LIMIT ?
    OFFSET ?
)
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
FROM page_prompts AS prompt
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
ORDER BY prompt.updated_at DESC, prompt.id DESC;

-- 2b. 基础列表总数，使用与 2a 分页前相同的提示词条件。
-- 参数 1 user_id (INTEGER)。COUNT 结果用 getLong 读取。
SELECT COUNT(*) AS total
FROM public.prompt
WHERE user_id = ?
  AND deleted_at IS NULL;

-- 3. 本人未删除提示词的详情和当前版本。也可用于创建后回读。
-- 参数 1 user_id (INTEGER)，2 prompt_id (INTEGER)。
-- content 原样返回。后端将版本字段组装为 latest_version 和 current_version。
-- 生成记录数由后端组装，按交接约定在生成记录表接入前为 0。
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
       SUBSTRING(version.content FROM 1 FOR 160) AS content_preview,
       version.content,
       COALESCE(version.change_note, '') AS change_note
FROM public.prompt AS prompt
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
WHERE prompt.user_id = ?
  AND prompt.id = ?
  AND prompt.deleted_at IS NULL;

-- 列表与详情共用的标签查询，每条提示词的无结果标签组装成 []。
-- 参数 1 user_id (INTEGER)，参数 2 起为本页或详情的 prompt_id (INTEGER)。
-- 列表按 ID 数量扩展 IN 内的 ?，由 JDBC 逐个绑定；列表为空时跳过本查询。
SELECT relation.prompt_id, tag.id AS tag_id, tag.name, tag.color
FROM public.prompt_tag AS relation
JOIN public.prompt AS prompt
    ON prompt.id = relation.prompt_id
JOIN public.tag AS tag
    ON tag.id = relation.tag_id
   AND tag.user_id = prompt.user_id
WHERE prompt.user_id = ?
  AND prompt.deleted_at IS NULL
  AND relation.prompt_id IN (?)
ORDER BY relation.prompt_id, tag.id;

-- 4. 锁定本人提示词，供编辑、版本校验及标签替换使用。
-- 参数 1 user_id (INTEGER)，2 prompt_id (INTEGER)。缺行表示不可访问。
-- 同一事务先锁本次指定的目录项，再锁提示词，详见 prompt_directory.sql。
SELECT id, category_id, title, description, updated_at
FROM public.prompt
WHERE user_id = ?
  AND id = ?
  AND deleted_at IS NULL
FOR UPDATE;

-- 5. 更新提示词元数据或在写入新版本后刷新更新时间，返回 id、updated_at。
-- 参数 1 title (VARCHAR，NULL 表示省略)，2 set_description (BOOLEAN)，
-- 3 description (VARCHAR，可空)，4 set_category (BOOLEAN)，
-- 5 category_id (INTEGER，可空)，6 user_id (INTEGER)，7 prompt_id (INTEGER)。
-- 两个标志区分 PATCH 省略字段和显式清空。调用前校验标题和目录并锁定提示词。
-- 仅在实际修改元数据、标签集合或当前正文时调用，正文写入沿用后端版本事务。
UPDATE public.prompt AS prompt
SET title = COALESCE(CAST(? AS VARCHAR), prompt.title),
    description = CASE WHEN CAST(? AS BOOLEAN) THEN CAST(? AS VARCHAR)
                       ELSE prompt.description END,
    category_id = CASE WHEN input.set_category THEN input.category_id
                       ELSE prompt.category_id END,
    updated_at = CURRENT_TIMESTAMP
FROM (
    SELECT CAST(? AS BOOLEAN) AS set_category,
           CAST(? AS INTEGER) AS category_id,
           CAST(? AS INTEGER) AS user_id,
           CAST(? AS INTEGER) AS prompt_id
) AS input
WHERE prompt.user_id = input.user_id
  AND prompt.id = input.prompt_id
  AND prompt.deleted_at IS NULL
  AND (input.set_category = FALSE OR input.category_id IS NULL OR EXISTS (
      SELECT 1
      FROM public.category AS category
      WHERE category.id = input.category_id
        AND category.user_id = input.user_id
  ))
RETURNING prompt.id, prompt.updated_at;

-- 6. 软删除本人有效提示词，保留版本和标签关联，返回删除响应所需字段。
-- 参数 1 user_id (INTEGER)，2 prompt_id (INTEGER)。零行按资源不存在处理。
UPDATE public.prompt
SET deleted_at = CURRENT_TIMESTAMP,
    updated_at = CURRENT_TIMESTAMP
WHERE user_id = ?
  AND id = ?
  AND deleted_at IS NULL
RETURNING id, TRUE AS deleted, deleted_at;

-- 7. 添加或取消星标。重复加星保留原时间，仅更新 favorited_at。
-- 参数 1 is_favorite (BOOLEAN)，2 user_id (INTEGER)，3 prompt_id (INTEGER)。
UPDATE public.prompt
SET favorited_at = CASE WHEN CAST(? AS BOOLEAN)
                        THEN COALESCE(favorited_at, CURRENT_TIMESTAMP)
                        ELSE NULL END
WHERE user_id = ?
  AND id = ?
  AND deleted_at IS NULL
RETURNING id AS prompt_id, favorited_at IS NOT NULL AS is_favorite, favorited_at;
