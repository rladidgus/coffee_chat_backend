from fastapi import APIRouter

router = APIRouter()

@router.get("/")
def get_posts():
    """시스템 전체 게시물 목록 조회 (최신순)"""
    return []

@router.get("/following")
def get_following_posts():
    """내가 팔로우한 유저들의 게시물만 필터링하여 보기"""
    return []

@router.post("/")
def create_post():
    """새로운 게시물 업로드 (텍스트 및 코드 스니펫 포함)"""
    return {"message": "Post created"}

@router.get("/{post_id}")
def get_post(post_id: str):
    """특정 게시물의 상세 내용 및 코드 데이터 조회"""
    return {"post_id": post_id}
