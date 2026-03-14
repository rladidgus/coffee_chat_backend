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

## 다음 단계: 파인튜닝 재시도 계획

### 방법 A: 구글 코랩 (권장)

- T4 GPU 무료 사용
- `transformers + peft`로 학습 → GGUF 변환 일관성 보장
- mlx-lm 포맷 호환 문제 없음
- 학습 데이터: `data/train.jsonl` (527개 중 80% = 약 420개)

### 방법 B: M1 로컬 mlx-lm 재시도

- PEFT 어댑터 변환 없이 mlx-lm으로 처음부터 직접 학습
- `data/train.jsonl`이 이미 mlx-lm 포맷으로 준비되어 있음

```bash
python -m mlx_lm.lora \
  --model ./models/mistral-7b \
  --train \
  --data ./data \
  --batch-size 4 \
  --num-layers 8 \
  --iters 1000 \
  --adapter-path ./adapters/mistral-developer-analyzer-v2
```

### 선택 기준

| 항목 | 코랩 | M1 로컬 |
| :--- | :--- | :--- |
| 안정성 | 높음 | 낮음 (포맷 변환 이슈 재발 가능) |
| 속도 | 빠름 (T4 GPU) | 느림 (~몇 시간) |
| 비용 | 무료 (기본 코랩) | 없음 |
| 권장 | **1순위** | 2순위 |

---

## 환경 변수 현황 (`.env`)

```env
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=mistral:7b   # 파인튜닝 성공 시: mistral-developer-analyzer
```

---

## 생성된 파일 목록

```text
models/
├── mistral-7b/                    # HuggingFace 원본 베이스 모델
├── mistral-7b-finetuned/          # mlx-lm fuse 결과 (파인튜닝 미적용)
├── mistral-7b-finetuned-peft/     # PEFT merge_and_unload 결과
├── mistral-7b-finetuned-f16.gguf  # GGUF f16 변환본
├── mistral-7b-finetuned-q4.gguf  # GGUF q4_K_M 양자화본 (Ollama 등록용)
└── Modelfile                      # ollama create 설정

adapters/
└── mistral-developer-analyzer/
    ├── adapter_config.json        # 패치됨 (scale: 2.0 추가)
    ├── adapter_model.safetensors  # PEFT 원본 가중치
    ├── adapters.safetensors       # mlx-lm용 복사본 (동일 내용)
    └── ...
```
