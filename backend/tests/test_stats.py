from app.domain.stats import derive, validate


def test_derived_basketball_percentages():
    values, errors = validate("basketball", {"points": "25", "fg_made": 9, "fg_attempted": 18, "three_made": 3,
                                             "three_attempted": 8, "ft_made": 4, "ft_attempted": 5})
    assert not errors
    assert derive("basketball", values) == {"FG%": 50.0, "3P%": 37.5, "FT%": 80.0, "eFG%": 58.3, "TS%": 61.9}


def test_missing_data_is_not_invented():
    assert derive("basketball", {"points": 10}) == {}
    assert validate("football", {"goals": ""}) == ({}, {})


def test_invalid_values():
    _, errors = validate("football", {"goals": -1, "assists": 1.5, "xg": "nan", "minutes": True, "points": 3})
    assert set(errors) == {"goals", "assists", "xg", "minutes", "points"}
    _, errors = validate("basketball", {"offensive_rebounds": 2, "defensive_rebounds": 3, "rebounds": 9})
    assert "rebounds" in errors
