import os
import sys
sys.path.insert(0, os.path.dirname(__file__))

from flask import Flask, jsonify
from flask_jwt_extended import JWTManager
from flask_cors import CORS
from config import Config
import atexit
import datetime
 
from routes.auth import auth_bp
from routes.textbook import textbook_bp
from routes.quiz import quiz_bp
from routes.worksheet import worksheet_bp
from routes.flashcard import flashcard_bp
from routes.tutor import tutor_bp
from routes.models_3d import models3d_bp
from routes.classroom import classroom_bp
from routes.analytics import analytics_bp

def create_app():
    app = Flask(__name__)
    app.config["JWT_SECRET_KEY"] = Config.JWT_SECRET_KEY
    app.config["MAX_CONTENT_LENGTH"] = Config.MAX_CONTENT_LENGTH

    CORS(
        app,
        origins=Config.CORS_ORIGINS,
        allow_headers=["Authorization", "Content-Type"],
        supports_credentials=True
    )
    JWTManager(app)

    os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
    os.makedirs(os.path.join(Config.UPLOAD_FOLDER, "pdfs"), exist_ok=True)
    os.makedirs(os.path.join(Config.UPLOAD_FOLDER, "models3d"), exist_ok=True)

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(textbook_bp, url_prefix="/api/textbook")
    app.register_blueprint(quiz_bp, url_prefix="/api/quiz")
    app.register_blueprint(worksheet_bp, url_prefix="/api/worksheet")
    app.register_blueprint(flashcard_bp, url_prefix="/api/flashcard")
    app.register_blueprint(tutor_bp, url_prefix="/api/tutor")
    app.register_blueprint(models3d_bp, url_prefix="/api/3d")
    app.register_blueprint(classroom_bp, url_prefix="/api/classroom")
    app.register_blueprint(analytics_bp, url_prefix="/api/analytics")

    @app.route("/api/health", methods=["GET"])
    def health():
        return jsonify({"status": "ok", "platform": "EduSphere - Immersive and AI-powered Platform"}), 200

    @app.errorhandler(413)
    def too_large(e):
        max_mb = max(1, Config.MAX_CONTENT_LENGTH // (1024 * 1024))
        return jsonify({"error": f"File too large. Maximum size is {max_mb}MB."}), 413

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"error": "Endpoint not found."}), 404

    @app.errorhandler(500)
    def server_error(e):
        import traceback
        print(f"Server Error: {str(e)}")
        print(traceback.format_exc())
        return jsonify({"error": "Internal server error. Please try again later."}), 500
    
    @app.errorhandler(400)
    def bad_request(e):
        return jsonify({"error": "Bad request. Please check your input."}), 400
    
    @app.errorhandler(401)
    def unauthorized(e):
        return jsonify({"error": "Authentication required."}), 401
    
    @app.errorhandler(403)
    def forbidden(e):
        return jsonify({"error": "Access denied. Insufficient permissions."}), 403

    return app

def seed_admin():
    """Auto-create the default admin account on startup if it doesn't exist."""
    from pymongo import MongoClient
    from services.auth_service import hash_password
    client = MongoClient(Config.MONGO_URI)
    db = client[Config.MONGO_DB]
    users = db["users"]
    if not users.find_one({"role": "admin"}):
        users.insert_one({
            "name": "Admin",
            "email": "kumarnaveen103@gmail.com",
            "password": hash_password("NaveenVK@2305"),
            "role": "admin",
            "created_at": datetime.datetime.utcnow(),
            "is_active": True
        })
        print("   ✅ Default admin account seeded: kumarnaveen103@gmail.com")
    else:
        print("   ℹ️  Admin account already exists, skipping seed.")

if __name__ == "__main__":
    app = create_app()
    seed_admin()
    print("\n🚀 EduSphere - Immersive and AI-powered Platform Backend Running!")
    print(f"   → API Base: http://localhost:{Config.API_PORT}/api")
    print(f"   → Health:   http://localhost:{Config.API_PORT}/api/health\n")
    app.run(debug=Config.DEBUG, host=Config.API_HOST, port=Config.API_PORT, use_reloader=False)
