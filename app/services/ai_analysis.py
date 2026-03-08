"""
Ollama HTTP API 기반 개발자 프로필 AI 분석 서비스.

환경변수:
    OLLAMA_BASE_URL : Ollama 서버 주소 (기본값: http://ollama:11434)
    OLLAMA_MODEL    : 사용 모델 (기본값: phi3:mini, 파인튜닝 후: phi3-developer-analyzer)
"""

import json
import os

import httpx

OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "phi3:mini")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434")

SYSTEM_PROMPT = """You are an expert developer profiler. Analyze the given GitHub profile data and return ONLY valid JSON with these fields (all values in Korean):
{
  "project_type": "개발자 유형을 구체적으로 한 줄로",
  "strengths": ["강점 3가지"],
  "weaknesses": ["약점 2~3가지"],
  "detailed_analysis": {
    "technical_depth": "기술 깊이와 특이점 (2~3문장, 구체적 기술명 포함)",
    "collaboration_style": "협업 성향 추론 (1~2문장)",
    "growth_path": "다음 성장 방향 (1~2문장, 구체적 기술명 포함)"
  },
  "summary": "2~3문장 서술 (3인칭 금지, '~개발자입니다' 형식)"
}
Return ONLY valid JSON. No markdown, no extra text.
Weaknesses = absence of tech areas, not opinions."""


def build_prompt(
    tech_stack: dict,
    repos: list[dict],
    all_topics: list[str] | None = None,
    activity: str = "",
) -> str:
    total = sum(tech_stack.values()) or 1
    lang_pct = ", ".join(
        f"{lang}({bytes_ / total * 100:.0f}%)"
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


def analyze_developer(
    tech_stack: dict,
    repos: list[dict],
    all_topics: list[str] | None = None,
    activity: str = "",
) -> dict:
    prompt = build_prompt(tech_stack, repos, all_topics, activity)

    try:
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
            timeout=None,  # 첫 모델 로딩 및 M1 도커 환경의 지연 시간을 고려하여 타임아웃 해제
        )
        response.raise_for_status()
    except httpx.ConnectError:
        raise RuntimeError(
            f"Ollama 서버에 연결할 수 없습니다 ({OLLAMA_BASE_URL}). "
            "docker-compose에 ollama 서비스가 실행 중인지 확인하세요."
        )
    except httpx.HTTPStatusError as e:
        raise RuntimeError(f"Ollama API 오류: {e.response.status_code} - {e.response.text}")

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
            "strengths": [],
            "weaknesses": [],
            "detailed_analysis": {
                "technical_depth": "",
                "collaboration_style": "",
                "growth_path": "",
            },
            "summary": raw.strip(),
        }
