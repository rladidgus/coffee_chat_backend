"""
수집된 GitHub 프로필에 AI 분석 레이블을 붙이는 스크립트.
GPT-4o mini로 output을 생성하고 train/valid로 분리한다.

사용법:
    python scripts/generate_labels.py

환경변수:
    OPENAI_API_KEY: OpenAI API 키 (필수)

입력:
    data/raw_github_profiles.json

출력:
    data/train.json
    data/valid.json
    data/labeled_all.json  (전체 결과 백업)
"""

import json
import os
import random
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI()  # OPENAI_API_KEY 환경변수 자동 사용

INPUT_PATH = Path("data/raw_github_profiles.json")
LABELED_PATH = Path("data/labeled_all.json")
TRAIN_PATH = Path("data/train.json")
VALID_PATH = Path("data/valid.json")
TRAIN_JSONL_PATH = Path("data/train.jsonl")
VALID_JSONL_PATH = Path("data/valid.jsonl")

SYSTEM_PROMPT = """You are an expert developer profiler specializing in analyzing GitHub profiles.
Analyze the given developer's GitHub data and return a JSON with exactly these fields (all values in Korean):

{
  "project_type": "개발자 유형을 구체적으로 한 줄로 (예: '시니어 백엔드 아키텍트 지망생', '풀스택 스타트업 개발자')",
  "strengths": ["강점 3가지 리스트 - 기술 스택과 레포 근거로 도출"],
  "weaknesses": ["약점 2~3가지 리스트 - 부재한 기술 영역이나 패턴으로 도출"],
  "detailed_analysis": {
    "technical_depth": "기술 스택과 레포 내용 기반으로 기술적 깊이와 특이점 분석 (2~3문장, 구체적 수치나 기술명 언급)",
    "collaboration_style": "테스트, 문서화, 레포 구성 패턴으로 추론한 협업 성향 (1~2문장)",
    "growth_path": "현재 역량에서 다음 단계 성장 방향 제안 (1~2문장, 구체적 기술명 포함)"
  },
  "summary": "위 항목들을 통합한 자연스러운 서술 (2~3문장, 3인칭 금지, '~개발자입니다' 형식으로 마무리)"
}

Rules:
- Return ONLY valid JSON. No markdown, no extra text.
- Be specific: mention actual technology names from the input.
- Weaknesses should be inferred from ABSENCE of certain tech areas, not just opinions.
- If topics are empty, infer from language stack and repo names only."""


def build_input_text(profile: dict) -> str:
    """프로필 dict → 모델 입력 텍스트 변환"""
    tech_stack = profile.get("tech_stack", {})
    total = sum(tech_stack.values()) or 1
    lang_pct = ", ".join(
        f"{lang}({bytes_ / total * 100:.0f}%)"
        for lang, bytes_ in sorted(tech_stack.items(), key=lambda x: -x[1])[:5]
    )

    # stars 내림차순 상위 10개 레포
    repos = profile.get("repos", [])
    top_repos = sorted(repos, key=lambda r: r.get("stars", 0), reverse=True)[:10]
    repo_lines = []
    for r in top_repos:
        if not r.get("description") and not r.get("topics") and not r.get("readme_summary"):
            continue
        topics_str = ", ".join(r["topics"]) if r.get("topics") else "없음"
        line = f"- {r['name']} (⭐{r.get('stars', 0)}, topics: {topics_str}): {r.get('description', '')}"
        if r.get("readme_summary"):
            line += f"\n  README: {r['readme_summary'][:200]}"
        if r.get("dependencies"):
            line += f"\n  Deps: {', '.join(r['dependencies'][:10])}"
        repo_lines.append(line)

    all_topics = ", ".join(profile.get("all_topics", [])[:15]) or "없음"
    activity = profile.get("activity", "정보 없음")

    lines = [f"Stack: {lang_pct}", "Key Repos:"]
    lines += repo_lines if repo_lines else ["- (레포 설명 없음)"]
    lines += [f"All Topics: {all_topics}", f"Activity: {activity}"]
    return "\n".join(lines)


