from fastapi import APIRouter

router = APIRouter()

@router.get("/")
def get_stories():
    """현재 활성화된 팔로잉 유저들의 실시간 스토리 목록"""
    return []

@router.post("/")
def create_story():
    """가벼운 일상이나 상태를 공유하는 새로운 스토리 업로드"""
    return {"message": "Story created"}
