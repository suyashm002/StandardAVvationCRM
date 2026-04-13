"""Pilot currency tracking per FAR 61.57 / KCAA equivalents."""

from datetime import date, timedelta
from dateutil.relativedelta import relativedelta

from models import FlightLog


def student_currency(student_id, on_date=None):
    """Compute pilot currency status for a student.

    Returns dict with:
      day_currency, night_currency, instrument_currency,
      flight_review, medical
    Each entry has: valid (bool), detail (str), expiry/deadline
    """
    if on_date is None:
        on_date = date.today()

    # ── Day passenger currency: 3 takeoffs+landings in 90 days ──
    day_90_start = on_date - timedelta(days=90)
    day_flights = FlightLog.query.filter(
        FlightLog.student_id == student_id,
        FlightLog.flight_date >= day_90_start,
        FlightLog.flight_date <= on_date,
    ).all()
    day_ldg = sum((f.day_landings or 0) for f in day_flights)
    day_to = sum((f.day_takeoffs or 0) for f in day_flights)
    day_count = min(day_ldg, day_to) if day_to > 0 else day_ldg
    day_valid = day_count >= 3

    # ── Night passenger currency: 3 full-stop night landings in 90 days ──
    night_ldg = sum((f.night_landings or 0) for f in day_flights)
    night_valid = night_ldg >= 3

    # ── Instrument currency: 6 approaches + hold in 6 calendar months ──
    inst_start = on_date - relativedelta(months=6)
    inst_flights = FlightLog.query.filter(
        FlightLog.student_id == student_id,
        FlightLog.flight_date >= inst_start,
        FlightLog.flight_date <= on_date,
    ).all()
    total_approaches = sum((f.num_approaches or 0) for f in inst_flights)
    total_holds = sum((f.holds or 0) for f in inst_flights)
    has_ipc = any(f.ipc for f in inst_flights)
    instrument_valid = (total_approaches >= 6 and total_holds >= 1) or has_ipc

    # ── Flight review: within 24 calendar months ──
    fr_start = on_date - relativedelta(months=24)
    fr_flights = FlightLog.query.filter(
        FlightLog.student_id == student_id,
        FlightLog.flight_date >= fr_start,
        FlightLog.flight_date <= on_date,
    ).all()
    has_fr = any(f.flight_review or f.checkride for f in fr_flights)

    # Find most recent flight review/checkride date
    last_fr_date = None
    for f in sorted(fr_flights, key=lambda x: x.flight_date, reverse=True):
        if f.flight_review or f.checkride:
            last_fr_date = f.flight_date
            break

    fr_expiry = None
    if last_fr_date:
        fr_expiry = last_fr_date + relativedelta(months=24)

    # ── Total hours summary ──
    all_flights = FlightLog.query.filter_by(student_id=student_id).all()
    total_hours = sum((f.total_time or 0) for f in all_flights)

    return {
        "day_currency": {
            "valid": day_valid,
            "count": day_count,
            "required": 3,
            "detail": f"{day_count}/3 landings in 90 days",
        },
        "night_currency": {
            "valid": night_valid,
            "count": night_ldg,
            "required": 3,
            "detail": f"{night_ldg}/3 night landings in 90 days",
        },
        "instrument_currency": {
            "valid": instrument_valid,
            "approaches": total_approaches,
            "holds": total_holds,
            "has_ipc": has_ipc,
            "detail": f"{total_approaches}/6 approaches, {total_holds}/1 hold in 6 months"
                      + (" (IPC)" if has_ipc else ""),
        },
        "flight_review": {
            "valid": has_fr,
            "last_date": last_fr_date,
            "expiry": fr_expiry,
            "detail": f"Last: {last_fr_date or 'None'}"
                      + (f" — Expires: {fr_expiry}" if fr_expiry else ""),
        },
        "total_hours": round(total_hours, 1),
    }
