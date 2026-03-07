# AI 개발자 프로필 분석 기능 구현 가이드

## 프로젝트 개요

`coffee_chat_backend`는 개발자들이 커피챗을 나누는 SNS 플랫폼이다.
GitHub OAuth 로그인 후 `POST /users/me/sync-github`를 통해 `tech_stack`(JSONB)과 `main_lang`이 DB에 저장된다.

**추가할 기능**: 유저의 tech_stack과 GitHub 레포지토리를 AI 모델로 분석하여

- 어떤 프로젝트 기반인지
- 강점과 약점이 무엇인지

를 자동으로 요약해주는 `POST /users/me/analyze` 엔드포인트.

---

## 최종 결정 사항 (검토 완료)

| 항목 | 결정 | 이유 |
| :--- | :--- | :--- |
| AI 접근법 | Fine-tuning만 (RAG 제외) | 입력이 자기완결적 (tech_stack + repos), RAG는 과도한 복잡도 |
| 모델 | `microsoft/Phi-3-mini-4k-instruct` | 3.8B, M1 Pro에서 ~40 토큰/초, 경량 + 고성능 |
| 추론/학습 프레임워크 | `mlx-lm` | Apple Silicon 전용, PyTorch MPS보다 2~3배 빠름 |
| 데이터 수집 | GitHub Public API | 완전 합법, 토큰 사용 시 시간당 5,000회 무료 |
| 레이블 생성 | GPT-4o mini | 1,000개에 $0.5~1, 생성 후 검수 |

> **RAG를 쓰지 않는 이유**: RAG는 최신 정보 검색이나 대규모 문서 참조가 필요할 때 유효하다.
> 이 프로젝트는 입력(tech_stack, repo 목록)만으로 분석이 가능하므로 파인튜닝만으로 충분하다.
> RAG는 모델 성능이 부족하다고 느껴질 때 2단계로 추가 고려한다.

---

## 환경 (M1 Pro 기준)

```text
MacBook M1 Pro (유니파이드 메모리 16GB)
- CPU/GPU가 메모리 공유 → 16GB 전부를 모델에 활용 가능
- bitsandbytes 사용 불가 (Linux/CUDA 전용) → MLX 내장 양자화 사용
- Google Colab T4 (무료) 병행 가능
```

### M1 Pro 실제 성능 (4-bit 양자화 기준)

| 작업 | 가능 여부 | 속도 |
| :--- | :--- | :--- |
| Phi-3-mini (3.8B) 추론 | 가능 | ~40 토큰/초 |
| Mistral-7B 추론 | 가능 | ~20 토큰/초 |
| Llama 3.1 8B 추론 | 가능 | ~15 토큰/초 |
| Phi-3-mini LoRA 파인튜닝 | 가능 | 몇 시간 |
| Mistral-7B LoRA 파인튜닝 | 가능 (느림) | 반나절 이상 |

---

## 기술 스택

```text
추론 / 파인튜닝  : mlx-lm          (Apple Silicon 전용)
임베딩 (예비)   : sentence-transformers  (RAG 추가 시)
데이터 관리     : datasets, huggingface_hub
모델 허브       : HuggingFace (microsoft/Phi-3-mini-4k-instruct)
```

### 설치

```bash
pip install mlx-lm datasets huggingface_hub openai httpx python-dotenv
```

---

## AI 분석 결과 구조

