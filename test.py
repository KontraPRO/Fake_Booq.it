import uuid
import re
from datetime import datetime, date, timezone
from flask import Flask, jsonify, request, abort, make_response
from flask_cors import CORS
from dateutil import parser as date_parser

app = Flask(__name__)
# Aktiviert CORS wie in der Spec gefordert
CORS(app) 

# ------------------------------------------------------------------------------
# MOCK DATABASE (In-Memory)
# In einer echten App würdest du hier SQLAlchemy oder PyMongo nutzen.
# Struktur: { "uuid-string": { ...reservation object... } }
# ------------------------------------------------------------------------------
reservations_db = {}

# ------------------------------------------------------------------------------
# HELPER FUNCTIONS
# ------------------------------------------------------------------------------

def get_current_time():
    """Gibt aktuelle Zeit im RFC3339 Format zurück (für deleted_at)"""
    return datetime.now(timezone.utc).isoformat()

def is_valid_uuid(val):
    try:
        uuid.UUID(str(val))
        return True
    except ValueError:
        return False

def validate_reservation_prototype(data):
    """Prüft, ob die Eingabedaten dem Prototype entsprechen"""
    if not data:
        return False, "No data provided"
    
    required = ['from', 'to', 'room_id']
    for field in required:
        if field not in data:
            return False, f"Missing field: {field}"
    
    if not is_valid_uuid(data['room_id']):
        return False, "Invalid room_id format"

    # Datums-Validierung
    try:
        from_date = date_parser.parse(data['from']).date()
        to_date = date_parser.parse(data['to']).date()
        
        if from_date >= to_date:
             return False, "'from' date must be before 'to' date"
    except Exception:
        return False, "Invalid date format"

    return True, None

def check_overlap(room_id, start_date, end_date, exclude_id=None):
    """
    Prüft, ob sich Reservierungen für einen Raum überschneiden.
    Spec: reservations on rooms MUST NOT overleap
    """
    start = date_parser.parse(start_date).date()
    end = date_parser.parse(end_date).date()

    for res in reservations_db.values():
        # Ignoriere gelöschte Reservierungen bei der Konfliktprüfung
        if res.get('deleted_at'):
            continue
        
        # Ignoriere die Reservierung selbst (bei Updates)
        if exclude_id and res['id'] == exclude_id:
            continue

        if res['room_id'] == room_id:
            res_start = date_parser.parse(res['from']).date()
            res_end = date_parser.parse(res['to']).date()

            # Logik: (StartA < EndB) und (EndA > StartB) bedeutet Überlappung
            if start < res_end and end > res_start:
                return True
    return False

# Dummy Decorator für Auth (Spec hat OAuth2 definiert)
def require_auth(f):
    def wrapper(*args, **kwargs):
        # Hier würde die Token-Validierung stattfinden
        # if not valid_token: return error_response("not_authorized", 401)
        return f(*args, **kwargs)
    wrapper.__name__ = f.__name__
    return wrapper

def error_response(code, message, status=400):
    return make_response(jsonify({
        "errors": [{
            "code": code,
            "message": message
        }],
        "trace": str(uuid.uuid4())
    }), status)

# ------------------------------------------------------------------------------
# ROUTES: STATUS & HEALTH
# ------------------------------------------------------------------------------

@app.route('/api/v3/reservations/status', methods=['GET'])
def get_status():
    return jsonify({
        "authors": ["Generative AI Assistant", "dh@blaimi.de"],
        "api_version": "3.0.1"
    })

@app.route('/api/v3/reservations/health', methods=['GET'])
def get_health():
    # Einfache Logik: Da DB im Speicher ist, sind wir immer live & ready
    return jsonify({
        "live": True,
        "ready": True,
        "details": "In-Memory database operational"
    })

@app.route('/api/v3/reservations/health/live', methods=['GET'])
def get_health_live():
    return jsonify({"live": True})

@app.route('/api/v3/reservations/health/ready', methods=['GET'])
def get_health_ready():
    return jsonify({"ready": True})

# ------------------------------------------------------------------------------
# ROUTES: RESERVATIONS
# ------------------------------------------------------------------------------

