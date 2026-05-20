import datetime, io
from flask import Blueprint, request, jsonify, make_response
from flask_jwt_extended import jwt_required, get_jwt_identity
from services.auth_service import get_current_user
from pymongo import MongoClient
from bson import ObjectId
from config import Config
from services.ai_service import generate_worksheet
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.units import cm
 
worksheet_bp = Blueprint("worksheet", __name__)
client = MongoClient(Config.MONGO_URI)
db = client[Config.MONGO_DB]
worksheets_col = db["worksheets"]
textbooks_col = db["textbooks"]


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

@worksheet_bp.route("/generate", methods=["POST"])
@jwt_required()
def gen_worksheet():
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can generate worksheets."}), 403
    
    data = request.get_json()
    if not data:
        return jsonify({"error": "Request body is required."}), 400
        
    topic = data.get("topic", "General")
    textbook_id = data.get("textbook_id", "")
    chapter = data.get("chapter", "").strip()
    title = data.get("title", f"Worksheet: {topic}")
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

    result = generate_worksheet(topic, content)
    doc = {
        "title": title, "topic": topic,
        "teacher_id": identity["id"], "textbook_id": textbook_id,
        "sections": result.get("sections", []),
        "created_at": datetime.datetime.utcnow()
    }
    ins = worksheets_col.insert_one(doc)
    doc["_id"] = str(ins.inserted_id)
    return jsonify({"message": "Worksheet generated.", "worksheet": doc}), 201

@worksheet_bp.route("/list", methods=["GET"])
@jwt_required()
def list_worksheets():
    identity = get_current_user()
    query = {"teacher_id": identity["id"]} if identity["role"] == "teacher" else {}
    # Limit results and add projection for better performance
    items = list(worksheets_col.find(query, {"sections": 0}).limit(50))  # Add limit and exclude sections for list
    for item in items:
        item["_id"] = str(item["_id"])
    return jsonify(items), 200

@worksheet_bp.route("/export/<ws_id>", methods=["GET"])
@jwt_required()
def export_pdf(ws_id):
    """Export worksheet as PDF."""
    ws = worksheets_col.find_one({"_id": ObjectId(ws_id)})
    if not ws:
        return jsonify({"error": "Worksheet not found."}), 404

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    story = [Paragraph(ws["title"], styles["Title"]), Spacer(1, 0.5*cm)]

    for section in ws.get("sections", []):
        story.append(Paragraph(section.get("title", ""), styles["Heading2"]))
        for q in section.get("questions", []):
            story.append(Paragraph(f"{q['id']}. {q['question']}", styles["Normal"]))
            story.append(Spacer(1, 0.3*cm))
        story.append(Spacer(1, 0.5*cm))

    doc.build(story)
    buffer.seek(0)
    response = make_response(buffer.read())
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = f"attachment; filename={ws['title'].replace(' ', '_')}.pdf"
    return response


@worksheet_bp.route("/<ws_id>", methods=["GET"])
@jwt_required()
def get_worksheet(ws_id):
    """Fetch full worksheet including all sections and questions."""
    ws = worksheets_col.find_one({"_id": ObjectId(ws_id)})
    if not ws:
        return jsonify({"error": "Worksheet not found."}), 404
    ws["_id"] = str(ws["_id"])
    return jsonify(ws), 200


@worksheet_bp.route("/<ws_id>", methods=["DELETE"])
@jwt_required()
def delete_worksheet(ws_id):
    """Delete a worksheet."""
    identity = get_current_user()
    if identity["role"] != "teacher":
        return jsonify({"error": "Only teachers can delete worksheets."}), 403
    result = worksheets_col.delete_one({"_id": ObjectId(ws_id), "teacher_id": identity["id"]})
    if result.deleted_count == 0:
        return jsonify({"error": "Not found or access denied."}), 404
    return jsonify({"message": "Worksheet deleted."}), 200
