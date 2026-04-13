"""Aviation Logbook — Flight School Student Tracking System."""

from datetime import date

from flask import Flask, flash, redirect, render_template, request, url_for
from flask_login import (
    LoginManager,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from flask_wtf.csrf import CSRFProtect

from compliance import (
    kcaa_status_for_instructor, kcaa_365_day, can_log_flight,
    check_any_28_days, daily_log,
    KCAA_MAX_FLIGHT_HOURS, KCAA_MAX_DUTY_HOURS,
)
from currency import student_currency
from progress import certificate_progress
from config import Config
from forms import AircraftForm, FlightLogForm, InstructorForm, LoginForm, StudentForm
from models import Aircraft, FlightLog, Instructor, Student, User, db

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)
csrf = CSRFProtect(app)

from api import api
app.register_blueprint(api)
csrf.exempt(api)  # API uses Basic Auth, not CSRF tokens

from reports import reports_bp
app.register_blueprint(reports_bp)


@app.context_processor
def inject_globals():
    from datetime import timedelta
    return {"today": date.today(), "soon_30": date.today() + timedelta(days=30)}


login_manager = LoginManager(app)
login_manager.login_view = "login"


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# ── Bootstrap database ──────────────────────────────────────────────
with app.app_context():
    db.create_all()
    if not User.query.filter_by(username="admin").first():
        admin = User(username="admin", role="admin", full_name="Administrator")
        admin.set_password("admin")
        db.session.add(admin)
        db.session.commit()


# ── Auth ────────────────────────────────────────────────────────────
@app.route("/login", methods=["GET", "POST"])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.check_password(form.password.data):
            login_user(user)
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "danger")
    return render_template("login.html", form=form)


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


# ── Dashboard ───────────────────────────────────────────────────────
@app.route("/")
@login_required
def dashboard():
    total_students = Student.query.count()
    total_aircraft = Aircraft.query.count()
    total_flights = FlightLog.query.count()
    total_hours = db.session.query(db.func.sum(FlightLog.total_time)).scalar() or 0
    recent_flights = (
        FlightLog.query.order_by(FlightLog.flight_date.desc()).limit(10).all()
    )

    # Expiry warnings (within 30 days)
    from datetime import timedelta

    soon = date.today() + timedelta(days=30)
    expiring_medicals = Student.query.filter(
        Student.medical_expiry.isnot(None), Student.medical_expiry <= soon
    ).all()
    expiring_instructor_certs = Instructor.query.filter(
        Instructor.certificate_expiry.isnot(None), Instructor.certificate_expiry <= soon
    ).all()
    expiring_instructor_medicals = Instructor.query.filter(
        Instructor.medical_expiry.isnot(None), Instructor.medical_expiry <= soon
    ).all()

    # KCAA warnings
    total_instructors = Instructor.query.count()
    kcaa_warnings = []
    for i in Instructor.query.all():
        status = kcaa_status_for_instructor(i.id)
        if status["status"] in ("warning", "exceeded"):
            kcaa_warnings.append({"instructor": i, "kcaa": status})

    return render_template(
        "dashboard.html",
        total_students=total_students,
        total_aircraft=total_aircraft,
        total_flights=total_flights,
        total_instructors=total_instructors,
        total_hours=round(total_hours, 1),
        recent_flights=recent_flights,
        expiring_medicals=expiring_medicals,
        expiring_instructor_certs=expiring_instructor_certs,
        expiring_instructor_medicals=expiring_instructor_medicals,
        kcaa_warnings=kcaa_warnings,
    )


# ── Students CRUD ───────────────────────────────────────────────────
@app.route("/students")
@login_required
def students_list():
    students = Student.query.order_by(Student.last_name).all()
    return render_template("students_list.html", students=students)


@app.route("/students/new", methods=["GET", "POST"])
@login_required
def student_new():
    form = StudentForm()
    if form.validate_on_submit():
        student = Student()
        form.populate_obj(student)
        db.session.add(student)
        db.session.commit()
        flash("Student added.", "success")
        return redirect(url_for("students_list"))
    return render_template("student_form.html", form=form, title="Add Student")


