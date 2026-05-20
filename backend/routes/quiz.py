import datetime
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from services.auth_service import get_current_user
from pymongo import MongoClient
from bson import ObjectId
from config import Config
from services.ai_service import generate_quiz
 
quiz_bp = Blueprint("quiz", __name__)
client = MongoClient(Config.MONGO_URI)
db = client[Config.MONGO_DB]
quizzes_col = db["quizzes"]
attempts_col = db["quiz_attempts"]
textbooks_col = db["textbooks"]


def _extract_chapter_content(raw_text: str, chapter: str, window: int = 8000) -> str:
    """Find the chapter/topic in raw_text and return surrounding content.
    Falls back to full raw_text if chapter heading is not found."""
    if not chapter or not raw_text:
        return raw_text
    # Case-insensitive search for the chapter title in the text
    lower_text = raw_text.lower()
    lower_chapter = chapter.lower()
    idx = lower_text.find(lower_chapter)
    if idx == -1:
        # Try matching individual words from chapter title
        for word in lower_chapter.split():
            if len(word) > 4:  # skip short words like 'the', 'and'
                idx = lower_text.find(word)
                if idx != -1:
                    break
    if idx == -1:
        return raw_text  # not found — use full text
    # Return content from the match point up to window chars
    start = max(0, idx - 200)  # include a little before the heading
    end = min(len(raw_text), idx + window)
    return raw_text[start:end]


@quiz_bp.route("/generate", methods=["POST"])
@jwt_required()
def gen_quiz():
    """Teacher generates a quiz."""
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can generate quizzes."}), 403
    
    data = request.get_json()
    if not data:
        return jsonify({"error": "Request body is required."}), 400
        
    textbook_id = data.get("textbook_id", "")
    topic = data.get("topic", "General")
    chapter = data.get("chapter", "").strip()  # chapter/topic name selected from textbook
    difficulty = data.get("difficulty", "medium")
    
    try:
        count = int(data.get("count", 10))
        marks = int(data.get("marks", 1))
    except (ValueError, TypeError):
        return jsonify({"error": "Count and marks must be valid integers."}), 400
        
    question_type = data.get("question_type", "mcq")
    shuffle = data.get("shuffle", False)
    title = data.get("title", f"Quiz: {topic}")

    content = ""
    if textbook_id:
        book = textbooks_col.find_one({"_id": ObjectId(textbook_id)})
        if book:
            raw_text = book.get("raw_text", "")
            # If a chapter was selected, try to extract its content section
            if chapter and raw_text:
                content = _extract_chapter_content(raw_text, chapter)
            else:
                content = raw_text

    result = generate_quiz(topic, content, difficulty, count, question_type, marks)
    if "error" in result and not result.get("questions"):
        return jsonify({"error": result["error"]}), 500

    questions = result.get("questions", [])
    total_marks = sum(q.get("marks", marks) for q in questions)

    quiz_doc = {
        "title": title,
        "topic": topic,
        "teacher_id": identity["id"],
        "textbook_id": textbook_id,
        "classroom_id": "",  # Empty by default - assigned later
        "difficulty": difficulty,
        "question_type": question_type,
        "questions": questions,
        "total_marks": total_marks,
        "shuffle": shuffle,
        "is_active": True,
        "created_at": datetime.datetime.utcnow()
    }
    ins = quizzes_col.insert_one(quiz_doc)
    quiz_doc["_id"] = str(ins.inserted_id)
    return jsonify({"message": "Quiz generated.", "quiz": quiz_doc}), 201

@quiz_bp.route("/list", methods=["GET"])
@jwt_required()
def list_quizzes():
    """List quizzes (teacher sees their own; students see quizzes for their classroom)."""
    identity = get_current_user()
    query = {}
    if identity["role"] == "teacher":
        query["teacher_id"] = identity["id"]
    elif identity["role"] == "student":
        student = db.users.find_one({"_id": ObjectId(identity["id"])})
        if student and student.get("classroom_id"):
            query["classroom_id"] = student["classroom_id"]
        query["is_active"] = True
    
    # Add projection to exclude questions for students to improve performance
    projection = {"questions": 0} if identity["role"] == "student" else {}
    items = list(quizzes_col.find(query, projection))
    
    if identity["role"] == "student":
        # Find which quizzes the student has attempted
        quiz_ids = [str(item["_id"]) for item in items]
        attempts = list(attempts_col.find({"student_id": identity["id"], "quiz_id": {"$in": quiz_ids}}))
        attempted_map = {a["quiz_id"]: str(a["_id"]) for a in attempts}
        
        for item in items:
            item["_id"] = str(item["_id"])
            item["attempted"] = item["_id"] in attempted_map
            if item["attempted"]:
                item["attempt_id"] = attempted_map[item["_id"]]
    else:
        for item in items:
            item["_id"] = str(item["_id"])
            
    return jsonify(items), 200

