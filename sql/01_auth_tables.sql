CREATE TABLE public.app_user (
    id SERIAL PRIMARY KEY,
    username VARCHAR(30) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_app_user_username UNIQUE (username),
    CONSTRAINT ck_app_user_username CHECK (username ~ '^[a-z0-9_]{3,30}$'),
    CONSTRAINT ck_app_user_password_hash CHECK (password_hash ~ '[^[:space:]]')
);

CREATE TABLE public.ai_model (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES public.app_user(id) ON DELETE RESTRICT,
    name VARCHAR(100) NOT NULL,
    provider VARCHAR(100) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    remark VARCHAR(1000),
    CONSTRAINT uq_ai_model_owner_provider_name UNIQUE (user_id, provider, name),
    CONSTRAINT ck_ai_model_name CHECK (name ~ '[^[:space:]]' AND name = btrim(name)),
    CONSTRAINT ck_ai_model_provider CHECK (provider ~ '[^[:space:]]' AND provider = btrim(provider))
);
