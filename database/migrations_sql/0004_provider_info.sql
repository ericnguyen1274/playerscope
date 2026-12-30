-- Facts and season figures reported by an external provider. Kept apart from scout-verified statistics.
CREATE TABLE player_provider_info (
    player_id uuid PRIMARY KEY REFERENCES players(id) ON DELETE CASCADE,
    club text,
    shirt_number int CHECK (shirt_number BETWEEN 0 AND 99),
    source text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE player_provider_stats (
    player_id uuid NOT NULL REFERENCES players(id) ON DELETE CASCADE,
    season int NOT NULL CHECK (season BETWEEN 2000 AND 2100),
    data jsonb NOT NULL,
    fetched_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (player_id, season)
);
