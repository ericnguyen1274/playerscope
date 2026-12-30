-- Remembers where an imported player came from, so the same person is not imported twice.
CREATE TABLE player_external_ids (
    provider text NOT NULL,
    external_id text NOT NULL,
    player_id uuid NOT NULL REFERENCES players(id) ON DELETE CASCADE,
    imported_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (provider, external_id)
);
