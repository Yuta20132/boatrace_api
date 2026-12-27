"""Read all six racers' earlier results in one query, using published versions only."""

from datetime import date, datetime, timedelta

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

_HISTORY = text("""
SELECT er.racer_number, er.entry_number, er.place_code, er.place_label,
       er.actual_st, er.actual_course, rr.technique_label, pv.exhibition_st,
       (SELECT MAX(w.actual_course) FROM entry_results w WHERE w.race_id=er.race_id
          AND w.fetch_id=er.fetch_id AND w.place_code=1 HAVING COUNT(*)=1) AS winner_course,
       (SELECT 1 + SUM(CASE WHEN peer.actual_st < er.actual_st THEN 1 ELSE 0 END)
          FROM entry_results peer WHERE peer.race_id=er.race_id AND peer.fetch_id=er.fetch_id
          AND peer.actual_st>=0 HAVING COUNT(*)>=2) AS st_rank,
       w.relative_wind_direction, w.wind_speed_mps, w.wave_height_cm, rp.closed_at_utc,
       r.race_date, r.race_number, r.meeting_id, rp.grade_number, rp.subtitle
FROM entry_results er
JOIN races r ON r.id = er.race_id
JOIN race_results rr ON rr.race_id = er.race_id AND rr.fetch_id = er.fetch_id
LEFT JOIN race_weather w ON w.race_id=r.id AND w.phase='preview' AND w.fetch_id=(
    SELECT x.fetch_id FROM race_weather x JOIN source_fetches f ON f.id=x.fetch_id
    WHERE x.race_id=r.id AND x.phase='preview' AND f.available_at_utc<=:cutoff
    ORDER BY f.available_at_utc DESC, x.fetch_id DESC LIMIT 1
)
LEFT JOIN entry_previews pv ON pv.race_id=r.id AND pv.entry_number=er.entry_number
  AND pv.fetch_id=(
    SELECT x.fetch_id FROM entry_previews x JOIN source_fetches f ON f.id=x.fetch_id
    WHERE x.race_id=r.id AND x.entry_number=er.entry_number AND f.available_at_utc<=:cutoff
    ORDER BY CASE WHEN x.exhibition_course BETWEEN 1 AND 6
                  AND x.exhibition_time_sec > 0 AND x.exhibition_st IS NOT NULL
                  THEN 1 ELSE 0 END DESC, f.available_at_utc DESC, x.fetch_id DESC LIMIT 1
)
LEFT JOIN race_programs rp ON rp.race_id = r.id AND rp.fetch_id = (
    SELECT p.fetch_id FROM race_programs p JOIN source_fetches f ON f.id = p.fetch_id
    WHERE p.race_id = r.id AND f.available_at_utc <= :cutoff
    ORDER BY f.available_at_utc DESC, p.fetch_id DESC LIMIT 1
)
WHERE er.racer_number IN :racers AND r.race_date >= :start_day
  AND (r.race_date < :day OR (r.race_date = :day AND r.stadium_number = :stadium
       AND r.race_number < :number))
  AND rr.fetch_id = (
    SELECT v.fetch_id FROM race_results v JOIN source_fetches f ON f.id = v.fetch_id
    WHERE v.race_id = r.id AND f.available_at_utc <= :cutoff
    ORDER BY f.available_at_utc DESC, v.fetch_id DESC LIMIT 1
  )
  AND (rr.result_status IS NULL OR LOWER(TRIM(rr.result_status)) IN
       ('finished', 'confirmed', '確定', '成立', '正常', ''))
ORDER BY r.race_date, r.race_number, r.id
""").bindparams(bindparam("racers", expanding=True))


def published_history(db: Session, *, racers: list[int], day: date, stadium: int,
                      number: int, cutoff: datetime):
    return db.execute(_HISTORY, dict(
        racers=racers, start_day=day - timedelta(days=179), day=day,
        stadium=stadium, number=number, cutoff=cutoff,
    )).mappings()