```json
{
  "project_type": "시니어 백엔드 아키텍트 지망생",
  "strengths": ["분산 시스템 설계", "비동기 프로그래밍", "테스트 주도 개발"],
  "weaknesses": ["클라우드 인프라(IaC)", "프론트엔드 협업 경험"],
  "detailed_analysis": {
    "technical_depth": "FastAPI를 활용한 비동기 최적화 경험이 매우 풍부함. 특히 Redis를 단순 저장소가 아닌 캐싱 아키텍처로 활용한 점이 돋보임.",
    "collaboration_style": "테스트 커버리지를 중시하고 코드 리팩토링 레포지토리가 있는 것으로 보아, 유지보수성이 높은 코드를 지향함.",
    "growth_path": "현재 백엔드 역량은 탄탄하나, 대규모 인프라 운영(Terraform, K8s) 경험을 추가한다면 풀스택 아키텍트로 성장 가능함."
  },
  "summary": "단순한 기능 구현을 넘어 시스템의 효율성과 확장성을 고민하는 개발자입니다. 특히 Python 생태계의 성능 최적화에 깊은 이해도를 가지고 있으며, 테스트 주도 개발 방식으로 안정적인 코드베이스를 유지합니다."
}
```

> **항목 설명**
>
> - `project_type`: 개발자 유형을 한 줄로 (구체적일수록 좋음)
> - `strengths` / `weaknesses`: 기술 스택과 레포 활동 근거로 도출한 강점/약점
> - `detailed_analysis.technical_depth`: 기술적 깊이와 특이점 분석
> - `detailed_analysis.collaboration_style`: 코드 스타일, 테스트, 문서화 패턴으로 추론한 협업 성향
> - `detailed_analysis.growth_path`: 현재 수준에서 다음 단계 성장 방향 제안
> - `summary`: 위 항목을 자연어로 통합한 2~3문장 서술

---

## 수집 데이터 구조 (raw_github_profiles.json)

유저 1명당 아래 필드를 수집한다.

| 필드 | 설명 | 수집 방법 |
| :--- | :--- | :--- |
| `tech_stack` | 언어별 바이트 합계 `{"Python": 52000, ...}` | 레포별 languages API |
| `main_lang` | 가장 많이 사용한 언어 | tech_stack 최댓값 |
| `all_topics` | 전체 레포 topics 집계 (중복 제거) | repos.topics 합산 |
| `activity` | 최근 1년 활성 레포 비율 | pushed_at 기준 |
| `repos[].description` | 레포 설명 | repos API |
| `repos[].topics` | 레포 태그 | repos API |
| `repos[].stars` | 스타 수 | repos API |
| `repos[].readme_summary` | README 핵심 문구 (배지·이미지 제거, 600자) | readme API, **상위 5개만** |
| `repos[].dependencies` | 의존성 패키지명 목록 (버전 제외, 최대 20개) | contents API, **상위 5개만** |

### 지원하는 의존성 파일

| 언어 | 파일 우선순위 |
| :--- | :--- |
| Python | `requirements.txt` → `pyproject.toml` → `Pipfile` |
| JavaScript / TypeScript | `package.json` |
| Go | `go.mod` |
| Rust | `Cargo.toml` |
| Java | `pom.xml` → `build.gradle` |
| Ruby | `Gemfile` |
| PHP | `composer.json` |

---

## 학습 데이터 구조

### Input 텍스트 포맷

```text
Stack: Python(75%), Go(20%), Redis(5%)
Key Repos:
- fastapi-scaler (⭐400, topics: MSA, async, redis-caching): 분산 환경에서의 비동기 처리 최적화
  README: High-performance async API server built with FastAPI. Handles 10k+ concurrent requests...
  Deps: fastapi, uvicorn, redis, celery, pytest, httpx
- legacy-refactor (⭐10, topics: django, microservices): Django 모놀리스를 마이크로서비스로 분리
  README: Migrating monolithic Django app to microservices architecture...
  Deps: django, djangorestframework, docker, rabbitmq
All Topics: MSA, Redis-Caching, Pytest, distributed-system, async
Activity: 최근 1년간 활성 레포 8개 / 전체 12개
```

### Output JSON 포맷

