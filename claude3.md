# 파인튜닝 모델 적용 과정 및 현황

## 개요

`mistral:7b` 베이스 모델에 LoRA 파인튜닝 어댑터를 병합하여 Ollama에 등록하는 전 과정을 기록한다.
현재 파인튜닝 적용이 실패하여 베이스 `mistral:7b` + 개선된 시스템 프롬프트로 서빙 중이다.

---

## 진행 단계별 결과

### 1단계: 어댑터 압축 해제

`mistral-adapter.zip`을 `adapters/mistral-developer-analyzer/`에 압축 해제.

**어댑터 파일 구성:**

| 파일 | 크기 | 비고 |
| :--- | :--- | :--- |
| `adapter_model.safetensors` | 27MB | PEFT 포맷 LoRA 가중치 |
| `adapter_config.json` | - | PEFT 포맷 설정 파일 |
| `tokenizer.json` | 3.4MB | - |
| `tokenizer_config.json` | - | - |
| `chat_template.jinja` | - | - |

---

### 2단계: mlx-lm fuse (어댑터 병합) — 실패 후 패치

**발생한 오류 및 해결:**

| 오류 | 원인 | 해결 |
| :--- | :--- | :--- |
| `KeyError: 'scale'` | `adapter_config.json`이 PEFT 포맷이라 mlx-lm이 요구하는 `scale` 필드 없음 | `lora_parameters`에 `"scale": 2.0` 추가 (= alpha/rank = 16/8) |
| `Failed to open file adapters.safetensors` | mlx-lm은 `adapters.safetensors`를 찾는데 파일명이 `adapter_model.safetensors` | `cp adapter_model.safetensors adapters.safetensors` |

**패치된 `adapter_config.json` 핵심 부분:**

```json
"lora_parameters": {
    "rank": 8,
    "alpha": 16,
    "dropout": 0.05,
    "scale": 2.0
}
```

mlx-lm fuse 실행 후 `models/mistral-7b-finetuned/` 생성 완료.

> **주의**: mlx-lm fuse는 성공했지만 실제로 파인튜닝이 적용되지 않았음 (아래 참고).

---

### 3단계: GGUF 변환

**발생한 오류 및 해결:**

| 오류 | 원인 | 해결 |
| :--- | :--- | :--- |
| `command not found: llama-convert-hf-to-gguf` | brew llama.cpp 버전에서 커맨드명 변경 | Python 스크립트 직접 사용 |
| `No module named 'torch'` | torch 미설치 | `pip install torch --index-url https://download.pytorch.org/whl/cpu` |
| `No module named 'gguf'` | gguf 미설치 | `pip install gguf` |
| `invalid choice: 'q4_K_M'` | convert 스크립트가 q4_K_M 미지원 | f16 변환 후 `llama-quantize`로 2단계 처리 |

**최종 변환 명령:**

```bash
# 1단계: f16 변환
python /opt/homebrew/Cellar/llama.cpp/8300/bin/convert_hf_to_gguf.py \
  ./models/mistral-7b-finetuned \
  --outfile ./models/mistral-7b-finetuned-f16.gguf \
  --outtype f16

# 2단계: q4_K_M 양자화
llama-quantize ./models/mistral-7b-finetuned-f16.gguf \
               ./models/mistral-7b-finetuned-q4.gguf \
               q4_K_M
```

---

### 4단계: Ollama 등록

```bash
# models/Modelfile
FROM ./mistral-7b-finetuned-q4.gguf
PARAMETER temperature 0.3
PARAMETER num_predict 1024

# 등록
cd ./models && ollama create mistral-developer-analyzer -f Modelfile
```

---

## 파인튜닝 적용 실패 원인 분석

### 증상

`ollama run mistral-developer-analyzer`로 테스트 시:

- 영어로 응답
- JSON 형식 미준수
- 학습 데이터처럼 보이는 GitHub 링크 목록을 무작위 출력

### 근본 원인

**PEFT 포맷 ↔ mlx-lm 포맷 가중치 키 이름 불일치**

| 포맷 | 가중치 키 예시 |
| :--- | :--- |
| PEFT (HuggingFace) | `base_model.model.model.layers.0.self_attn.q_proj.lora_A.weight` |
| mlx-lm | `layers.0.self_attn.q_proj.lora_A` |

mlx-lm이 `adapters.safetensors`를 `strict=False`로 로드하면서 키가 맞지 않는 모든 가중치를 **조용히 무시**했다.
결과적으로 `mistral-7b-finetuned`는 베이스 `mistral-7b`와 동일한 모델이 되었다.

### PEFT merge_and_unload 시도

PEFT의 `merge_and_unload()`로 올바르게 병합 후 재변환:

