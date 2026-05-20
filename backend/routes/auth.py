from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from pymongo import MongoClient
from bson import ObjectId
from config import Config
from services.auth_service import hash_password, check_password, generate_token, validate_email, get_current_user
import datetime
 
auth_bp = Blueprint("auth", __name__)
client = MongoClient(Config.MONGO_URI)
db = client[Config.MONGO_DB]
users = db["users"]

@auth_bp.route("/register", methods=["POST"])
def register():
    """Register Admin only (public endpoint). Admin is pre-seeded; this endpoint is effectively disabled."""
    data = request.get_json()
    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    role = data.get("role", "")

    # Only admin role allowed via public registration — and only if no admin exists yet
    if role != "admin":
        return jsonify({"error": "Self-registration is disabled. Teachers are added by the Admin."}), 403
    if users.find_one({"role": "admin"}):
        return jsonify({"error": "Admin already exists. Only one admin allowed."}), 403
    if not name or not email or not password:
        return jsonify({"error": "Name, email, and password are required."}), 400
    if not validate_email(email):
        return jsonify({"error": "Invalid email format."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400
    if users.find_one({"email": email}):
        return jsonify({"error": "Email already registered."}), 409

    user_doc = {
        "name": name,
        "email": email,
        "password": hash_password(password),
        "role": "admin",
        "created_at": datetime.datetime.utcnow(),
        "is_active": True
    }
    result = users.insert_one(user_doc)
    token = generate_token(str(result.inserted_id), "admin", email)
    return jsonify({
        "message": "Admin registration successful.",
        "token": token,
        "user": {"id": str(result.inserted_id), "name": name, "email": email, "role": "admin"}
    }), 201

@auth_bp.route("/login", methods=["POST"])
def login():
    """Login for all roles."""
    data = request.get_json()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    user = users.find_one({"email": email})
    if not user or not check_password(password, user["password"]):
        return jsonify({"error": "Invalid email or password."}), 401
    if not user.get("is_active", True):
        return jsonify({"error": "Account has been deactivated."}), 403

    token = generate_token(str(user["_id"]), user["role"], email)
    return jsonify({
        "token": token,
        "user": {
            "id": str(user["_id"]),
            "name": user["name"],
            "email": user["email"],
            "role": user["role"]
        }
    }), 200

@auth_bp.route("/admin/add-teacher", methods=["POST"])
@jwt_required()
def add_teacher():
    """Admin adds a teacher. Auto-generates email and password from the teacher's name."""
    identity = get_current_user()
    if identity["role"] != "admin":
        return jsonify({"error": "Admin access required."}), 403

    data = request.get_json()
    name = data.get("name", "").strip()
    if not name:
        return jsonify({"error": "Teacher name is required."}), 400

    # Auto-generate credentials
    first_name = name.split()[0]
    # Password: FirstName@2026 (first letter capitalised)
    password_plain = first_name[0].upper() + first_name[1:].lower() + "@2026"
    # Email: firstname@edusphere.com (lowercase), handle conflicts
    base_email = first_name.lower() + "@edusphere.com"
    email = base_email
    counter = 1
    while users.find_one({"email": email}):
        email = first_name.lower() + str(counter) + "@edusphere.com"
        counter += 1

    teacher_doc = {
        "name": name,
        "email": email,
        "password": hash_password(password_plain),
        "role": "teacher",
        "created_at": datetime.datetime.utcnow(),
        "is_active": True
    }
    result = users.insert_one(teacher_doc)
    return jsonify({
        "message": "Teacher account created successfully.",
        "teacher": {
            "id": str(result.inserted_id),
            "name": name,
            "email": email,
            "password": password_plain   # Returned once so admin can share it
        }
    }), 201

@auth_bp.route("/create-student", methods=["POST"])
@jwt_required()
def create_student():
    """Teacher creates a student account."""
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can create student accounts."}), 403

    data = request.get_json()
    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    classroom_id = data.get("classroom_id", "")
    grade = data.get("grade", "").strip()

    if not name or not email or not password:
        return jsonify({"error": "Name, email, and password are required."}), 400
    if not grade:
        return jsonify({"error": "Student grade is required."}), 400
    if users.find_one({"email": email}):
        return jsonify({"error": "Email already registered."}), 409

    student_doc = {
        "name": name,
        "email": email,
        "password": hash_password(password),
        "role": "student",
        "grade": grade,
        "teacher_id": identity["id"],
        "classroom_id": classroom_id,
        "created_at": datetime.datetime.utcnow(),
        "is_active": True
    }
    result = users.insert_one(student_doc)
    return jsonify({
        "message": "Student account created.",
        "student": {"id": str(result.inserted_id), "name": name, "email": email, "grade": grade}
    }), 201

@auth_bp.route("/me", methods=["GET"])
@jwt_required()
def me():
    """Get current logged-in user info."""
    identity = get_current_user()
    user = users.find_one({"_id": ObjectId(identity["id"])})
    if not user:
        return jsonify({"error": "User not found."}), 404
    return jsonify({
        "id": str(user["_id"]),
        "name": user["name"],
        "email": user["email"],
        "role": user["role"]
    }), 200

@auth_bp.route("/users", methods=["GET"])
@jwt_required()
def list_users():
    """Admin: list all users."""
    identity = get_current_user()
    if identity["role"] != "admin":
        return jsonify({"error": "Admin access required."}), 403
    all_users = list(users.find({}, {"password": 0}))
    for u in all_users:
        u["_id"] = str(u["_id"])
    return jsonify(all_users), 200

@auth_bp.route("/users/<user_id>/toggle", methods=["PUT"])
@jwt_required()
def toggle_user(user_id):
    """Admin: activate/deactivate user."""
    identity = get_current_user()
    if identity["role"] != "admin":
        return jsonify({"error": "Admin access required."}), 403
    user = users.find_one({"_id": ObjectId(user_id)})
    if not user:
        return jsonify({"error": "User not found."}), 404
    new_status = not user.get("is_active", True)
    users.update_one({"_id": ObjectId(user_id)}, {"$set": {"is_active": new_status}})
    return jsonify({"message": f"User {'activated' if new_status else 'deactivated'}.", "is_active": new_status}), 200

