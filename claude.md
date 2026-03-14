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
| 모델 | `mistral:7b` 또는 `llama3.1:8b` (Ollama) | MVP 평가 결과 4/4 목표 통과. phi3:mini·llama3.2:3b는 한국어·길이 미달로 탈락 |
| 추론 서버 | **Ollama** (Docker 서비스) | Docker 호환, OpenAI 호환 API, GGUF 포맷 지원 |
| 파인튜닝 | **mlx-lm** (M1 로컬) → GGUF 변환 → Ollama 로드 | 학습은 M1 네이티브, 서빙은 Docker |
| 데이터 수집 | GitHub Public API | 완전 합법, 토큰 사용 시 시간당 5,000회 무료 |
| 레이블 생성 | GPT-4o mini | 1,000개에 $0.5~1, 생성 후 검수 |

> **mlx-lm을 추론에 쓰지 않는 이유**: mlx-lm은 Apple Silicon 네이티브 전용이라 Docker에서 동작하지 않는다.
> Ollama는 Docker로 띄울 수 있고 OpenAI 호환 API를 제공하므로 코드 변경이 최소화된다.
> 파인튜닝은 여전히 M1에서 mlx-lm으로 진행하고, 결과물을 GGUF로 변환해 Ollama에 로드한다.
>
> **RAG를 쓰지 않는 이유**: 입력(tech_stack, repo 목록)만으로 분석이 가능하므로 파인튜닝만으로 충분하다.

---

## 환경

```text
서빙 (Docker)      : Ollama 컨테이너 → OpenAI 호환 HTTP API
파인튜닝 (M1 로컬) : mlx-lm (Apple Silicon 네이티브)
변환               : mlx_lm.convert → GGUF → Ollama 로드
Google Colab T4    : transformers + peft (LoRA) → GGUF 변환 대안
```

### M1 Pro Ollama 성능 (4-bit 양자화 기준)

| 작업 | 가능 여부 | 속도 |
| :--- | :--- | :--- |
| phi3:mini (3.8B) 추론 | 가능 | ~30~40 토큰/초 |
| mistral:7b 추론 | 가능 | ~15~20 토큰/초 |
| Phi-3-mini LoRA 파인튜닝 (mlx-lm) | M1 로컬만 가능 | 몇 시간 |

---

## 기술 스택

```text
추론 서버     : Ollama          (Docker 서비스, OpenAI 호환 API)
파인튜닝      : mlx-lm         (M1 로컬 전용, 학습 후 GGUF 변환)
데이터 관리   : datasets, huggingface_hub
모델          : mistral:7b 또는 llama3.1:8b (MVP 평가 통과 모델)
임베딩 (예비) : sentence-transformers  (RAG 추가 시)
```

### 설치

```bash
# Python 패키지
pip install datasets huggingface_hub openai httpx python-dotenv

# Ollama (Docker로 실행, docker-compose.yml에 포함)
# 또는 로컬 설치: brew install ollama
```

### Ollama Docker 설정 (docker-compose.yml에 추가)

```yaml
ollama:
  image: ollama/ollama
  ports:
    - "11434:11434"
  volumes:
    - ollama_data:/root/.ollama

volumes:
  ollama_data:
```

### 모델 초기화 (Ollama 컨테이너 기동 후 1회 실행)

```bash
# MVP 평가 통과 모델 pull (둘 중 하나 선택)
docker exec -it <ollama_container> ollama pull mistral:7b
docker exec -it <ollama_container> ollama pull llama3.1:8b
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

## LoRA 파인튜닝 (M1 로컬) → GGUF 변환 → Ollama 로드

### Step 1. 모델 다운로드 (M1 로컬)

```bash
# huggingface-cli가 안먹히면 아래 방법 사용
python -c "
from huggingface_hub import snapshot_download
snapshot_download(
    repo_id='mistralai/Mistral-7B-Instruct-v0.2',
    local_dir='./models/mistral-7b',
    ignore_patterns=['*.bin', '*.bin.index.json']
)
"

```

### Step 2. LoRA 파인튜닝 (M1 로컬, mlx-lm)

```bash
pip install mlx-lm  # M1 로컬에만 설치

python -m mlx_lm lora \
  --model ./models/mistral-7b \
  --train \
  --data ./data \
  --batch-size 4 \
  --num-layers 8 \
  --iters 1000 \
  --val-batches 10 \
  --adapter-path ./adapters/mistral-developer-analyzer

```

### Step 3. 어댑터 병합

```bash
python -m mlx_lm.fuse \
  --model ./models/phi3-mini \
  --adapter-path ./adapters/phi3-mini-developer-analyzer \
  --save-path ./models/phi3-mini-finetuned
```

### Step 4. GGUF 변환 (llama.cpp 사용)

```bash
# llama.cpp 설치 (M1 로컬)
brew install llama.cpp

