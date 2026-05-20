import datetime
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from services.auth_service import get_current_user
from pymongo import MongoClient
from bson import ObjectId
from config import Config
 
classroom_bp = Blueprint("classroom", __name__)
client = MongoClient(Config.MONGO_URI)
db = client[Config.MONGO_DB]
classrooms_col  = db["classrooms"]
users_col       = db["users"]
attendance_col  = db["attendance"]


# ─── helpers ─────────────────────────────────────────────────────────────────
def _teacher_owns(cls, identity):
    return cls and cls.get("teacher_id") == identity["id"]


# ─── Classrooms CRUD ─────────────────────────────────────────────────────────

@classroom_bp.route("/create", methods=["POST"])
@jwt_required()
def create_classroom():
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can create classrooms."}), 403
    data = request.get_json()
    subject = data.get("subject", "General").strip()
    grade = data.get("grade", "").strip()
    
    # Check for duplicate classroom with same subject and grade
    if subject and grade:
        existing = classrooms_col.find_one({
            "teacher_id": identity["id"],
            "subject": subject,
            "grade": grade
        })
        if existing:
            return jsonify({"error": f"You already have a classroom for {subject} - {grade}. Please use a different subject or grade combination."}), 409
    
    doc = {
        "name":       data.get("name", "My Class"),
        "subject":    subject,
        "grade":      grade,
        "teacher_id": identity["id"],
        "students":   [],
        "created_at": datetime.datetime.utcnow()
    }
    ins = classrooms_col.insert_one(doc)
    doc["_id"] = str(ins.inserted_id)
    return jsonify({"message": "Classroom created.", "classroom": doc}), 201


@classroom_bp.route("/list", methods=["GET"])
@jwt_required()
def list_classrooms():
    identity = get_current_user()
    if identity["role"] == "teacher":
        query = {"teacher_id": identity["id"]}
    elif identity["role"] == "student":
        query = {"students": identity["id"]}
    else:
        query = {}
    items = list(classrooms_col.find(query))
    for item in items:
        item["_id"] = str(item["_id"])
    return jsonify(items), 200


@classroom_bp.route("/<classroom_id>", methods=["GET"])
@jwt_required()
def get_classroom(classroom_id):
    cls = classrooms_col.find_one({"_id": ObjectId(classroom_id)})
    if not cls:
        return jsonify({"error": "Classroom not found."}), 404
    cls["_id"] = str(cls["_id"])
    student_ids = [ObjectId(sid) for sid in cls.get("students", [])]
    students = list(users_col.find({"_id": {"$in": student_ids}}, {"password": 0}))
    for s in students:
        s["_id"] = str(s["_id"])
    cls["student_details"] = students
    return jsonify(cls), 200


@classroom_bp.route("/<classroom_id>", methods=["PUT"])
@jwt_required()
def update_classroom(classroom_id):
    """Edit classroom name / subject / grade."""
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can edit classrooms."}), 403
    cls = classrooms_col.find_one({"_id": ObjectId(classroom_id)})
    if not _teacher_owns(cls, identity):
        return jsonify({"error": "Not found or access denied."}), 404
    data = request.get_json()
    
    # Check for duplicate if subject or grade is being changed
    new_subject = data.get("subject", cls.get("subject", "")).strip()
    new_grade = data.get("grade", cls.get("grade", "")).strip()
    
    if new_subject and new_grade:
        # Only check if subject or grade actually changed
        if new_subject != cls.get("subject") or new_grade != cls.get("grade"):
            existing = classrooms_col.find_one({
                "teacher_id": identity["id"],
                "subject": new_subject,
                "grade": new_grade,
                "_id": {"$ne": ObjectId(classroom_id)}
            })
            if existing:
                return jsonify({"error": f"You already have a classroom for {new_subject} - {new_grade}. Please use a different subject or grade combination."}), 409
    
    updates = {"updated_at": datetime.datetime.utcnow()}
    for field in ("name", "subject", "grade"):
        if field in data:
            updates[field] = data[field].strip() if isinstance(data[field], str) else data[field]
    classrooms_col.update_one({"_id": ObjectId(classroom_id)}, {"$set": updates})
    return jsonify({"message": "Classroom updated."}), 200


@classroom_bp.route("/<classroom_id>", methods=["DELETE"])
@jwt_required()
def delete_classroom(classroom_id):
    """Delete a classroom and its attendance records."""
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can delete classrooms."}), 403
    cls = classrooms_col.find_one({"_id": ObjectId(classroom_id)})
    if not _teacher_owns(cls, identity):
        return jsonify({"error": "Not found or access denied."}), 404
    classrooms_col.delete_one({"_id": ObjectId(classroom_id)})
    attendance_col.delete_many({"classroom_id": classroom_id})
    return jsonify({"message": "Classroom deleted."}), 200


# ─── Student enrolment ────────────────────────────────────────────────────────

