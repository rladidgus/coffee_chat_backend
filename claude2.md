# 모델 정량적 지표 평가 가이드

## 개요

`scripts/evaluate.py`로 **파인튜닝 전/후 여러 모델**의 품질을 측정하고 비교한다.
측정 결과는 아래 표에 실제 수치를 기록하여 모델 선택 근거로 활용한다.

---

## 평가 지표 정의

| 지표 | 측정 기준 | 목표 |
| :--- | :--- | :--- |
| **JSON 파싱 성공률** | `json.loads()` 성공 여부 | 90% 이상 |
| **필드 완성률** | `project_type`, `strengths`, `weaknesses`, `detailed_analysis`(3개 하위 필드), `summary` 전부 존재 | 85% 이상 |
| **한국어 준수율** | `summary` 내 한글 문자 비중 30% 이상 | 90% 이상 |
| **길이 적정률** | `summary` 길이 50~300자 | 80% 이상 |

---

## 평가 대상 모델

### 파인튜닝 전 (Base)

Ollama에서 바로 pull 가능한 모델들.

| 모델 태그 | 파라미터 | 메모리(4-bit) | Ollama pull 명령 |
| :--- | :--- | :--- | :--- |
| `phi3:mini` | 3.8B | ~2.3GB | `ollama pull phi3:mini` |
| `llama3.2:3b` | 3B | ~2.0GB | `ollama pull llama3.2:3b` |
| `mistral:7b` | 7B | ~4.1GB | `ollama pull mistral:7b` |
| `llama3.1:8b` | 8B | ~4.7GB | `ollama pull llama3.1:8b` |

### 파인튜닝 후 (Fine-tuned)

M1 로컬에서 mlx-lm으로 학습 → GGUF 변환 → Ollama 로드.

| 모델 태그 | 베이스 | 학습 데이터 | Ollama 등록 |
| :--- | :--- | :--- | :--- |
| `phi3-developer-analyzer` | phi3:mini | data/train.jsonl | `ollama create` |
| `llama3.2-developer-analyzer` | llama3.2:3b | data/train.jsonl | `ollama create` |

> 현재 파인튜닝 계획 모델: **phi3:mini** (우선순위 1순위)
> llama3.2:3b는 phi3:mini 파인튜닝 결과가 목표 미달 시 대안으로 시도

---

## 평가 실행 방법

```bash
# 공통: Ollama가 로컬에서 실행 중이어야 함
# (Docker가 아닌 로컬 Ollama: brew install ollama && ollama serve)

# ── 파인튜닝 전 ──────────────────────────────────
OLLAMA_MODEL=phi3:mini         python scripts/evaluate.py --samples 30
OLLAMA_MODEL=llama3.2:3b       python scripts/evaluate.py --samples 30
OLLAMA_MODEL=mistral:7b        python scripts/evaluate.py --samples 30
OLLAMA_MODEL=llama3.1:8b       python scripts/evaluate.py --samples 30

# ── 파인튜닝 후 ──────────────────────────────────
OLLAMA_MODEL=phi3-developer-analyzer    python scripts/evaluate.py --samples 30
OLLAMA_MODEL=llama3.2-developer-analyzer python scripts/evaluate.py --samples 30
```

---

## 측정 결과 기록

> 아래 표에 `evaluate.py` 실행 후 실제 수치를 직접 기입한다.

### 파인튜닝 전 (Base 모델)

| 모델 | JSON 파싱 | 필드 완성 | 한국어 | 길이 적정 | 목표 달성 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `phi3:mini` | 46.7% | 46.7% | 43.3% | 36.7% | 0/4 |
| `llama3.2:3b` | 96.7% | 96.7% | 46.7% | 46.7% | 2/4 |
| `mistral:7b` | 100% | 100% | 100% | 100% | 4/4 |
| `llama3.1:8b` | 96.7% | 96.7% | 96.7% | 93.3% | 4/4 |
| **목표** | **90%** | **85%** | **90%** | **80%** | **4/4** |

### 파인튜닝 후 (Fine-tuned 모델)

| 모델 | JSON 파싱 | 필드 완성 | 한국어 | 길이 적정 | 목표 달성 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `mistral-developer-analyzer` | -% | -% | -% | -% | 0/4 |
| `llama3.1-developer-analyzer` | -% | -% | -% | -% | 0/4 |
| **목표** | **90%** | **85%** | **90%** | **80%** | **4/4** |

### 파인튜닝 개선폭 (파인튜닝 후 - 파인튜닝 전)

