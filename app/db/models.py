import uuid
from sqlalchemy import Column, String, Text, Integer, Boolean, DateTime, ForeignKey, CheckConstraint, PrimaryKeyConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .database import Base

# 1. 사용자 프로필 테이블
class Profile(Base):
    __tablename__ = "profiles"

    user_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nickname = Column(String)
    info = Column(Text, server_default='반갑습니다! 커피챗 해요.')
    profile_img = Column(String)
    github_url = Column(String)
    github_id = Column(String)
    tech_stack = Column(JSONB)  # 전체 기술 언어 비중 저장
    main_lang = Column(String)  # 가장 많이 사용한 언어
    ai_summary = Column(JSONB)  # AI 분석 결과 캐시
    ai_analyzed_at = Column(DateTime(timezone=True))  # 마지막 AI 분석 시각 (24시간 캐싱)
    last_active_at = Column(DateTime(timezone=True), server_default=func.now()) # 최근 접속(활동) 시간
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # 관계 설정 (작성한 게시글, 받은 리뷰 등)
    posts = relationship("Post", back_populates="author", cascade="all, delete-orphan")
    stories = relationship("Story", back_populates="user", cascade="all, delete-orphan")

# 2. 팔로우 테이블
class Follow(Base):
    __tablename__ = "follows"

    follower_id = Column(UUID(as_uuid=True), ForeignKey("profiles.user_id", ondelete="CASCADE"), primary_key=True)
    following_id = Column(UUID(as_uuid=True), ForeignKey("profiles.user_id", ondelete="CASCADE"), primary_key=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

# 3. 리뷰 테이블
class Review(Base):
    __tablename__ = "reviews"

    review_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    reviewer_id = Column(UUID(as_uuid=True), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    rating = Column(Integer)
    comment = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # 별점 1~5점 제한 조건
    __table_args__ = (CheckConstraint('rating >= 1 AND rating <= 5', name='check_rating_range'),)

# 4. 게시물 테이블
class Post(Base):
    __tablename__ = "posts"

    post_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    title = Column(String, nullable=False)
    content = Column(Text)
    code_content = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    author = relationship("Profile", back_populates="posts")

# 5. 스토리 테이블
class Story(Base):
    __tablename__ = "stories"

    story_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    content = Column(Text)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("Profile", back_populates="stories")

# 6. 채팅방 테이블
class ChatRoom(Base):
    __tablename__ = "chat_rooms"

    room_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # 채팅방 생성자(예: 멘티/신청자)
    creator_id = Column(UUID(as_uuid=True), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    # 채팅방 참여자(예: 멘토/수락자)
    participant_id = Column(UUID(as_uuid=True), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # 관계 설정 (프로필 정보 접근 용이)
    creator = relationship("Profile", foreign_keys=[creator_id])
    participant = relationship("Profile", foreign_keys=[participant_id])
    messages = relationship("ChatMessage", back_populates="room", cascade="all, delete-orphan")

# 7. 채팅 메시지 테이블
class ChatMessage(Base):
    __tablename__ = "chat_messages"

    message_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    room_id = Column(UUID(as_uuid=True), ForeignKey("chat_rooms.room_id", ondelete="CASCADE"))
    sender_id = Column(UUID(as_uuid=True), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # 관계 설정
    room = relationship("ChatRoom", back_populates="messages")
    sender = relationship("Profile", foreign_keys=[sender_id])