import os
from typing import List
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from supabase import create_client, Client

from app.db.database import SessionLocal
from app.db.models import Profile, Follow, Review
from app.db.schemas import ProfileResponse, ReviewCreate
from app.services.github import get_github_user, get_github_languages
from app.dependencies import get_current_user, github_security
from datetime import datetime, timedelta
import pytz

router = APIRouter()

# Supabase 클라이언트 세팅 (auth쪽은 dependencies.py에서 공통 처리)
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
    user_uuid: str = Depends(get_current_user),
    github_token: str = Depends(github_security),
    db: Session = Depends(get_db)
):
    """(로그인 직후) 사용자의 GitHub 아이디와 언어 비중(Tech Stack)을 분석하여 DB에 동기화합니다."""
    if not github_token:
        raise HTTPException(status_code=400, detail="GitHub 토큰이 제공되지 않았습니다.")

    # 2. GitHub API를 통해 유저네임(username) 가져오기
    github_user = await get_github_user(github_token)
    if not github_user:
        raise HTTPException(status_code=401, detail="유효하지 않은 GitHub 토큰입니다.")
    
    github_id = github_user.get("login")

    # 3. 공개 리포지토리 코드를 분석하여 언어 비중 통계 도출
    tech_stack, main_lang = await get_github_languages(github_id)

    # 4. DB(profiles 테이블)에 기술스택 업데이트 및 프로필 생성
    profile = db.query(Profile).filter(Profile.user_id == user_uuid).first()
    if profile:
        profile.github_id = github_id
        profile.github_url = github_user.get("html_url")
        profile.tech_stack = tech_stack
        profile.main_lang = main_lang
        
        # 닉네임, 프로필 이미지 등이 비어있으면 깃허브 정보로 초기화
        if not profile.nickname:
            profile.nickname = github_user.get("name") or github_id
        if not profile.profile_img:
            profile.profile_img = github_user.get("avatar_url")
            
        db.commit()
        db.refresh(profile)
    else:
        # DB에 프로필이 아예 없으면 새로 생성 (초기 회원가입 효과)
        profile = Profile(
            user_id=user_uuid,
            nickname=github_user.get("name") or github_id,
            profile_img=github_user.get("avatar_url"),
            github_id=github_id,
            github_url=github_user.get("html_url"),
            tech_stack=tech_stack,
            main_lang=main_lang
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)

    return {
        "message": "GitHub 정보 동기화 완료!",
        "github_id": github_id,
        "nickname": profile.nickname,
        "profile_img": profile.profile_img,
        "main_lang": main_lang,
        "tech_stack": tech_stack
    }

@router.get("/{user_id}/profile")
def get_user_profile(
    user_id: str,
    db: Session = Depends(get_db)
):
    """특정 유저의 상세 프로필 및 리뷰 목록 조회"""
    # 1. 프로필 정보 가져오기
    profile = db.query(Profile).filter(Profile.user_id == user_id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="해당 유저의 프로필을 찾을 수 없습니다.")
        
    # 2. 해당 유저가 받은 리뷰 목록 가져오기
    reviews = db.query(Review).filter(Review.user_id == user_id).order_by(Review.created_at.desc()).all()
    
    return {
        "user_id": user_id,
        "profile": profile,
        "reviews": reviews
    }

@router.post("/{user_id}/follow")
def toggle_follow(
    user_id: str,
    user_uuid: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """특정 유저 팔로우/언팔로우 토글 (Toggle)"""
    if user_id == str(user_uuid):
        raise HTTPException(status_code=400, detail="자기 자신을 팔로우할 수 없습니다.")
        
    existing_follow = db.query(Follow).filter(
        Follow.follower_id == user_uuid,
        Follow.following_id == user_id
    ).first()
    
    if existing_follow:
        db.delete(existing_follow)
        db.commit()
        return {"message": f"Unfollowed user {user_id}"}
    else:
        new_follow = Follow(follower_id=user_uuid, following_id=user_id)
        db.add(new_follow)
        db.commit()
        return {"message": f"Followed user {user_id}"}

@router.post("/{user_id}/reviews")
def create_review(
    user_id: str,
    review: ReviewCreate,
    user_uuid: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """커피챗 완료 후 상대방에 대한 만족도 리뷰 작성"""
    new_review = Review(
        user_id=user_id,
        reviewer_id=user_uuid,
        rating=review.rating,
        comment=review.comment
    )
    db.add(new_review)
    db.commit()
    db.refresh(new_review)
    return {"message": f"Review created for {user_id}", "review_id": new_review.review_id}

@router.post("/me/activate")
def update_heartbeat(
    user_uuid: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """(주기적 호출) 현재 로그인한 사용자의 마지막 접속 시간을 갱신합니다."""
    profile = db.query(Profile).filter(Profile.user_id == user_uuid).first()
    if profile:
        profile.last_active_at = datetime.now(pytz.utc)
        db.commit()
    
    return {"message": "Heartbeat updated"}

@router.get("/following", response_model=List[ProfileResponse])
def get_following_users(
    user_uuid: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """내가 팔로우한 전체 유저 목록을 반환합니다."""
    following_records = db.query(Follow.following_id).filter(Follow.follower_id == user_uuid).all()
    following_id_list = [record.following_id for record in following_records]

    if not following_id_list:
        return []

    following_users = db.query(Profile).filter(Profile.user_id.in_(following_id_list)).all()
    return following_users

@router.get("/followers", response_model=List[ProfileResponse])
def get_followers(
    user_uuid: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """나를 팔로우하는 유저(팔로워) 전체 목록을 반환합니다."""
    follower_records = db.query(Follow.follower_id).filter(Follow.following_id == user_uuid).all()
    follower_id_list = [record.follower_id for record in follower_records]

    if not follower_id_list:
        return []

    followers = db.query(Profile).filter(Profile.user_id.in_(follower_id_list)).all()
    return followers

@router.get("/following/online", response_model=List[ProfileResponse])
def get_online_following_users(
    user_uuid: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """내가 팔로우한 유저 중 현재(최근 5분 이내) 온라인 상태인 유저 목록을 반환합니다."""
    # 1. 내가 팔로우하는 유저 목록 조회
    following_records = db.query(Follow.following_id).filter(Follow.follower_id == user_uuid).all()
    following_id_list = [record.following_id for record in following_records]

    if not following_id_list:
        return []

    # 2. 최근 5분 이내에 활동(activate) 기록이 있는 "실시간 초록불" 유저들만 필터링
    five_minutes_ago = datetime.now(pytz.utc) - timedelta(minutes=5)
    
    online_users = db.query(Profile).filter(
        Profile.user_id.in_(following_id_list),
        Profile.last_active_at >= five_minutes_ago
    ).all()

    return online_users