```bash
pip install peft transformers

python - << 'EOF'
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel
import torch

base = AutoModelForCausalLM.from_pretrained(
    "./models/mistral-7b",
    torch_dtype=torch.float16,
    device_map="cpu"
)
model = PeftModel.from_pretrained(base, "./adapters/mistral-developer-analyzer")
model = model.merge_and_unload()
model.save_pretrained("./models/mistral-7b-finetuned-peft")

tokenizer = AutoTokenizer.from_pretrained("./models/mistral-7b")
tokenizer.save_pretrained("./models/mistral-7b-finetuned-peft")
EOF
```

GGUF 재변환 및 Ollama 재등록 후에도 동일하게 엉뚱한 내용 출력 → **파인튜닝 품질 자체의 문제**로 판단.

---

## 현재 서빙 상태 (임시)

**모델**: `mistral:7b` (베이스, 파인튜닝 없음)
**방법**: 시스템 프롬프트 강화 + `format: "json"` 옵션으로 JSON 출력 보장

### 적용된 개선 사항 (`app/services/ai_analysis.py`)

1. **`format: "json"` 추가** — Ollama가 JSON 구조를 강제로 출력
2. **시스템 프롬프트에 출력 예시 추가** — 모델이 올바른 구조를 따라오도록 one-shot 예시 포함

**현재 결과 예시:**

```json
{
  "project_type": "Python 기반 백엔드 개발자",
  "strengths": ["Python 기반 백엔드 개발", "HTML, CSS 기반 웹 개발"],
  "weaknesses": ["JavaScript 기반 프론트엔드 개발"],
  "detailed_analysis": {
    "technical_depth": "Python을 주로 활용하여 백엔드 개발을 수행하고 있으며...",
    "collaboration_style": "GitHub를 통한 협업 경험이 있으며 코드 리뷰를 중시합니다.",
    "growth_path": "JavaScript 기반 프론트엔드 개발 경험을 쌓아..."
  },
  "summary": "Python 기반 백엔드 개발자입니다. HTML과 CSS 기반 웹 개발 경험이 있으며..."
}
```

> 베이스 모델 특성상 분석 내용이 단순하고 구체성이 낮음.

---

## 1차 코랩 파인튜닝 결과 (실패)

### 증상

- `mistral-developer-analyzer-q4.gguf` (4.07GB) 생성 완료 및 Ollama 등록 완료
- 테스트 결과: 올바른 JSON 구조 대신 전혀 다른 구조 출력 (`{"Python": 8, "JavaScript": 2}` 등)
- `ollama run` 테스트에서도 분석 대신 입력 데이터를 다른 형태로 재구성하는 수준

### 원인

- 코랩 학습이 **checkpoint-159**에서 종료 (목표 iters 대비 너무 적음)
- 학습량 부족으로 베이스 모델의 기존 동작을 override 하지 못함
- `num_train_epochs=3`이지만 실제로는 조기 종료된 것으로 추정

### 현재 상태

- `.env`: `OLLAMA_MODEL=mistral:7b` (베이스 모델로 복귀)
- 베이스 모델 + 시스템 프롬프트 강화로 정상 동작 중

---

## 파인튜닝 재시도 계획 (2차)

### 실패 원인 해결책

| 문제 | 해결 |
| :--- | :--- |
| 학습량 부족 (checkpoint-159) | `num_train_epochs=5` 또는 `max_steps=500` 명시 |
| 베이스 모델 동작 override 실패 | `learning_rate=3e-4`로 상향 |
| 조기 종료 가능성 | `load_best_model_at_end=False`로 변경 |

### 코랩 재시도 코드 (셀 5만 수정)

```python
training_args = TrainingArguments(
    output_dir="./mistral-developer-analyzer",
    num_train_epochs=10,          # 3 → 10 (loss를 0.8 이하로 낮추기 위해)
    per_device_train_batch_size=1,
    gradient_accumulation_steps=8,
    gradient_checkpointing=True,
    warmup_steps=50,
    learning_rate=2e-4,
    fp16=True,
    logging_steps=10,
    eval_strategy="steps",
    eval_steps=100,
    save_steps=100,               # 200 → 100
    save_total_limit=3,
    load_best_model_at_end=True,
    report_to="none",
    optim="paged_adamw_32bit"
)

```

### 셀 6 체크포인트 경로 확인 방법

```python
# 학습 완료 후 실행해서 실제 폴더명 확인
import os
checkpoints = [d for d in os.listdir("./mistral-developer-analyzer") if d.startswith("checkpoint")]
print(sorted(checkpoints))
# 가장 큰 숫자 폴더 사용: checkpoint-XXX
```

### 다운로드 후 로컬 적용 순서