@quiz_bp.route("/<quiz_id>", methods=["GET"])
@jwt_required()
def get_quiz(quiz_id):
    """Get quiz details (student gets questions without answers)."""
    identity = get_current_user()
    quiz = quizzes_col.find_one({"_id": ObjectId(quiz_id)})
    if not quiz:
        return jsonify({"error": "Quiz not found."}), 404
    quiz["_id"] = str(quiz["_id"])
    
    if identity["role"] == "student":
        # Hide correct answers for students
        for q in quiz.get("questions", []):
            q.pop("correct_answer", None)
            q.pop("explanation", None)
    return jsonify(quiz), 200

@quiz_bp.route("/attempt", methods=["POST"])
@jwt_required()
def attempt_quiz():
    """Student submits quiz answers — auto evaluation."""
    identity = get_current_user()
    if identity["role"] != "student":
        return jsonify({"error": "Only students can attempt quizzes."}), 403
    
    data = request.get_json()
    quiz_id = data.get("quiz_id")
    answers = data.get("answers", {})  # {question_id: selected_answer}

    quiz = quizzes_col.find_one({"_id": ObjectId(quiz_id)})
    if not quiz:
        return jsonify({"error": "Quiz not found."}), 404

    # Check if already attempted
    existing = attempts_col.find_one({"quiz_id": quiz_id, "student_id": identity["id"]})
    if existing:
        return jsonify({"error": "You have already attempted this quiz.", "attempt_id": str(existing["_id"])}), 409

    # Auto-evaluate
    results = []
    earned_marks = 0
    for q in quiz["questions"]:
        qid = str(q["id"])
        student_ans = answers.get(qid, "")
        correct = q.get("correct_answer", "")
        is_correct = student_ans.strip().upper() == correct.strip().upper()
        q_marks = q.get("marks", 1)
        if is_correct:
            earned_marks += q_marks
        results.append({
            "question_id": qid,
            "question": q["question"],
            "student_answer": student_ans,
            "correct_answer": correct,
            "explanation": q.get("explanation", ""),
            "is_correct": is_correct,
            "marks_earned": q_marks if is_correct else 0
        })

    percentage = round((earned_marks / quiz["total_marks"]) * 100, 2) if quiz["total_marks"] > 0 else 0
    attempt_doc = {
        "quiz_id": quiz_id,
        "quiz_title": quiz["title"],
        "student_id": identity["id"],
        "answers": answers,
        "results": results,
        "earned_marks": earned_marks,
        "total_marks": quiz["total_marks"],
        "percentage": percentage,
        "passed": percentage >= 60,
        "submitted_at": datetime.datetime.utcnow()
    }
    ins = attempts_col.insert_one(attempt_doc)
    attempt_doc["_id"] = str(ins.inserted_id)
    return jsonify({"message": "Quiz submitted.", "attempt": attempt_doc}), 201

@quiz_bp.route("/<quiz_id>/assign", methods=["POST"])
@jwt_required()
def assign_quiz(quiz_id):
    """Teacher assigns quiz to a classroom."""
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can assign quizzes."}), 403
    
    data = request.get_json()
    classroom_id = data.get("classroom_id", "")
    
    quiz = quizzes_col.find_one({"_id": ObjectId(quiz_id), "teacher_id": identity["id"]})
    if not quiz:
        return jsonify({"error": "Quiz not found or access denied."}), 404
    
    quizzes_col.update_one(
        {"_id": ObjectId(quiz_id)},
        {"$set": {"classroom_id": classroom_id}}
    )
    return jsonify({"message": "Quiz assigned successfully."}), 200

@quiz_bp.route("/results/<quiz_id>", methods=["GET"])
@jwt_required()
def quiz_results(quiz_id):
    """Get all student results for a quiz (teacher) or own result (student)."""
    identity = get_current_user()
    query = {"quiz_id": quiz_id}
    if identity["role"] == "student":
        query["student_id"] = identity["id"]
    results = list(attempts_col.find(query))
    for r in results:
        r["_id"] = str(r["_id"])
    return jsonify(results), 200
