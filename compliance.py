"""KCAA flight and duty time compliance tracking — for INSTRUCTORS.

KCAA rules (from the school's tracking spreadsheet):
- Maximum 105 flight hours in any 28 consecutive days
- Maximum 160 duty hours in any 28 consecutive days
- 365-day rolling flight hour tracking (informational)
"""

from datetime import date, timedelta

from models import FlightLog


# KCAA rolling 28-day limits
KCAA_WINDOW_DAYS = 28
KCAA_MAX_FLIGHT_HOURS = 105.0
KCAA_MAX_DUTY_HOURS = 160.0

# Warning thresholds (85% of limit)
WARN_FLIGHT_HOURS = KCAA_MAX_FLIGHT_HOURS * 0.85  # 89.25
WARN_DUTY_HOURS = KCAA_MAX_DUTY_HOURS * 0.85  # 136


def _sum_window(instructor_id, start_date, end_date):
    """Sum flight and duty hours for an instructor in a date range (inclusive)."""
    flights = FlightLog.query.filter(
        FlightLog.instructor_id == instructor_id,
        FlightLog.flight_date >= start_date,
        FlightLog.flight_date <= end_date,
    ).all()

    flight_hours = round(sum((f.total_time or 0) for f in flights), 2)
    duty_hours = round(sum((f.duty_hours or f.total_time or 0) for f in flights), 2)
    return flights, flight_hours, duty_hours


def kcaa_status_for_instructor(instructor_id, on_date=None):
    """28-day rolling compliance status for an instructor ending on `on_date`."""
    if on_date is None:
        on_date = date.today()
    window_start = on_date - timedelta(days=KCAA_WINDOW_DAYS - 1)

    flights, flight_hours, duty_hours = _sum_window(instructor_id, window_start, on_date)

    status = "ok"
    if flight_hours > KCAA_MAX_FLIGHT_HOURS or duty_hours > KCAA_MAX_DUTY_HOURS:
        status = "exceeded"
    elif flight_hours >= WARN_FLIGHT_HOURS or duty_hours >= WARN_DUTY_HOURS:
        status = "warning"

    return {
        "window_start": window_start,
        "window_end": on_date,
        "flight_hours": flight_hours,
        "flight_limit": KCAA_MAX_FLIGHT_HOURS,
        "flight_remaining": round(KCAA_MAX_FLIGHT_HOURS - flight_hours, 2),
        "flight_pct": round(min(100, (flight_hours / KCAA_MAX_FLIGHT_HOURS) * 100), 1),
        "duty_hours": duty_hours,
        "duty_limit": KCAA_MAX_DUTY_HOURS,
        "duty_remaining": round(KCAA_MAX_DUTY_HOURS - duty_hours, 2),
        "duty_pct": round(min(100, (duty_hours / KCAA_MAX_DUTY_HOURS) * 100), 1),
        "status": status,
        "num_flights": len(flights),
    }


def kcaa_365_day(instructor_id, on_date=None):
    """365-day rolling flight hour total for an instructor."""
    if on_date is None:
        on_date = date.today()
    window_start = on_date - timedelta(days=364)
    _, flight_hours, duty_hours = _sum_window(instructor_id, window_start, on_date)
    return {
        "window_start": window_start,
        "window_end": on_date,
        "flight_hours": flight_hours,
        "duty_hours": duty_hours,
    }


def daily_log(instructor_id, year, month):
    """Build a day-by-day log for an instructor for a given month.

    Returns a list of dicts, one per day, matching the Excel layout:
        day_name, date, duty_hours, flight_hours, duty_28d_count,
        prog_duty, prog_flight,
        flying_28d (total flight hrs in trailing 28 days),
        flying_365d (total flight hrs in trailing 365 days)
    """
    import calendar

    _, num_days = calendar.monthrange(year, month)
    rows = []
    prog_duty = 0.0
    prog_flight = 0.0

    for day in range(1, num_days + 1):
        d = date(year, month, day)

        # Daily totals from flights on this day
        day_flights = FlightLog.query.filter(
            FlightLog.instructor_id == instructor_id,
            FlightLog.flight_date == d,
        ).all()

        day_flight_hrs = round(sum((f.total_time or 0) for f in day_flights), 2)
        day_duty_hrs = round(sum((f.duty_hours or f.total_time or 0) for f in day_flights), 2)

        prog_duty += day_duty_hrs
        prog_flight += day_flight_hrs

        # Rolling 28-day totals
        w28_start = d - timedelta(days=27)
        _, flight_28d, duty_28d = _sum_window(instructor_id, w28_start, d)

        # Rolling 365-day flight total
        w365_start = d - timedelta(days=364)
        _, flight_365d, _ = _sum_window(instructor_id, w365_start, d)

        # How many of the last 28 days had duty
        duty_days_28 = FlightLog.query.filter(
            FlightLog.instructor_id == instructor_id,
            FlightLog.flight_date >= w28_start,
            FlightLog.flight_date <= d,
        ).with_entities(FlightLog.flight_date).distinct().count()

        rows.append({
            "day_name": d.strftime("%a"),
            "date": d,
            "duty_hours": day_duty_hrs,
            "flight_hours": day_flight_hrs,
            "duty_28d_count": duty_days_28,
            "prog_duty": round(prog_duty, 2),
            "prog_flight": round(prog_flight, 2),
            "flying_28d": flight_28d,
            "flying_365d": flight_365d,
            "flight_28d_exceeded": flight_28d > KCAA_MAX_FLIGHT_HOURS,
            "duty_28d_exceeded": duty_28d > KCAA_MAX_DUTY_HOURS,
        })

    return rows


def check_any_28_days(instructor_id, check_date):
    """Check any specific 28-day window ending on check_date.

    Matches the Excel feature: "enter the date to determine flight and duty time
    in 28 consecutive days".
    """
    status = kcaa_status_for_instructor(instructor_id, check_date)
    year365 = kcaa_365_day(instructor_id, check_date)
    return {**status, "year365": year365}


def can_log_flight(instructor_id, flight_date, new_total_time, new_duty_hours):
    """Check whether adding a new flight would exceed KCAA limits for this instructor.

    Returns (ok: bool, message: str, projected_status: dict)
    If instructor_id is None (no instructor assigned), the check is skipped.
    """
    if not instructor_id:
        return (True, "OK (no instructor assigned)", None)

    status = kcaa_status_for_instructor(instructor_id, flight_date)
    projected_flight = status["flight_hours"] + (new_total_time or 0)
    projected_duty = status["duty_hours"] + (new_duty_hours or new_total_time or 0)

    if projected_flight > KCAA_MAX_FLIGHT_HOURS:
        return (
            False,
            f"KCAA LIMIT EXCEEDED: This flight would bring the instructor's 28-day total to "
            f"{projected_flight:.1f} flight hrs (limit {KCAA_MAX_FLIGHT_HOURS:.0f}).",
            status,
        )
    if projected_duty > KCAA_MAX_DUTY_HOURS:
        return (
            False,
            f"KCAA LIMIT EXCEEDED: This would bring the instructor's 28-day duty to "
            f"{projected_duty:.1f} hrs (limit {KCAA_MAX_DUTY_HOURS:.0f}).",
            status,
        )
    return (True, "OK", status)
