import os
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload
from supabase import create_client, Client

from app.db.database import SessionLocal
from app.db.models import Post, Follow
from app.db.schemas import PostCreate, PostResponse
from typing import List
from app.dependencies import get_current_user

router = APIRouter()

# Supabase 클라이언트 세팅
supabase: Client = create_client(os.getenv("SUPABASE_URL", ""), os.getenv("SUPABASE_KEY", ""))

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get("/", response_model=List[PostResponse])
def get_posts(db: Session = Depends(get_db)):
    """시스템 전체 게시물 목록 조회 (최신순)"""
    posts = db.query(Post).options(joinedload(Post.author)).order_by(Post.created_at.desc()).all()
    return posts

@router.get("/following", response_model=List[PostResponse])
def get_following_posts(
    user_uuid: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """내가 팔로우한 유저들의 게시물만 필터링하여 보기"""
    # 2. 내가 팔로우하는 유저들의 UUID 목록 조회
    following_records = db.query(Follow.following_id).filter(Follow.follower_id == user_uuid).all()
    following_id_list = [record.following_id for record in following_records]

    # 팔로우하는 유저가 없으면 빈 리스트 반환
    if not following_id_list:
        return []

    # 3. 팔로우하는 유저들의 게시물들을 최신순으로 가져오기
    posts = db.query(Post).filter(Post.user_id.in_(following_id_list)).options(joinedload(Post.author)).order_by(Post.created_at.desc()).all()
    
    return posts

@router.post("/upload")
def create_post(
    post: PostCreate,
    user_uuid: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """새로운 게시물 업로드 (텍스트 및 코드 스니펫 포함)"""
    new_post = Post(
        user_id=user_uuid,
        title=post.title,
        content=post.content,
        code_content=post.code_content
    )
    db.add(new_post)
    db.commit()
    db.refresh(new_post)

    return {"message": "Post created successfully", "post_id": new_post.post_id}

@router.get("/{post_id}", response_model=PostResponse)
def get_post(
    post_id: str,
    db: Session = Depends(get_db)
):
    """특정 게시물의 상세 내용 및 코드 데이터 조회"""
    post = db.query(Post).options(joinedload(Post.author)).filter(Post.post_id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="게시물을 찾을 수 없습니다.")
    return post

@router.delete("/{post_id}")
def delete_post(
    post_id: str,
    user_uuid: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """게시물 삭제 (작성자 본인만 가능)"""
    post = db.query(Post).filter(Post.post_id == post_id).first()
    
    if not post:
        raise HTTPException(status_code=404, detail="게시물을 찾을 수 없습니다.")
        
    # 작성자 확인 (UUID 형식을 맞추기 위해 str() 사용)
    if str(post.user_id) != user_uuid:
        raise HTTPException(status_code=403, detail="권한이 없습니다. 자신의 게시물만 삭제할 수 있습니다.")
        
    db.delete(post)
    db.commit()
    
    return {"success": True, "message": "게시물이 성공적으로 삭제되었습니다."}
