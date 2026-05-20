import os
import datetime
from flask import Blueprint, request, jsonify, send_from_directory
from flask_jwt_extended import jwt_required, get_jwt_identity
from services.auth_service import get_current_user
from werkzeug.utils import secure_filename
from pymongo import MongoClient
from bson import ObjectId
from config import Config
from services.pdf_service import extract_text, get_page_count
from services.ai_service import structure_textbook
 
textbook_bp = Blueprint("textbook", __name__)
client = MongoClient(Config.MONGO_URI)
db = client[Config.MONGO_DB]
textbooks_col = db["textbooks"]

def allowed_pdf(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in Config.ALLOWED_PDF_EXTENSIONS

def validate_pdf_file(file):
    """Validate PDF file: extension, size, and basic structure."""
    if not file or not file.filename:
        return False, "No file provided"
    
    # Check extension
    if not allowed_pdf(file.filename):
        return False, "Only PDF files are allowed"
    
    # Check file size (50MB limit)
    file.seek(0, os.SEEK_END)
    file_size = file.tell()
    file.seek(0)
    
    if file_size > Config.MAX_CONTENT_LENGTH:
        return False, f"File too large. Maximum size is {Config.MAX_CONTENT_LENGTH / (1024*1024):.0f}MB"
    
    if file_size < 100:  # Too small to be a valid PDF
        return False, "File appears to be empty or corrupted"
    
    # Check PDF magic bytes
    try:
        header = file.read(4)
        file.seek(0)
        if header[:4] != b'%PDF':
            return False, "File does not appear to be a valid PDF"
    except Exception:
        return False, "Error reading file"
    
    return True, "Valid"

@textbook_bp.route("/upload", methods=["POST"])
@jwt_required()
def upload_textbook():
    """Teacher uploads a PDF and gets AI-structured content (async processing)."""
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can upload textbooks."}), 403

    if "file" not in request.files:
        return jsonify({"error": "No file provided."}), 400
    file = request.files["file"]
    
    if not file or not file.filename:
        return jsonify({"error": "No file selected."}), 400
        
    title = request.form.get("title", file.filename)
    subject = request.form.get("subject", "General")
    grade = request.form.get("grade", "")
    language = request.form.get("language", "en")  # Default to English

    # Validate file
    is_valid, error_msg = validate_pdf_file(file)
    if not is_valid:
        return jsonify({"error": error_msg}), 400

    filename = secure_filename(f"{datetime.datetime.utcnow().timestamp()}_{file.filename}")
    pdf_dir = os.path.join(Config.UPLOAD_FOLDER, "pdfs")
    os.makedirs(pdf_dir, exist_ok=True)
    filepath = os.path.join(pdf_dir, filename)
    file.save(filepath)

    # Create a pending record
    doc = {
        "title": title,
        "subject": subject,
        "grade": grade,
        "language": language,
        "teacher_id": identity["id"],
        "filename": filename,
        "status": "processing",
        "created_at": datetime.datetime.utcnow(),
        "structure": None,
        "raw_text": "",
        "version": 1,
        "progress": 0
    }
    result = textbooks_col.insert_one(doc)
    textbook_id = str(result.inserted_id)

    # Start background processing
    import threading
    thread = threading.Thread(target=process_textbook_async, args=(textbook_id, filepath, language))
    thread.daemon = True
    thread.start()

    # Return immediately with processing status
    return jsonify({
        "message": "Textbook uploaded successfully. Processing in background...",
        "id": textbook_id,
        "status": "processing"
    }), 202  # 202 Accepted

def process_textbook_async(textbook_id, filepath, language):
    """Background task to process textbook."""
    try:
        # Update progress
        textbooks_col.update_one(
            {"_id": ObjectId(textbook_id)},
            {"$set": {"progress": 10, "status": "extracting_text"}}
        )
        
        # Extract text
        raw_text = extract_text(filepath)
        page_count = get_page_count(filepath)
        
        textbooks_col.update_one(
            {"_id": ObjectId(textbook_id)},
            {"$set": {"progress": 50, "status": "structuring_content"}}
        )
        
        # AI structure
        structure = structure_textbook(filepath, raw_text, language)
        
        textbooks_col.update_one(
            {"_id": ObjectId(textbook_id)},
            {"$set": {"progress": 90, "status": "finalizing"}}
        )
        
        # Final update
        textbooks_col.update_one(
            {"_id": ObjectId(textbook_id)},
            {"$set": {
                "status": "ready",
                "structure": structure,
                "raw_text": raw_text,
                "page_count": page_count,
                "detected_language": structure.get("detected_language", language),
                "processed_at": datetime.datetime.utcnow(),
                "progress": 100
            }}
        )
    except Exception as e:
        textbooks_col.update_one(
            {"_id": ObjectId(textbook_id)},
            {"$set": {"status": "error", "error": str(e), "progress": 0}}
        )

@textbook_bp.route("/list", methods=["GET"])
@jwt_required()
def list_textbooks():
    """Get textbooks for the current teacher."""
    identity = get_current_user()
    query = {}
    if identity["role"] == "teacher":
        query["teacher_id"] = identity["id"]
    elif identity["role"] == "student":
        # Students see textbooks from their teacher
        from pymongo import MongoClient as MC
        mc = MC(Config.MONGO_URI)
        users_col = mc[Config.MONGO_DB]["users"]
        student = users_col.find_one({"_id": ObjectId(identity["id"])})
        if student and student.get("teacher_id"):
            query["teacher_id"] = student["teacher_id"]
    
    books = list(textbooks_col.find(query, {"raw_text": 0}))
    for b in books:
        b["_id"] = str(b["_id"])
    return jsonify(books), 200

@textbook_bp.route("/<textbook_id>/status", methods=["GET"])
@jwt_required()
def get_textbook_status(textbook_id):
    """Check processing status of a textbook."""
    book = textbooks_col.find_one({"_id": ObjectId(textbook_id)}, {"status": 1, "progress": 1, "error": 1, "structure": 1, "page_count": 1})
    if not book:
        return jsonify({"error": "Textbook not found."}), 404
    
    response = {
        "id": str(book["_id"]),
        "status": book.get("status", "unknown"),
        "progress": book.get("progress", 0)
    }
    
    if book.get("error"):
        response["error"] = book["error"]
    
    if book.get("status") == "ready":
        response["structure"] = book.get("structure")
        response["page_count"] = book.get("page_count")
    
    return jsonify(response), 200

@textbook_bp.route("/<textbook_id>", methods=["GET"])
@jwt_required()
def get_textbook(textbook_id):
    """Get full textbook structure."""
    book = textbooks_col.find_one({"_id": ObjectId(textbook_id)})
    if not book:
        return jsonify({"error": "Textbook not found."}), 404
    book["_id"] = str(book["_id"])
    book.pop("raw_text", None)
    return jsonify(book), 200

@textbook_bp.route("/<textbook_id>", methods=["PUT"])
@jwt_required()
def update_textbook(textbook_id):
    """Teacher edits the textbook hierarchy."""
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can edit textbooks."}), 403
    
    data = request.get_json()
    book = textbooks_col.find_one({"_id": ObjectId(textbook_id), "teacher_id": identity["id"]})
    if not book:
        return jsonify({"error": "Textbook not found or access denied."}), 404

    updates = {"version": book.get("version", 1) + 1, "updated_at": datetime.datetime.utcnow()}
    if "structure" in data:
        updates["structure"] = data["structure"]
    if "title" in data:
        updates["title"] = data["title"]

    textbooks_col.update_one({"_id": ObjectId(textbook_id)}, {"$set": updates})
    return jsonify({"message": "Textbook updated.", "version": updates["version"]}), 200

@textbook_bp.route("/<textbook_id>/content", methods=["GET"])
@jwt_required()
def get_content(textbook_id):
    """Get raw text content for AI operations."""
    book = textbooks_col.find_one({"_id": ObjectId(textbook_id)}, {"raw_text": 1})
    if not book:
        return jsonify({"error": "Not found."}), 404
    return jsonify({"content": book.get("raw_text", "")}), 200
