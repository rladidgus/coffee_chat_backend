import os
from fastapi import APIRouter, Depends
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
    # redirect_to를 백엔드의 콜백 엔드포인트로 지정합니다.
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
    """OAuth 콜백: 깃허브 로그인 완료 후 리다이렉트되어 토큰을 발급받습니다."""
    try:
        # 1. 반환받은 code를 사용하여 세션 생성 (토큰 발급)
        res = supabase.auth.exchange_code_for_session({"auth_code": code})
        
        # 2. 발급된 토큰 2가지를 보기 좋게 리턴
        return {
            "message": "로그인 성공! 아래 토큰들을 스웨거 테스트에 사용하세요.",
            "access_token": res.session.access_token,
            "provider_token": res.session.provider_token,
        }
    except Exception as e:
        return {"error": str(e), "message": "토큰 발급에 실패했습니다."}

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
