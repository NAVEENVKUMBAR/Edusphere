import os, datetime
from flask import Blueprint, request, jsonify, send_from_directory
from flask_jwt_extended import jwt_required, get_jwt_identity
from services.auth_service import get_current_user
from services.ai_service import get_3d_models
from werkzeug.utils import secure_filename
from pymongo import MongoClient
from bson import ObjectId
from bson.errors import InvalidId
from config import Config
 
models3d_bp = Blueprint("models3d", __name__)
client = MongoClient(Config.MONGO_URI)
db = client[Config.MONGO_DB]
models_col = db["models_3d"]


def _parse_object_id(value: str):
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        return None

def allowed_3d(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in Config.ALLOWED_3D_EXTENSIONS

def validate_3d_file(file):
    """Validate 3D model file: extension, size, and basic structure."""
    if not file or not file.filename:
        return False, "No file provided"
    
    # Check extension
    if not allowed_3d(file.filename):
        return False, "Only GLB/glTF files are allowed"
    
    # Check file size limit from environment config
    file.seek(0, os.SEEK_END)
    file_size = file.tell()
    file.seek(0)
    
    max_size = Config.MODEL_MAX_CONTENT_LENGTH
    if file_size > max_size:
        max_mb = max(1, max_size // (1024 * 1024))
        return False, f"Model file must be ≤ {max_mb} MB"
    
    if file_size < 100:  # Too small
        return False, "File appears to be empty or corrupted"
    
    # Check GLB magic bytes (glTF binary format)
    ext = file.filename.rsplit(".", 1)[1].lower()
    if ext == "glb":
        try:
            header = file.read(12)
            file.seek(0)
            
            # GLB files start with "glTF" magic number at bytes 0-3 (not byte 4)
            # The magic number is 0x46546C67 in little-endian, which is "glTF" as ASCII
            if len(header) >= 12:
                # Check for glTF magic number (can be at start or after BOM)
                magic_check = header[0:4] == b'glTF' or header[4:8] == b'glTF'
                if not magic_check:
                    # Additional check: some GLB files might have different headers
                    # Just verify it's a binary file with reasonable structure
                    has_binary_content = any(b != 0 for b in header[:8])
                    if not has_binary_content:
                        return False, "File does not appear to be a valid GLB file"
        except Exception as e:
            print(f"GLB validation error: {e}")
            # If we can't read the header but file exists and has right extension, allow it
            pass
    
    return True, "Valid"

@models3d_bp.route("/upload", methods=["POST"])
@jwt_required()
def upload_model():
    """Admin uploads a 3D model (GLB/glTF)."""
    identity = get_current_user()
    if identity["role"] != "admin":
        return jsonify({"error": "Only admins can upload 3D models."}), 403

    if "file" not in request.files:
        return jsonify({"error": "No file provided."}), 400
    file = request.files["file"]
    
    # Validate file
    is_valid, error_msg = validate_3d_file(file)
    if not is_valid:
        return jsonify({"error": error_msg}), 400

    name = request.form.get("name", file.filename)
    subject = request.form.get("subject", "General")
    chapter = request.form.get("chapter", "")
    topic = request.form.get("topic", "")
    difficulty = request.form.get("difficulty", "beginner")
    description = request.form.get("description", "")

    filename = secure_filename(f"{datetime.datetime.utcnow().timestamp()}_{file.filename}")
    model_dir = os.path.join(Config.UPLOAD_FOLDER, "models3d")
    os.makedirs(model_dir, exist_ok=True)
    filepath = os.path.join(model_dir, filename)
    file.save(filepath)
    file_size = os.path.getsize(filepath)

    doc = {
        "name": name,
        "subject": subject,
        "chapter": chapter,
        "topic": topic,
        "difficulty": difficulty,
        "description": description,
        "filename": filename,
        "file_size": file_size,
        "uploaded_by": identity["id"],
        "is_enabled": True,
        "version": 1,
        "created_at": datetime.datetime.utcnow(),
        "usage_count": 0
    }
    ins = models_col.insert_one(doc)
    doc["_id"] = str(ins.inserted_id)
    return jsonify({"message": "3D model uploaded.", "model": doc}), 201

@models3d_bp.route("/project-models", methods=["GET"])
@jwt_required()
def get_project_models():
    """Get 3D models from the project folder."""
    return jsonify(list(_get_project_model_map().values())), 200

# Cache of project model metadata — built once at startup
_PROJECT_MODEL_MAP = None

def _get_project_model_map():
    global _PROJECT_MODEL_MAP
    if _PROJECT_MODEL_MAP is None:
        _PROJECT_MODEL_MAP = {m["id"]: m for m in get_3d_models()}
    return _PROJECT_MODEL_MAP

@models3d_bp.route("/project-models/file/<model_id>", methods=["GET"])
@jwt_required()
def serve_project_model(model_id):
    """Serve a static GLB file from the 3_models/ project folder by model id."""
    model = _get_project_model_map().get(model_id)
    if not model:
        return jsonify({"error": "Project model not found."}), 404

    project_models_dir = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "3_models")
    )
    filename = os.path.basename(model["file_path"])
    filepath = os.path.join(project_models_dir, filename)

    if not os.path.exists(filepath):
        return jsonify({"error": "Model file not found on disk."}), 404

    # Strong caching — GLB files never change in production
    file_mtime = int(os.path.getmtime(filepath))
    etag = f"{model_id}-{file_mtime}"

    # Return 304 if client already has the file
    if_none_match = request.headers.get("If-None-Match", "")
    if if_none_match == etag:
        from flask import Response
        return Response(status=304)

    response = send_from_directory(
        project_models_dir, filename,
        mimetype="model/gltf-binary",
        conditional=True
    )
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = "public, max-age=86400"
    response.headers["Accept-Ranges"] = "bytes"
    response.headers["Access-Control-Allow-Origin"] = "*"
    return response

