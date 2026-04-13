from wtforms import (
    BooleanField,
    DateField,
    FloatField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    TextAreaField,
    validators,
)
from flask_wtf import FlaskForm


class LoginForm(FlaskForm):
    username = StringField("Username", [validators.DataRequired()])
    password = PasswordField("Password", [validators.DataRequired()])


class StudentForm(FlaskForm):
    first_name = StringField("First Name", [validators.DataRequired()])
    last_name = StringField("Last Name", [validators.DataRequired()])
    date_of_birth = DateField("Date of Birth", [validators.Optional()])
    email = StringField("Email", [validators.Optional(), validators.Email()])
    phone = StringField("Phone")
    address = TextAreaField("Address")
    student_pilot_cert = StringField("Student Pilot Certificate #")
    medical_class = SelectField(
        "Medical Class",
        choices=[("", "---"), ("1", "Class 1"), ("2", "Class 2"), ("3", "Class 3")],
        validators=[validators.Optional()],
    )
    medical_expiry = DateField("Medical Expiry", [validators.Optional()])
    enrollment_date = DateField("Enrollment Date", [validators.Optional()])
    current_course = SelectField(
        "Current Course",
        choices=[
            ("", "---"),
            ("PPL", "Private Pilot (PPL)"),
            ("IR", "Instrument Rating (IR)"),
            ("CPL", "Commercial Pilot (CPL)"),
            ("CFI", "Flight Instructor (CFI)"),
            ("ATP", "Airline Transport (ATP)"),
            ("Sport", "Sport Pilot"),
        ],
        validators=[validators.Optional()],
    )
    emergency_contact_name = StringField("Emergency Contact Name")
    emergency_contact_phone = StringField("Emergency Contact Phone")
    notes = TextAreaField("Notes")


class InstructorForm(FlaskForm):
    first_name = StringField("First Name", [validators.DataRequired()])
    last_name = StringField("Last Name", [validators.DataRequired()])
    email = StringField("Email", [validators.Optional(), validators.Email()])
    phone = StringField("Phone")
    certificate_number = StringField("Certificate #")
    certificate_type = SelectField(
        "Certificate Type",
        choices=[
            ("", "---"),
            ("CFI", "CFI"),
            ("CFII", "CFII"),
            ("MEI", "MEI"),
            ("CFI/CFII", "CFI/CFII"),
            ("CFI/CFII/MEI", "CFI/CFII/MEI"),
            ("ATP", "ATP Instructor"),
        ],
        validators=[validators.Optional()],
    )
    certificate_expiry = DateField("Certificate Expiry", [validators.Optional()])
    medical_class = SelectField(
        "Medical Class",
        choices=[("", "---"), ("1", "Class 1"), ("2", "Class 2"), ("3", "Class 3")],
        validators=[validators.Optional()],
    )
    medical_expiry = DateField("Medical Expiry", [validators.Optional()])
    hire_date = DateField("Hire Date", [validators.Optional()])
    hourly_rate = FloatField("Hourly Rate", [validators.Optional()])
    notes = TextAreaField("Notes")


class AircraftForm(FlaskForm):
    tail_number = StringField("Tail Number", [validators.DataRequired()])
    make = StringField("Make", [validators.DataRequired()])
    model = StringField("Model", [validators.DataRequired()])
    year = IntegerField("Year", [validators.Optional()])
    category = SelectField(
        "Category",
        choices=[("Airplane", "Airplane"), ("Rotorcraft", "Rotorcraft"), ("Glider", "Glider")],
    )
    engine_class = SelectField(
        "Class",
        choices=[
            ("Single-Engine Land", "Single-Engine Land (SEL)"),
            ("Multi-Engine Land", "Multi-Engine Land (MEL)"),
            ("Single-Engine Sea", "Single-Engine Sea (SES)"),
            ("Multi-Engine Sea", "Multi-Engine Sea (MES)"),
        ],
    )
    engine_type = SelectField(
        "Engine Type",
        choices=[("Piston", "Piston"), ("Turbine", "Turbine"), ("Electric", "Electric")],
    )
    is_complex = BooleanField("Complex")
    is_high_performance = BooleanField("High Performance")
    is_taa = BooleanField("TAA (Technically Advanced)")
    equipment = TextAreaField("Equipment (GPS, autopilot, etc.)")
    rental_rate_wet = FloatField("Rental Rate Wet ($/hr)", [validators.Optional()])
    rental_rate_dry = FloatField("Rental Rate Dry ($/hr)", [validators.Optional()])
    status = SelectField(
        "Status",
        choices=[
            ("Airworthy", "Airworthy"),
            ("Maintenance", "In Maintenance"),
            ("Grounded", "Grounded"),
        ],
    )
    next_annual_date = DateField("Next Annual Inspection", [validators.Optional()])
    next_100hr = FloatField("100-hr Due at Hobbs", [validators.Optional()])
    current_hobbs = FloatField("Current Hobbs", [validators.Optional()])
    last_oil_change_hobbs = FloatField("Last Oil Change (Hobbs)", [validators.Optional()])
    oil_change_interval = FloatField("Oil Change Interval (hrs)", [validators.Optional()])
    notes = TextAreaField("Notes")


