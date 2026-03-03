# ☕ coffee_chat: 개발자 실시간 커피챗 플랫폼

"개발자를 발견하고, 신뢰하고, 바로 대화하세요."  
형식적인 절차 없이 필요할 때 즉시 연결되는 개발자 특화 실시간 1:1 커피챗 플랫폼입니다.

---

## 1. 서비스 개요

- **한 줄 설명**: 개발자들이 스토리 기반으로 일상을 공유하고, 실시간으로 커피챗을 연결하는 플랫폼
- **해결 방향**:
  - **가벼운 노출**: 스토리 및 게시물 기반의 UI로 접근성 향상
  - **신뢰 확보**: GitHub 연동 프로필을 통한 개발자 정체성 검증
  - **즉시 연결**: 복잡한 신청 과정 없는 소액 유료/무료 1:1 채팅

## 2. 기술 스택

- **Backend**: Python 3.10 (FastAPI)
- **Database / Auth**: Supabase
- **Real-time**: Supabase Realtime (Websocket)
- **Container**: Docker / Docker Hub
- **CI/CD**: GitHub Actions
- **Deployment**: Render

---

## 3. 유저 및 인증 정책

### 3.1 인증 (Authentication)

- **방식**: GitHub OAuth 로그인 (Supabase Auth)
- **고유 식별자**: 소셜 Provider(GitHub)에서 제공하는 고유 ID

### 3.2 프로필 설정 (Profiles)

- **닉네임**: 최초 로그인 시 이메일의 `@` 앞부분으로 자동 설정됩니다. (마이페이지에서 수정 가능, 중복 허용)
- **자동화**: 유저가 GitHub으로 가입하는 즉시 DB 트리거를 통해 `profiles` 테이블에 기본 정보가 생성됩니다.

---

## 4. 데이터베이스 스키마 (SQL)

Supabase SQL Editor에 복사하여 사용할 수 있는 테이블 정의입니다. `auth.users` 테이블과의 관계를 고려하여 설계되었습니다.

```sql
-- 1. 사용자 프로필 테이블
create table public.profiles (
  user_id uuid references auth.users not null primary key,
  nickname text,
  info text default '반갑습니다! 커피챗 해요.',
  profile_img text,
  github_url text,
  github_id text,        -- 깃허브 사용자 아이디
  tech_stack jsonb,     -- 전체 기술 언어 비중 (예: {"Python": 5000, "JS": 2000})
  main_lang text,       -- 가장 많이 사용한 언어
  updated_at timestamp with time zone default now()
);

-- 2. 팔로우 테이블
create table public.follows (
  follower_id uuid references public.profiles(user_id) on delete cascade,
  following_id uuid references public.profiles(user_id) on delete cascade,
  created_at timestamp with time zone default now(),
  primary key (follower_id, following_id)
);

-- 3. 리뷰 테이블
create table public.reviews (
  review_id uuid default gen_random_uuid() primary key,
  target_id uuid references public.profiles(user_id) on delete cascade,
  reviewer_id uuid references public.profiles(user_id) on delete cascade,
  rating int check (rating >= 1 and rating <= 5),
  comment text,
  created_at timestamp with time zone default now()
);

-- 4. 게시물 테이블
create table public.posts (
  post_id uuid default gen_random_uuid() primary key,
  user_id uuid references public.profiles(user_id) on delete cascade,
  title text not null,
  content text,
  code_content text,
  created_at timestamp with time zone default now(),
  updated_at timestamp with time zone default now()
);

-- 5. 스토리 테이블 (24시간 휘발성 등 비즈니스 로직용)
create table public.stories (
  story_id uuid default gen_random_uuid() primary key,
  user_id uuid references public.profiles(user_id) on delete cascade,
  content text,
  is_active boolean default true,
  created_at timestamp with time zone default now()
);

-- [핵심] 신규 유저 가입 시 프로필 자동 생성 트리거
create or replace function public.handle_new_user()
returns trigger as $$
begin
  insert into public.profiles (user_id, nickname, profile_img)
  values (
    new.id, 
    coalesce(new.raw_user_meta_data->>'full_name', split_part(new.email, '@', 1)), 
    new.raw_user_meta_data->>'avatar_url'
  );
  return new;
end;
$$ language plpgsql security definer;

-- 트리거 생성 (이미 존재할 경우를 대비해 삭제 후 생성 권장)
drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute procedure public.handle_new_user();


## 🔌 API 엔드포인트 명세 (API Endpoints)

| 분류 | 메서드 | 엔드포인트 | 설명 |
| :--- | :--- | :--- | :--- |
| **인증** | `POST` | `/oauth/login` | GitHub OAuth 로그인 연동 |
| | `POST` | `/oauth/logout` | 로그아웃 및 세션 종료 |
| **유저** | `GET` | `/users/{user_id}/profile` | 특정 유저의 상세 프로필 및 리뷰 목록 조회 |
| | `POST` | `/follow/{user_id}` | 특정 유저 팔로우/언팔로우 토글 (Toggle) |
| | `POST` | `/users/{user_id}/reviews` | 커피챗 완료 후 상대방에 대한 만족도 리뷰 작성 |
| **피드** | `GET` | `/posts` | 시스템 전체 게시물 목록 조회 (최신순) |
| | `GET` | `/posts/following` | 내가 팔로우한 유저들의 게시물만 필터링하여 보기 |
| | `POST` | `/posts` | 새로운 게시물 업로드 (텍스트 및 코드 스니펫 포함) |
| | `GET` | `/posts/{post_id}` | 특정 게시물의 상세 내용 및 코드 데이터 조회 |
| **스토리** | `GET` | `/stories` | 현재 활성화된 팔로잉 유저들의 실시간 스토리 목록 |
| | `POST` | `/stories` | 가벼운 일상이나 상태를 공유하는 새로운 스토리 업로드 |
| **채팅** | `GET` | `/chat/rooms` | 내가 참여 중인 모든 채팅방 리스트 조회 |
| | `POST` | `/chat/rooms` | 특정 유저와의 새로운 1:1 커피챗 채팅방 생성 |
| | `GET` | `/chat/rooms/{room_id}/messages` | 해당 채팅방의 이전 대화 기록(메시지 히스토리) 로드 |

---

## 5. 피드 알고리즘 테스트 (Faker 연동)

알고리즘 고도화 및 화면 구성을 위해 Python `Faker` 라이브러리를 사용해 임의의 데이터를 구축합니다.
1. **관리자 권한 회원가입**: `SUPABASE_SERVICE_ROLE_KEY`를 이용하여 Supabase `auth.users`에 가짜 유저(50명)를 직접 가입시킵니다.
2. **프로필 동기화**: DB 트리거에 의해 생성된 `profiles` 지표를 Faker로 만든 가짜 닉네임, 기술 스택 데이터로 업데이트합니다.
3. **더미 게시물 생성**: 생성된 가짜 유저들의 `user_id`를 외래키로 사용하여 랜덤한 게시물(200개)을 생성합니다.
