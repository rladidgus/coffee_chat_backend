import os
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from supabase import create_client, Client

from app.db.database import SessionLocal
from app.db.models import Story, Follow
from app.db.schemas import StoryCreate, StoryResponse
from typing import List
from app.dependencies import get_current_user

router = APIRouter()

supabase: Client = create_client(os.getenv("SUPABASE_URL", ""), os.getenv("SUPABASE_KEY", ""))

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get("/", response_model=List[StoryResponse])
def get_stories(
    user_uuid: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """팔로잉 유저들의 실시간 스토리 목록"""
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
def create_story(story: StoryCreate, user_uuid: str = Depends(get_current_user), db: Session = Depends(get_db)):
    """새로운 스토리 업로드"""
    new_story = Story(user_id=user_uuid, content=story.content, is_active=story.is_active)
    db.add(new_story)
    db.commit()
    db.refresh(new_story)
    return {"message": "Story created", "story_id": new_story.story_id}
