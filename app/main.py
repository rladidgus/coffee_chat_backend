from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import oauth, users, posts, stories, chat, trends
app = FastAPI(
    title="coffee_chat API",
    description="개발자를 발견하고, 신뢰하고, 바로 대화하세요.",
    version="1.0.0"
)

# CORS 설정 (프론트엔드 localhost:3000 허용)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],  # GET, POST, PUT, DELETE 등 모든 메서드 허용
    allow_headers=["*"],  # 모든 헤더 허용
)

# DB 모델 생성 (앱 시작 시 테이블들을 읽고, 없으면 Supabase에 생성해줌)
from app.db.database import engine
from app.db import models
models.Base.metadata.create_all(bind=engine)

# 라우터 등록
app.include_router(oauth.router, prefix="/oauth", tags=["인증"])
app.include_router(users.router, prefix="/users", tags=["유저"]) # /users 및 /follow
app.include_router(posts.router, prefix="/posts", tags=["피드"])
app.include_router(stories.router, prefix="/stories", tags=["스토리"])
app.include_router(chat.router, prefix="/chat", tags=["채팅"])
app.include_router(trends.router, prefix="/trends", tags=["트렌딩"])

@app.get("/")
def read_root():
    return {"message": "Welcome to coffee_chat API"}
