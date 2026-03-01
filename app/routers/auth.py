import os
from fastapi import APIRouter
from supabase import create_client, Client

router = APIRouter()

# Supabase 연결
supabase: Client = create_client(
    os.getenv("SUPABASE_URL", ""),
    os.getenv("SUPABASE_KEY", "")
)

@router.post("/login")
def login():
    """GitHub OAuth 로그인 접속 URL 반환"""
    # redirect_to에는 프론트엔드 주소나 앱 주소가 들어갑니다.
    res = supabase.auth.sign_in_with_oauth({
        "provider": "github",
        "options": {"redirect_to": "http://localhost:8000"}  
    })
    return {"login_url": res.url}

@router.post("/logout")
def logout():
    """로그아웃 및 세션 종료"""
    supabase.auth.sign_out()
    return {"message": "로그아웃 되었습니다."}
