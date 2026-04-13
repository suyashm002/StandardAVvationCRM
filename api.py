"""REST API for the Android companion app to sync flight data."""

from datetime import date, datetime

from flask import Blueprint, jsonify, request
from werkzeug.security import check_password_hash

from models import Aircraft, FlightLog, Instructor, Student, User, db

api = Blueprint("api", __name__, url_prefix="/api")


def _auth():
    """Simple token-less auth via Basic Auth for the companion app."""
    auth = request.authorization
    if not auth:
        return None
    user = User.query.filter_by(username=auth.username).first()
    if user and user.check_password(auth.password):
        return user
    return None


@api.route("/ping")
def ping():
    return jsonify(status="ok", server="Aviation Logbook")


@api.route("/students", methods=["GET"])
def list_students():
    if not _auth():
        return jsonify(error="Unauthorized"), 401
    students = Student.query.order_by(Student.last_name).all()
    return jsonify([
        {"id": s.id, "name": s.full_name, "course": s.current_course}
        for s in students
    ])


@api.route("/aircraft", methods=["GET"])
def list_aircraft():
    if not _auth():
        return jsonify(error="Unauthorized"), 401
    planes = Aircraft.query.filter_by(status="Airworthy").order_by(Aircraft.tail_number).all()
    return jsonify([
        {"id": a.id, "tail_number": a.tail_number, "make": a.make, "model": a.model}
        for a in planes
    ])


@api.route("/flights", methods=["POST"])
def create_flight():
    """Receive a flight record from the Android app."""
    user = _auth()
    if not user:
        return jsonify(error="Unauthorized"), 401

    data = request.get_json()
    if not data:
        return jsonify(error="No JSON body"), 400

    required = ["student_id", "aircraft_id", "flight_date", "departure_airport",
                 "arrival_airport", "total_time"]
    missing = [f for f in required if f not in data]
    if missing:
        return jsonify(error=f"Missing fields: {missing}"), 400

    log = FlightLog(
        student_id=data["student_id"],
        aircraft_id=data["aircraft_id"],
        flight_date=datetime.strptime(data["flight_date"], "%Y-%m-%d").date(),
        departure_airport=data["departure_airport"].upper(),
        arrival_airport=data["arrival_airport"].upper(),
        total_time=float(data["total_time"]),
        departure_time=data.get("departure_time"),
        arrival_time=data.get("arrival_time"),
        route=data.get("route"),
        instructor_name=data.get("instructor_name"),
        instructor_cert_no=data.get("instructor_cert_no"),
        pic_time=data.get("pic_time", 0),
        sic_time=data.get("sic_time", 0),
        dual_received=data.get("dual_received", 0),
        solo_time=data.get("solo_time", 0),
        cross_country=data.get("cross_country", 0),
        night_time=data.get("night_time", 0),
        actual_instrument=data.get("actual_instrument", 0),
        simulated_instrument=data.get("simulated_instrument", 0),
        ground_training=data.get("ground_training", 0),
        day_landings=data.get("day_landings", 0),
        night_landings=data.get("night_landings", 0),
        touch_and_go=data.get("touch_and_go", 0),
        num_approaches=data.get("num_approaches", 0),
        approach_types=data.get("approach_types"),
        holds=data.get("holds", 0),
        flight_conditions=data.get("flight_conditions", "VFR"),
        weather=data.get("weather"),
        wind=data.get("wind"),
        temperature_c=data.get("temperature_c"),
        visibility_sm=data.get("visibility_sm"),
        lesson_number=data.get("lesson_number"),
        maneuvers=data.get("maneuvers"),
        lesson_grade=data.get("lesson_grade"),
        remarks=data.get("remarks"),
    )
    db.session.add(log)
    db.session.commit()
    return jsonify(id=log.id, status="created"), 201


@api.route("/flights/<int:fid>/track", methods=["POST"])
def upload_track(fid):
    """Receive GPS track points for a flight (array of {lat, lon, alt, speed, time})."""
    user = _auth()
    if not user:
        return jsonify(error="Unauthorized"), 401

    log = db.session.get(FlightLog, fid)
    if not log:
        return jsonify(error="Flight not found"), 404

    data = request.get_json()
    if not data or "track" not in data:
        return jsonify(error="Expected JSON with 'track' array"), 400

    # Store as GPX in remarks for now (simple approach)
    points = data["track"]
    gpx_lines = ['<?xml version="1.0"?>', '<gpx version="1.1">',
                 f'<trk><name>Flight {fid}</name><trkseg>']
    for pt in points:
        gpx_lines.append(
            f'<trkpt lat="{pt["lat"]}" lon="{pt["lon"]}">'
            f'<ele>{pt.get("alt", 0)}</ele>'
            f'<time>{pt.get("time", "")}</time>'
            f'<speed>{pt.get("speed", 0)}</speed>'
            f'</trkpt>'
        )
    gpx_lines.extend(['</trkseg></trk>', '</gpx>'])

    # Save GPX to a file
    import os
    tracks_dir = os.path.join(os.path.dirname(__file__), "tracks")
    os.makedirs(tracks_dir, exist_ok=True)
    gpx_path = os.path.join(tracks_dir, f"flight_{fid}.gpx")
    with open(gpx_path, "w") as f:
        f.write("\n".join(gpx_lines))

    return jsonify(status="track_saved", file=f"flight_{fid}.gpx"), 200


# ── Auto-fill endpoints (no auth required — internal use) ───────
@api.route("/aircraft_defaults/<int:aid>")
def aircraft_defaults(aid):
    """Return aircraft details for auto-fill on the flight form."""
    a = db.session.get(Aircraft, aid)
    if not a:
        return jsonify(error="Not found"), 404
    return jsonify(
        tail_number=a.tail_number,
        make=a.make,
        model=a.model,
        category=a.category,
        engine_class=a.engine_class,
        is_complex=a.is_complex,
        is_high_performance=a.is_high_performance,
        is_taa=a.is_taa,
        rental_rate_wet=a.rental_rate_wet or 0,
        rental_rate_dry=a.rental_rate_dry or 0,
    )


@api.route("/instructor_defaults/<int:iid>")
def instructor_defaults(iid):
    """Return instructor details for auto-fill."""
    i = db.session.get(Instructor, iid)
    if not i:
        return jsonify(error="Not found"), 404
    return jsonify(
        full_name=i.full_name,
        certificate_number=i.certificate_number,
        certificate_type=i.certificate_type,
        hourly_rate=i.hourly_rate or 0,
    )


@api.route("/cost_estimate")
def cost_estimate():
    """Calculate estimated cost for a flight."""
    from flask import request as req
    aid = req.args.get("aircraft_id", type=int, default=0)
    iid = req.args.get("instructor_id", type=int, default=0)
    tt = req.args.get("total_time", type=float, default=0)

    aircraft_cost = 0
    instructor_cost = 0

    if aid:
        a = db.session.get(Aircraft, aid)
        if a and a.rental_rate_wet:
            aircraft_cost = tt * a.rental_rate_wet
    if iid:
        i = db.session.get(Instructor, iid)
        if i and i.hourly_rate:
            instructor_cost = tt * i.hourly_rate

    return jsonify(
        aircraft_cost=round(aircraft_cost, 2),
        instructor_cost=round(instructor_cost, 2),
        total_cost=round(aircraft_cost + instructor_cost, 2),
    )
