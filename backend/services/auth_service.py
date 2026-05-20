import bcrypt, json
from flask_jwt_extended import create_access_token, get_jwt_identity
from pymongo import MongoClient
from config import Config
from datetime import timedelta
import re

client = MongoClient(Config.MONGO_URI) 
db = client[Config.MONGO_DB]

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def check_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())

def generate_token(user_id: str, role: str, email: str) -> str:
    # flask-jwt-extended v4 requires identity to be a string
    identity = json.dumps({"id": str(user_id), "role": role, "email": email})
    return create_access_token(identity=identity, expires_delta=timedelta(hours=8))

def get_current_user() -> dict:
    """Parse the JSON-string identity back into a dict."""
    raw = get_jwt_identity()
    if isinstance(raw, str):
        return json.loads(raw)
    return raw  # backwards compat

def validate_email(email: str) -> bool:
    return bool(re.match(r'^[\w\.-]+@[\w\.-]+\.\w+$', email))
