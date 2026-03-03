import os
from fastapi import APIRouter, Header, HTTPException, Depends
from sqlalchemy.orm import Session
from supabase import create_client, Client

from app.db.database import SessionLocal
from app.db.models import Profile, Follow
from app.services.github import get_github_user, get_github_languages
from datetime import datetime, timedelta
import pytz

router = APIRouter()

# Supabase 클라이언트 세팅
supabase: Client = create_client(os.getenv("SUPABASE_URL", ""), os.getenv("SUPABASE_KEY", ""))

# DB Session 의존성
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# GitHub 프로필 동기화
@router.post("/me/sync-github")
async def sync_github_profile(
    authorization: str = Header(..., description="Supabase JWT 인증 토큰 (Bearer ...)"),
    github_token: str = Header(..., description="GitHub 로그인 시 발급받은 Provider Token"),
    db: Session = Depends(get_db)
):
    """(로그인 직후) 사용자의 GitHub 아이디와 언어 비중(Tech Stack)을 분석하여 DB에 동기화합니다."""
    
    # 1. Supabase 로그인 유저(UUID) 식별
    token = authorization.removeprefix("Bearer").strip()
    try:
        user_res = supabase.auth.get_user(token)
        user_uuid = user_res.user.id
    except Exception:
        raise HTTPException(status_code=401, detail="유효하지 않은 Supabase 로그인 토큰입니다.")

    # 2. GitHub API를 통해 유저네임(username) 가져오기
    github_user = await get_github_user(github_token)
    if not github_user:
        raise HTTPException(status_code=401, detail="유효하지 않은 GitHub 토큰입니다.")
    
    github_id = github_user.get("login")

    # 3. 공개 리포지토리 코드를 분석하여 언어 비중 통계 도출
    tech_stack, main_lang = await get_github_languages(github_id)

    # 4. DB(profiles 테이블)에 기술스택 업데이트
    profile = db.query(Profile).filter(Profile.user_id == user_uuid).first()
    if profile:
        profile.github_id = github_id
        profile.github_url = github_user.get("html_url")
        profile.tech_stack = tech_stack
        profile.main_lang = main_lang
        db.commit()
        db.refresh(profile)
    else:
        raise HTTPException(status_code=404, detail="해당 유저의 프로필을 찾을 수 없습니다.")

    return {
        "message": "GitHub 정보 동기화 완료!",
        "github_id": github_id,
        "main_lang": main_lang,
        "tech_stack": tech_stack
    }

@router.get("/{user_id}/profile")
def get_user_profile(user_id: str):
    """특정 유저의 상세 프로필 및 리뷰 목록 조회"""
    return {"user_id": user_id, "profile": {}}

@router.post("/follow/{user_id}")
def toggle_follow(user_id: str):
    """특정 유저 팔로우/언팔로우 토글 (Toggle)"""
    return {"message": f"Follow toggled for {user_id}"}

@router.post("/{user_id}/reviews")
def create_review(user_id: str):
    """커피챗 완료 후 상대방에 대한 만족도 리뷰 작성"""
    return {"message": f"Review created for {user_id}"}

@router.post("/me/heartbeat")
def update_heartbeat(
    authorization: str = Header(..., description="Supabase JWT 인증 토큰 (Bearer ...)"),
    db: Session = Depends(get_db)
):
    """(주기적 호출) 현재 로그인한 사용자의 마지막 접속 시간을 갱신합니다."""
    token = authorization.removeprefix("Bearer").strip()
    try:
        user_res = supabase.auth.get_user(token)
        user_uuid = user_res.user.id
    except Exception:
        raise HTTPException(status_code=401, detail="유효하지 않은 토큰입니다.")

    profile = db.query(Profile).filter(Profile.user_id == user_uuid).first()
    if profile:
        profile.last_active_at = datetime.now(pytz.utc)
        db.commit()
    
    return {"message": "Heartbeat updated"}

@router.get("/following/online")
def get_online_following_users(
    authorization: str = Header(..., description="Supabase JWT 인증 토큰 (Bearer ...)"),
    db: Session = Depends(get_db)
):
    """내가 팔로우한 유저 중 현재(최근 5분 이내) 온라인 상태인 유저 목록을 반환합니다."""
    token = authorization.removeprefix("Bearer").strip()
    try:
        user_res = supabase.auth.get_user(token)
        user_uuid = user_res.user.id
    except Exception:
        raise HTTPException(status_code=401, detail="유효하지 않은 토큰입니다.")

    # 1. 내가 팔로우하는 유저 목록 조회
    following_records = db.query(Follow.following_id).filter(Follow.follower_id == user_uuid).all()
    following_id_list = [record.following_id for record in following_records]

    if not following_id_list:
        return []

    # 2. 최근 5분 이내에 활동(heartbeat) 기록이 있는 유저들만 필터링
    five_minutes_ago = datetime.now(pytz.utc) - timedelta(minutes=5)
    
    online_users = db.query(Profile).filter(
        Profile.user_id.in_(following_id_list),
        Profile.last_active_at >= five_minutes_ago
    ).all()

    return online_users