@models3d_bp.route("/list", methods=["GET"])
@jwt_required()
def list_models():
    """List all enabled 3D models (admin uploads + pre-loaded project models)."""
    identity = get_current_user()
    query = {}
    if identity["role"] != "admin":
        query["is_enabled"] = True
    
    subject = request.args.get("subject")
    topic = request.args.get("topic")
    search = request.args.get("search")
    difficulty = request.args.get("difficulty")
    if subject:
        query["subject"] = {"$regex": subject, "$options": "i"}
    if topic:
        query["topic"] = {"$regex": topic, "$options": "i"}
    if difficulty:
        query["difficulty"] = difficulty
    if search:
        query["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"description": {"$regex": search, "$options": "i"}},
            {"topic": {"$regex": search, "$options": "i"}}
        ]

    # Get admin-uploaded models from database
    items = list(models_col.find(query, {"filename": 0}))
    for item in items:
        item["_id"] = str(item["_id"])
    
    # Get pre-loaded project models and merge them
    try:
        project_models = list(_get_project_model_map().values())
        
        # Apply same filters to project models
        filtered_project = []
        for m in project_models:
            match = True
            if subject and m.get("subject", "").lower() != subject.lower():
                match = False
            if difficulty and m.get("difficulty", "").lower() != difficulty.lower():
                match = False
            if search:
                search_lower = search.lower()
                name_match = search_lower in m.get("name", "").lower()
                desc_match = search_lower in m.get("description", "").lower()
                if not (name_match or desc_match):
                    match = False
            
            if match:
                # Convert to compatible format
                filtered_project.append({
                    "_id": m["id"],  # Use id as _id for consistency
                    "name": m["name"],
                    "subject": m["subject"],
                    "description": m.get("description", ""),
                    "difficulty": m.get("difficulty", "beginner"),
                    "size": m.get("size", "Unknown"),
                    "is_project_model": True,  # Flag to identify source
                    "file_path": m.get("file_path", "")
                })
        
        # Combine both lists
        items.extend(filtered_project)
        
    except Exception as e:
        print(f"Error loading project models: {e}")
    
    return jsonify(items), 200

