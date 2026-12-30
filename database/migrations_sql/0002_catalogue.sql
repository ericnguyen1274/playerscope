-- League membership per season, and how each league names its seasons.
ALTER TABLE competitions ADD COLUMN tier smallint, ADD COLUMN calendar text NOT NULL DEFAULT 'split'
    CHECK (calendar IN ('split','year'));
CREATE TABLE team_competitions (
    team_id uuid NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    competition_id uuid NOT NULL REFERENCES competitions(id) ON DELETE CASCADE,
    season_id uuid NOT NULL REFERENCES seasons(id),
    PRIMARY KEY (competition_id, season_id, team_id)
);
