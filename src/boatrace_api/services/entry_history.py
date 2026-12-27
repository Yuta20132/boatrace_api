from datetime import date, datetime, timedelta
from typing import Any
from unicodedata import normalize

from sqlalchemy.orm import Session

from boatrace_api.repositories.entry_history import published_history
from boatrace_api.schemas.race import CourseStats, FrameStats, MeetingStart, RecentStart, WaterRecord


def _points(place: int, grade: int | None, subtitle: str | None) -> int:
    bonus = {1: 2, 2: 1, 3: 1, 6: 1}.get(grade, 0)
    title = "".join((subtitle or "").split())
    if "優勝戦" in title and "準優" not in title:
        bonus += 1 if place <= 3 else 2
    return (10, 8, 6, 4, 2, 1)[place - 1] + bonus


def _technique(label: str | None) -> str:
    label = "".join(normalize("NFKC", label or "").split()).replace("捲", "まく")
    return {"まくり差": "まくり差し", "ぬき": "抜き", "めぐまれ": "恵まれ"}.get(label, label or "不明")


def _conditions(row):
    direction = row["relative_wind_direction"]
    if direction in {"向かい風", "追い風", "横風", "無風"}:
        yield direction
    speed = row["wind_speed_mps"]
    if speed is not None and speed >= 0:
        yield "wind_low" if speed < 3 else "wind_mid" if speed < 6 else "wind_high"
    wave = row["wave_height_cm"]
    if wave is not None and wave >= 0:
        yield "wave_low" if wave < 3 else "wave_mid" if wave < 6 else "wave_high"
    if row["closed_at_utc"] is not None:
        local = row["closed_at_utc"] + timedelta(hours=9)
        yield "night" if local.hour >= 18 else "day"


def attach_history(db: Session, entries: list[dict[str, Any]], *, day: date,
                   stadium: int, number: int, meeting_id: int | None, cutoff: datetime) -> None:
    racers = {int(e["racer_number"]): e for e in entries if e["racer_number"] is not None}
    if not racers:
        return
    frames: dict[int, dict[int, FrameStats]] = {r: {} for r in racers}
    for entry in racers.values():
        entry["water_records"] = {}
        entry["course_stats"] = CourseStats()
        entry["recent_starts"] = []
        entry["meeting_starts"] = [] if meeting_id is not None else None

    for row in published_history(db, racers=list(racers), day=day, stadium=stadium,
                                 number=number, cutoff=cutoff):
        racer = row["racer_number"]
        lane = row["entry_number"]
        place = row["place_code"]
        ranked = place in range(1, 7)
        entry = racers[racer]
        start = MeetingStart(
            race_date=row["race_date"], race_number=row["race_number"], entry_number=lane,
            finish=str(place) if ranked else row["place_label"] or "—",
            course=row["actual_course"], st=row["actual_st"],
        )
        if meeting_id is not None and row["meeting_id"] == meeting_id:
            entry["meeting_starts"].append(start)
        if not ranked:
            continue
        for condition in _conditions(row):
            record = entry["water_records"].setdefault(condition, WaterRecord())
            record.starts += 1
            record.wins += int(place == 1)
            record.seconds += int(place == 2)
            record.thirds += int(place == 3)
        entry["recent_starts"].append(RecentStart(
            **start.model_dump(), exhibition_st=row["exhibition_st"],
            st_rank=row["st_rank"] if start.st is not None and start.st >= 0 else None,
        ))
        method = _technique(row["technique_label"])
        winner = row["winner_course"]
        course = entry["course_stats"]
        if winner in range(1, 7) and method in {"逃げ", "差し", "まくり", "まくり差し", "抜き", "恵まれ"}:
            escaped = winner == 1 and method == "逃げ"
            if start.course == 1:
                course.inside += 1
                course.escapes += int(escaped)
                course.passed += int(winner != 1 and method == "差し")
                course.swept += int(winner != 1 and method == "まくり")
                course.swept_passed += int(winner != 1 and method == "まくり差し")
            elif start.course == 2:
                course.second += 1
                course.allowed += int(escaped)
        if lane not in frames[racer]:
            frames[racer][lane] = FrameStats(entry_number=lane)
        stats = frames[racer][lane]
        stats.starts += 1
        stats.points += _points(place, row["grade_number"], row["subtitle"])
        stats.top_two += int(place <= 2)
        stats.top_three += int(place <= 3)
        if place == 1:
            key = _technique(row["technique_label"])
            stats.wins[key] = stats.wins.get(key, 0) + 1
    for racer, entry in racers.items():
        entry["recent_starts"] = entry["recent_starts"][:-31:-1]
        entry["frame_stats"] = [frames[racer][lane] for lane in sorted(frames[racer])]