```json
{
  "project_type": "시니어 백엔드 아키텍트 지망생",
  "strengths": ["분산 시스템 설계", "비동기 프로그래밍", "테스트 주도 개발"],
  "weaknesses": ["클라우드 인프라(IaC)", "프론트엔드 협업 경험"],
  "detailed_analysis": {
    "technical_depth": "FastAPI를 활용한 비동기 최적화 경험이 풍부하며, Redis를 캐싱 아키텍처로 활용한 점이 돋보임.",
    "collaboration_style": "테스트 픽스처 라이브러리를 별도 레포로 관리할 만큼 팀 생산성을 중시함.",
    "growth_path": "인프라(Terraform, K8s) 경험을 추가하면 풀스택 아키텍트로 성장 가능."
  },
  "summary": "시스템 효율성과 확장성을 고민하는 개발자입니다. Python 생태계의 성능 최적화에 깊은 이해도를 가지고 있습니다."
}
```

### 파일 구조 (train/valid)

```json
[
  {
    "input": "Stack: Python(75%)...",
    "output": "{\"project_type\": ...}"
  }
]
```

> **주의**: mlx-lm LoRA 학습은 위 JSON 배열이 아닌 **JSONL 형식**을 요구한다.
> `generate_labels.py`가 `train.jsonl` / `valid.jsonl`도 함께 생성한다.
> mlx-lm이 읽는 파일: `data/train.jsonl`, `data/valid.jsonl`

### mlx-lm용 JSONL 포맷

```jsonl
{"text": "<s>[INST] Stack: Python(75%)...\n위 개발자를 분석해줘 [/INST] {\"project_type\": ...}</s>"}
```

### 최소 필요 데이터 양

| 용도 | 필요량 |
| :--- | :--- |
| LoRA 파인튜닝 학습 | 100~300개 |
| 검증 (과적합 방지) | 50개 |
| 합계 | **150~350개** |

---

## 데이터 수집 방법 (scripts/collect_data.py)

**합법성**: GitHub API는 공개 데이터 수집을 위해 공식 제공하는 인터페이스다.
웹 스크래핑(HTML 파싱)과 다르며 ToS 위반이 아니다.

**계정 정지 방지 규칙**:

1. 개인 액세스 토큰 사용 (시간당 60회 → 5,000회)
2. 요청 사이 0.3~1.0초 딜레이
3. `X-RateLimit-Remaining` 헤더 체크 후 15 미만이면 자동 대기

### API 호출 수 (유저 1명 기준)

| 작업 | 호출 수 |
| :--- | :--- |
| 레포 목록 | 1 |
| 언어 통계 (최대 15개 레포) | ~15 |
| README (상위 5개 레포) | ~5 |
| 의존성 파일 (상위 5개 레포) | ~5 |
| 합계 | **~26회** |

100명 기준 약 2,600회 → 시간당 5,000회 한도 내에서 여유 있음.

### 핵심 함수 요약

```python
# scripts/collect_data.py 핵심 로직 요약

async def fetch_readme_summary(client, owner, repo) -> str:
    # GET /repos/{owner}/{repo}/readme
    # base64 디코딩 → 배지/이미지/HTML 제거 → 앞 600자 반환

async def fetch_dep_packages(client, owner, repo, main_lang) -> list[str]:
    # 언어별 DEP_FILES 우선순위로 파일 탐색
    # GET /repos/{owner}/{repo}/contents/{filename}
    # requirements.txt / package.json / go.mod / Cargo.toml 등 파싱
    # 패키지명만 추출 (버전 제외), 최대 20개

async def collect_user(client, username) -> dict:
    # 1. 레포 목록 (fork 제외)
    # 2. 언어 통계 (상위 15개 레포)
    # 3. 상위 5개 레포(stars 순) → README + 의존성 수집
    # 반환: tech_stack, main_lang, all_topics, activity, repos[]
```

---

## 레이블 생성 (scripts/generate_labels.py)

수집한 raw 데이터에 output(분석 결과)을 붙이는 과정.
비용: 1,000개 기준 $0.5~1 수준.

### build_input_text 핵심 로직