@app.route("/students/<int:sid>")
@login_required
def student_detail(sid):
    student = db.session.get(Student, sid) or _abort(404)
    flights = (
        FlightLog.query.filter_by(student_id=sid)
        .order_by(FlightLog.flight_date.desc())
        .all()
    )
    totals = _student_totals(flights)
    currency = student_currency(sid)
    progress = certificate_progress(sid)
    return render_template(
        "student_detail.html", student=student, flights=flights,
        totals=totals, currency=currency, progress=progress,
    )


@app.route("/compliance")
@login_required
def compliance_dashboard():
    """KCAA 28-day rolling compliance overview for all instructors."""
    instructors = Instructor.query.order_by(Instructor.last_name).all()
    report = []
    for i in instructors:
        report.append({
            "instructor": i,
            "kcaa": kcaa_status_for_instructor(i.id),
        })
    order = {"exceeded": 0, "warning": 1, "ok": 2}
    report.sort(key=lambda r: order.get(r["kcaa"]["status"], 3))
    return render_template(
        "compliance.html",
        report=report,
        instructors=instructors,
        max_flight=KCAA_MAX_FLIGHT_HOURS,
        max_duty=KCAA_MAX_DUTY_HOURS,
    )


@app.route("/compliance/check", methods=["GET"])
@login_required
def compliance_check():
    """Check any 28-consecutive-day window for an instructor (like the Excel date lookup)."""
    instructor_id = request.args.get("instructor_id", type=int)
    check_date_str = request.args.get("check_date", "")
    instructors = Instructor.query.order_by(Instructor.last_name).all()

    result = None
    instructor = None
    check_date = None

    if instructor_id and check_date_str:
        from datetime import datetime
        check_date = datetime.strptime(check_date_str, "%Y-%m-%d").date()
        instructor = db.session.get(Instructor, instructor_id)
        result = check_any_28_days(instructor_id, check_date)

    return render_template(
        "compliance_check.html",
        instructors=instructors,
        instructor=instructor,
        check_date=check_date,
        result=result,
        max_flight=KCAA_MAX_FLIGHT_HOURS,
        max_duty=KCAA_MAX_DUTY_HOURS,
    )


@app.route("/compliance/daily/<int:iid>")
@login_required
def compliance_daily(iid):
    """Monthly daily log view for an instructor — mirrors the Excel layout."""
    instructor = db.session.get(Instructor, iid) or _abort(404)
    year = request.args.get("year", type=int, default=date.today().year)
    month = request.args.get("month", type=int, default=date.today().month)

    rows = daily_log(iid, year, month)
    kcaa28 = kcaa_status_for_instructor(iid)
    year365 = kcaa_365_day(iid)

    return render_template(
        "compliance_daily.html",
        instructor=instructor,
        rows=rows,
        year=year,
        month=month,
        kcaa28=kcaa28,
        year365=year365,
        max_flight=KCAA_MAX_FLIGHT_HOURS,
        max_duty=KCAA_MAX_DUTY_HOURS,
    )


# ── Instructors CRUD ────────────────────────────────────────────────
@app.route("/instructors")
@login_required
def instructors_list():
    instructors = Instructor.query.order_by(Instructor.last_name).all()
    data = [
        {"instructor": i, "kcaa": kcaa_status_for_instructor(i.id)}
        for i in instructors
    ]
    return render_template("instructors_list.html", data=data)


@app.route("/instructors/new", methods=["GET", "POST"])
@login_required
def instructor_new():
    form = InstructorForm()
    if form.validate_on_submit():
        i = Instructor()
        form.populate_obj(i)
        db.session.add(i)
        db.session.commit()
        flash("Instructor added.", "success")
        return redirect(url_for("instructors_list"))
    return render_template("instructor_form.html", form=form, title="Add Instructor")


@app.route("/instructors/<int:iid>/edit", methods=["GET", "POST"])
@login_required
def instructor_edit(iid):
    i = db.session.get(Instructor, iid) or _abort(404)
    form = InstructorForm(obj=i)
    if form.validate_on_submit():
        form.populate_obj(i)
        db.session.commit()
        flash("Instructor updated.", "success")
        return redirect(url_for("instructors_list"))
    return render_template("instructor_form.html", form=form, title="Edit Instructor")