| 모델 쌍 | JSON 파싱 | 필드 완성 | 한국어 | 길이 적정 |
| :--- | :---: | :---: | :---: | :---: |
| mistral:7b → mistral-developer-analyzer | +?% | +?% | +?% | +?% |
| llama3.1:8b → llama3.1-developer-analyzer | +?% | +?% | +?% | +?% |

---

## 모델 선택 기준

```text
1. 파인튜닝 후 목표 달성 (4/4) 여부 → 최우선 기준
2. 파인튜닝 전 베이스 품질 → 높을수록 파인튜닝 효과가 안정적
3. 추론 속도 (M1 Docker 기준)
   - phi3:mini / llama3.2:3b : ~30~40 토큰/초 (빠름, 서비스에 적합)
   - mistral:7b / llama3.1:8b : ~15~20 토큰/초 (느림, 품질 우선 시)
4. 모델 크기 → 서버 메모리 제약 고려
```

평가 대상에 포함된 4가지 오픈소스 베이스 모델(`phi3:mini`, `llama3.2:3b`, `mistral:7b`, `llama3.1:8b`)은 다음 **4가지 최우선 기준**을 충족하는 가성비 모델들로 선정되었다.

1. **로컬 및 서버 구동 가능성 (소형 파라미터 및 메모리 효율)**
   - 3B ~ 8B 사이의 소형 언어 모델(sLLM)로 한정.
   - 4-bit 양자화 적용 시 2GB ~ 5GB 수준의 메모리만 점유하므로, 제한된 메모리를 가진 M1 Mac 로컬 개발 환경 및 향후 클라우드 서버 배포 시에도 앱과 함께 안정적으로 동작한다.
2. **서비스 적합성 (빠른 추론 속도)**
   - 백엔드 API 서비스 특성상, 유저의 대기 시간을 최소화하기 위해 분석 값을 즉각적으로 반환해야 한다.
   - `phi3:mini`, `llama3.2:3b`: 초당 30~40 토큰 이상을 생성하여 상용 서비스에 적합한 1~2순위 최우선 모델.
   - `mistral:7b`, `llama3.1:8b`: 속도는 다소 느리지만 논리력이 뛰어나, 소형 모델 파인튜닝 목표 미달 시 대안으로 고려할 백업 모델.
3. **도메인 특화 및 정형 구조 출력 능력 (코딩 지식 + JSON 포맷)**
   - 단순한 일상 대화를 넘어 방대한 개발 생태계의 지식 파악이 필수적.
   - 개발자 프로필을 분석하여 5가지 하위 항목을 가진 명확하고 엄격한 JSON 구조로 일관되게 출력(JSON Formatting)하는 능력이 타 모델 대비 검증된 모델들.
4. **Ollama 생태계 1티어 지원**
   - 복잡한 환경 세팅 없이 앱 내부에서 `ollama pull [모델명]` 단일 명령만으로 공식 보장된 최고의 최적화와 안정성을 발휘하는 인기 라인업.

`scripts/evaluate.py`를 통한 파인튜닝 전후 성능 평가 결과에서 **목표 달성(4/4)을 이루는 모델 중 가장 가볍고 빠른 모델**을 최종 선택한다.

### 최종 모델 결정 (기입란)

| 항목 | 결정 | 근거 |
| :--- | :--- | :--- |
| 서빙 모델 | - | - |
| 결정일 | - | - |

---

## 파인튜닝 전 모델 품질이 낮은 이유 (참고)

| 원인 | 설명 |
| :--- | :--- |
| 출력 형식 미학습 | 기본 모델은 특정 JSON 구조(`project_type`, `strengths` 등)를 학습한 적 없음 |
| 도메인 낯섦 | `Stack: Python(60%)...` 형태 입력을 개발자 분석 태스크로 연결하는 패턴 없음 |
| 한국어 JSON 혼합 | 영문 키 + 한국어 값 구조를 일관되게 출력하는 능력 부족 |

→ **파인튜닝으로 해결**: 300~400개 예시를 학습시키면 형식·언어·내용 모두 교정됨

---

## 평가 샘플 수 권장

| 목적 | 권장 샘플 수 | 소요 시간 (phi3:mini 기준) |
| :--- | :--- | :--- |
| 빠른 확인 | 10개 | ~3분 |
| 표준 측정 | 30개 | ~10분 |
| 정밀 측정 | 전체 valid.json | ~30분+ |

## colab 환경에서 파인튜닝 코드

```
코랩에 작성되어 있음
```