```python
def build_input_text(profile: dict) -> str:
    # 1. 언어 비중 (상위 5개)
    lang_pct = "Python(75%), Go(20%), Redis(5%)"

    # 2. 상위 10개 레포 (stars 내림차순)
    #    - description, topics, stars
    #    - readme_summary (있을 경우)
    #    - dependencies (있을 경우)
    repo_lines = [
        "- fastapi-scaler (⭐400, topics: MSA, async): 분산 처리 최적화",
        "  README: High-performance async API...",
        "  Deps: fastapi, uvicorn, redis, celery",
    ]

    # 3. All Topics + Activity
    return f"Stack: {lang_pct}\nKey Repos:\n...\nAll Topics: ...\nActivity: ..."
```

### GPT-4o mini 시스템 프롬프트

```python
SYSTEM_PROMPT = """
You are an expert developer profiler. Analyze the given developer's GitHub profile data,
then return a JSON with exactly these fields (all values in Korean):

{
  "project_type": "개발자 유형을 구체적으로 한 줄로",
  "strengths": ["강점 3가지"],
  "weaknesses": ["약점 2~3가지"],
  "detailed_analysis": {
    "technical_depth": "기술적 깊이와 특이점 (2~3문장, 구체적 기술명 포함)",
    "collaboration_style": "협업 성향 추론 (1~2문장)",
    "growth_path": "다음 성장 방향 (1~2문장, 구체적 기술명 포함)"
  },
  "summary": "2~3문장 서술 (3인칭 금지, '~개발자입니다' 형식)"
}

Return ONLY valid JSON. No markdown, no extra text.
Weaknesses = absence of tech areas, not opinions.
"""
```

### 출력 파일

| 파일 | 형식 | 용도 |
| :--- | :--- | :--- |
| `data/labeled_all.json` | JSON 배열 | 전체 레이블 백업 |
| `data/train.json` | JSON 배열 (80%) | 검수/확인용 |
| `data/valid.json` | JSON 배열 (20%) | 검수/확인용 |
| `data/train.jsonl` | JSONL | **mlx-lm 학습 입력** |
| `data/valid.jsonl` | JSONL | **mlx-lm 검증 입력** |

---

## LoRA 파인튜닝 (MLX, M1 Pro)

```bash
# 1. 모델 다운로드
huggingface-cli download microsoft/Phi-3-mini-4k-instruct --local-dir ./models/phi3-mini

# 2. LoRA 파인튜닝 실행 (M1 Pro에서 몇 시간 소요)
#    --data ./data 를 지정하면 data/train.jsonl, data/valid.jsonl 자동 탐색
python -m mlx_lm.lora \
  --model ./models/phi3-mini \
  --train \
  --data ./data \
  --batch-size 4 \
  --lora-layers 8 \
  --iters 1000 \
  --val-batches 10 \
  --adapter-path ./adapters/phi3-mini-developer-analyzer

# 3. 어댑터 병합 (배포용 단일 모델 생성)
python -m mlx_lm.fuse \
  --model ./models/phi3-mini \
  --adapter-path ./adapters/phi3-mini-developer-analyzer \
  --save-path ./models/phi3-mini-finetuned
```

---

## 추론 코드 (app/services/ai_analysis.py)