@app.route("/instructors/<int:iid>/delete", methods=["POST"])
@login_required
def instructor_delete(iid):
    i = db.session.get(Instructor, iid) or _abort(404)
    db.session.delete(i)
    db.session.commit()
    flash("Instructor deleted.", "warning")
    return redirect(url_for("instructors_list"))


@app.route("/students/<int:sid>/edit", methods=["GET", "POST"])
@login_required
def student_edit(sid):
    student = db.session.get(Student, sid) or _abort(404)
    form = StudentForm(obj=student)
    if form.validate_on_submit():
        form.populate_obj(student)
        db.session.commit()
        flash("Student updated.", "success")
        return redirect(url_for("student_detail", sid=sid))
    return render_template("student_form.html", form=form, title="Edit Student")


@app.route("/students/<int:sid>/delete", methods=["POST"])
@login_required
def student_delete(sid):
    student = db.session.get(Student, sid) or _abort(404)
    db.session.delete(student)
    db.session.commit()
    flash("Student deleted.", "warning")
    return redirect(url_for("students_list"))


# ── Aircraft CRUD ───────────────────────────────────────────────────
@app.route("/aircraft")
@login_required
def aircraft_list():
    planes = Aircraft.query.order_by(Aircraft.tail_number).all()
    return render_template("aircraft_list.html", aircraft=planes)


@app.route("/aircraft/new", methods=["GET", "POST"])
@login_required
def aircraft_new():
    form = AircraftForm()
    if form.validate_on_submit():
        plane = Aircraft()
        form.populate_obj(plane)
        db.session.add(plane)
        db.session.commit()
        flash("Aircraft added.", "success")
        return redirect(url_for("aircraft_list"))
    return render_template("aircraft_form.html", form=form, title="Add Aircraft")


@app.route("/aircraft/<int:aid>/edit", methods=["GET", "POST"])
@login_required
def aircraft_edit(aid):
    plane = db.session.get(Aircraft, aid) or _abort(404)
    form = AircraftForm(obj=plane)
    if form.validate_on_submit():
        form.populate_obj(plane)
        db.session.commit()
        flash("Aircraft updated.", "success")
        return redirect(url_for("aircraft_list"))
    return render_template("aircraft_form.html", form=form, title="Edit Aircraft")


@app.route("/aircraft/<int:aid>/delete", methods=["POST"])
@login_required
def aircraft_delete(aid):
    plane = db.session.get(Aircraft, aid) or _abort(404)
    db.session.delete(plane)
    db.session.commit()
    flash("Aircraft deleted.", "warning")
    return redirect(url_for("aircraft_list"))


# ── Flight Logs CRUD ────────────────────────────────────────────────
@app.route("/flights")
@login_required
def flights_list():
    query = FlightLog.query

    # Filters
    student_filter = request.args.get("student_id", type=int)
    aircraft_filter = request.args.get("aircraft_id", type=int)
    instructor_filter = request.args.get("instructor_id", type=int)
    date_from = request.args.get("date_from", "")
    date_to = request.args.get("date_to", "")

    if student_filter:
        query = query.filter_by(student_id=student_filter)
    if aircraft_filter:
        query = query.filter_by(aircraft_id=aircraft_filter)
    if instructor_filter:
        query = query.filter_by(instructor_id=instructor_filter)
    if date_from:
        from datetime import datetime as dt
        query = query.filter(FlightLog.flight_date >= dt.strptime(date_from, "%Y-%m-%d").date())
    if date_to:
        from datetime import datetime as dt
        query = query.filter(FlightLog.flight_date <= dt.strptime(date_to, "%Y-%m-%d").date())

    flights = query.order_by(FlightLog.flight_date.desc()).all()

    return render_template(
        "flights_list.html",
        flights=flights,
        students=Student.query.order_by(Student.last_name).all(),
        aircraft_all=Aircraft.query.order_by(Aircraft.tail_number).all(),
        instructors=Instructor.query.order_by(Instructor.last_name).all(),
        filters={
            "student_id": student_filter or "",
            "aircraft_id": aircraft_filter or "",
            "instructor_id": instructor_filter or "",
            "date_from": date_from,
            "date_to": date_to,
        },
    )


