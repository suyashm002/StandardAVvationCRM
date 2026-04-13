from datetime import date, datetime

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


class User(UserMixin, db.Model):
    """Application users (admin, instructors)."""

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="instructor")  # admin / instructor
    full_name = db.Column(db.String(120))
    certificate_number = db.Column(db.String(40))
    certificate_expiry = db.Column(db.Date)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Student(db.Model):
    """Flight school student profile."""

    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(60), nullable=False)
    last_name = db.Column(db.String(60), nullable=False)
    date_of_birth = db.Column(db.Date)
    email = db.Column(db.String(120))
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)

    # Aviation-specific
    student_pilot_cert = db.Column(db.String(40))
    medical_class = db.Column(db.String(10))  # 1, 2, 3
    medical_expiry = db.Column(db.Date)
    enrollment_date = db.Column(db.Date, default=date.today)
    current_course = db.Column(db.String(40))  # PPL, IR, CPL, ATP
    emergency_contact_name = db.Column(db.String(120))
    emergency_contact_phone = db.Column(db.String(20))
    notes = db.Column(db.Text)

    flight_logs = db.relationship("FlightLog", backref="student", lazy=True)

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    @property
    def total_hours(self):
        return sum(f.total_time for f in self.flight_logs if f.total_time)


class Instructor(db.Model):
    """Flight instructor profile — KCAA duty/flight-hour limits apply here."""

    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(60), nullable=False)
    last_name = db.Column(db.String(60), nullable=False)
    email = db.Column(db.String(120))
    phone = db.Column(db.String(20))
    certificate_number = db.Column(db.String(40))
    certificate_type = db.Column(db.String(40))  # CFI, CFII, MEI, etc.
    certificate_expiry = db.Column(db.Date)
    medical_class = db.Column(db.String(10))
    medical_expiry = db.Column(db.Date)
    hire_date = db.Column(db.Date)
    hourly_rate = db.Column(db.Float)
    notes = db.Column(db.Text)

    flight_logs = db.relationship("FlightLog", backref="instructor", lazy=True)

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"


class Aircraft(db.Model):
    """Aircraft in the school fleet."""

    id = db.Column(db.Integer, primary_key=True)
    tail_number = db.Column(db.String(10), unique=True, nullable=False)
    make = db.Column(db.String(40), nullable=False)
    model = db.Column(db.String(40), nullable=False)
    year = db.Column(db.Integer)
    category = db.Column(db.String(30), default="Airplane")  # Airplane, Rotorcraft, Glider
    engine_class = db.Column(db.String(30), default="Single-Engine Land")  # SEL, MEL, SES, MES
    engine_type = db.Column(db.String(20), default="Piston")  # Piston, Turbine
    is_complex = db.Column(db.Boolean, default=False)
    is_high_performance = db.Column(db.Boolean, default=False)
    is_taa = db.Column(db.Boolean, default=False)
    equipment = db.Column(db.Text)  # GPS, autopilot, G1000, etc.
    rental_rate_wet = db.Column(db.Float)
    rental_rate_dry = db.Column(db.Float)
    status = db.Column(db.String(20), default="Airworthy")  # Airworthy, Maintenance, Grounded

    # Maintenance tracking
    next_annual_date = db.Column(db.Date)
    next_100hr = db.Column(db.Float)  # hobbs reading when 100-hr is due
    current_hobbs = db.Column(db.Float)
    last_oil_change_hobbs = db.Column(db.Float)
    oil_change_interval = db.Column(db.Float, default=50)

    notes = db.Column(db.Text)

    flight_logs = db.relationship("FlightLog", backref="aircraft", lazy=True)


