CREATE TABLE public.category (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES public.app_user(id) ON DELETE RESTRICT,
    name VARCHAR(40) NOT NULL,
    CONSTRAINT uq_category_owner_name UNIQUE (user_id, name),
    CONSTRAINT ck_category_name CHECK (name ~ '[^[:space:]]' AND name = btrim(name))
);

CREATE TABLE public.tag (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES public.app_user(id) ON DELETE RESTRICT,
    name VARCHAR(30) NOT NULL,
    color VARCHAR(7) NOT NULL DEFAULT '#64748B',
    CONSTRAINT uq_tag_owner_name UNIQUE (user_id, name),
    CONSTRAINT ck_tag_name CHECK (name ~ '[^[:space:]]' AND name = btrim(name)),
    CONSTRAINT ck_tag_color CHECK (color IN (
        '#64748B', '#2563EB', '#0891B2', '#059669', '#D97706', '#DC2626', '#7C3AED', '#DB2777'
    ))
);

CREATE TABLE public.prompt (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES public.app_user(id) ON DELETE RESTRICT,
    category_id INTEGER REFERENCES public.category(id) ON DELETE RESTRICT,
    title VARCHAR(100) NOT NULL,
    description VARCHAR(2000),
    favorited_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT ck_prompt_title CHECK (title ~ '[^[:space:]]')
);

CREATE TABLE public.prompt_version (
    id SERIAL PRIMARY KEY,
    prompt_id INTEGER NOT NULL REFERENCES public.prompt(id) ON DELETE RESTRICT,
    version_no INTEGER NOT NULL,
    content TEXT NOT NULL,
    change_note VARCHAR(500),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_prompt_version_no UNIQUE (prompt_id, version_no),
    CONSTRAINT ck_prompt_version_positive CHECK (version_no > 0),
    CONSTRAINT ck_prompt_version_content CHECK (
        char_length(content) <= 50000 AND content ~ '[^[:space:]]'
    )
);

CREATE TABLE public.prompt_tag (
    prompt_id INTEGER NOT NULL REFERENCES public.prompt(id) ON DELETE RESTRICT,
    tag_id INTEGER NOT NULL REFERENCES public.tag(id) ON DELETE RESTRICT,
    PRIMARY KEY (prompt_id, tag_id)
);

CREATE INDEX idx_prompt_owner_active_updated
    ON public.prompt (user_id, updated_at, id) WHERE deleted_at IS NULL;
CREATE INDEX idx_prompt_category ON public.prompt (category_id);
CREATE INDEX idx_prompt_tag_tag ON public.prompt_tag (tag_id);