@app.route("/flights/new", methods=["GET", "POST"])
@login_required
def flight_new():
    form = _populate_flight_form(FlightLogForm())
    if form.validate_on_submit():
        # KCAA 28-day rolling limit enforcement — applies to the INSTRUCTOR
        ok, msg, _ = can_log_flight(
            form.instructor_id.data or None,
            form.flight_date.data,
            form.total_time.data or 0,
            form.duty_hours.data or form.total_time.data or 0,
        )
        if not ok:
            flash(msg, "danger")
            return render_template("flight_form.html", form=form, title="Log New Flight")

        log = FlightLog()
        form.populate_obj(log)
        if log.instructor_id == 0:
            log.instructor_id = None
        db.session.add(log)
        db.session.commit()
        flash("Flight logged.", "success")
        return redirect(url_for("flights_list"))
    return render_template("flight_form.html", form=form, title="Log New Flight")


@app.route("/flights/<int:fid>/edit", methods=["GET", "POST"])
@login_required
def flight_edit(fid):
    log = db.session.get(FlightLog, fid) or _abort(404)
    form = _populate_flight_form(FlightLogForm(obj=log))
    if form.validate_on_submit():
        form.populate_obj(log)
        db.session.commit()
        flash("Flight updated.", "success")
        return redirect(url_for("flights_list"))
    return render_template("flight_form.html", form=form, title="Edit Flight")


@app.route("/flights/<int:fid>/delete", methods=["POST"])
@login_required
def flight_delete(fid):
    log = db.session.get(FlightLog, fid) or _abort(404)
    db.session.delete(log)
    db.session.commit()
    flash("Flight deleted.", "warning")
    return redirect(url_for("flights_list"))


@app.route("/flights/<int:fid>")
@login_required
def flight_detail(fid):
    log = db.session.get(FlightLog, fid) or _abort(404)
    return render_template("flight_detail.html", log=log)


@app.route("/flights/<int:fid>/copy")
@login_required
def flight_copy(fid):
    """Duplicate a flight as a new entry pre-filled with same details (different date)."""
    src = db.session.get(FlightLog, fid) or _abort(404)
    form = _populate_flight_form(FlightLogForm(obj=src))
    form.flight_date.data = date.today()
    form.departure_time.data = ""
    form.arrival_time.data = ""
    form.on_duty.data = ""
    form.off_duty.data = ""
    form.hobbs_start.data = None
    form.hobbs_end.data = None
    form.tach_start.data = None
    form.tach_end.data = None
    return render_template("flight_form.html", form=form, title="Copy Flight")


