-- F03 分类、F04 标签和提示词标签关联。表结构依据 02_prompt_tables.sql。
-- 每条语句独立绑定 JDBC 参数。user_id 来自会话，所有 ID 和数组由后端校验。
-- 列表 page_size 默认为 20、最大 100，offset = (page - 1) * page_size。
-- q 去除首尾空白后按字面搜索。分页列表把目录 ID 绑定为 NULL。
-- 详情复用列表查询，传实际目录 ID、q = NULL、page_size = 1、offset = 0。

-- 1a. 分类列表或详情，按名称、ID 升序。目录计数保留零值。
-- 参数 1 user_id (INTEGER)，2 category_id (INTEGER，可空)，3 q (VARCHAR，可空)，
-- 4 page_size (INTEGER)，5 offset (BIGINT)。COUNT 字段用 getLong 读取。
WITH input AS (
    SELECT CAST(? AS INTEGER) AS user_id,
           CAST(? AS INTEGER) AS category_id,
           NULLIF(BTRIM(CAST(? AS TEXT)), '') AS keyword
),
page_categories AS (
    SELECT category.id, category.user_id, category.name
    FROM public.category AS category
    CROSS JOIN input
    WHERE category.user_id = input.user_id
      AND (input.category_id IS NULL OR category.id = input.category_id)
      AND (input.keyword IS NULL OR STRPOS(LOWER(category.name), LOWER(input.keyword)) > 0)
    ORDER BY category.name, category.id
    LIMIT ?
    OFFSET ?
)
SELECT category.id,
       category.name,
       COUNT(CASE WHEN prompt.deleted_at IS NULL THEN prompt.id END) AS prompt_count,
       COUNT(prompt.id) AS referenced_prompt_count
FROM page_categories AS category
LEFT JOIN public.prompt AS prompt
    ON prompt.category_id = category.id
   AND prompt.user_id = category.user_id
GROUP BY category.id, category.name
ORDER BY category.name, category.id;

-- 1b. 分类列表总数。参数 1 user_id (INTEGER)，2 q (VARCHAR，可空)。
WITH input AS (
    SELECT CAST(? AS INTEGER) AS user_id,
           NULLIF(BTRIM(CAST(? AS TEXT)), '') AS keyword
)
SELECT COUNT(*) AS total
FROM public.category AS category
CROSS JOIN input
WHERE category.user_id = input.user_id
  AND (input.keyword IS NULL OR STRPOS(LOWER(category.name), LOWER(input.keyword)) > 0);

-- 1c. 新建分类。参数 1 user_id (INTEGER)，2 name (VARCHAR，已校验并去首尾空白)。
INSERT INTO public.category (user_id, name)
VALUES (?, ?)
RETURNING id, name;

-- 1d. 重命名分类。参数 1 name (VARCHAR)，2 user_id (INTEGER)，3 category_id (INTEGER)。
UPDATE public.category
SET name = ?
WHERE user_id = ?
  AND id = ?
RETURNING id, name;

-- 1e. 锁定本人分类，用于指定分类的新建、编辑和删除。
-- 参数 1 user_id (INTEGER)，2 category_id (INTEGER)。零行表示分类不可用。
SELECT id
FROM public.category
WHERE user_id = ?
  AND id = ?
FOR UPDATE;

-- 1f. 删除分类时先执行 1e，再执行下列两条语句，最后提交。
-- 每条参数 1 user_id (INTEGER)，2 category_id (INTEGER)。
-- 迁移包括已软删除记录。任一步骤失败或最终 DELETE 无返回行时回滚。
UPDATE public.prompt
SET category_id = NULL
WHERE user_id = ?
  AND category_id = ?;

DELETE FROM public.category
WHERE user_id = ?
  AND id = ?
RETURNING id, TRUE AS deleted;

-- 2a. 标签列表或详情，按名称、ID 升序。目录计数保留零值。
-- 参数 1 user_id (INTEGER)，2 tag_id (INTEGER，可空)，3 q (VARCHAR，可空)，
-- 4 page_size (INTEGER)，5 offset (BIGINT)。
WITH input AS (
    SELECT CAST(? AS INTEGER) AS user_id,
           CAST(? AS INTEGER) AS tag_id,
           NULLIF(BTRIM(CAST(? AS TEXT)), '') AS keyword
),
page_tags AS (
    SELECT tag.id, tag.user_id, tag.name, tag.color
    FROM public.tag AS tag
    CROSS JOIN input
    WHERE tag.user_id = input.user_id
      AND (input.tag_id IS NULL OR tag.id = input.tag_id)
      AND (input.keyword IS NULL OR STRPOS(LOWER(tag.name), LOWER(input.keyword)) > 0)
    ORDER BY tag.name, tag.id
    LIMIT ?
    OFFSET ?
)
SELECT tag.id,
       tag.name,
       tag.color,
       COUNT(CASE WHEN prompt.deleted_at IS NULL THEN prompt.id END) AS prompt_count,
       COUNT(prompt.id) AS referenced_prompt_count
