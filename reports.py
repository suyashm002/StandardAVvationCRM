"""PDF report generation using fpdf2."""

import io
from datetime import date

from flask import Blueprint, Response, abort
from fpdf import FPDF

from models import Aircraft, FlightLog, Instructor, Student, db
from compliance import kcaa_status_for_instructor, kcaa_365_day, daily_log, KCAA_MAX_FLIGHT_HOURS, KCAA_MAX_DUTY_HOURS

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


class LogbookPDF(FPDF):
    """Base PDF class with header/footer."""

    title_text = "Aviation Logbook"

    def header(self):
        self.set_font("Helvetica", "B", 14)
        self.cell(0, 8, self.title_text, align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "", 8)
        self.cell(0, 4, f"Generated: {date.today().strftime('%d %b %Y')}", align="C", new_x="LMARGIN", new_y="NEXT")
        self.ln(4)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 7)
        self.cell(0, 8, f"Page {self.page_no()}/{{nb}}", align="C")

    def section_title(self, text):
        self.set_font("Helvetica", "B", 11)
        self.set_fill_color(30, 60, 100)
        self.set_text_color(255, 255, 255)
        self.cell(0, 7, f"  {text}", fill=True, new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(0, 0, 0)
        self.ln(2)

    def kv_row(self, key, value):
        self.set_font("Helvetica", "B", 9)
        self.cell(50, 5, key)
        self.set_font("Helvetica", "", 9)
        self.cell(0, 5, str(value), new_x="LMARGIN", new_y="NEXT")


def _pdf_response(pdf, filename):
    buf = io.BytesIO()
    pdf.output(buf)
    buf.seek(0)
    return Response(
        buf.getvalue(),
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment;filename={filename}"},
    )


# ── Student Logbook PDF ─────────────────────────────────────────────
@reports_bp.route("/student/<int:sid>")
def student_report(sid):
    student = db.session.get(Student, sid)
    if not student:
        abort(404)

    flights = (
        FlightLog.query.filter_by(student_id=sid)
        .order_by(FlightLog.flight_date)
        .all()
    )

    pdf = LogbookPDF(orientation="L", format="A4")
    pdf.title_text = f"Student Logbook — {student.full_name}"
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Student info
    pdf.section_title("Student Information")
    pdf.kv_row("Name", student.full_name)
    pdf.kv_row("DOB", str(student.date_of_birth or "—"))
    pdf.kv_row("Email", student.email or "—")
    pdf.kv_row("Certificate #", student.student_pilot_cert or "—")
    pdf.kv_row("Medical", f"Class {student.medical_class or '?'} — Exp: {student.medical_expiry or '—'}")
    pdf.kv_row("Course", student.current_course or "—")
    pdf.kv_row("Enrolled", str(student.enrollment_date or "—"))
    pdf.ln(4)

    # Hour totals
    keys = ["total_time", "pic_time", "sic_time", "dual_received", "solo_time",
            "cross_country", "night_time", "actual_instrument", "simulated_instrument",
            "ground_training"]
    labels = ["Total", "PIC", "SIC", "Dual Rcvd", "Solo", "XC", "Night",
              "Act Inst", "Sim Inst", "Ground"]
    totals = {k: round(sum(getattr(f, k) or 0 for f in flights), 1) for k in keys}

    pdf.section_title("Hour Totals")
    pdf.set_font("Helvetica", "B", 8)
    for i, label in enumerate(labels):
        pdf.cell(27, 5, label, border=1, align="C")
    pdf.ln()
    pdf.set_font("Helvetica", "", 8)
    for k in keys:
        pdf.cell(27, 5, str(totals[k]), border=1, align="C")
    pdf.ln(8)

    # Flight log table
    pdf.section_title(f"Flight Log ({len(flights)} flights)")

    col_widths = [18, 22, 15, 15, 14, 12, 12, 12, 12, 12, 12, 10, 10, 10, 30, 40]
    headers_row = ["Date", "Aircraft", "From", "To", "Total", "PIC", "Dual",
                   "Solo", "XC", "Night", "Inst", "D.Ldg", "N.Ldg", "Rules",
                   "Wind", "Remarks"]

    pdf.set_font("Helvetica", "B", 7)
    for i, h in enumerate(headers_row):
        pdf.cell(col_widths[i], 5, h, border=1, align="C")
    pdf.ln()

    pdf.set_font("Helvetica", "", 7)
    for f in flights:
        if pdf.get_y() > 180:
            pdf.add_page()
            pdf.set_font("Helvetica", "B", 7)
            for i, h in enumerate(headers_row):
                pdf.cell(col_widths[i], 5, h, border=1, align="C")
            pdf.ln()
            pdf.set_font("Helvetica", "", 7)

        vals = [
            f.flight_date.strftime("%d/%m/%y") if f.flight_date else "",
            (f.aircraft.tail_number if f.aircraft else "")[:8],
            (f.departure_airport or "")[:5],
            (f.arrival_airport or "")[:5],
            str(f.total_time or 0),
            str(f.pic_time or ""),
            str(f.dual_received or ""),
            str(f.solo_time or ""),
            str(f.cross_country or ""),
            str(f.night_time or ""),
            str(f.actual_instrument or ""),
            str(f.day_landings or 0),
            str(f.night_landings or 0),
            f.flight_conditions or "",
            (f.wind or "")[:12],
            (f.remarks or "")[:20],
        ]
        for i, v in enumerate(vals):
            pdf.cell(col_widths[i], 4, v, border=1)
        pdf.ln()

    return _pdf_response(pdf, f"student_{student.last_name}_{student.first_name}_logbook.pdf")


# ── Instructor KCAA Report PDF ──────────────────────────────────────
@reports_bp.route("/instructor/<int:iid>/kcaa")
def instructor_kcaa_report(iid):
    instructor = db.session.get(Instructor, iid)
    if not instructor:
        abort(404)

    kcaa28 = kcaa_status_for_instructor(iid)
    year365 = kcaa_365_day(iid)
    today = date.today()
    rows = daily_log(iid, today.year, today.month)

    pdf = LogbookPDF(format="A4")
    pdf.title_text = f"KCAA Compliance Report — {instructor.full_name}"
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Instructor info
    pdf.section_title("Instructor Information")
    pdf.kv_row("Name", instructor.full_name)
    pdf.kv_row("Certificate #", instructor.certificate_number or "—")
    pdf.kv_row("Certificate Type", instructor.certificate_type or "—")
    pdf.kv_row("Certificate Expiry", str(instructor.certificate_expiry or "—"))
    pdf.kv_row("Medical Expiry", str(instructor.medical_expiry or "—"))
    pdf.ln(4)

    # 28-day summary
    pdf.section_title("28-Day Rolling Summary")
    pdf.kv_row("Window", f"{kcaa28['window_start']} to {kcaa28['window_end']}")
    pdf.kv_row("Flights", str(kcaa28["num_flights"]))
    pdf.kv_row("Flight Hours", f"{kcaa28['flight_hours']} / {KCAA_MAX_FLIGHT_HOURS} (remaining: {kcaa28['flight_remaining']})")
    pdf.kv_row("Duty Hours", f"{kcaa28['duty_hours']} / {KCAA_MAX_DUTY_HOURS} (remaining: {kcaa28['duty_remaining']})")
    pdf.kv_row("Status", kcaa28["status"].upper())
    pdf.ln(2)

    # 365-day summary
    pdf.section_title("365-Day Rolling Summary")
    pdf.kv_row("Window", f"{year365['window_start']} to {year365['window_end']}")
    pdf.kv_row("Flight Hours", str(year365["flight_hours"]))
    pdf.kv_row("Duty Hours", str(year365["duty_hours"]))
    pdf.ln(4)

    # Daily log
    pdf.section_title(f"Daily Log — {today.strftime('%B %Y')}")
    cols = [18, 22, 18, 18, 22, 22, 22, 22]
    hdrs = ["Day", "Date", "Duty", "Flight", "28d Duty#", "Flight 28d", "Duty 28d", "Flight 365d"]
    pdf.set_font("Helvetica", "B", 7)
    for i, h in enumerate(hdrs):
        pdf.cell(cols[i], 5, h, border=1, align="C")
    pdf.ln()

    pdf.set_font("Helvetica", "", 7)
    for r in rows:
        vals = [
            r["day_name"],
            r["date"].strftime("%d-%b"),
            str(r["duty_hours"]),
            str(r["flight_hours"]),
            str(r["duty_28d_count"]),
            str(r["flying_28d"]),
            str(r["prog_duty"]),
            str(r["flying_365d"]),
        ]
        if r["flight_28d_exceeded"] or r["duty_28d_exceeded"]:
            pdf.set_fill_color(255, 200, 200)
            fill = True
        else:
            fill = False
        for i, v in enumerate(vals):
            pdf.cell(cols[i], 4, v, border=1, fill=fill)
        pdf.ln()

    return _pdf_response(pdf, f"kcaa_{instructor.last_name}_{today.strftime('%Y%m')}.pdf")


# ── Fleet Utilization Report PDF ────────────────────────────────────
@reports_bp.route("/fleet")
def fleet_report():
    aircraft_list = Aircraft.query.order_by(Aircraft.tail_number).all()

    pdf = LogbookPDF(format="A4")
    pdf.title_text = "Fleet Utilization Report"
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.section_title("Fleet Summary")

    cols = [25, 35, 35, 20, 25, 25, 25]
    hdrs = ["Tail #", "Make", "Model", "Status", "Total Hrs", "Flights", "Rate (wet)"]
    pdf.set_font("Helvetica", "B", 8)
    for i, h in enumerate(hdrs):
        pdf.cell(cols[i], 6, h, border=1, align="C")
    pdf.ln()

    pdf.set_font("Helvetica", "", 8)
    total_fleet_hours = 0
    total_fleet_flights = 0

    for a in aircraft_list:
        flights = FlightLog.query.filter_by(aircraft_id=a.id).all()
        hours = round(sum(f.total_time or 0 for f in flights), 1)
        count = len(flights)
        total_fleet_hours += hours
        total_fleet_flights += count

        if a.status != "Airworthy":
            pdf.set_fill_color(255, 230, 200)
            fill = True
        else:
            fill = False

        vals = [
            a.tail_number,
            a.make,
            a.model,
            a.status,
            str(hours),
            str(count),
            f"${a.rental_rate_wet or 0:.0f}",
        ]
        for i, v in enumerate(vals):
            pdf.cell(cols[i], 5, v, border=1, fill=fill)
        pdf.ln()

    # Totals row
    pdf.set_font("Helvetica", "B", 8)
    pdf.cell(cols[0] + cols[1] + cols[2] + cols[3], 5, "TOTALS", border=1, align="R")
    pdf.cell(cols[4], 5, str(round(total_fleet_hours, 1)), border=1, align="C")
    pdf.cell(cols[5], 5, str(total_fleet_flights), border=1, align="C")
    pdf.cell(cols[6], 5, "", border=1)
    pdf.ln()

    return _pdf_response(pdf, f"fleet_report_{date.today().strftime('%Y%m%d')}.pdf")