@app.route("/flights/export")
@login_required
def flights_export():
    """Export all flights as ForeFlight-compatible CSV."""
    import csv
    import io

    output = io.StringIO()
    writer = csv.writer(output)

    # ForeFlight CSV header
    header = [
        "Date", "AircraftID", "From", "To", "Route", "TimeOut", "TimeIn",
        "OnDuty", "OffDuty", "TotalTime", "PIC", "SIC", "Night", "Solo",
        "CrossCountry", "Distance", "DayTakeoffs", "DayLandingsFullStop",
        "NightTakeoffs", "NightLandingsFullStop", "AllLandings",
        "ActualInstrument", "SimulatedInstrument", "HobbsStart", "HobbsEnd",
        "TachStart", "TachEnd", "Holds", "Approach1", "Approach2", "Approach3",
        "Approach4", "Approach5", "Approach6", "DualGiven", "DualReceived",
        "SimulatedFlight", "GroundTraining", "InstructorName",
        "InstructorComments", "Person1", "Person2", "Person3", "Person4",
        "Person5", "Person6", "FlightReview", "Checkride", "IPC",
        "PilotComments", "[Text]StudentName", "[Text]LessonGrade",
        "[Text]LessonNumber", "[Text]Remarks",
    ]
    writer.writerow(header)

    for f in FlightLog.query.order_by(FlightLog.flight_date).all():
        writer.writerow([
            f.flight_date.strftime("%Y-%m-%d") if f.flight_date else "",
            f.aircraft.tail_number if f.aircraft else "",
            f.departure_airport or "", f.arrival_airport or "", f.route or "",
            f.departure_time or "", f.arrival_time or "",
            f.on_duty or "", f.off_duty or "",
            f.total_time or 0, f.pic_time or 0, f.sic_time or 0,
            f.night_time or 0, f.solo_time or 0, f.cross_country or 0,
            f.distance_nm or 0, f.day_takeoffs or 0, f.day_landings or 0,
            f.night_takeoffs or 0, f.night_landings or 0, f.all_landings or 0,
            f.actual_instrument or 0, f.simulated_instrument or 0,
            f.hobbs_start or "", f.hobbs_end or "",
            f.tach_start or "", f.tach_end or "",
            f.holds or 0,
            f.approach_1 or "", f.approach_2 or "", f.approach_3 or "",
            f.approach_4 or "", f.approach_5 or "", f.approach_6 or "",
            f.dual_given or 0, f.dual_received or 0,
            f.simulated_flight or 0, f.ground_training or 0,
            f.instructor.full_name if f.instructor else (f.instructor_name or ""),
            f.instructor_comments or "",
            f.crew_1 or "", f.crew_2 or "", f.crew_3 or "",
            f.crew_4 or "", f.crew_5 or "", f.crew_6 or "",
            "TRUE" if f.flight_review else "",
            "TRUE" if f.checkride else "",
            "TRUE" if f.ipc else "",
            f.pilot_comments or "",
            f.student.full_name if f.student else "",
            f.lesson_grade or "", f.lesson_number or "", f.remarks or "",
        ])

    from flask import Response
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=logbook_export.csv"},
    )


