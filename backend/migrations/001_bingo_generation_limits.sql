CREATE TABLE IF NOT EXISTS public.bingo_generation_settings (
    guild_id TEXT NOT NULL,
    collection_id UUID NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    max_generations INTEGER NOT NULL DEFAULT 3
        CHECK (max_generations BETWEEN 1 AND 100),
    reset_hours INTEGER NOT NULL DEFAULT 6
        CHECK (reset_hours BETWEEN 1 AND 720),
    reset_mode TEXT NOT NULL DEFAULT 'rolling'
        CHECK (reset_mode IN ('rolling', 'fixed')),
    first_card_free BOOLEAN NOT NULL DEFAULT TRUE,
    show_remaining BOOLEAN NOT NULL DEFAULT TRUE,
    show_reset_time BOOLEAN NOT NULL DEFAULT TRUE,
    enabled_since TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (guild_id, collection_id)
);

ALTER TABLE public.bingo_generation_settings
ENABLE ROW LEVEL SECURITY;

CREATE TABLE IF NOT EXISTS public.bingo_generation_events (
    guild_id TEXT NOT NULL,
    collection_id UUID NOT NULL,
    user_id TEXT NOT NULL,
    card_id UUID NOT NULL,
    generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (guild_id, collection_id, user_id, card_id)
);

CREATE INDEX IF NOT EXISTS bingo_generation_events_lookup_idx
ON public.bingo_generation_events (
    guild_id,
    collection_id,
    user_id,
    generated_at DESC
);

ALTER TABLE public.bingo_generation_events
ENABLE ROW LEVEL SECURITY;
