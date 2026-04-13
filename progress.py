"""Student progress tracking toward certificate milestones."""

from models import FlightLog

# FAA Part 61 minimums by course
REQUIREMENTS = {
    "PPL": [
        ("Total Flight Time", "total_time", 40),
        ("Dual Instruction", "dual_received", 20),
        ("Solo Flight", "solo_time", 10),
        ("Night Time", "night_time", 3),
        ("Instrument Training", "instrument", 3),
        ("Solo Cross-Country", "xc_solo", 5),
    ],
    "IR": [
        ("Instrument Time (Actual+Sim)", "instrument", 50),
        ("Actual Instrument", "actual_instrument", 40),
        ("Cross-Country PIC", "xc_pic", 50),
    ],
    "CPL": [
        ("Total Flight Time", "total_time", 250),
        ("PIC Time", "pic_time", 100),
        ("Cross-Country PIC", "xc_pic", 50),
        ("Instrument Time", "instrument", 10),
    ],
    "CFI": [
        ("Total Flight Time", "total_time", 250),
    ],
    "ATP": [
        ("Total Flight Time", "total_time", 1500),
        ("Cross-Country", "cross_country", 500),
        ("Night Time", "night_time", 100),
        ("Instrument Time", "instrument", 75),
    ],
    "Sport": [
        ("Total Flight Time", "total_time", 20),
        ("Dual Instruction", "dual_received", 15),
        ("Solo Flight", "solo_time", 5),
    ],
}


def certificate_progress(student_id):
    """Return progress data for a student's current course."""
    from models import Student
    student = Student.query.get(student_id)
    if not student or not student.current_course:
        return None

    reqs = REQUIREMENTS.get(student.current_course)
    if not reqs:
        return None

    flights = FlightLog.query.filter_by(student_id=student_id).all()

    # Compute aggregated values
    sums = {}
    for key in ["total_time", "pic_time", "sic_time", "dual_received", "solo_time",
                 "cross_country", "night_time", "actual_instrument", "simulated_instrument"]:
        sums[key] = round(sum(getattr(f, key) or 0 for f in flights), 1)

    # Combined instrument = actual + simulated
    sums["instrument"] = round(sums["actual_instrument"] + sums["simulated_instrument"], 1)
    # XC PIC = cross_country where PIC > 0
    sums["xc_pic"] = round(sum(
        (f.cross_country or 0) for f in flights if (f.pic_time or 0) > 0
    ), 1)
    # XC Solo = cross_country where solo > 0
    sums["xc_solo"] = round(sum(
        (f.cross_country or 0) for f in flights if (f.solo_time or 0) > 0
    ), 1)

    result = []
    for name, key, required in reqs:
        logged = sums.get(key, 0)
        remaining = max(0, required - logged)
        pct = min(100, round((logged / required) * 100, 1)) if required > 0 else 100
        result.append({
            "name": name,
            "required": required,
            "logged": logged,
            "remaining": remaining,
            "pct": pct,
        })

    return {
        "course": student.current_course,
        "items": result,
    }
