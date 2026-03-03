import os
from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session
from supabase import create_client, Client

from app.db.database import SessionLocal
from app.db.models import Story, Follow

router = APIRouter()

supabase: Client = create_client(os.getenv("SUPABASE_URL", ""), os.getenv("SUPABASE_KEY", ""))

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get("/")
def get_stories(
    authorization: str = Header(..., description="Supabase JWT 인증 토큰 (Bearer ...)"),
    db: Session = Depends(get_db)
):
    """팔로잉 유저들의 실시간 스토리 목록"""
    token = authorization.removeprefix("Bearer").strip()
    try:
        user_res = supabase.auth.get_user(token)
        if not user_res or not user_res.user:
            raise Exception("유저를 찾을 수 없습니다.")
        user_uuid = user_res.user.id
    except Exception:
        raise HTTPException(status_code=401, detail="유효하지 않은 토큰입니다.")

    following_records = db.query(Follow.following_id).filter(Follow.follower_id == user_uuid).all()
    following_id_list = [record.following_id for record in following_records]

    if not following_id_list:
        return []

    stories = db.query(Story).filter(
        Story.user_id.in_(following_id_list),
        Story.is_active == True
    ).order_by(Story.created_at.desc()).all()
    
    return stories

@router.post("/upload")
def create_story():
    """새로운 스토리 업로드"""
    return {"message": "Story created"}
