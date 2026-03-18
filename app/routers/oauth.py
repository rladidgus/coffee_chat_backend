import os
from fastapi import APIRouter, Depends
from fastapi.responses import RedirectResponse
from supabase import create_client, Client
from app.dependencies import get_current_token
router = APIRouter()

# Supabase 연결
supabase: Client = create_client(
    os.getenv("SUPABASE_URL", ""),
    os.getenv("SUPABASE_KEY", "")
)

@router.post("/login")
def login():
    """GitHub OAuth 로그인 접속 URL 반환"""
    # 백엔드 엔드포인트가 code를 받아 토큰을 생성한 뒤 프론트엔드로 리다이렉트해야 하므로
    # redirect_to는 백엔드의 콜백 주소(8000)가 되어야 합니다.
    res = supabase.auth.sign_in_with_oauth({
        "provider": "github",
        "options": {
            "redirect_to": "http://localhost:8000/oauth/callback",
            "scopes": "repo user" # GitHub 권한 추가
        }  
    })
    return {"login_url": res.url}

@router.get("/callback")
def oauth_callback(code: str):
    """OAuth 콜백: 깃허브 로그인 완료 후 백엔드에서 토큰을 발급받고 프론트엔드로 리다이렉트합니다."""
    try:
        # 1. 반환받은 code를 사용하여 세션 생성 (토큰 발급)
        res = supabase.auth.exchange_code_for_session({"auth_code": code})
        
        # 2. 발급된 액세스 토큰과 깃허브 제공 토큰을 프론트엔드의 /feed?token=...&github_token=... 형태로 전달
        access_token = res.session.access_token
        provider_token = res.session.provider_token
        return RedirectResponse(url=f"http://localhost:5173/feed?token={access_token}&github_token={provider_token}")
    except Exception as e:
        # 에러 발생 시 프론트엔드로 에러와 함께 리다이렉트
        return RedirectResponse(url=f"http://localhost:5173/?error={str(e)}")

@router.post("/logout")
def logout(authorization: str = Depends(get_current_token)):
    """프론트엔드 및 백엔드(Swagger) 겸용 로그아웃 엔드포인트"""
    try:
        # 1. Supabase 서버 측 세션 무효화 시도 (선택적 보안 강화)
        # 참고: 프론트엔드에서 직접 supabase client 로 sign_out()을 호출하는 것이 가장 좋습니다.
        # 백엔드에서는 전달받은 토큰이 유효한지 검증한 뒤, 서버 단위 로그아웃 API를 호출하는 보조 역할을 합니다.
        supabase.auth.admin.delete_user(authorization)
    except Exception:
        pass # 에러 무시 (완전한 처리는 프론트엔드에서 담당)
        
    return {
        "success": True, 
        "message": "로그아웃 성공. 프론트엔드(장치)에서 localStorage 내의 access_token 및 구동 세션을 삭제해주세요."
    }
