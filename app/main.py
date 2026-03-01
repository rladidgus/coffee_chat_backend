from fastapi import FastAPI
from app.routers import auth, users, posts, stories, chat

app = FastAPI(
    title="coffee_chat API",
    description="개발자를 발견하고, 신뢰하고, 바로 대화하세요.",
    version="1.0.0"
)

# DB 모델 생성 (앱 시작 시 테이블들을 읽고, 없으면 Supabase에 생성해줌)
from app.db.database import engine
from app.db import models
models.Base.metadata.create_all(bind=engine)

# 라우터 등록
app.include_router(auth.router, prefix="/oauth", tags=["인증"])
app.include_router(users.router, prefix="", tags=["유저"]) # /users 및 /follow
app.include_router(posts.router, prefix="/posts", tags=["피드"])
app.include_router(stories.router, prefix="/stories", tags=["스토리"])
app.include_router(chat.router, prefix="/chat", tags=["채팅"])

@app.get("/")
def read_root():
    return {"message": "Welcome to coffee_chat API"}