class FlightLog(db.Model):
    """Individual flight log entry — the core record."""

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Associations
    student_id = db.Column(db.Integer, db.ForeignKey("student.id"), nullable=False)
    aircraft_id = db.Column(db.Integer, db.ForeignKey("aircraft.id"), nullable=False)
    instructor_id = db.Column(db.Integer, db.ForeignKey("instructor.id"), nullable=True)
    instructor_name = db.Column(db.String(120))  # legacy / fallback
    instructor_cert_no = db.Column(db.String(40))

    # Date and Route (ForeFlight: Date, From, To, Route)
    flight_date = db.Column(db.Date, nullable=False, default=date.today)
    departure_airport = db.Column(db.String(10), nullable=False)  # From
    arrival_airport = db.Column(db.String(10), nullable=False)  # To
    route = db.Column(db.String(200))
    distance_nm = db.Column(db.Float, default=0)  # ForeFlight: Distance

    # Times — ForeFlight: TimeOut, TimeIn, OnDuty, OffDuty
    departure_time = db.Column(db.String(5))  # HH:MM — TimeOut
    arrival_time = db.Column(db.String(5))  # HH:MM — TimeIn
    on_duty = db.Column(db.String(5))  # HH:MM — OnDuty
    off_duty = db.Column(db.String(5))  # HH:MM — OffDuty
    duty_hours = db.Column(db.Float, default=0)  # total duty hours (for KCAA tracking)

    # Pilot time categories (all decimal hours)
    total_time = db.Column(db.Float, nullable=False)  # TotalTime
    pic_time = db.Column(db.Float, default=0)  # PIC
    sic_time = db.Column(db.Float, default=0)  # SIC
    dual_received = db.Column(db.Float, default=0)  # DualReceived
    dual_given = db.Column(db.Float, default=0)  # DualGiven (CFI time)
    solo_time = db.Column(db.Float, default=0)  # Solo
    cross_country = db.Column(db.Float, default=0)  # CrossCountry
    night_time = db.Column(db.Float, default=0)  # Night
    actual_instrument = db.Column(db.Float, default=0)  # ActualInstrument
    simulated_instrument = db.Column(db.Float, default=0)  # SimulatedInstrument
    simulated_flight = db.Column(db.Float, default=0)  # SimulatedFlight (sim/FTD)
    ground_training = db.Column(db.Float, default=0)  # GroundTraining
    cfi_time = db.Column(db.Float, default=0)  # legacy — kept for compatibility

    # Hobbs / Tach
    hobbs_start = db.Column(db.Float)
    hobbs_end = db.Column(db.Float)
    tach_start = db.Column(db.Float)
    tach_end = db.Column(db.Float)

    # Takeoffs and Landings (ForeFlight fields)
    day_takeoffs = db.Column(db.Integer, default=0)  # DayTakeoffs
    day_landings = db.Column(db.Integer, default=0)  # DayLandingsFullStop
    night_takeoffs = db.Column(db.Integer, default=0)  # NightTakeoffs
    night_landings = db.Column(db.Integer, default=0)  # NightLandingsFullStop
    all_landings = db.Column(db.Integer, default=0)  # AllLandings (includes touch-and-go)
    touch_and_go = db.Column(db.Integer, default=0)

    # Instrument (ForeFlight has Approach1..6 with type/airport/runway)
    holds = db.Column(db.Integer, default=0)
    num_approaches = db.Column(db.Integer, default=0)
    approach_types = db.Column(db.String(200))  # summary: "ILS, GPS, VOR"
    approach_1 = db.Column(db.String(80))  # e.g. "ILS Z RWY 04R KJFK"
    approach_2 = db.Column(db.String(80))
    approach_3 = db.Column(db.String(80))
    approach_4 = db.Column(db.String(80))
    approach_5 = db.Column(db.String(80))
    approach_6 = db.Column(db.String(80))

    # Conditions
    flight_conditions = db.Column(db.String(10), default="VFR")  # VFR / IFR
    weather = db.Column(db.String(200))  # weather description / METAR
    wind = db.Column(db.String(60))  # e.g. "270@12G18"
    temperature_c = db.Column(db.Integer)
    visibility_sm = db.Column(db.Float)

    # Training
    lesson_number = db.Column(db.String(20))
    maneuvers = db.Column(db.Text)  # comma-separated: steep turns, stalls, etc.
    lesson_grade = db.Column(db.String(20))  # Satisfactory, Unsatisfactory, Incomplete
    is_stage_check = db.Column(db.Boolean, default=False)
    stage_check_result = db.Column(db.String(20))

    # ForeFlight event flags
    flight_review = db.Column(db.Boolean, default=False)  # BFR
    checkride = db.Column(db.Boolean, default=False)
    ipc = db.Column(db.Boolean, default=False)  # Instrument Proficiency Check

    # Crew / Passengers (ForeFlight: Person1..6)
    crew_1 = db.Column(db.String(80))
    crew_2 = db.Column(db.String(80))
    crew_3 = db.Column(db.String(80))
    crew_4 = db.Column(db.String(80))
    crew_5 = db.Column(db.String(80))
    crew_6 = db.Column(db.String(80))

    # Remarks (ForeFlight splits Instructor/Pilot comments)
    instructor_comments = db.Column(db.Text)
    pilot_comments = db.Column(db.Text)
    remarks = db.Column(db.Text)