def label_profile(profile: dict, retry: int = 2) -> dict | None:
    """GPT-4o mini로 레이블 생성. 실패 시 retry 횟수만큼 재시도."""
    input_text = build_input_text(profile)

    for attempt in range(retry + 1):
        try:
            res = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": input_text},
                ],
                temperature=0.3,
                max_tokens=800,
            )
            raw = res.choices[0].message.content.strip()

            # JSON 블록만 추출 (```json ... ``` 형태 대응)
            if "```" in raw:
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]

            output = json.loads(raw)

            # 필수 필드 검증
            required = {"project_type", "strengths", "weaknesses", "detailed_analysis", "summary"}
            if not required.issubset(output.keys()):
                raise ValueError(f"필수 필드 누락: {required - output.keys()}")

            return {
                "input": input_text,
                "output": json.dumps(output, ensure_ascii=False),
            }

        except Exception as e:
            if attempt < retry:
                print(f"    [RETRY {attempt + 1}] {profile.get('github_username')}: {e}")
                time.sleep(2)
            else:
                print(f"    [SKIP] {profile.get('github_username')}: {e}")
                return None


def main() -> None:
    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit("[ERROR] OPENAI_API_KEY가 .env에 없습니다.")

    if not INPUT_PATH.exists():
        raise SystemExit(f"[ERROR] {INPUT_PATH} 없음. collect_data.py를 먼저 실행하세요.")

    with open(INPUT_PATH) as f:
        profiles: list[dict] = json.load(f)

    print(f"총 {len(profiles)}개 프로필 로드.")

    # 기존 레이블 이어받기
    existing_labeled: list[dict] = []
    existing_inputs: set[str] = set()
    if LABELED_PATH.exists():
        with open(LABELED_PATH) as f:
            existing_labeled = json.load(f)
        existing_inputs = {d["input"][:50] for d in existing_labeled}
        print(f"기존 레이블 {len(existing_labeled)}개 로드. 중복은 스킵합니다.")

    labeled = list(existing_labeled)
    skipped = 0

    for i, profile in enumerate(profiles):
        input_text = build_input_text(profile)
        if input_text[:50] in existing_inputs:
            continue

        print(f"[{i+1}/{len(profiles)}] {profile.get('github_username')} ...", end=" ")
        result = label_profile(profile)

        if result:
            labeled.append(result)
            print("완료")
        else:
            skipped += 1

        # 20개마다 중간 저장
        if len(labeled) % 20 == 0:
            with open(LABELED_PATH, "w") as f:
                json.dump(labeled, f, ensure_ascii=False, indent=2)

        # API rate limit 방지
        time.sleep(0.3)

    # 최종 저장
    with open(LABELED_PATH, "w") as f:
        json.dump(labeled, f, ensure_ascii=False, indent=2)

    # train / valid 분리 (80 / 20)
    random.seed(42)
    shuffled = labeled.copy()
    random.shuffle(shuffled)
    split = int(len(shuffled) * 0.8)

    train_data = shuffled[:split]
    valid_data = shuffled[split:]

    with open(TRAIN_PATH, "w") as f:
        json.dump(train_data, f, ensure_ascii=False, indent=2)
    with open(VALID_PATH, "w") as f:
        json.dump(valid_data, f, ensure_ascii=False, indent=2)

    # mlx-lm용 JSONL 변환: {"text": "<s>[INST] {input}\n위 개발자를 분석해줘 [/INST] {output}</s>"}
    def to_jsonl_line(item: dict) -> str:
        text = f"<s>[INST] {item['input']}\n위 개발자를 분석해줘 [/INST] {item['output']}</s>"
        return json.dumps({"text": text}, ensure_ascii=False)

    with open(TRAIN_JSONL_PATH, "w") as f:
        f.write("\n".join(to_jsonl_line(d) for d in train_data))
    with open(VALID_JSONL_PATH, "w") as f:
        f.write("\n".join(to_jsonl_line(d) for d in valid_data))

    print(f"\n완료: 총 {len(labeled)}개 레이블 생성 (스킵: {skipped}개)")
    print(f"  train: {split}개 → {TRAIN_PATH}, {TRAIN_JSONL_PATH}")
    print(f"  valid: {len(shuffled) - split}개 → {VALID_PATH}, {VALID_JSONL_PATH}")
    print(f"  전체 백업: {LABELED_PATH}")


if __name__ == "__main__":
    main()
