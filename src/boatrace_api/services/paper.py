import json
from datetime import date, datetime

from sqlalchemy.orm import Session

from boatrace_api.repositories.paper import decisions
from boatrace_api.repositories.races import get_race
from boatrace_api.schemas.paper import (
    Decision,
    PaperEntry,
    PaperPrediction,
    Strategy,
    Totals,
)
from boatrace_api.services.predictions import (
    get_prediction_analysis,
    get_prediction_detail,
)


def _decode(row):
    decision = Decision.model_validate_json(row["decision"])
    stakes = json.loads(row["stakes_yen"])
    expected = {s: 100 for s, a in decision.decisions.items() if a == "buy"}
    if stakes != expected or (stakes and decision.ticket is None):
        raise ValueError("inconsistent paper stakes")
    return decision, stakes


def compare(
    db: Session, race_id: str, at: datetime, limit: int, *, include_running: bool
):
    if not race_id.isdigit() or get_race(db, int(race_id)) is None:
        return None
    result = []
    seen = set()
    for row in decisions(db, at, race_id=int(race_id)):
        family = row["family"]
        if family in seen:
            continue
        seen.add(family)
        pid = row["prediction_id"]
        detail = get_prediction_detail(db, prediction_id=pid, as_of=at, limit=limit)
        if detail is None:
            continue
        analysis = get_prediction_analysis(
            db, prediction_id=pid, as_of=at, include_running=include_running
        )
        if analysis is None:
            continue
        decision, stakes = _decode(row)
        result.append(
            PaperPrediction(
                family=family,
                prediction=detail[0],
                decision=decision,
                stakes_yen=stakes,
                analysis=analysis[0],
            )
        )
    return result


def history(
    db: Session, start: date, end: date, at: datetime, strategy: Strategy | None
):
    entries = []
    totals = {
        s: Totals(strategy=s)
        for s in ("4-B", "at_least_two", "all_three")
        if not strategy or s == strategy
    }
    for row in decisions(db, at, start=start, end=end):
        decision, stakes = _decode(row)
        for key, action in decision.decisions.items():
            if key not in totals:
                continue
            t = totals[key]
            stake = stakes.get(key, 0)
            entry = PaperEntry(
                race_id=str(row["race_id"]),
                race_date=row["race_date"],
                race_number=row["race_number"],
                stadium_number=row["stadium_number"],
                prediction_id=row["prediction_id"],
                family=row["family"],
                strategy=key,
                published_at_utc=row["published_at_utc"],
                action=action,
                ticket=decision.ticket,
                stake_yen=stake,
            )
            entries.append(entry)
            if not stake:
                t.skipped += 1
                continue
            t.bets += 1
            t.stake_yen += stake
            if row.get("settled_at_utc") is None:
                t.pending += 1
                continue
            returned = row["returned_per_bet_yen"]
            entry.settled_at_utc = row["settled_at_utc"]
            entry.returned_yen = returned
            entry.net_yen = returned - stake
            entry.outcome = row["outcome"]
            t.hits += int(entry.outcome == "hit")
            t.refunds += int(entry.outcome == "refund")
            t.returned_yen += returned
            t.settled_stake_yen += stake
            t.net_yen += entry.net_yen
    for t in totals.values():
        if t.settled_stake_yen:
            t.roi_pct = round(100 * t.returned_yen / t.settled_stake_yen, 2)
    return entries, list(totals.values())
