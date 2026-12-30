-- PlayerScope v2 initial schema (PostgreSQL 16). Frozen once released: add new migrations instead of editing.

CREATE TABLE users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text NOT NULL,
    password_hash text NOT NULL,
    full_name text NOT NULL,
    role text NOT NULL DEFAULT 'scout' CHECK (role IN ('admin','reviewer','scout','analyst')),
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_users_email ON users (lower(email));

CREATE TABLE scouts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL UNIQUE REFERENCES users(id),
    organization text,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE competitions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    sport text NOT NULL CHECK (sport IN ('football','basketball')),
    name text NOT NULL,
    country text,
    UNIQUE NULLS NOT DISTINCT (sport, name, country)
);

CREATE TABLE seasons (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    label text NOT NULL UNIQUE,
    starts_on date NOT NULL,
    ends_on date NOT NULL,
    CHECK (ends_on > starts_on)
);

CREATE TABLE teams (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    sport text NOT NULL CHECK (sport IN ('football','basketball')),
    name text NOT NULL,
    country text,
    UNIQUE (id, sport),
    UNIQUE NULLS NOT DISTINCT (sport, name, country)
);

CREATE TABLE players (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    sport text NOT NULL CHECK (sport IN ('football','basketball')),
    full_name text NOT NULL,
    date_of_birth date,
    nationality text,
    height_cm numeric(5,1) CHECK (height_cm BETWEEN 100 AND 260),
    weight_kg numeric(5,1) CHECK (weight_kg BETWEEN 30 AND 200),
    photo_media_id uuid,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, sport)
);
CREATE INDEX ix_players_sport_name ON players (sport, full_name);

CREATE TABLE football_player_profiles (
    player_id uuid PRIMARY KEY,
    sport text NOT NULL DEFAULT 'football' CHECK (sport = 'football'),
    position text,
    preferred_foot text CHECK (preferred_foot IN ('left','right','both')),
    FOREIGN KEY (player_id, sport) REFERENCES players(id, sport) ON DELETE CASCADE
);

CREATE TABLE basketball_player_profiles (
    player_id uuid PRIMARY KEY,
    sport text NOT NULL DEFAULT 'basketball' CHECK (sport = 'basketball'),
    position text,
    FOREIGN KEY (player_id, sport) REFERENCES players(id, sport) ON DELETE CASCADE
);

-- Club and shirt number change between seasons, so they live here and not on players.
CREATE TABLE roster_entries (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    sport text NOT NULL,
    player_id uuid NOT NULL,
    team_id uuid NOT NULL,
    season_id uuid NOT NULL REFERENCES seasons(id),
    shirt_number smallint CHECK (shirt_number BETWEEN 0 AND 99),
    FOREIGN KEY (player_id, sport) REFERENCES players(id, sport),
    FOREIGN KEY (team_id, sport) REFERENCES teams(id, sport),
    UNIQUE (player_id, team_id, season_id)
);

CREATE TABLE matches (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    sport text NOT NULL CHECK (sport IN ('football','basketball')),
    competition_id uuid NOT NULL REFERENCES competitions(id),
    season_id uuid NOT NULL REFERENCES seasons(id),
    home_team_id uuid NOT NULL,
    away_team_id uuid NOT NULL,
    kickoff_at timestamptz NOT NULL,
    FOREIGN KEY (home_team_id, sport) REFERENCES teams(id, sport),
    FOREIGN KEY (away_team_id, sport) REFERENCES teams(id, sport),
    CHECK (home_team_id <> away_team_id),
    UNIQUE (id, sport, season_id),
    UNIQUE (sport, home_team_id, away_team_id, kickoff_at)
);

CREATE TABLE scout_submissions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    scout_id uuid NOT NULL REFERENCES scouts(id),
    sport text NOT NULL,
    player_id uuid NOT NULL,
    match_id uuid NOT NULL,
    season_id uuid NOT NULL,
    status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft','submitted','processing','pending_review','approved','rejected')),
    notes text,
    submitted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (player_id, sport) REFERENCES players(id, sport),
    FOREIGN KEY (match_id, sport, season_id) REFERENCES matches(id, sport, season_id),
    CHECK (status = 'draft' OR submitted_at IS NOT NULL)
);
-- Blocks accidental duplicates; a rejected submission can be replaced.
CREATE UNIQUE INDEX uq_submission_active ON scout_submissions (scout_id, player_id, match_id)
    WHERE status <> 'rejected';
CREATE INDEX ix_submissions_status ON scout_submissions (status, submitted_at);

CREATE TABLE scout_statistics (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id uuid NOT NULL REFERENCES scout_submissions(id) ON DELETE CASCADE,
    metric text NOT NULL,
    value numeric NOT NULL,
    origin text NOT NULL CHECK (origin IN ('manual','file_import','computer_vision','manual_correction')),
    UNIQUE (submission_id, metric, origin)
);

