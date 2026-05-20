from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from services.auth_service import get_current_user
from pymongo import MongoClient
from bson import ObjectId
from config import Config
import datetime 

analytics_bp = Blueprint("analytics", __name__)
client = MongoClient(Config.MONGO_URI)
db = client[Config.MONGO_DB]

@analytics_bp.route("/teacher", methods=["GET"])
@jwt_required()
def teacher_analytics():
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Teacher access required."}), 403

    teacher_id = identity["id"]
    quizzes = list(db["quizzes"].find({"teacher_id": teacher_id}))
    quiz_ids = [str(q["_id"]) for q in quizzes]
    attempts = list(db["quiz_attempts"].find({"quiz_id": {"$in": quiz_ids}}))
    textbooks = list(db["textbooks"].find({"teacher_id": teacher_id}, {"raw_text": 0}))
    classrooms = list(db["classrooms"].find({"teacher_id": teacher_id}))

    # Calculate stats
    total_students = sum(len(c.get("students") or []) for c in classrooms)
    avg_score = 0
    if attempts:
        avg_score = round(sum(a.get("percentage") or 0 for a in attempts) / len(attempts), 2)
    
    # Topic performance
    topic_stats = {}
    for a in attempts:
        quiz = next((q for q in quizzes if str(q["_id"]) == a.get("quiz_id")), None)
        if quiz:
            topic = quiz.get("topic", "General")
            if topic not in topic_stats:
                topic_stats[topic] = {"attempts": 0, "total_score": 0, "passed": 0}
            topic_stats[topic]["attempts"] += 1
            topic_stats[topic]["total_score"] += a.get("percentage") or 0
            if a.get("passed", False):
                topic_stats[topic]["passed"] += 1
    
    # Format topic stats
    topic_performance = []
    for topic, stats in topic_stats.items():
        topic_performance.append({
            "topic": topic,
            "attempts": stats["attempts"],
            "average_score": round(stats["total_score"] / stats["attempts"], 2) if stats["attempts"] > 0 else 0,
            "pass_rate": round((stats["passed"] / stats["attempts"]) * 100, 2) if stats["attempts"] > 0 else 0
        })
    topic_performance.sort(key=lambda x: x["average_score"])
    
    # Quiz-level stats
    quiz_stats = []
    for quiz in quizzes:
        quiz_attempts = [a for a in attempts if a["quiz_id"] == str(quiz["_id"])]
        quiz_stats.append({
            "quiz_id": str(quiz["_id"]),
            "title": quiz.get("title", ""),
            "topic": quiz.get("topic", "General"),
            "attempt_count": len(quiz_attempts),
            "avg_score": round(sum(a.get("percentage") or 0 for a in quiz_attempts) / len(quiz_attempts), 2) if quiz_attempts else 0,
            "pass_rate": round(sum(1 for a in quiz_attempts if a.get("passed", False)) / len(quiz_attempts) * 100, 2) if quiz_attempts else 0
        })

    return jsonify({
        "total_quizzes": len(quizzes),
        "total_textbooks": len(textbooks),
        "total_classrooms": len(classrooms),
        "total_students": total_students,
        "total_attempts": len(attempts),
        "average_score": avg_score,
        "quiz_stats": quiz_stats,
        "topic_performance": topic_performance,
        "weak_topics": [t["topic"] for t in topic_performance if t["average_score"] < 60][:5]
    }), 200

