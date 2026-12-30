"""Constraint tests against a real PostgreSQL. Uses psql, so no Python driver is needed.

Set TEST_DATABASE_URL (postgresql://...) to an EMPTY throwaway database that has the schema loaded.
Every test runs in a transaction that is rolled back.
"""
import os
import subprocess

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")

# Synthetic rows that exist only inside each rolled-back test transaction.
SEED = """
INSERT INTO users(id,email,password_hash,full_name) VALUES ('00000000-0000-0000-0000-000000000001','a@test.invalid','h','Test');
INSERT INTO scouts(id,user_id) VALUES ('00000000-0000-0000-0000-000000000002','00000000-0000-0000-0000-000000000001');
INSERT INTO competitions(id,sport,name) VALUES ('00000000-0000-0000-0000-000000000003','football','Test Cup');
INSERT INTO seasons(id,label,starts_on,ends_on) VALUES ('00000000-0000-0000-0000-000000000004','test','2026-01-01','2026-12-31');
INSERT INTO teams(id,sport,name) VALUES ('00000000-0000-0000-0000-000000000005','football','A'),('00000000-0000-0000-0000-000000000006','football','B');
INSERT INTO players(id,sport,full_name) VALUES ('00000000-0000-0000-0000-000000000007','football','P'),('00000000-0000-0000-0000-000000000008','basketball','Q');
INSERT INTO matches(id,sport,competition_id,season_id,home_team_id,away_team_id,kickoff_at) VALUES
 ('00000000-0000-0000-0000-000000000009','football','00000000-0000-0000-0000-000000000003','00000000-0000-0000-0000-000000000004','00000000-0000-0000-0000-000000000005','00000000-0000-0000-0000-000000000006',now());
"""


def submission(player="7", sport="football"):
    return f"""INSERT INTO scout_submissions(scout_id,sport,player_id,match_id,season_id) VALUES
    ('00000000-0000-0000-0000-000000000002','{sport}','00000000-0000-0000-0000-00000000000{player}',
     '00000000-0000-0000-0000-000000000009','00000000-0000-0000-0000-000000000004');"""


def stat(status, value=1):
    return f"""INSERT INTO player_statistics(player_id,match_id,metric,value,origin,status) VALUES
    ('00000000-0000-0000-0000-000000000007','00000000-0000-0000-0000-000000000009','goals',{value},'manual','{status}');"""


def run(sql):
    return subprocess.run(["psql", URL, "-v", "ON_ERROR_STOP=1", "-qtA"], input=f"BEGIN;{SEED}{sql}ROLLBACK;",
                          capture_output=True, text=True)


def rejected(sql, fragment):
    result = run(sql)
    assert result.returncode != 0 and fragment in result.stderr, result.stderr


def test_valid_submission_and_default_status():
    result = run(submission() + "SELECT status FROM scout_submissions;")
    assert result.returncode == 0 and result.stdout.strip() == "draft", result.stderr


def test_duplicate_submission_blocked():
    rejected(submission() + submission(), "uq_submission_active")


def test_resubmit_allowed_after_rejection():
    sql = submission() + "UPDATE scout_submissions SET status='rejected', submitted_at=now();" + submission()
    assert run(sql).returncode == 0


def test_cross_sport_submission_blocked():
    rejected(submission(player="8"), "violates foreign key")
    rejected(submission(player="8", sport="basketball"), "violates foreign key")


def test_only_one_current_verified_value():
    rejected(stat("verified") + stat("verified", 2), "uq_stat_verified_current")


def test_unverified_values_coexist_with_verified():
    assert run(stat("verified") + stat("unverified", 2)).returncode == 0


def test_rejection_needs_comment():
    sql = submission() + """INSERT INTO scout_reviews(submission_id,reviewer_id,decision,comment)
    SELECT id,'00000000-0000-0000-0000-000000000001','rejected','  ' FROM scout_submissions;"""
    rejected(sql, "check constraint")


def test_audit_log_is_append_only():
    sql = "INSERT INTO audit_logs(action,entity_type,entity_id) VALUES ('a','b','c'); DELETE FROM audit_logs;"
    rejected(sql, "append-only")