# HuggingFace 포맷 → GGUF 변환 (4-bit 양자화)
llama-convert-hf-to-gguf ./models/phi3-mini-finetuned \
  --outfile ./models/phi3-mini-finetuned-q4.gguf \
  --outtype q4_K_M
```

### Step 5. Ollama에 파인튜닝 모델 로드

```bash
# Modelfile 생성
cat > ./models/Modelfile << 'EOF'
FROM ./phi3-mini-finetuned-q4.gguf
PARAMETER temperature 0.3
PARAMETER num_predict 1024
EOF

# Ollama에 등록 (Ollama가 실행 중이어야 함)
ollama create phi3-developer-analyzer -f ./models/Modelfile

# 등록 확인
ollama list
```

> **파인튜닝 전 MVP 테스트**: Step 1~5 없이 `ollama pull phi3:mini`만으로 기본 모델 테스트 가능

---

## 추론 코드 (app/services/ai_analysis.py)

Ollama의 OpenAI 호환 API를 httpx로 직접 호출한다.
환경변수 `OLLAMA_BASE_URL` (기본값: `http://ollama:11434`) 으로 엔드포인트 설정.

```python
import os
import json
import httpx

# 파인튜닝 전: "phi3:mini" / 파인튜닝 후: "phi3-developer-analyzer"
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "phi3:mini")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434")

SYSTEM_PROMPT = """You are an expert developer profiler. Analyze the given GitHub profile data and return ONLY valid JSON with these fields (all values in Korean):
{
  "project_type": "개발자 유형 한 줄",
  "strengths": ["강점 3가지"],
  "weaknesses": ["약점 2~3가지"],
  "detailed_analysis": {
    "technical_depth": "기술 깊이 2~3문장",
    "collaboration_style": "협업 성향 1~2문장",
    "growth_path": "성장 방향 1~2문장"
  },
  "summary": "2~3문장 서술 (~개발자입니다 형식)"
}
No markdown, no extra text. Weaknesses = absence of tech areas."""


def build_prompt(tech_stack, repos, all_topics=None, activity="") -> str:
    total = sum(tech_stack.values()) or 1
    lang_pct = ", ".join(
        f"{lang}({bytes_/total*100:.0f}%)"
        for lang, bytes_ in sorted(tech_stack.items(), key=lambda x: -x[1])[:5]
    )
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
        f"Stack: {lang_pct}\nKey Repos:\n"
        + ("\n".join(repo_lines) if repo_lines else "- (레포 설명 없음)")
        + f"\nAll Topics: {all_topics_str}\nActivity: {activity or '정보 없음'}"
    )


def analyze_developer(tech_stack, repos, all_topics=None, activity="") -> dict:
    prompt = build_prompt(tech_stack, repos, all_topics, activity)

    response = httpx.post(
        f"{OLLAMA_BASE_URL}/api/chat",
        json={
            "model": OLLAMA_MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "options": {"temperature": 0.3, "num_predict": 1024},
        },
        timeout=120,
    )
    response.raise_for_status()
    raw = response.json()["message"]["content"].strip()

    # ```json ... ``` 블록 대응
    if "```" in raw:
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]

    try:
        start = raw.find("{")
        end = raw.rfind("}") + 1
        return json.loads(raw[start:end])
    except Exception:
        return {
            "project_type": "분석 불가",
            "strengths": [], "weaknesses": [],
            "detailed_analysis": {"technical_depth": "", "collaboration_style": "", "growth_path": ""},
            "summary": raw.strip(),
        }
```

---

## 정량적 지표 평가 (scripts/evaluate.py)

### 학습 중 자동 측정 (mlx-lm 출력, M1 로컬)

```text
Iter 100: Train loss 2.341, Val loss 2.180, Tokens/sec 412
Iter 500: Train loss 1.102, Val loss 1.089, Tokens/sec 421
```

- **Val loss**가 올라가기 시작하면 과적합 → 조기 중단

### 학습 후 평가 스크립트 (Ollama 기준)

```bash
# 베이스 모델 기준값 측정 (OLLAMA_MODEL=phi3:mini)
python scripts/evaluate.py

# 파인튜닝 후 개선폭 측정 (OLLAMA_MODEL=phi3-developer-analyzer)
OLLAMA_MODEL=phi3-developer-analyzer python scripts/evaluate.py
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
1단계: 데이터 수집 및 레이블링  ✅ 완료
   - python scripts/collect_data.py  → data/raw_github_profiles.json (500개)
   - python scripts/generate_labels.py → data/train.jsonl, data/valid.jsonl

2단계: Ollama 기본 모델로 MVP 테스트  ← 현재 단계
   - docker-compose.yml에 ollama 서비스 추가
   - docker exec ollama ollama pull phi3:mini
   - app/services/ai_analysis.py → Ollama HTTP API 호출로 재작성
   - POST /users/me/analyze 엔드포인트 테스트