@app.route('/api/v3/reservations/reservations', methods=['GET'])
def get_reservations():
    # Query Parameters
    include_deleted = request.args.get('include_deleted', 'false').lower() == 'true'
    room_filter = request.args.get('room_id')
    before_str = request.args.get('before')
    after_str = request.args.get('after')

    results = []

    for res in reservations_db.values():
        # 1. Deleted Filter
        if not include_deleted and res.get('deleted_at'):
            continue
        
        # 2. Room Filter
        if room_filter and res['room_id'] != room_filter:
            continue

        # 3. Date Range Filter (Overlap Logic aus der Spec ASCII Art)
        # request ?after=16 -> returns everything that ends AFTER 16 (res['to'] > after)
        # request ?before=18 -> returns everything that starts BEFORE 18 (res['from'] < before)
        
        try:
            res_from = date_parser.parse(res['from']).date()
            res_to = date_parser.parse(res['to']).date()

            if after_str:
                after_date = date_parser.parse(after_str).date()
                # Spec: filter where query:after < reservation:to
                if not (after_date < res_to):
                    continue
            
            if before_str:
                before_date = date_parser.parse(before_str).date()
                # Spec: filter where query:before > reservation:from
                if not (before_date > res_from):
                    continue

        except ValueError:
             return error_response("bad_request", "Invalid date format in query params")

        results.append(res)

    return jsonify({"reservations": results})

@app.route('/api/v3/reservations/reservations', methods=['POST'])
def create_reservation():
    data = request.json
    is_valid, msg = validate_reservation_prototype(data)
    if not is_valid:
        return error_response("bad_request", msg)

    # Check Overlap
    if check_overlap(data['room_id'], data['from'], data['to']):
         return error_response("bad_request", "Room is already booked for this timeframe")

    new_id = str(uuid.uuid4())
    new_res = {
        "id": new_id,
        "from": data['from'],
        "to": data['to'],
        "room_id": data['room_id']
    }

    reservations_db[new_id] = new_res
    
    response = make_response(jsonify(new_res), 201)
    response.headers['Location'] = f"/api/v3/reservations/reservations/{new_id}"
    return response

@app.route('/api/v3/reservations/reservations/<string:res_id>', methods=['GET'])
def get_reservation(res_id):
    if not is_valid_uuid(res_id):
        return error_response("bad_request", "Invalid UUID format")

    res = reservations_db.get(res_id)
    if not res:
        return error_response("not_found", "Reservation not found", 404)
    
    return jsonify(res)

@app.route('/api/v3/reservations/reservations/<string:res_id>', methods=['PUT'])
@require_auth # Spec sagt Auth required if exists
def replace_reservation(res_id):
    if not is_valid_uuid(res_id):
        return error_response("bad_request", "Invalid UUID format")

    data = request.json
    is_valid, msg = validate_reservation_prototype(data)
    if not is_valid:
        return error_response("bad_request", msg)

    exists = res_id in reservations_db
    existing_res = reservations_db.get(res_id)

    # RESTORE LOGIC: Wenn deleted_at explizit null ist
    is_restore = 'deleted_at' in data and data['deleted_at'] is None
    
    if exists and existing_res.get('deleted_at') and not is_restore:
        return error_response("bad_request", "Reservation is deleted. Use deleted_at: null to restore.")

    # Check Overlap (exclude self if updating)
    if check_overlap(data['room_id'], data['from'], data['to'], exclude_id=res_id):
        return error_response("bad_request", "Room is already booked for this timeframe")

    # Update or Create object
    new_res = {
        "id": res_id,
        "from": data['from'],
        "to": data['to'],
        "room_id": data['room_id']
    }

    # Falls Restore, sicherstellen, dass deleted_at weg ist (ist in new_res eh nicht drin)
    # Falls es vorher existierte, behalten wir die ID (ist eh die gleiche)
    
    reservations_db[res_id] = new_res

    if exists:
        return jsonify(new_res)
    else:
        response = make_response(jsonify(new_res), 201)
        response.headers['Location'] = f"/api/v3/reservations/reservations/{res_id}"
        return response

@app.route('/api/v3/reservations/reservations/<string:res_id>', methods=['DELETE'])
@require_auth
def delete_reservation(res_id):
    if not is_valid_uuid(res_id):
        return error_response("bad_request", "Invalid UUID format")

    permanent = request.args.get('permanent', 'false').lower() == 'true'
    
    res = reservations_db.get(res_id)
    
    # Spec: 404 if not found OR already deleted (und nicht permanent angefordert, könnte man diskutieren)
    # Hier einfache Interpretation: Wenn weg oder schon soft-deleted, dann 404
    if not res or (res.get('deleted_at') and not permanent):
        return error_response("not_found", "Reservation not found or already deleted", 404)

    if permanent:
        del reservations_db[res_id]
    else:
        # Soft Delete
        res['deleted_at'] = get_current_time()
        reservations_db[res_id] = res

    return '', 204

if __name__ == '__main__':
    # Startet auf Port 9090 wie in der Spec 'servers' Sektion angedeutet (default kind installation)
    app.run(host='0.0.0.0', port=9099, debug=True)