```bash
# 1. 기존 파일 교체
cp ~/Downloads/mistral-developer-analyzer-q4.gguf \
   /Users/gim-yanghyeon/coffee_chat_backend/models/mistral-7b-finetuned-q4.gguf

# 2. Ollama 재등록
cd /Users/gim-yanghyeon/coffee_chat_backend/models
ollama rm mistral-developer-analyzer  # 기존 삭제
ollama create mistral-developer-analyzer -f Modelfile

# 3. 테스트 (시스템 프롬프트 없이 직접 확인)
ollama run mistral-developer-analyzer "Stack: Python(80%), JavaScript(20%)
Key Repos:
- test-repo (⭐10, topics: python): 백엔드 API 서버
All Topics: python, fastapi
Activity: 정보 없음

위 개발자를 분석해줘"

# 4. JSON 구조가 올바르면 .env 변경
# OLLAMA_MODEL=mistral-developer-analyzer

# 5. Supabase profiles 테이블에서 ai_summary, ai_analyzed_at → null 초기화 후 API 테스트
```

### 성공 기준

`ollama run` 테스트에서 아래 구조가 나와야 성공:

```json
{
  "project_type": "...",
  "strengths": ["...", "...", "..."],
  "weaknesses": ["...", "..."],
  "detailed_analysis": {
    "technical_depth": "...",
    "collaboration_style": "...",
    "growth_path": "..."
  },
  "summary": "...개발자입니다."
}
```

---

## 환경 변수 현황 (`.env`)

```env
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=mistral-developer-analyzer   # 2차 파인튜닝 성공 후 적용 완료
```

---

## 생성된 파일 목록

```text
models/
├── mistral-7b/                    # HuggingFace 원본 베이스 모델
├── mistral-7b-finetuned/          # mlx-lm fuse 결과 (파인튜닝 미적용)
├── mistral-7b-finetuned-peft/     # PEFT merge_and_unload 결과
├── mistral-7b-finetuned-f16.gguf  # GGUF f16 변환본
├── mistral-7b-finetuned-q4.gguf  # ★ 현재 사용 중 (2차 Colab 파인튜닝 결과, 4.38GB)
└── Modelfile                      # ollama create 설정

adapters/
└── mistral-developer-analyzer/
    ├── adapter_config.json        # 패치됨 (scale: 2.0 추가)
    ├── adapter_model.safetensors  # PEFT 원본 가중치
    ├── adapters.safetensors       # mlx-lm용 복사본 (동일 내용)
    └── ...
```

---

## 2차 파인튜닝 완료 (최종 성공)

### 결과 요약

| 항목 | 내용 |
| :--- | :--- |
| 학습 환경 | Google Colab T4 |
| 베이스 모델 | `mistral:7b` |
| 학습 설정 | `num_train_epochs=10`, `learning_rate=2e-4`, `save_steps=100` |
| 결과물 | `mistral-developer-analyzer-q4.gguf` (4.38GB) |
| Ollama 등록명 | `mistral-developer-analyzer` |
| 현재 상태 | **서빙 중** |

### 정량 평가 결과 (evaluate.py, 20샘플)

| 지표 | 결과 | 목표 |
| :--- | :--- | :--- |
| JSON 파싱 성공률 | 100% | 90% |
| 필드 완성률 | 100% | 85% |
| 한국어 준수율 | 100% | 90% |
| 길이 적정률 | 100% | 80% |

→ **4/4 목표 달성**

### 해결된 문제들

| 문제 | 원인 | 해결 |
| :--- | :--- | :--- |
| `{"name": "name", "stars": "stars"}` 출력 | Ollama `format: "json"` 옵션이 파인튜닝 모델 출력 패턴과 충돌 | `ai_analysis.py`에서 `format: "json"` 제거 |
| 캐시된 잘못된 결과 반환 | DB의 `ai_summary`에 이전 오답이 저장되어 24시간 캐시 적용 | Supabase에서 `ai_summary`, `ai_analyzed_at` → NULL 초기화 |
| 시스템 프롬프트 무시 | 파인튜닝 학습 데이터에 시스템 프롬프트 없이 `[INST]...[/INST]` 형식만 사용 | 파인튜닝 모델 호출 시 시스템 프롬프트 제거, 유저 메시지만 전달 |

### 현재 API 호출 방식 (`app/services/ai_analysis.py`)

```python
# 파인튜닝 모델: 시스템 프롬프트 없이 유저 메시지만 전달
messages = (
    [{"role": "user", "content": prompt + "\n\n위 개발자를 분석해줘"}]
    if OLLAMA_MODEL != "mistral:7b"
    else [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]
)
# format: "json" 미사용 — 파인튜닝 모델이 이미 JSON을 출력하도록 학습됨
```

> **주의**: `[/INST]` 접두사가 raw 출력에 붙어 나오는 것은 정상 (학습 포맷의 잔재).
> `ai_analysis.py`의 `raw.find("{")` 파싱 로직이 이를 자동으로 제거한다.