FROM page_tags AS tag
LEFT JOIN public.prompt_tag AS relation
    ON relation.tag_id = tag.id
LEFT JOIN public.prompt AS prompt
    ON prompt.id = relation.prompt_id
   AND prompt.user_id = tag.user_id
GROUP BY tag.id, tag.name, tag.color
ORDER BY tag.name, tag.id;

-- 2b. 标签列表总数。参数 1 user_id (INTEGER)，2 q (VARCHAR，可空)。
WITH input AS (
    SELECT CAST(? AS INTEGER) AS user_id,
           NULLIF(BTRIM(CAST(? AS TEXT)), '') AS keyword
)
SELECT COUNT(*) AS total
FROM public.tag AS tag
CROSS JOIN input
WHERE tag.user_id = input.user_id
  AND (input.keyword IS NULL OR STRPOS(LOWER(tag.name), LOWER(input.keyword)) > 0);

-- 2c. 新建标签。参数 1 user_id (INTEGER)，2 name (VARCHAR)，3 color (VARCHAR，可空)。
-- 省略颜色时绑定 NULL，采用建表默认色。显式非法颜色由后端校验和数据库约束拒绝。
INSERT INTO public.tag (user_id, name, color)
VALUES (?, ?, COALESCE(CAST(? AS VARCHAR), '#64748B'))
RETURNING id, name, color;

-- 2d. 修改标签名称或颜色。参数 1 name (VARCHAR，可空)，2 color (VARCHAR，可空)，
-- 3 user_id (INTEGER)，4 tag_id (INTEGER)。绑定 NULL 表示省略该字段。
UPDATE public.tag
SET name = COALESCE(CAST(? AS VARCHAR), name),
    color = COALESCE(CAST(? AS VARCHAR), color)
WHERE user_id = ?
  AND id = ?
RETURNING id, name, color;

-- 2e. 删除标签前锁定本人标签。参数 1 user_id (INTEGER)，2 tag_id (INTEGER)。
-- 锁定成功后才能在同一事务执行 2f。零行表示标签不可用。
SELECT id
FROM public.tag
WHERE user_id = ?
  AND id = ?
FOR UPDATE;

-- 2f. 清除被锁标签的全部引用，包括软删除提示词，再删除标签。
-- 两条语句的参数均为 1 user_id (INTEGER)，2 tag_id (INTEGER)。
-- 任一步骤失败或最终 DELETE 无返回行时回滚。
DELETE FROM public.prompt_tag
WHERE tag_id IN (
    SELECT id
    FROM public.tag
    WHERE user_id = ?
      AND id = ?
);

DELETE FROM public.tag
WHERE user_id = ?
  AND id = ?
RETURNING id, TRUE AS deleted;

-- 3a. 绑定前按 ID 升序锁定全部选中的本人标签。
-- 参数 1 user_id (INTEGER)，2 tag_ids (VARCHAR，例 '6,7'，空集用 NULL)。
-- 后端先校验正整数并去重，最多 20 个。锁定行数必须与去重后数量一致，否则回滚。
-- 涉及分类时先执行 1e，再执行本查询，随后才可锁定或插入提示词。
SELECT id
FROM public.tag
WHERE user_id = ?
  AND id IN (
      SELECT CAST(item.tag_id AS INTEGER)
      FROM (SELECT UNNEST(STRING_TO_ARRAY(CAST(? AS TEXT), ',')) AS tag_id) AS item
  )
ORDER BY id
FOR UPDATE;

-- 3b. 全量替换前清空旧标签。参数 1 user_id (INTEGER)，2 prompt_id (INTEGER)。
-- 编辑时先执行 3a 并用 prompt_core.sql 的语句 4 锁住有效提示词，再执行 3b、3c。
-- tag_ids 省略时跳过替换，显式空数组只执行 3b。新建提示词无旧关联。
DELETE FROM public.prompt_tag
WHERE prompt_id IN (
    SELECT id
    FROM public.prompt
    WHERE user_id = ?
      AND id = ?
      AND deleted_at IS NULL
);

-- 3c. 写入新标签关系。参数 1 tag_ids (VARCHAR，已验证并去重)，
-- 2 user_id (INTEGER)，3 prompt_id (INTEGER)。仅非空集合执行。
-- 写入条数必须与已校验标签数一致，否则连同本次元数据或 V1 写入一起回滚。
INSERT INTO public.prompt_tag (prompt_id, tag_id)
SELECT prompt.id, tag.id
FROM (
    SELECT DISTINCT CAST(item.tag_id AS INTEGER) AS tag_id
    FROM (
        SELECT UNNEST(STRING_TO_ARRAY(CAST(? AS TEXT), ',')) AS tag_id
    ) AS item
) AS requested
JOIN public.tag AS tag
    ON requested.tag_id = tag.id
JOIN public.prompt AS prompt
    ON prompt.user_id = tag.user_id
WHERE prompt.user_id = ?
  AND prompt.id = ?
  AND prompt.deleted_at IS NULL;
