import datetime
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from services.auth_service import get_current_user
from pymongo import MongoClient
from bson import ObjectId
from config import Config
from services.ai_service import tutor_chat
 
tutor_bp = Blueprint("tutor", __name__)
client = MongoClient(Config.MONGO_URI)
db = client[Config.MONGO_DB]
sessions_col = db["tutor_sessions"]
textbooks_col = db["textbooks"]

@tutor_bp.route("/chat", methods=["POST"])
@jwt_required()
def chat():
    """Multi-turn AI tutor chat (student only)."""
    identity = get_current_user()
    if identity["role"] != "student":
        return jsonify({"error": "Only students can use the AI tutor."}), 403
    
    data = request.get_json()
    message = data.get("message", "").strip()
    session_id = data.get("session_id")
    textbook_id = data.get("textbook_id", "")

    if not message:
        return jsonify({"error": "Message cannot be empty."}), 400

    # Get or create session
    if session_id:
        session = sessions_col.find_one({"_id": ObjectId(session_id), "student_id": identity["id"]})
    else:
        session = None

    if not session:
        session = {
            "student_id": identity["id"],
            "textbook_id": textbook_id,
            "history": [],
            "created_at": datetime.datetime.utcnow(),
            "updated_at": datetime.datetime.utcnow()
        }
        ins = sessions_col.insert_one(session)
        session["_id"] = ins.inserted_id
        session_id = str(ins.inserted_id)

    # Get textbook context
    context = ""
    if textbook_id:
        book = textbooks_col.find_one({"_id": ObjectId(textbook_id)})
        if book:
            context = book.get("raw_text", "")

    history = session.get("history", [])
    response_text = tutor_chat(history, message, context)

    # Save conversation turn
    history.append({"role": "user", "content": message, "ts": datetime.datetime.utcnow().isoformat()})
    history.append({"role": "model", "content": response_text, "ts": datetime.datetime.utcnow().isoformat()})

    sessions_col.update_one(
        {"_id": session["_id"]},
        {"$set": {"history": history[-40:], "updated_at": datetime.datetime.utcnow()}}
    )
    return jsonify({
        "session_id": session_id,
        "response": response_text,
        "history_count": len(history)
    }), 200

@tutor_bp.route("/sessions", methods=["GET"])
@jwt_required()
def list_sessions():
    identity = get_current_user()
    sessions = list(sessions_col.find({"student_id": identity["id"]}, {"history": {"$slice": -2}}))
    for s in sessions:
        s["_id"] = str(s["_id"])
    return jsonify(sessions), 200

@tutor_bp.route("/sessions/<session_id>", methods=["GET"])
@jwt_required()
def get_session(session_id):
    identity = get_current_user()
    session = sessions_col.find_one({"_id": ObjectId(session_id), "student_id": identity["id"]})
    if not session:
        return jsonify({"error": "Session not found."}), 404
    session["_id"] = str(session["_id"])
    return jsonify(session), 200

@tutor_bp.route("/sessions/<session_id>", methods=["DELETE"])
@jwt_required()
def delete_session(session_id):
    identity = get_current_user()
    sessions_col.delete_one({"_id": ObjectId(session_id), "student_id": identity["id"]})
    return jsonify({"message": "Session deleted."}), 200