-- One row per value, so every statistic carries its own origin and verification status.
CREATE TABLE player_statistics (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    player_id uuid NOT NULL REFERENCES players(id),
    match_id uuid NOT NULL REFERENCES matches(id),
    metric text NOT NULL,
    value numeric NOT NULL,
    origin text NOT NULL
        CHECK (origin IN ('provider','manual','file_import','computer_vision','manual_correction')),
    provider text,
    status text NOT NULL DEFAULT 'unverified' CHECK (status IN ('unverified','verified','rejected')),
    is_estimate boolean NOT NULL DEFAULT false,
    is_demo boolean NOT NULL DEFAULT false,
    submission_id uuid REFERENCES scout_submissions(id),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    superseded_at timestamptz,
    CHECK (origin <> 'provider' OR provider IS NOT NULL)
);
-- Only one current verified value per player, match and metric. Corrections supersede; nothing is overwritten.
CREATE UNIQUE INDEX uq_stat_verified_current ON player_statistics (player_id, match_id, metric)
    WHERE status = 'verified' AND superseded_at IS NULL;
CREATE INDEX ix_stats_player_metric ON player_statistics (player_id, metric);

-- Individual shots, passes and so on: needed for shot and passing maps.
CREATE TABLE match_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    player_id uuid NOT NULL REFERENCES players(id),
    match_id uuid NOT NULL REFERENCES matches(id),
    submission_id uuid REFERENCES scout_submissions(id),
    event_type text NOT NULL,
    outcome text,
    body_part text,
    x numeric CHECK (x BETWEEN 0 AND 1),
    y numeric CHECK (y BETWEEN 0 AND 1),
    end_x numeric CHECK (end_x BETWEEN 0 AND 1),
    end_y numeric CHECK (end_y BETWEEN 0 AND 1),
    match_second integer CHECK (match_second >= 0),
    origin text NOT NULL
        CHECK (origin IN ('provider','manual','file_import','computer_vision','manual_correction')),
    status text NOT NULL DEFAULT 'unverified' CHECK (status IN ('unverified','verified','rejected'))
);
CREATE INDEX ix_events_player ON match_events (player_id, match_id, event_type);

CREATE TABLE media_assets (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    uploaded_by uuid NOT NULL REFERENCES users(id),
    kind text NOT NULL CHECK (kind IN ('player_photo','match_image','video','document')),
    storage_key text NOT NULL UNIQUE,
    original_name text NOT NULL,
    content_type text NOT NULL,
    size_bytes bigint NOT NULL CHECK (size_bytes > 0),
    player_id uuid REFERENCES players(id),
    match_id uuid REFERENCES matches(id),
    submission_id uuid REFERENCES scout_submissions(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE players ADD FOREIGN KEY (photo_media_id) REFERENCES media_assets(id) ON DELETE SET NULL;

CREATE TABLE analysis_jobs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    media_id uuid NOT NULL REFERENCES media_assets(id),
    requested_by uuid NOT NULL REFERENCES users(id),
    status text NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued','processing','completed','failed','pending_review','approved')),
    model_name text,
    parameters jsonb NOT NULL DEFAULT '{}',
    error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz
);

CREATE TABLE detection_results (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id uuid NOT NULL REFERENCES analysis_jobs(id) ON DELETE CASCADE,
    frame_index integer NOT NULL CHECK (frame_index >= 0),
    object_class text NOT NULL,
    confidence real NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    bbox jsonb NOT NULL,
    track_id integer
);
CREATE INDEX ix_detection_job_frame ON detection_results (job_id, frame_index);

-- A tracking ID is not a player identity: player_id stays NULL until a person maps it.
CREATE TABLE player_tracking (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id uuid NOT NULL REFERENCES analysis_jobs(id) ON DELETE CASCADE,
    track_id integer NOT NULL,
    player_id uuid REFERENCES players(id),
    mapped_by uuid REFERENCES users(id),
    trajectory jsonb NOT NULL DEFAULT '[]',
    calibrated boolean NOT NULL DEFAULT false,
    CHECK (player_id IS NULL OR mapped_by IS NOT NULL),
    UNIQUE (job_id, track_id)
);

CREATE TABLE scout_reviews (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id uuid NOT NULL REFERENCES scout_submissions(id),
    reviewer_id uuid NOT NULL REFERENCES users(id),
    decision text NOT NULL CHECK (decision IN ('approved','rejected')),
    comment text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (decision <> 'rejected' OR length(btrim(coalesce(comment, ''))) > 0)
);

CREATE TABLE ai_player_reports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    player_id uuid NOT NULL REFERENCES players(id),
    season_id uuid REFERENCES seasons(id),
    requested_by uuid NOT NULL REFERENCES users(id),
    model_name text NOT NULL,
    content jsonb NOT NULL,
    evidence jsonb NOT NULL,
    limitations text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE audit_logs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id uuid REFERENCES users(id),
    action text NOT NULL,
    entity_type text NOT NULL,
    entity_id text NOT NULL,
    changes jsonb NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_audit_entity ON audit_logs (entity_type, entity_id);

CREATE FUNCTION forbid_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only';
END $$;
CREATE TRIGGER audit_logs_append_only BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION forbid_audit_change();

CREATE FUNCTION touch_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END $$;
CREATE TRIGGER users_touch BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
CREATE TRIGGER players_touch BEFORE UPDATE ON players FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
CREATE TRIGGER submissions_touch BEFORE UPDATE ON scout_submissions FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