@analytics_bp.route("/student", methods=["GET"])
@jwt_required()
def student_analytics():
    identity = get_current_user()
    if identity["role"] != "student":
        return jsonify({"error": "Student access required."}), 403

    student_id = identity["id"]
    attempts = list(db["quiz_attempts"].find({"student_id": student_id}))
    tutor_sessions = list(db["tutor_sessions"].find({"student_id": student_id}, {"history": 0}))
    
    # Get 3D model usage
    model_usage_logs = list(db["model_usage_logs"].find({"user_id": student_id}))
    total_3d_time = sum(log.get("time_spent", 0) for log in model_usage_logs)
    models_explored = len(set(log.get("model_id") for log in model_usage_logs))

    # Get attendance data - find all classrooms student is enrolled in
    student_classrooms = list(db["classrooms"].find({"students": student_id}))
    classroom_ids = [str(c["_id"]) for c in student_classrooms]
    
    # Get all attendance records for student's classrooms
    all_attendance = list(db["attendance"].find({"classroom_id": {"$in": classroom_ids}}))
    
    # Calculate attendance across all classrooms
    total_days = len(all_attendance)
    present_days = sum(1 for r in all_attendance if student_id in r.get("present", []))
    absent_days = total_days - present_days
    attendance_percentage = round((present_days / total_days * 100), 2) if total_days > 0 else 0

    for a in attempts:
        a["_id"] = str(a["_id"])
    
    topic_scores = {}
    for a in attempts:
        topic = a.get("quiz_title", "General")
        if topic not in topic_scores:
            topic_scores[topic] = []
        topic_scores[topic].append(a.get("percentage", 0))

    weak_areas = [t for t, scores in topic_scores.items() if (sum(scores)/len(scores)) < 60] if topic_scores else []

    return jsonify({
        "total_quizzes_attempted": len(attempts),
        "average_score": round(sum(a.get("percentage", 0) for a in attempts) / len(attempts), 2) if attempts else 0,
        "passed_quizzes": sum(1 for a in attempts if a.get("passed", False)),
        "weak_areas": weak_areas,
        "tutor_sessions": len(tutor_sessions),
        "recent_attempts": [a for a in attempts[-5:]],
        "models_3d": {
            "models_explored": models_explored,
            "total_time_spent": total_3d_time,
            "total_sessions": len(model_usage_logs)
        },
        "attendance": {
            "total_days": total_days,
            "present_days": present_days,
            "absent_days": absent_days,
            "percentage": attendance_percentage
        }
    }), 200

@analytics_bp.route("/admin", methods=["GET"])
@jwt_required()
def admin_analytics():
    identity = get_current_user()
    if identity["role"] != "admin":
        return jsonify({"error": "Admin access required."}), 403

    user_counts = {
        "total": db["users"].count_documents({}),
        "teachers": db["users"].count_documents({"role": "teacher"}),
        "students": db["users"].count_documents({"role": "student"}),
        "admins": db["users"].count_documents({"role": "admin"})
    }
    model_count = db["models_3d"].count_documents({})
    enabled_models = db["models_3d"].count_documents({"is_enabled": True})
    total_usage = list(db["models_3d"].find({}, {"name": 1, "usage_count": 1, "total_time_spent": 1, "subject": 1}))
    for m in total_usage:
        m["_id"] = str(m["_id"])
        m["total_time_spent"] = m.get("total_time_spent", 0)

    # Get recent usage trends
    recent_logs = list(db["model_usage_logs"].find({}).sort("timestamp", -1).limit(100))
    usage_by_date = {}
    for log in recent_logs:
        date = log.get("timestamp", datetime.datetime.utcnow()).strftime("%Y-%m-%d")
        usage_by_date[date] = usage_by_date.get(date, 0) + 1

    return jsonify({
        "users": user_counts,
        "total_textbooks": db["textbooks"].count_documents({}),
        "total_quizzes": db["quizzes"].count_documents({}),
        "total_quiz_attempts": db["quiz_attempts"].count_documents({}),
        "total_tutor_sessions": db["tutor_sessions"].count_documents({}),
        "models_3d": {
            "total": model_count,
            "enabled": enabled_models,
            "disabled": model_count - enabled_models,
            "top_models": sorted(total_usage, key=lambda x: x.get("usage_count", 0), reverse=True)[:5],
            "total_time_spent": sum(m.get("total_time_spent", 0) for m in total_usage),
            "recent_usage_trend": usage_by_date
        }
    }), 200