```python
from mlx_lm import load, generate
import json

_model = None
_tokenizer = None


def get_model():
    global _model, _tokenizer
    if _model is None:
        # 파인튜닝 전: 기본 모델 / 파인튜닝 후: finetuned 모델 경로로 교체
        _model, _tokenizer = load("microsoft/Phi-3-mini-4k-instruct")
    return _model, _tokenizer


def build_prompt(tech_stack: dict, repos: list[dict], all_topics: list[str] = None, activity: str = "") -> str:
    total = sum(tech_stack.values()) or 1
    lang_pct = ", ".join(
        f"{lang}({bytes_/total*100:.0f}%)"
        for lang, bytes_ in sorted(tech_stack.items(), key=lambda x: -x[1])[:5]
    )
    # stars 내림차순 상위 10개 레포
    top_repos = sorted(repos, key=lambda r: r.get("stars", 0), reverse=True)[:10]
    repo_lines = []
    for r in top_repos:
        if not r.get("description") and not r.get("topics") and not r.get("readme_summary"):
            continue
        topics_str = ", ".join(r.get("topics", [])) or "없음"
        line = f"- {r['name']} (⭐{r.get('stars', 0)}, topics: {topics_str}): {r.get('description', '')}"
        if r.get("readme_summary"):
            line += f"\n  README: {r['readme_summary'][:200]}"
        if r.get("dependencies"):
            line += f"\n  Deps: {', '.join(r['dependencies'][:10])}"
        repo_lines.append(line)

    all_topics_str = ", ".join((all_topics or [])[:15]) or "없음"

    return (
        f"Stack: {lang_pct}\n"
        f"Key Repos:\n" + "\n".join(repo_lines) + "\n"
        f"All Topics: {all_topics_str}\n"
        f"Activity: {activity or '정보 없음'}\n\n"
        "위 개발자를 분석하여 project_type, strengths, weaknesses, "
        "detailed_analysis(technical_depth/collaboration_style/growth_path), summary 필드를 포함한 JSON으로 응답해줘."
    )


def analyze_developer(tech_stack: dict, repos: list[dict], all_topics: list[str] = None, activity: str = "") -> dict:
    model, tokenizer = get_model()
    prompt = build_prompt(tech_stack, repos, all_topics, activity)

    response = generate(model, tokenizer, prompt=prompt, max_tokens=1024, temp=0.3, verbose=False)

    try:
        start = response.find("{")
        end = response.rfind("}") + 1
        return json.loads(response[start:end])
    except Exception:
        return {
            "project_type": "분석 불가",
            "strengths": [],
            "weaknesses": [],
            "detailed_analysis": {"technical_depth": "", "collaboration_style": "", "growth_path": ""},
            "summary": response.strip()
        }
```

---

## 정량적 지표 평가 (scripts/evaluate.py)

### 학습 중 자동 측정 (mlx-lm 출력)

LoRA 학습 실행 시 아래 지표가 자동 출력된다.

```text
Iter 100: Train loss 2.341, Val loss 2.180, Tokens/sec 412
Iter 500: Train loss 1.102, Val loss 1.089, Tokens/sec 421
```

- **Train loss**: 학습 데이터 손실값 (낮을수록 좋음)
- **Val loss**: 검증 데이터 손실값 — 이 값이 올라가기 시작하면 과적합
- **목표**: Val loss가 Train loss와 함께 수렴하는 것

### 학습 후 평가 스크립트 (scripts/evaluate.py)

mlx-lm은 loss 외 추가 지표를 자동 제공하지 않으므로 직접 실행해야 한다.

```bash
# 베이스 모델 기준값 측정
python scripts/evaluate.py --model microsoft/Phi-3-mini-4k-instruct

# 파인튜닝 후 개선폭 측정
python scripts/evaluate.py --model ./models/phi3-mini-finetuned
```

### 측정 지표 4가지

| 지표 | 기준 | 목표 |
| :--- | :--- | :--- |
| **JSON 파싱 성공률** | 출력이 유효한 JSON인지 | 90% 이상 |
| **필드 완성률** | 6개 필수 필드 모두 존재하는지 | 85% 이상 |
| **한국어 준수율** | summary 기준 한글 비중 30% 이상 | 90% 이상 |
| **길이 적정률** | summary 길이 50~300자 | 80% 이상 |

### 베이스 vs 파인튜닝 비교 예시

