import datetime
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from services.auth_service import get_current_user
from pymongo import MongoClient
from bson import ObjectId
from config import Config
from services.ai_service import generate_flashcards
 
flashcard_bp = Blueprint("flashcard", __name__)
client = MongoClient(Config.MONGO_URI)
db = client[Config.MONGO_DB]
flashcards_col = db["flashcards"]
textbooks_col = db["textbooks"]
classrooms_col = db["classrooms"]


def _extract_chapter_content(raw_text: str, chapter: str, window: int = 8000) -> str:
    """Find chapter/topic in raw_text and return surrounding content."""
    if not chapter or not raw_text:
        return raw_text
    lower_text = raw_text.lower()
    lower_chapter = chapter.lower()
    idx = lower_text.find(lower_chapter)
    if idx == -1:
        for word in lower_chapter.split():
            if len(word) > 4:
                idx = lower_text.find(word)
                if idx != -1:
                    break
    if idx == -1:
        return raw_text
    start = max(0, idx - 200)
    end = min(len(raw_text), idx + window)
    return raw_text[start:end]


@flashcard_bp.route("/generate", methods=["POST"])
@jwt_required()
def gen_flashcards():
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can generate flashcards."}), 403
    
    data = request.get_json()
    if not data:
        return jsonify({"error": "Request body is required."}), 400
        
    topic = data.get("topic", "General")
    textbook_id = data.get("textbook_id", "")
    chapter = data.get("chapter", "").strip()
    classroom_id = data.get("classroom_id", "")
    content = ""
    if textbook_id:
        try:
            book = textbooks_col.find_one({"_id": ObjectId(textbook_id)})
            if book:
                raw_text = book.get("raw_text", "")
                if chapter and raw_text:
                    content = _extract_chapter_content(raw_text, chapter)
                else:
                    content = raw_text
        except Exception:
            pass

    result = generate_flashcards(topic, content)
    doc = {
        "topic": topic, "teacher_id": identity["id"],
        "textbook_id": textbook_id,
        "classroom_id": classroom_id,
        "flashcards": result.get("flashcards", []),
        "created_at": datetime.datetime.utcnow()
    }
    ins = flashcards_col.insert_one(doc)
    doc["_id"] = str(ins.inserted_id)
    return jsonify({"message": "Flashcards generated.", "deck": doc}), 201

@flashcard_bp.route("/list", methods=["GET"])
@jwt_required()
def list_flashcards():
    identity = get_current_user()
    if identity["role"] == "teacher":
        query = {"teacher_id": identity["id"]}
    elif identity["role"] == "student":
        # fetch classrooms the student in
        student_classrooms = list(classrooms_col.find({"students": identity["id"]}))
        classroom_ids = [str(c["_id"]) for c in student_classrooms]
        query = {"classroom_id": {"$in": classroom_ids}}
    else:
        query = {}
        
    # Fetch full documents so we can compute card count; limit to 50 for performance
    items = list(flashcards_col.find(query).sort("created_at", -1).limit(50))
    for item in items:
        item["_id"] = str(item["_id"])
        item["flashcard_count"] = len(item.get("flashcards", []))
        # keep flashcards array for inline view (strip large base64 if ever added)
    return jsonify(items), 200


@flashcard_bp.route("/<fc_id>", methods=["DELETE"])
@jwt_required()
def delete_deck(fc_id):
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can delete flashcard decks."}), 403
    result = flashcards_col.delete_one({"_id": ObjectId(fc_id), "teacher_id": identity["id"]})
    if result.deleted_count == 0:
        return jsonify({"error": "Not found or access denied."}), 404
    return jsonify({"message": "Deck deleted."}), 200

@flashcard_bp.route("/<fc_id>", methods=["GET"])
@jwt_required()
def get_deck(fc_id):
    item = flashcards_col.find_one({"_id": ObjectId(fc_id)})
    if not item:
        return jsonify({"error": "Not found."}), 404
    item["_id"] = str(item["_id"])
    return jsonify(item), 200
