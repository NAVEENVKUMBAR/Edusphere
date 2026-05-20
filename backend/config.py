import os
from dotenv import load_dotenv

load_dotenv() 

class Config:
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
    MONGO_DB = os.getenv("MONGO_DB", "EduSphere")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "change-me")
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), os.getenv("UPLOAD_FOLDER", "uploads"))
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH", 52428800))  # 50MB
    MODEL_MAX_CONTENT_LENGTH = int(os.getenv("MODEL_MAX_CONTENT_LENGTH", 104857600))  # 100MB
    TEXTBOOK_RAW_TEXT_LIMIT = int(os.getenv("TEXTBOOK_RAW_TEXT_LIMIT", 50000))
    ALLOWED_PDF_EXTENSIONS = {"pdf"}
    ALLOWED_3D_EXTENSIONS = {"glb", "gltf"}
    ENV = os.getenv("FLASK_ENV", "development").lower()
    DEBUG = os.getenv("DEBUG", "false").lower() == "true"
    CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
    API_HOST = os.getenv("API_HOST", "0.0.0.0")
    API_PORT = int(os.getenv("API_PORT", "5000"))
