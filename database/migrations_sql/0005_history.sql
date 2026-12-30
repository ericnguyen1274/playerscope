CREATE TABLE league_results (
    league text NOT NULL,
    season text NOT NULL,
    data jsonb NOT NULL,
    fetched_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (league, season)
);

CREATE TABLE player_provider_career (
    player_id uuid PRIMARY KEY REFERENCES players(id) ON DELETE CASCADE,
    data jsonb NOT NULL,
    fetched_at timestamptz NOT NULL DEFAULT now()
);
