from app.db.database import SessionLocal
from app.db.models import Profile
import json

def get_profiles():
    db = SessionLocal()
    profiles = db.query(Profile).all()
    for p in profiles:
        print(f"User: {p.user_id}, Github: {p.github_id}")
        print(f"Tech Stack: {p.tech_stack}")
        print(f"Main Lang: {p.main_lang}")
        print("-" * 20)

get_profiles()
