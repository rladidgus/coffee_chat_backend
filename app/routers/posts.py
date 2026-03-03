import os
from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session
from supabase import create_client, Client

from app.db.database import SessionLocal
from app.db.models import Post, Follow
from app.db.schemas import PostCreate

router = APIRouter()

# Supabase 클라이언트 세팅
supabase: Client = create_client(os.getenv("SUPABASE_URL", ""), os.getenv("SUPABASE_KEY", ""))

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get("/")
def get_posts(db: Session = Depends(get_db)):
    """시스템 전체 게시물 목록 조회 (최신순)"""
    posts = db.query(Post).order_by(Post.created_at.desc()).all()
    return posts

@router.get("/following")
def get_following_posts(
    authorization: str = Header(..., description="Supabase JWT 인증 토큰 (Bearer ...)"),
    db: Session = Depends(get_db)
):
    """내가 팔로우한 유저들의 게시물만 필터링하여 보기"""
    # 1. JWT 토큰을 사용하여 현재 로그인한 사용자 검증
    token = authorization.removeprefix("Bearer").strip()
    try:
        user_res = supabase.auth.get_user(token)
        if not user_res or not user_res.user:
            raise Exception("유저를 찾을 수 없습니다.")
        user_uuid = user_res.user.id
    except Exception:
        raise HTTPException(status_code=401, detail="유효하지 않은 Supabase 로그인 토큰입니다.")

    # 2. 내가 팔로우하는 유저들의 UUID 목록 조회
    following_records = db.query(Follow.following_id).filter(Follow.follower_id == user_uuid).all()
    following_id_list = [record.following_id for record in following_records]

    # 팔로우하는 유저가 없으면 빈 리스트 반환
    if not following_id_list:
        return []

    # 3. 팔로우하는 유저들의 게시물들을 최신순으로 가져오기
    posts = db.query(Post).filter(Post.user_id.in_(following_id_list)).order_by(Post.created_at.desc()).all()
    
    return posts

@router.post("/upload")
def create_post(
    post: PostCreate,
    authorization: str = Header(..., description="Supabase JWT 인증 토큰 (Bearer ...)"),
    db: Session = Depends(get_db)
):
    """새로운 게시물 업로드 (텍스트 및 코드 스니펫 포함)"""
    token = authorization.removeprefix("Bearer").strip()
    try:
        user_res = supabase.auth.get_user(token)
        if not user_res or not user_res.user:
            raise Exception("유저를 찾을 수 없습니다.")
        user_uuid = user_res.user.id
    except Exception:
        raise HTTPException(status_code=401, detail="유효하지 않은 Supabase 로그인 토큰입니다.")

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

@router.get("/{post_id}")
def get_post(post_id: str):
    """특정 게시물의 상세 내용 및 코드 데이터 조회"""
    return {"post_id": post_id}