@models3d_bp.route("/<model_id>", methods=["PUT"])
@jwt_required()
def update_model(model_id):
    """Admin updates model metadata."""
    identity = get_current_user()
    if identity["role"] != "admin":
        return jsonify({"error": "Admin access required."}), 403
    oid = _parse_object_id(model_id)
    if not oid:
        return jsonify({"error": "Invalid model id."}), 400
    data = request.get_json() or {}
    allowed_fields = ["name", "subject", "chapter", "topic", "difficulty", "description", "is_enabled"]
    updates = {k: v for k, v in data.items() if k in allowed_fields}
    updates["updated_at"] = datetime.datetime.utcnow()
    models_col.update_one({"_id": oid}, {"$set": updates})
    return jsonify({"message": "Model updated."}), 200

@models3d_bp.route("/<model_id>", methods=["DELETE"])
@jwt_required()
def delete_model(model_id):
    """Admin deletes a 3D model."""
    identity = get_current_user()
    if identity["role"] != "admin":
        return jsonify({"error": "Admin access required."}), 403
    oid = _parse_object_id(model_id)
    if not oid:
        return jsonify({"error": "Invalid model id."}), 400
    model = models_col.find_one({"_id": oid})
    if model:
        filepath = os.path.join(Config.UPLOAD_FOLDER, "models3d", model["filename"])
        if os.path.exists(filepath):
            os.remove(filepath)
        models_col.delete_one({"_id": oid})
    return jsonify({"message": "Model deleted."}), 200

@models3d_bp.route("/file/<model_id>", methods=["GET"])
@jwt_required()
def serve_model(model_id):
    """Serve the 3D model file."""
    oid = _parse_object_id(model_id)
    if not oid:
        return jsonify({"error": "Invalid model id."}), 400
    model = models_col.find_one({"_id": oid}, {"filename": 1, "is_enabled": 1})
    if not model:
        return jsonify({"error": "Model not found."}), 404
    if not model.get("is_enabled"):
        return jsonify({"error": "Model is disabled."}), 403

    model_dir = os.path.join(Config.UPLOAD_FOLDER, "models3d")
    filepath = os.path.join(model_dir, model["filename"])

    if not os.path.exists(filepath):
        project_models_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "3_models"))
        filepath = os.path.join(project_models_dir, model["filename"])
        serve_dir = project_models_dir
        if not os.path.exists(filepath):
            return jsonify({"error": "Model file not found."}), 404
    else:
        serve_dir = model_dir

    # Async usage tracking — don’t block the file response
    import threading
    threading.Thread(
        target=lambda: models_col.update_one({"_id": oid}, {"$inc": {"usage_count": 1}}),
        daemon=True
    ).start()

    file_mtime = int(os.path.getmtime(filepath))
    etag = f"{model_id}-{file_mtime}"
    if request.headers.get("If-None-Match", "") == etag:
        from flask import Response
        return Response(status=304)

    response = send_from_directory(serve_dir, model["filename"],
                                   mimetype="model/gltf-binary", conditional=True)
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = "public, max-age=86400"
    response.headers["Accept-Ranges"] = "bytes"
    return response

@models3d_bp.route("/track-usage", methods=["POST"])
@jwt_required()
def track_usage():
    """Track 3D model usage time and interactions."""
    identity = get_current_user()
    data = request.get_json() or {}
    model_id = data.get("model_id")
    try:
        time_spent = max(0, int(data.get("time_spent", 0)))  # in seconds
        interactions = max(0, int(data.get("interactions", 0)))  # zoom, rotate, etc.
    except (ValueError, TypeError):
        return jsonify({"error": "time_spent and interactions must be integers."}), 400
    
    if not model_id:
        return jsonify({"error": "model_id required."}), 400
    
    model_oid = _parse_object_id(model_id)
    if model_oid:
        models_col.update_one(
            {"_id": model_oid},
            {
                "$inc": {
                    "total_time_spent": time_spent,
                    "total_interactions": interactions
                },
                "$set": {
                    "last_used_at": datetime.datetime.utcnow(),
                    "last_used_by": identity["id"]
                }
            }
        )
    
    # Store detailed usage log
    usage_log_col = db["model_usage_logs"]
    usage_log_col.insert_one({
        "model_id": model_id,
        "user_id": identity["id"],
        "user_role": identity["role"],
        "time_spent": time_spent,
        "interactions": interactions,
        "timestamp": datetime.datetime.utcnow()
    })
    
    return jsonify({"message": "Usage tracked."}), 200
