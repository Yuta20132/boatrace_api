from datetime import date, datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from boatrace_api.services.entry_history import attach_history


def test_history_filters_before_aggregating():
    engine = create_engine("sqlite://")
    with engine.begin() as db:
        db.connection.driver_connection.executescript("""
            CREATE TABLE races(id, race_date TEXT, stadium_number, race_number, meeting_id);
            CREATE TABLE source_fetches(id, available_at_utc TEXT);
            CREATE TABLE race_results(race_id, fetch_id, result_status, technique_label);
            CREATE TABLE entry_results(race_id, fetch_id, racer_number, entry_number,
                                       actual_course, actual_st, place_code, place_label);
            CREATE TABLE entry_previews(race_id, entry_number, fetch_id, exhibition_st,
                                       exhibition_course, exhibition_time_sec);
            CREATE TABLE race_weather(race_id,fetch_id,phase,relative_wind_direction,wind_speed_mps,wave_height_cm);
            INSERT INTO race_weather VALUES (1,2,'preview','向かい風',3,0),(1,3,'preview','横風',7,7),
                (2,1,'preview','追い風',0,6),(2,2,'result','横風',7,7);
            CREATE TABLE race_programs(race_id, fetch_id, grade_number, subtitle, closed_at_utc);
            INSERT INTO source_fetches VALUES (1,'2026-12-25'), (2,'2026-12-26'),
                (3,'2026-12-28'), (4,NULL);
            INSERT INTO races VALUES (1,'2026-12-25',24,2,20), (2,'2026-12-27',24,1,20),
                (3,'2026-12-27',24,3,20), (4,'2026-12-27',24,4,20),
                (5,'2026-01-01',24,1,1), (6,'2026-12-15',12,1,19),
                (7,'2026-12-26',24,2,20), (8,'2026-12-26',24,4,20);
            INSERT INTO race_results VALUES (1,1,'finished','逃げ'), (1,2,'finished','捲り'),
                (1,3,'finished','差し'), (1,4,'finished','差し'), (2,2,NULL,'逃げ'),
                (3,1,NULL,'差し'), (4,1,NULL,'差し'), (5,1,NULL,'差し'), (6,1,NULL,NULL),
                (7,1,'finished','逃げ'), (7,2,'void',NULL), (8,1,'finished','逃げ');
            INSERT INTO entry_results VALUES (1,1,4001,3,2,0.1,2,NULL),
                (1,2,4001,3,2,0.1,1,NULL), (1,3,4001,3,2,0.1,3,NULL),
                (1,4,4001,3,2,0.1,3,NULL), (2,2,4001,3,2,0,2,NULL),
                (3,1,4001,3,3,0,1,NULL), (4,1,4001,3,3,0,1,NULL),
                (5,1,4001,3,3,0,1,NULL), (6,1,4001,1,1,0,1,NULL),
                (7,1,4001,3,1,0,1,NULL), (8,1,4001,2,2,-0.01,NULL,'F');
            INSERT INTO entry_results VALUES (2,2,4003,1,1,0,1,NULL),
                (1,2,4003,1,1,0.12,3,NULL);
            INSERT INTO entry_previews VALUES (1,3,1,0.08,3,6.7),
                (1,3,2,NULL,NULL,NULL),(1,3,3,0.42,2,6.8);
            INSERT INTO race_programs(race_id,fetch_id,grade_number,subtitle) VALUES (6,1,1,'優勝戦'),(6,3,5,'予選');
        """)
    entries = [{"racer_number": 4001}, {"racer_number": 4002}, {"racer_number": 4003}]
    with Session(engine) as session:
        attach_history(session, entries, day=date(2026, 12, 27), stadium=24, number=3,
                       meeting_id=20, cutoff=datetime(2026, 12, 27, 5))
    first, third = entries[0]["frame_stats"]
    assert first.points == 13 and first.wins == {"不明": 1}
    assert third.starts == 2 and third.points == 18 and third.entry_number == 3
    assert third.wins == {"まくり": 1} and third.top_two == third.top_three == 2
    starts = entries[0]["meeting_starts"]
    assert [s.finish for s in starts] == ["1", "F", "2"]
    assert starts[0].course == 2 and starts[-1].st == 0
    assert entries[1]["frame_stats"] == entries[1]["meeting_starts"] == []
    assert entries[2]["course_stats"].swept == 1
    assert entries[2]["course_stats"].inside == 2
    assert entries[0]["course_stats"].second == 2
    assert entries[0]["course_stats"].allowed == 1
    assert entries[2]["course_stats"].escapes == 1
    assert entries[0]["recent_starts"][1].exhibition_st == 0.08
    assert entries[0]["recent_starts"][1].st_rank == 1
    assert entries[2]["recent_starts"][0].st_rank == 1
    records = entries[0]["water_records"]
    assert records["向かい風"].wins == records["wave_low"].wins == records["wind_mid"].wins == 1
    assert records["追い風"].seconds == records["wave_high"].seconds == 1
    assert "横風" not in records
