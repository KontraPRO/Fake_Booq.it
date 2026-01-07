from flask import Blueprint, jsonify, request, current_app, make_response
from dateutil import parser as date_parser
from sqlalchemy import or_, and_
from .models import db, Reservation, get_current_time
from .auth import require_auth
import uuid

main_bp = Blueprint('main', __name__)

# --- HELPER ---
def error_resp(code, msg, status=400):
    return make_response(jsonify({
        "errors": [{"code": code, "message": msg}],
        "trace": str(uuid.uuid4())
    }), status)

# --- STATUS & HEALTH (10% Read API) ---
@main_bp.route('/api/v3/reservations/status', methods=['GET'])
def get_status():
    return jsonify({"authors": ["Felix Miller", "Nik Wachsmann", "Ben Stahl"], "api_version": "0.0.1"})

@main_bp.route('/api/v3/reservations/health', methods=['GET'])
def get_health():
    # Check DB Connection
    try:
        db.session.execute(db.text("SELECT 1"))
        return jsonify({
            "live": True,
            "ready": True,
            "databases": {
                "assets": {
                    "connected": True
                }
            }
        })
    except Exception as e:
        current_app.logger.error("Health check failed", extra={"error": str(e)})
        return error_resp("service_unavailable", "Database check failed", 503)

@main_bp.route('/api/v3/reservations/health/live', methods=['GET'])
def get_liveness():
    # Eine Liveness-Probe prüft normalerweise nur, ob der Webserver antwortet.
    # Sie führt keine schweren Datenbank-Abfragen aus.
    try:
        return jsonify({
            "live": True
        })
    except Exception as e:
        current_app.logger.error("Liveness check failed", extra={"error": str(e)})
        return error_resp("service_unavailable", "Liveness check failed", 503)

@main_bp.route('/api/v3/reservations/health/ready', methods=['GET'])
def get_readiness():
    # Eine Readiness-Probe prüft, ob der Service bereit ist, Anfragen zu verarbeiten.
    # Hierzu gehört auch die Datenbank-Verbindung.
    try:
        db.session.execute(db.text("SELECT 1"))
        return jsonify({
            "ready": True,
        })
    except Exception as e:
        current_app.logger.error("Readiness check failed", extra={"error": str(e)})
        return error_resp("service_unavailable", "Readiness check failed", 503)

# --- RESERVATIONS ---
@main_bp.route('/api/v3/reservations/reservations', methods=['GET'])
def get_reservations():
    # Query Params
    include_deleted = request.args.get('include_deleted', 'false').lower() == 'true'
    room_id = request.args.get('room_id')
    before = request.args.get('before')
    after = request.args.get('after')
    
    query = Reservation.query

    if not include_deleted:
        query = query.filter(Reservation.deleted_at == None)
    
    if room_id:
        query = query.filter(Reservation.room_id == room_id)

    # Pagination / Limits sollten hier noch hin, aber für Basic reicht's
    results = [r.to_dict() for r in query.all()]
    return jsonify({"reservations": results})

@main_bp.route('/api/v3/reservations/reservations', methods=['POST'])
def create_reservation():
    data = request.json
    try:
        req_from = date_parser.parse(data['from']).date()
        req_to = date_parser.parse(data['to']).date()
        room_id = uuid.UUID(data['room_id'])
        
        if req_from >= req_to:
            return error_resp("bad_request", "From must be before To")
    except Exception:
        return error_resp("bad_request", "Invalid Input")

    # Overlap Check via DB (SQLAlchemy)
    overlap = Reservation.query.filter(
        Reservation.room_id == room_id,
        Reservation.deleted_at == None,
        Reservation.start_date < req_to,
        Reservation.end_date > req_from
    ).first()

    if overlap:
        return error_resp("bad_request", "Overlap detected")

    new_res = Reservation(
        room_id=room_id,
        start_date=req_from,
        end_date=req_to
    )
    db.session.add(new_res)
    db.session.commit()

    # --- AUDIT LOGGING (5% Logging) ---
    current_app.logger.info("Reservation created", extra={
        "action": "CREATE",
        "object_type": "reservation",
        "object_id": new_res.id,
        "user_id": getattr(request, 'user_id', 'anonymous')
    })

    resp = make_response(jsonify(new_res.to_dict()), 201)
    resp.headers['Location'] = f"/api/v3/reservations/reservations/{new_res.id}"
    return resp

@main_bp.route('/api/v3/reservations/reservations/<string:res_id>', methods=['GET'])
def get_reservation(res_id):
    try:
        valid_uuid = uuid.UUID(res_id)
    except ValueError:
        # Ungültige UUID
        return error_resp("not_found", "Not found", 404)

    res = Reservation.query.get(valid_uuid)
    
    if not res or res.deleted_at:
        # Ungültige Reservation ID
        return error_resp("not_found", "Not found", 404)
        
    return jsonify(res.to_dict())

@main_bp.route('/api/v3/reservations/reservations/<string:res_id>', methods=['DELETE'])
@require_auth
def delete_reservation(res_id):
    permanent = request.args.get('permanent', 'false').lower() == 'true'
    res = Reservation.query.get(res_id)

    if not res or (res.deleted_at and not permanent):
         return error_resp("not_found", "Not found", 404)

    if permanent:
        db.session.delete(res)
        action = "DELETE_PERMANENT"
    else:
        res.deleted_at = get_current_time()
        action = "SOFT_DELETE"
    
    db.session.commit()

    # Audit Log
    current_app.logger.info("Reservation deleted", extra={
        "action": action,
        "object_type": "reservation",
        "object_id": res_id,
        "user_id": getattr(request, 'user_id', 'anonymous')
    })

    return '', 204