| 지표 | 베이스 모델 | 파인튜닝 후 |
| :--- | :--- | :--- |
| JSON 파싱 성공률 | ~60% | 95%+ |
| 필드 완성률 | ~40% | 90%+ |
| 한국어 준수율 | ~50% | 95%+ |
| 길이 적정률 | ~55% | 85%+ |

> evaluate.py 실행 시점: 3단계 LoRA 파인튜닝 완료 후

---

## 구현 단계 (순서)

```text
1단계: 데이터 수집 및 레이블링  ← 현재 진행 중
   - python scripts/collect_data.py  → data/raw_github_profiles.json
   - python scripts/generate_labels.py → data/train.jsonl, data/valid.jsonl
   - 목표: 학습 150개 + 검증 50개

2단계: 기본 모델로 MVP 먼저 테스트
   - 파인튜닝 전 Phi-3-mini 기본 모델로 분석 결과 품질 확인
   - app/services/ai_analysis.py 작성
   - POST /users/me/analyze 엔드포인트 구현 및 테스트

3단계: LoRA 파인튜닝
   - M1 Pro 로컬 또는 Google Colab T4에서 학습
   - data/train.jsonl, data/valid.jsonl 사용
   - 파인튜닝 모델로 교체 후 품질 비교

4단계: (선택) RAG 추가
   - 파인튜닝 후에도 품질이 부족하다고 판단될 때만 추가
   - sentence-transformers + FAISS로 유사 프로필 검색
```

---

## 신규 API 엔드포인트

```http
POST /users/me/analyze
Authorization: Bearer {supabase_access_token}

응답:
{
  "project_type": "시니어 백엔드 아키텍트 지망생",
  "strengths": ["분산 시스템 설계", "비동기 프로그래밍", "테스트 주도 개발"],
  "weaknesses": ["클라우드 인프라(IaC)", "프론트엔드 협업 경험"],
  "detailed_analysis": {
    "technical_depth": "FastAPI를 활용한 비동기 최적화 경험이 풍부하며, Redis를 캐싱 아키텍처로 활용한 점이 돋보임.",
    "collaboration_style": "테스트 커버리지를 중시하고 코드 리팩토링 레포지토리가 있는 것으로 보아, 유지보수성이 높은 코드를 지향함.",
    "growth_path": "인프라(Terraform, K8s) 경험을 추가하면 풀스택 아키텍트로 성장 가능함."
  },
  "summary": "시스템 효율성과 확장성을 고민하는 개발자입니다. Python 생태계의 성능 최적화에 깊은 이해도를 가지고 있으며, 테스트 주도 방식으로 안정적인 코드베이스를 유지합니다."
}
```

- DB `profiles` 테이블에 `ai_summary` (Text) 컬럼 추가 → 24시간 캐싱
- 기존 `get_current_user` 인증 재사용
- 기존 `services/github.py`의 레포 조회 재사용

---

## 디렉토리 구조 (추가 후)

```text
coffee_chat_backend/
├── app/
│   ├── services/
│   │   ├── github.py               # 기존 (재활용)
│   │   └── ai_analysis.py          # 신규: MLX 추론
│   └── routers/
│       └── users.py                # POST /users/me/analyze 추가
├── scripts/
│   ├── collect_data.py             # GitHub 데이터 수집 (README + 의존성 포함)
│   └── generate_labels.py          # GPT-4o mini 레이블 생성 + JSONL 변환
├── data/
│   ├── raw_github_profiles.json    # 수집 원본
│   ├── labeled_all.json            # 레이블 전체 백업
│   ├── train.json / valid.json     # 검수용 JSON
│   ├── train.jsonl                 # mlx-lm 학습 입력 ← 핵심
│   └── valid.jsonl                 # mlx-lm 검증 입력 ← 핵심
├── models/
│   ├── phi3-mini/                  # 기본 모델
│   └── phi3-mini-finetuned/        # 파인튜닝 완료 모델
└── adapters/
    └── phi3-mini-developer-analyzer/  # LoRA 어댑터
```
