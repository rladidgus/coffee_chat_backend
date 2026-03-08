from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session
from typing import List
from uuid import UUID

from app.db.database import SessionLocal
from app.db.models import ChatRoom, ChatMessage
from app.db.schemas import ChatRoomCreate, ChatRoomResponse, ChatMessageResponse
from app.dependencies import get_current_user

router = APIRouter()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/rooms", response_model=List[ChatRoomResponse])
def get_chat_rooms(
    user_uuid: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """내가 참여 중인 모든 채팅방 리스트 조회 (생성자 또는 참여자)"""
    rooms = (
        db.query(ChatRoom)
        .filter(
            or_(
                ChatRoom.creator_id == user_uuid,
                ChatRoom.participant_id == user_uuid,
            )
        )
        .order_by(ChatRoom.created_at.desc())
        .all()
    )
    return rooms


@router.post("/rooms", response_model=ChatRoomResponse, status_code=201)
def create_chat_room(
    body: ChatRoomCreate,
    user_uuid: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """특정 유저와의 1:1 커피챗 채팅방 생성 (이미 존재하면 기존 방 반환)"""
    if str(body.user_id) == user_uuid:
        raise HTTPException(status_code=400, detail="자기 자신과는 채팅방을 만들 수 없습니다.")

    # 동일 두 유저 간 기존 방이 있으면 재사용
    existing = (
        db.query(ChatRoom)
        .filter(
            or_(
                (ChatRoom.creator_id == user_uuid) & (ChatRoom.participant_id == str(body.user_id)),
                (ChatRoom.creator_id == str(body.user_id)) & (ChatRoom.participant_id == user_uuid),
            )
        )
        .first()
    )
    if existing:
        return existing

    room = ChatRoom(creator_id=user_uuid, participant_id=body.user_id)
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


@router.get("/rooms/{room_id}/messages", response_model=List[ChatMessageResponse])
def get_chat_messages(
    room_id: UUID,
    user_uuid: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """해당 채팅방의 메시지 히스토리 조회 (참여자만 접근 가능)"""
    room = db.query(ChatRoom).filter(ChatRoom.room_id == room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="채팅방을 찾을 수 없습니다.")

    if user_uuid not in (str(room.creator_id), str(room.participant_id)):
        raise HTTPException(status_code=403, detail="이 채팅방에 접근 권한이 없습니다.")

    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.room_id == room_id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    return messages


@router.delete("/rooms/{room_id}", status_code=200)
def delete_chat_room(
    room_id: UUID,
    user_uuid: str = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """채팅방 삭제 (참여자만 삭제 가능)"""
    room = db.query(ChatRoom).filter(ChatRoom.room_id == room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="채팅방을 찾을 수 없습니다.")

    if user_uuid not in (str(room.creator_id), str(room.participant_id)):
        raise HTTPException(status_code=403, detail="이 채팅방을 삭제할 권한이 없습니다.")

    db.delete(room)
    db.commit()
    
    return {"message": "채팅방이 정상적으로 삭제되었습니다."}
