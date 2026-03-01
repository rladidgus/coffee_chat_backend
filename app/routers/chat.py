from fastapi import APIRouter

router = APIRouter()

@router.get("/rooms")
def get_chat_rooms():
    """내가 참여 중인 모든 채팅방 리스트 조회"""
    return []

@router.post("/rooms")
def create_chat_room():
    """특정 유저와의 새로운 1:1 커피챗 채팅방 생성"""
    return {"message": "Chat room created"}

@router.get("/rooms/{room_id}/messages")
def get_chat_messages(room_id: str):
    """해당 채팅방의 이전 대화 기록(메시지 히스토리) 로드"""
    return {"room_id": room_id, "messages": []}