class FlightLogForm(FlaskForm):
    student_id = SelectField("Student", coerce=int, validators=[validators.DataRequired()])
    aircraft_id = SelectField("Aircraft", coerce=int, validators=[validators.DataRequired()])
    instructor_id = SelectField("Instructor", coerce=int, validators=[validators.Optional()])

    flight_date = DateField("Flight Date", [validators.DataRequired()])
    departure_airport = StringField("Departure Airport (ICAO)", [validators.DataRequired()])
    arrival_airport = StringField("Arrival Airport (ICAO)", [validators.DataRequired()])
    route = StringField("Route / Waypoints")

    departure_time = StringField("Time Out (HH:MM)")
    arrival_time = StringField("Time In (HH:MM)")
    on_duty = StringField("On Duty (HH:MM)")
    off_duty = StringField("Off Duty (HH:MM)")
    duty_hours = FloatField("Duty Hours (for KCAA)", [validators.Optional()])
    distance_nm = FloatField("Distance (NM)", [validators.Optional()])

    total_time = FloatField("Total Flight Time (hrs)", [validators.DataRequired()])
    pic_time = FloatField("PIC", [validators.Optional()])
    sic_time = FloatField("SIC", [validators.Optional()])
    dual_received = FloatField("Dual Received", [validators.Optional()])
    dual_given = FloatField("Dual Given", [validators.Optional()])
    solo_time = FloatField("Solo", [validators.Optional()])
    cross_country = FloatField("Cross-Country", [validators.Optional()])
    night_time = FloatField("Night", [validators.Optional()])
    actual_instrument = FloatField("Actual Instrument", [validators.Optional()])
    simulated_instrument = FloatField("Simulated Instrument", [validators.Optional()])
    simulated_flight = FloatField("Simulated Flight (Sim/FTD)", [validators.Optional()])
    ground_training = FloatField("Ground Training", [validators.Optional()])
    cfi_time = FloatField("CFI Time", [validators.Optional()])

    hobbs_start = FloatField("Hobbs Start", [validators.Optional()])
    hobbs_end = FloatField("Hobbs End", [validators.Optional()])
    tach_start = FloatField("Tach Start", [validators.Optional()])
    tach_end = FloatField("Tach End", [validators.Optional()])

    day_takeoffs = IntegerField("Day Takeoffs", [validators.Optional()])
    day_landings = IntegerField("Day Landings", [validators.Optional()])
    night_takeoffs = IntegerField("Night Takeoffs", [validators.Optional()])
    night_landings = IntegerField("Night Landings", [validators.Optional()])
    all_landings = IntegerField("All Landings (incl. T&G)", [validators.Optional()])
    touch_and_go = IntegerField("Touch & Go", [validators.Optional()])

    num_approaches = IntegerField("# Approaches", [validators.Optional()])
    approach_types = StringField("Approach Types (summary)")
    approach_1 = StringField("Approach 1")
    approach_2 = StringField("Approach 2")
    approach_3 = StringField("Approach 3")
    approach_4 = StringField("Approach 4")
    approach_5 = StringField("Approach 5")
    approach_6 = StringField("Approach 6")
    holds = IntegerField("Holds", [validators.Optional()])

    flight_conditions = SelectField(
        "Flight Rules", choices=[("VFR", "VFR"), ("IFR", "IFR")]
    )
    weather = StringField("Weather / METAR")
    wind = StringField("Wind (e.g. 270@12G18)")
    temperature_c = IntegerField("Temperature (C)", [validators.Optional()])
    visibility_sm = FloatField("Visibility (SM)", [validators.Optional()])

    lesson_number = StringField("Lesson #")
    maneuvers = TextAreaField("Maneuvers Performed")
    lesson_grade = SelectField(
        "Lesson Grade",
        choices=[
            ("", "---"),
            ("Satisfactory", "Satisfactory"),
            ("Unsatisfactory", "Unsatisfactory"),
            ("Incomplete", "Incomplete"),
        ],
        validators=[validators.Optional()],
    )
    is_stage_check = BooleanField("Stage Check")
    stage_check_result = SelectField(
        "Stage Check Result",
        choices=[("", "---"), ("Pass", "Pass"), ("Fail", "Fail")],
        validators=[validators.Optional()],
    )
    flight_review = BooleanField("Flight Review (BFR)")
    checkride = BooleanField("Checkride")
    ipc = BooleanField("IPC (Instrument Proficiency Check)")

    crew_1 = StringField("Crew / Passenger 1")
    crew_2 = StringField("Crew / Passenger 2")
    crew_3 = StringField("Crew / Passenger 3")
    crew_4 = StringField("Crew / Passenger 4")
    crew_5 = StringField("Crew / Passenger 5")
    crew_6 = StringField("Crew / Passenger 6")

    instructor_comments = TextAreaField("Instructor Comments")
    pilot_comments = TextAreaField("Pilot Comments")
    remarks = TextAreaField("Remarks / Endorsements")
