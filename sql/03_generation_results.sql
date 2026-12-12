CREATE TABLE public.generation_result (
    id SERIAL PRIMARY KEY,
    version_id INTEGER NOT NULL REFERENCES public.prompt_version(id) ON DELETE RESTRICT,
    model_id INTEGER NOT NULL REFERENCES public.ai_model(id) ON DELETE RESTRICT,
    title VARCHAR(100) NOT NULL CHECK (title ~ '[^[:space:]]'),
    input_text TEXT NOT NULL CHECK (char_length(input_text) <= 50000 AND input_text ~ '[^[:space:]]'),
    output_text TEXT CHECK (char_length(output_text) <= 100000),
    rating NUMERIC CHECK (rating BETWEEN 0 AND 5 AND rating * 2 = trunc(rating * 2)),
    remark VARCHAR(1000),
    generated_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    suggestion TEXT,
    CONSTRAINT ck_generation_result_information CHECK (
        rating IS NOT NULL OR COALESCE(output_text ~ '[^[:space:]]', FALSE)
        OR COALESCE(remark ~ '[^[:space:]]', FALSE)
    )
);

CREATE INDEX idx_generation_result_version_time ON public.generation_result (version_id, generated_at, id);
CREATE INDEX idx_generation_result_model ON public.generation_result (model_id);