@classroom_bp.route("/<classroom_id>/enroll", methods=["POST"])
@jwt_required()
def enroll_student(classroom_id):
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can enroll students."}), 403
    
    data = request.get_json()
    student_id = data.get("student_id")
    
    # Get classroom and student details
    classroom = classrooms_col.find_one({"_id": ObjectId(classroom_id)})
    if not classroom:
        return jsonify({"error": "Classroom not found."}), 404
    
    student = users_col.find_one({"_id": ObjectId(student_id)})
    if not student:
        return jsonify({"error": "Student not found."}), 404
    
    classroom_grade = classroom.get("grade", "").strip()
    classroom_subject = classroom.get("subject", "").strip()
    student_grade = student.get("grade", "").strip()
    
    # Validate: Student grade must match classroom grade
    if classroom_grade and student_grade and classroom_grade != student_grade:
        return jsonify({"error": f"Student grade ({student_grade}) does not match classroom grade ({classroom_grade})."}), 400
    
    # Check if student is already enrolled in this specific classroom
    if student_id in classroom.get("students", []):
        return jsonify({"error": "Student is already enrolled in this classroom."}), 409
    
    # Enroll student (allows multiple teachers' classes for same subject)
    classrooms_col.update_one(
        {"_id": ObjectId(classroom_id)},
        {"$addToSet": {"students": student_id}}
    )
    return jsonify({"message": "Student enrolled."}), 200


@classroom_bp.route("/<classroom_id>/remove/<student_id>", methods=["DELETE"])
@jwt_required()
def remove_student(classroom_id, student_id):
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can remove students."}), 403
    classrooms_col.update_one(
        {"_id": ObjectId(classroom_id)},
        {"$pull": {"students": student_id}}
    )
    return jsonify({"message": "Student removed."}), 200


# ─── Attendance ───────────────────────────────────────────────────────────────

@classroom_bp.route("/<classroom_id>/attendance", methods=["POST"])
@jwt_required()
def mark_attendance(classroom_id):
    """
    Mark attendance for a given date.
    Body: { "date": "YYYY-MM-DD", "present": ["student_id", ...] }
    Upserts so re-submission for a date overwrites the previous record.
    """
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can mark attendance."}), 403
    cls = classrooms_col.find_one({"_id": ObjectId(classroom_id)})
    if not _teacher_owns(cls, identity):
        return jsonify({"error": "Not found or access denied."}), 404

    data    = request.get_json()
    date_str = data.get("date")           # "YYYY-MM-DD"
    present  = data.get("present", [])    # list of student_id strings

    if not date_str:
        return jsonify({"error": "date is required (YYYY-MM-DD)."}), 400

    all_students = cls.get("students", [])
    absent = [s for s in all_students if s not in present]

    attendance_col.update_one(
        {"classroom_id": classroom_id, "date": date_str},
        {"$set": {
            "classroom_id": classroom_id,
            "teacher_id":   identity["id"],
            "date":         date_str,
            "present":      present,
            "absent":       absent,
            "total":        len(all_students),
            "present_count": len(present),
            "absent_count":  len(absent),
            "marked_at":    datetime.datetime.utcnow()
        }},
        upsert=True
    )
    return jsonify({"message": "Attendance marked.", "date": date_str,
                    "present": len(present), "absent": len(absent)}), 200


@classroom_bp.route("/<classroom_id>/attendance", methods=["GET"])
@jwt_required()
def get_attendance(classroom_id):
    """
    Get attendance records.
    Query param ?date=YYYY-MM-DD  →  single day
    Without param  →  all records (most recent first, limit 60)
    """
    date_filter = request.args.get("date")
    query = {"classroom_id": classroom_id}
    if date_filter:
        query["date"] = date_filter
    records = list(attendance_col.find(query, {"_id": 0})
                   .sort("date", -1).limit(60))
    return jsonify(records), 200


@classroom_bp.route("/<classroom_id>/attendance/summary", methods=["GET"])
@jwt_required()
def attendance_summary(classroom_id):
    """Per-student attendance percentage summary."""
    cls = classrooms_col.find_one({"_id": ObjectId(classroom_id)})
    if not cls:
        return jsonify({"error": "Classroom not found."}), 404

    records = list(attendance_col.find({"classroom_id": classroom_id}, {"_id": 0}))
    total_days = len(records)

    student_ids = cls.get("students", [])
    students = list(users_col.find(
        {"_id": {"$in": [ObjectId(sid) for sid in student_ids]}},
        {"name": 1, "email": 1}
    ))

    summary = []
    for s in students:
        sid = str(s["_id"])
        present_days = sum(1 for r in records if sid in r.get("present", []))
        pct = round((present_days / total_days * 100), 1) if total_days else 0
        summary.append({
            "_id":          sid,
            "name":         s.get("name", ""),
            "email":        s.get("email", ""),
            "present_days": present_days,
            "absent_days":  total_days - present_days,
            "total_days":   total_days,
            "percentage":   pct
        })
    return jsonify({"total_days": total_days, "students": summary}), 200
