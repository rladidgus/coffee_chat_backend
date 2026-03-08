"""
AI 분석 모델 정량적 지표 평가 스크립트.

data/valid.json의 샘플을 Ollama API에 돌려 4가지 지표를 측정한다.

사용법:
    # 베이스 모델 측정 (기본값)
    python scripts/evaluate.py

    # 샘플 수 지정
    python scripts/evaluate.py --samples 30

    # 파인튜닝 모델 측정
    OLLAMA_MODEL=phi3-developer-analyzer python scripts/evaluate.py

환경변수:
    OLLAMA_BASE_URL : 기본값 http://localhost:11434
    OLLAMA_MODEL    : 기본값 phi3:mini
"""

import argparse
import json
import os
import re
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()

OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "phi3:mini")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
VALID_PATH = Path("data/valid.json")

REQUIRED_FIELDS = {"project_type", "strengths", "weaknesses", "detailed_analysis", "summary"}
DETAIL_FIELDS = {"technical_depth", "collaboration_style", "growth_path"}

SYSTEM_PROMPT = """You are an expert developer profiler. Analyze the given GitHub profile data and return ONLY valid JSON with these fields (all values in Korean):
{
  "project_type": "개발자 유형을 구체적으로 한 줄로",
  "strengths": ["강점 3가지"],
  "weaknesses": ["약점 2~3가지"],
  "detailed_analysis": {
    "technical_depth": "기술 깊이 2~3문장",
    "collaboration_style": "협업 성향 1~2문장",
    "growth_path": "성장 방향 1~2문장"
  },
  "summary": "2~3문장 서술 (~개발자입니다 형식)"
}
Return ONLY valid JSON. No markdown, no extra text.
Weaknesses = absence of tech areas, not opinions."""


def call_ollama(input_text: str) -> str:
    """Ollama API 호출 후 raw 텍스트 반환."""
    response = httpx.post(
        f"{OLLAMA_BASE_URL}/api/chat",
        json={
            "model": OLLAMA_MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": input_text},
            ],
            "stream": False,
            "options": {"temperature": 0.3, "num_predict": 1024},
        },
        timeout=120,
    )
    response.raise_for_status()
    return response.json()["message"]["content"].strip()


def parse_json(raw: str) -> dict | None:
    """raw 텍스트에서 JSON 파싱 시도."""
    # ```json ... ``` 블록 제거
    if "```" in raw:
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    try:
        start = raw.find("{")
        end = raw.rfind("}") + 1
        return json.loads(raw[start:end])
    except Exception:
        return None


def korean_ratio(text: str) -> float:
    """문자열 내 한글 비중 반환 (0.0 ~ 1.0)."""
    if not text:
        return 0.0
    korean = len(re.findall(r"[\uAC00-\uD7A3]", text))
    return korean / len(text)


def evaluate_sample(parsed: dict | None) -> dict:
    """파싱된 결과에서 각 지표 계산."""
    if parsed is None:
        return {
            "json_ok": False,
            "fields_ok": False,
            "korean_ok": False,
            "length_ok": False,
        }

    # 필드 완성률: 필수 필드 + detailed_analysis 내부 필드
    detail = parsed.get("detailed_analysis", {})
    fields_ok = (
        REQUIRED_FIELDS.issubset(parsed.keys())
        and isinstance(detail, dict)
        and DETAIL_FIELDS.issubset(detail.keys())
    )

    summary = parsed.get("summary", "")
    return {
        "json_ok": True,
        "fields_ok": fields_ok,
        "korean_ok": korean_ratio(summary) >= 0.3,
        "length_ok": 50 <= len(summary) <= 300,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=20, help="평가할 샘플 수 (기본값: 20)")
    args = parser.parse_args()

    if not VALID_PATH.exists():
        raise SystemExit(f"[ERROR] {VALID_PATH} 없음. generate_labels.py를 먼저 실행하세요.")

    with open(VALID_PATH) as f:
        valid_data = json.load(f)

    n = min(args.samples, len(valid_data))
    samples = valid_data[:n]

    print(f"모델  : {OLLAMA_MODEL}")
    print(f"서버  : {OLLAMA_BASE_URL}")
    print(f"샘플  : {n}개\n")
    print("-" * 50)

    results = []
    for i, item in enumerate(samples, 1):
        print(f"[{i:2d}/{n}] ", end="", flush=True)
        try:
            raw = call_ollama(item["input"])
            parsed = parse_json(raw)
            metrics = evaluate_sample(parsed)
            results.append(metrics)

            flags = (
                f"JSON={'✅' if metrics['json_ok'] else '❌'} "
                f"Fields={'✅' if metrics['fields_ok'] else '❌'} "
                f"KO={'✅' if metrics['korean_ok'] else '❌'} "
                f"Len={'✅' if metrics['length_ok'] else '❌'}"
            )
            print(flags)
        except Exception as e:
            print(f"❌ 오류: {e}")
            results.append({"json_ok": False, "fields_ok": False, "korean_ok": False, "length_ok": False})
        time.sleep(0.5)

    # 집계
    total = len(results)
    json_rate    = sum(r["json_ok"]    for r in results) / total * 100
    fields_rate  = sum(r["fields_ok"]  for r in results) / total * 100
    korean_rate  = sum(r["korean_ok"]  for r in results) / total * 100
    length_rate  = sum(r["length_ok"]  for r in results) / total * 100

    print("\n" + "=" * 50)
    print(f"{'지표':<20} {'결과':>8}  {'목표':>8}")
    print("-" * 50)
    print(f"{'JSON 파싱 성공률':<18} {json_rate:>7.1f}%  {'90%':>8}")
    print(f"{'필드 완성률':<20} {fields_rate:>7.1f}%  {'85%':>8}")
    print(f"{'한국어 준수율':<19} {korean_rate:>7.1f}%  {'90%':>8}")
    print(f"{'길이 적정률':<20} {length_rate:>7.1f}%  {'80%':>8}")
    print("=" * 50)

    # 목표 달성 여부
    goals = {
        "JSON 파싱 성공률": (json_rate, 90),
        "필드 완성률": (fields_rate, 85),
        "한국어 준수율": (korean_rate, 90),
        "길이 적정률": (length_rate, 80),
    }
    passed = sum(1 for v, goal in goals.values() if v >= goal)
    print(f"\n목표 달성: {passed}/4 항목")
    if passed < 4:
        print("→ 파인튜닝 필요")
    else:
        print("→ 파인튜닝 없이도 목표 수준 도달!")


if __name__ == "__main__":
    main()