3단계: LoRA 파인튜닝 (M1 로컬)
   - pip install mlx-lm (M1 로컬 only)
   - python -m mlx_lm.lora ... → ./adapters/phi3-mini-developer-analyzer
   - python -m mlx_lm.fuse ... → ./models/phi3-mini-finetuned
   - GGUF 변환 → Ollama에 phi3-developer-analyzer 로 등록
   - OLLAMA_MODEL=phi3-developer-analyzer 환경변수로 교체

4단계: (선택) RAG 추가
   - 파인튜닝 후에도 품질이 부족할 때만 추가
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
│   │   └── ai_analysis.py          # 신규: Ollama HTTP API 호출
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
├── models/                         # M1 로컬 파인튜닝 결과물 (Docker 볼륨 아님)
│   ├── phi3-mini/                  # HuggingFace 원본 모델
│   ├── phi3-mini-finetuned/        # mlx-lm fuse 결과
│   ├── phi3-mini-finetuned-q4.gguf # Ollama 로드용 GGUF
│   └── Modelfile                   # ollama create 설정
├── adapters/
│   └── phi3-mini-developer-analyzer/  # LoRA 어댑터
└── docker-compose.yml              # ollama 서비스 포함
```

### 환경변수 (.env)

```env
OLLAMA_BASE_URL=http://ollama:11434   # Docker 내부 서비스명
OLLAMA_MODEL=phi3:mini                # 파인튜닝 후: phi3-developer-analyzer
```

## `generate_labels.py` 기능 명세서 및 요약 (PRD)

## 1. 개요 (Overview)

`generate_labels.py`는 수집된 GitHub 개발자 프로필 원본 데이터를 바탕으로 **OpenAI API(GPT-4o mini)를 활용하여 AI 분석 결과(Label)를 자동 생성(라벨링)하는 스크립트**입니다. 최종적으로 생성된 데이터를 향후 AI 파인튜닝(학습)에 바로 사용할 수 있도록 학습용(Train)과 검증용(Valid) 데이터셋으로 분리하여 저장하는 역할을 수행합니다.

## 2. 주요 로직 및 흐름

1. **데이터 로드**: 이전에 수집된 프로필 데이터(`raw_github_profiles.json`)를 읽어옵니다.
2. **입력 텍스트 구성**: 프로필 데이터에서 깃허브 핵심 레포지토리(탑 10개), 언어 기술 스택, 기여 활동(Activity), 관련 토픽 등을 추출하여 GPT 모델이 분석할 수 있도록 텍스트로 가공(`build_input_text`)합니다.
3. **OpenAI 기반 라벨 생성**: 프롬프트를 통해 GPT-4o mini 모델에게 아래 5가지 JSON 형태의 개발자 평가 결과를 요구합니다.
   - **Project Type**: 개발자 유형 및 지향점
   - **Strengths**: 저장소(Repo)와 기술 기반 강점 3가지
   - **Weaknesses**: 부재한 영역으로 도출된 약점 2~3가지
   - **Detailed Analysis**: 기술적 깊이, 협업 스타일(문서화, 테스트), 향후 성장 방향
   - **Summary**: 위 항목을 자연스러운 3인칭 시점으로 통합한 요약
4. **데이터셋 분할 처리**: 완성된 전체 결과(Label)를 8:2 비율(Train: 80%, Valid: 20%)로 무작위 분할 시켜 각각 저장합니다.

## 3. 입출력 구조 (I/O)

- **입력 파일 (Input)**
  - `data/raw_github_profiles.json` (사전 수집 정보)
- **출력 파일 (Output)**
  - `data/labeled_all.json`: 전체 레이블 결과 (백업용)
  - `data/train.json`, `data/valid.json`: 분할된 기본 JSON 파일
  - `data/train.jsonl`, `data/valid.jsonl`: 오픈소스 모델(`mlx-lm` 등) 파인튜닝 양식(`<s>[INST]...[/INST]</s>`)으로 변환 처리된 학습 전용 파일

## 4. 안정성 및 예외 처리 (Fault Tolerance)

- **이어하기 지원**: `labeled_all.json`에 저장된 이전 작업 기록을 바탕으로 처음부터 다시 하지 않고 **중복을 스킵하며 이어하기**가 가능하게 설계되었습니다.
- **주기적 중간 저장**: 20개의 프로필을 라벨링 할 때마다 결괏값을 중간 저장하여 스크립트가 멈추더라도 데이터 유실을 방지합니다.
- **Rate Limit (API 호촐 제한) 방지**: OpenAI API의 호출 제한을 피하기 위해 재시도 지연(2초) 및 호출 지연(`time.sleep(0.3)`) 로직이 내장되어 있습니다.

## 5. 실행을 위한 요구사항

- **환경 변수**: `OPENAI_API_KEY` 발급 및 `.env` 파일 내 기재 필수
- 의존성 패키지: `openai`, `python-dotenv`
- 사전 실행 필수: `collect_data.py` (원천 데이터 확보 목적)
