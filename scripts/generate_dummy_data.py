import os
import random
import uuid
from faker import Faker
from dotenv import load_dotenv
from supabase import create_client, Client

# 가짜 유저 데이터 생성 및 DB에 저장

# .env 불러오기
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
# 가짜 회원가입을 위해서는 일반 KEY가 아닌 어드민 전용 SERVICE_ROLE_KEY가 필수입니다.
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

if not SUPABASE_SERVICE_ROLE_KEY or "여기에" in SUPABASE_SERVICE_ROLE_KEY:
    print("❌ .env 파일에 SUPABASE_SERVICE_ROLE_KEY를 먼저 설정해주세요!")
    exit(1)

# 어드민 클라이언트 생성
supabase_admin: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)
fake = Faker("ko_KR")

USER_COUNT = 50
POST_COUNT = 200

# 기술 스택 후보군
TECH_STACKS = ["Python", "JavaScript", "TypeScript", "Java", "Go", "C++", "Rust", "Swift"]

def generate_dummy_data():
    print("🚀 가짜 유저 및 게시물 데이터 생성을 시작합니다...")
    
    created_user_ids = []

    # 1. 50명의 가짜 유저 회원가입 및 프로필 업데이트
    for i in range(USER_COUNT):
        email = f"dummy_{fake.unique.user_name()}@test.com"
        password = "Password123!"
        name = fake.name()
        
        # 어드민 권한으로 이메일 회원가입 (바로 인증됨)
        try:
            res = supabase_admin.auth.admin.create_user({
                "email": email,
                "password": password,
                "email_confirm": True, # 이메일 인증 절차 무시
                "user_metadata": {"full_name": name, "avatar_url": f"https://i.pravatar.cc/150?u={email}"}
            })
            user_id = res.user.id
            created_user_ids.append(user_id)
            
            # 주 언어 및 기술 스택 비중 랜덤 생성
            main_lang = random.choice(TECH_STACKS)
            tech_stack = {main_lang: random.randint(3000, 10000), random.choice(TECH_STACKS): random.randint(1000, 3000)}
            
            # 혹시 SQL 트리거가 작동하지 않은 경우를 대비해 upsert(삽입 or 수정) 사용
            supabase_admin.table("profiles").upsert({
                "user_id": user_id,
                "nickname": name,
                "profile_img": f"https://i.pravatar.cc/150?u={email}",
                "github_id": fake.user_name(),
                "main_lang": main_lang,
                "tech_stack": tech_stack,
                "info": fake.sentence(nb_words=10)
            }).execute()
            
            print(f"✅ 유저 생성 완료: {name} ({i+1}/{USER_COUNT})")
            
        except Exception as e:
            print(f"⚠️ 유저 생성 실패: {email} | {e}")
            
    print("\n🚀 가짜 피드 게시물 생성을 시작합니다...")

    # 2. 200개의 가짜 게시물 생성
    posts = []
    for i in range(POST_COUNT):
        random_user_id = random.choice(created_user_ids)
        title = fake.catch_phrase()
        content = fake.text(max_nb_chars=500)
        
        # 30% 확률로 가짜 파이썬 코드 스니펫 삽입
        code_content = ""
        if random.random() < 0.3:
            code_content = f"def {fake.word()}():\n    print('Hello World in {random.choice(TECH_STACKS)}')\n    return True"
            
        posts.append({
            "post_id": str(uuid.uuid4()),  # 수동으로 UUID 생성하여 해결
            "user_id": random_user_id,
            "title": title,
            "content": content,
            "code_content": code_content if code_content else None
        })
        
        # 한번에 많이 넣으면 무리가 갈 수 있으므로 50개씩 나눠서 insert
        if len(posts) == 50:
            supabase_admin.table("posts").insert(posts).execute()
            posts = []
            print(f"✅ 게시물 50개 삽입 완료... ({i+1}/{POST_COUNT})")
            
    # 남은 데이터 마저 삽입
    if posts:
        supabase_admin.table("posts").insert(posts).execute()
        print(f"✅ 게시물 잔여분 삽입 완료")

    print(f"\n🎉 성공! 총 {len(created_user_ids)}명의 유저와 {POST_COUNT}개의 게시물이 생성되었습니다.")

if __name__ == "__main__":
    generate_dummy_data()