@app.route("/flights/import", methods=["GET", "POST"])
@login_required
def flights_import():
    """Import flights from a CSV file."""
    if request.method == "GET":
        return render_template("flights_import.html")

    import csv
    import io
    from datetime import datetime as dt

    file = request.files.get("csv_file")
    if not file:
        flash("No file selected.", "danger")
        return redirect(url_for("flights_import"))

    stream = io.StringIO(file.stream.read().decode("utf-8-sig"))
    reader = csv.DictReader(stream)

    imported = 0
    errors = []

    for row_num, row in enumerate(reader, start=2):
        try:
            # Match aircraft by tail number
            tail = row.get("AircraftID", "").strip()
            aircraft = Aircraft.query.filter_by(tail_number=tail).first()
            if not aircraft:
                errors.append(f"Row {row_num}: Aircraft '{tail}' not found — skipped.")
                continue

            # Try to match student
            student_name = row.get("[Text]StudentName", "").strip()
            student = None
            if student_name:
                parts = student_name.split()
                if len(parts) >= 2:
                    student = Student.query.filter_by(
                        first_name=parts[0], last_name=" ".join(parts[1:])
                    ).first()
            if not student:
                student = Student.query.first()
            if not student:
                errors.append(f"Row {row_num}: No students in system — skipped.")
                continue

            # Match instructor
            instr_name = row.get("InstructorName", "").strip()
            instructor = None
            if instr_name:
                parts = instr_name.split()
                if len(parts) >= 2:
                    instructor = Instructor.query.filter_by(
                        first_name=parts[0], last_name=" ".join(parts[1:])
                    ).first()

            def fval(key, default=0):
                v = row.get(key, "").strip()
                if not v:
                    return default
                try:
                    return float(v)
                except ValueError:
                    return default

            def ival(key, default=0):
                v = row.get(key, "").strip()
                if not v:
                    return default
                try:
                    return int(float(v))
                except ValueError:
                    return default

            flight_date_str = row.get("Date", "").strip()
            if not flight_date_str:
                continue
            try:
                flight_date = dt.strptime(flight_date_str, "%Y-%m-%d").date()
            except ValueError:
                flight_date = dt.strptime(flight_date_str, "%m/%d/%Y").date()

            log = FlightLog(
                student_id=student.id,
                aircraft_id=aircraft.id,
                instructor_id=instructor.id if instructor else None,
                flight_date=flight_date,
                departure_airport=row.get("From", "").strip().upper(),
                arrival_airport=row.get("To", "").strip().upper(),
                route=row.get("Route", ""),
                departure_time=row.get("TimeOut", ""),
                arrival_time=row.get("TimeIn", ""),
                on_duty=row.get("OnDuty", ""),
                off_duty=row.get("OffDuty", ""),
                total_time=fval("TotalTime"),
                pic_time=fval("PIC"),
                sic_time=fval("SIC"),
                night_time=fval("Night"),
                solo_time=fval("Solo"),
                cross_country=fval("CrossCountry"),
                distance_nm=fval("Distance"),
                day_takeoffs=ival("DayTakeoffs"),
                day_landings=ival("DayLandingsFullStop"),
                night_takeoffs=ival("NightTakeoffs"),
                night_landings=ival("NightLandingsFullStop"),
                all_landings=ival("AllLandings"),
                actual_instrument=fval("ActualInstrument"),
                simulated_instrument=fval("SimulatedInstrument"),
                hobbs_start=fval("HobbsStart", None),
                hobbs_end=fval("HobbsEnd", None),
                tach_start=fval("TachStart", None),
                tach_end=fval("TachEnd", None),
                holds=ival("Holds"),
                approach_1=row.get("Approach1", ""),
                approach_2=row.get("Approach2", ""),
                approach_3=row.get("Approach3", ""),
                approach_4=row.get("Approach4", ""),
                approach_5=row.get("Approach5", ""),
                approach_6=row.get("Approach6", ""),
                dual_given=fval("DualGiven"),
                dual_received=fval("DualReceived"),
                simulated_flight=fval("SimulatedFlight"),
                ground_training=fval("GroundTraining"),
                instructor_comments=row.get("InstructorComments", ""),
                pilot_comments=row.get("PilotComments", ""),
                crew_1=row.get("Person1", ""),
                crew_2=row.get("Person2", ""),
                crew_3=row.get("Person3", ""),
                crew_4=row.get("Person4", ""),
                crew_5=row.get("Person5", ""),
                crew_6=row.get("Person6", ""),
                flight_review=row.get("FlightReview", "").upper() == "TRUE",
                checkride=row.get("Checkride", "").upper() == "TRUE",
                ipc=row.get("IPC", "").upper() == "TRUE",
                lesson_grade=row.get("[Text]LessonGrade", ""),
                lesson_number=row.get("[Text]LessonNumber", ""),
                remarks=row.get("[Text]Remarks", ""),
            )
            db.session.add(log)
            imported += 1
        except Exception as e:
            errors.append(f"Row {row_num}: {str(e)}")

    db.session.commit()
    flash(f"Imported {imported} flights.", "success")
    if errors:
        flash(f"{len(errors)} rows had errors: {'; '.join(errors[:5])}", "warning")
    return redirect(url_for("flights_list"))


# ── Helpers ─────────────────────────────────────────────────────────
def _abort(code):
    from flask import abort

    abort(code)


def _populate_flight_form(form):
    form.student_id.choices = [
        (s.id, s.full_name) for s in Student.query.order_by(Student.last_name).all()
    ]
    form.aircraft_id.choices = [
        (a.id, f"{a.tail_number} — {a.make} {a.model}")
        for a in Aircraft.query.order_by(Aircraft.tail_number).all()
    ]
    form.instructor_id.choices = [(0, "— None —")] + [
        (i.id, i.full_name) for i in Instructor.query.order_by(Instructor.last_name).all()
    ]
    return form


def _student_totals(flights):
    keys = [
        "total_time", "pic_time", "sic_time", "dual_received", "solo_time",
        "cross_country", "night_time", "actual_instrument", "simulated_instrument",
        "ground_training", "cfi_time",
    ]
    totals = {k: round(sum(getattr(f, k) or 0 for f in flights), 1) for k in keys}
    totals["day_landings"] = sum(f.day_landings or 0 for f in flights)
    totals["night_landings"] = sum(f.night_landings or 0 for f in flights)
    totals["num_flights"] = len(flights)
    return totals


if __name__ == "__main__":
    app.run(debug=True, port=5050)
