import os
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials, APIKeyHeader
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

supabase: Client = create_client(os.getenv("SUPABASE_URL", ""), os.getenv("SUPABASE_KEY", ""))

# Swagger "Authorize" 자물쇠 버튼을 만들기 위한 보안 컴포넌트
security = HTTPBearer(description="Supabase 로그인을 통해 발급받은 access_token을 입력하세요.")
github_security = APIKeyHeader(name="github_token", description="GitHub 로그인 시 발급받은 Provider Token (github_token)", auto_error=False)

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> str:
    """JWT 토큰을 검증하고 현재 유저의 UUID를 반환합니다."""
    token = credentials.credentials
    try:
        user_res = supabase.auth.get_user(token)
        if not user_res or not user_res.user:
            raise Exception("유저를 찾을 수 없습니다.")
        return user_res.user.id
    except Exception:
        raise HTTPException(status_code=401, detail="유효하지 않은 Supabase 로그인 토큰입니다.")

def get_current_token(credentials: HTTPAuthorizationCredentials = Depends(security)) -> str:
    """헤더에서 JWT 토큰 원본을 추출합니다."""
    return credentials.credentials
