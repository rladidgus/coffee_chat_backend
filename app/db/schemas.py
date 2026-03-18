from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from uuid import UUID
from datetime import datetime

# -----------------
# 1. Profile (프로필)
# -----------------
class ProfileBase(BaseModel):
    nickname: Optional[str] = None
    info: Optional[str] = "반갑습니다! 커피챗 해요."
    profile_img: Optional[str] = None
    github_url: Optional[str] = None
    github_id: Optional[str] = None
    tech_stack: Optional[Dict[str, Any]] = None
    main_lang: Optional[str] = None

class ProfileUpdate(ProfileBase):
    pass

class ProfileResponse(ProfileBase):
    user_id: UUID
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}  # (구 orm_mode=True) DB 모델을 Pydantic으로 변환 허용


# -----------------
# 2. Review (리뷰)
# -----------------
class ReviewBase(BaseModel):
    rating: int = Field(..., ge=1, le=5, description="1에서 5 사이의 별점")
    comment: Optional[str] = None

class ReviewCreate(ReviewBase):
    pass # 작성자 id는 인증 토큰에서, 대상은 URL 등에서 가져옴

class ReviewResponse(ReviewBase):
    review_id: UUID
    user_id: UUID
    reviewer_id: UUID
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# -----------------
# 3. Post (게시물 피드)
# -----------------
class PostBase(BaseModel):
    title: str
    content: Optional[str] = None
    code_content: Optional[str] = None

class PostCreate(PostBase):
    pass

class PostUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    code_content: Optional[str] = None

class PostAuthorResponse(BaseModel):
    nickname: Optional[str] = None
    github_id: Optional[str] = None
    profile_img: Optional[str] = None

    model_config = {"from_attributes": True}

class PostResponse(PostBase):
    post_id: UUID
    user_id: UUID
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    author: Optional[PostAuthorResponse] = None

    model_config = {"from_attributes": True}


# -----------------
# 4. Story (스토리)
# -----------------
class StoryBase(BaseModel):
    content: Optional[str] = None
    is_active: bool = True

class StoryCreate(StoryBase):
    pass

class StoryResponse(StoryBase):
    story_id: UUID
    user_id: UUID
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# -----------------
# 5. Follow (팔로우)
# -----------------
class FollowResponse(BaseModel):
    follower_id: UUID
    following_id: UUID
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# -----------------
# 6. ChatRoom (채팅방)
# -----------------
class ChatRoomCreate(BaseModel):
    user_id: UUID

class ChatRoomResponse(BaseModel):
    room_id: UUID
    creator_id: UUID
    participant_id: UUID
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# -----------------
# 7. ChatMessage (채팅 메시지)
# -----------------
class ChatMessageResponse(BaseModel):
    message_id: UUID
    room_id: UUID
    sender_id: UUID
    content: str
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
