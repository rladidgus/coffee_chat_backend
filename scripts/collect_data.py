"""
GitHub Public API로 개발자 프로필 데이터 수집 스크립트.

수집 항목:
    - tech_stack: 언어별 바이트 합계
    - repos: 이름 / 설명 / topics / stars
    - readme_summary: 상위 5개 레포의 README 핵심 문구
    - dependencies: 상위 5개 레포의 의존성 패키지 목록
    - all_topics: 전체 레포 topics 합산
    - activity: 최근 1년 활동도

저장 위치:
    data/raw_github_profiles.json
    (프로젝트 루트 기준 data/ 디렉토리. 스크립트 실행 위치 무관하게 동작)

사용법:
    python scripts/collect_data.py

환경변수 (.env):
    GITHUB_TOKEN  - Personal Access Token (시간당 5,000회 / 없으면 60회)
"""

import asyncio
import base64
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

# 프로젝트 루트 기준으로 .env 로드
ROOT = Path(__file__).parent.parent
load_dotenv(ROOT / ".env")

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
HEADERS = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "User-Agent": "coffee-chat-data-collector",
    "Accept": "application/vnd.github+json",
}
if not GITHUB_TOKEN:
    del HEADERS["Authorization"]
    print("[WARNING] GITHUB_TOKEN 없음 → 시간당 60회 제한.")

# 수집할 총 유저 수
TARGET_COUNT = 100

# 언어별 주요 의존성 파일 (우선순위 순)
DEP_FILES: dict[str, list[str]] = {
    "Python":     ["requirements.txt", "pyproject.toml", "Pipfile"],
    "JavaScript": ["package.json"],
    "TypeScript": ["package.json"],
    "Go":         ["go.mod"],
    "Rust":       ["Cargo.toml"],
    "Java":       ["pom.xml", "build.gradle"],
    "Kotlin":     ["build.gradle.kts", "pom.xml"],
    "Ruby":       ["Gemfile"],
    "PHP":        ["composer.json"],
}

SEARCH_QUERIES = [
    "language:python followers:>50",
    "language:javascript followers:>50",
    "language:typescript followers:>30",
    "language:go followers:>30",
    "language:java followers:>50",
    "language:rust followers:>20",
]

OUTPUT_PATH = ROOT / "data" / "raw_github_profiles.json"


# ---------------------------------------------------------------------------
# 유틸
# ---------------------------------------------------------------------------

async def show_rate_limit(client: httpx.AsyncClient) -> None:
    """현재 GitHub API 요청 가능 횟수를 조회해서 출력한다."""
    res = await client.get("https://api.github.com/rate_limit", headers=HEADERS)
    data = res.json().get("rate", {})
    limit     = data.get("limit", "?")
    remaining = data.get("remaining", "?")
    reset_ts  = data.get("reset", 0)
    reset_str = datetime.fromtimestamp(reset_ts).strftime("%H:%M:%S") if reset_ts else "?"
    print(f"[Rate Limit] 허용: {limit}회 | 남은 횟수: {remaining}회 | 초기화 시각: {reset_str}")


async def check_rate_limit(headers: dict) -> None:
    remaining = int(headers.get("X-RateLimit-Remaining", 100))
    if remaining < 15:
        reset_at = int(headers.get("X-RateLimit-Reset", time.time() + 60))
        wait = max(reset_at - time.time() + 5, 0)
        print(f"\n  [WAIT] Rate limit {remaining}회 남음 → {wait:.0f}초 대기...")
        await asyncio.sleep(wait)


def calc_activity(repos: list[dict]) -> str:
    now = datetime.now(timezone.utc)
    active = sum(
        1 for r in repos
        if r.get("pushed_at") and
        (now - datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00"))).days <= 365
    )
    return f"최근 1년간 활성 레포 {active}개 / 전체 {len(repos)}개"


def extract_readme_summary(raw_content: str, max_chars: int = 600) -> str:
    """
    README에서 의미 있는 핵심 문구 추출.
    배지([![...), 이미지 라인, HTML 태그, 빈 줄을 제거하고
    앞부분 max_chars 글자를 반환.
    """
    lines = raw_content.splitlines()
    clean = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.startswith("[!["):        # 배지
            continue
        if line.startswith("<"):          # HTML 태그
            continue
        if re.match(r"!\[.*\]\(.*\)", line):  # 이미지
            continue
        if line.startswith("---") or line.startswith("==="):  # 구분선
            continue
        clean.append(line)

    text = " ".join(clean)
    return text[:max_chars].strip()


def parse_dependencies(filename: str, content: str) -> list[str]:
    """파일 종류에 따라 패키지명만 추출 (버전 제외)."""
    packages: list[str] = []

    if filename == "requirements.txt":
        for line in content.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            # 버전 구분자 제거: flask>=2.0 → flask
            pkg = re.split(r"[>=<!;\[]", line)[0].strip()
            if pkg:
                packages.append(pkg)

    elif filename == "pyproject.toml":
        in_deps = False
        for line in content.splitlines():
            if re.match(r"\[.*dependencies.*\]", line, re.IGNORECASE):
                in_deps = True
                continue
            if in_deps and line.startswith("["):
                in_deps = False
            if in_deps:
                pkg = re.split(r"[>=<!;\[= ]", line.strip())[0].strip().strip('"')
                if pkg and not pkg.startswith("#"):
                    packages.append(pkg)

    elif filename == "package.json":
        try:
            data = json.loads(content)
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            packages = list(deps.keys())
        except Exception:
            pass

    elif filename == "go.mod":
        for line in content.splitlines():
            line = line.strip()
            if line.startswith("require ") or (line and not line.startswith("/")):
                parts = line.split()
                if len(parts) >= 1 and "/" in parts[0]:
                    packages.append(parts[0])

    elif filename == "Cargo.toml":
        in_deps = False
        for line in content.splitlines():
            if "[dependencies]" in line:
                in_deps = True
                continue
            if in_deps and line.startswith("["):
                in_deps = False
            if in_deps:
                pkg = line.split("=")[0].strip()
                if pkg and not pkg.startswith("#"):
                    packages.append(pkg)

    elif filename in ("pom.xml", "build.gradle", "build.gradle.kts"):
        # artifactId 또는 name 추출
        packages = re.findall(r"<artifactId>(.*?)</artifactId>", content)
        if not packages:
            packages = re.findall(r"['\"]([a-zA-Z0-9_\-]+:[a-zA-Z0-9_\-]+)['\"]", content)

    elif filename == "Gemfile":
        for line in content.splitlines():
            m = re.match(r"gem ['\"]([^'\"]+)['\"]", line.strip())
            if m:
                packages.append(m.group(1))

    elif filename == "composer.json":
        try:
            data = json.loads(content)
            deps = {**data.get("require", {}), **data.get("require-dev", {})}
            packages = [k for k in deps if "/" in k]
        except Exception:
            pass

    return packages[:20]  # 상위 20개만


# ---------------------------------------------------------------------------
# GitHub API 호출
# ---------------------------------------------------------------------------

async def search_users(client: httpx.AsyncClient, query: str, count: int = 30) -> list[str]:
    users = []
    for page in range(1, count // 30 + 2):
        try:
            res = await client.get(
                "https://api.github.com/search/users",
                params={"q": query, "per_page": 30, "page": page},
                headers=HEADERS,
            )
            await check_rate_limit(res.headers)
            items = res.json().get("items", [])
            if not items:
                break
            users += [u["login"] for u in items]
            await asyncio.sleep(1.0)
        except Exception as e:
            print(f"  [SKIP] search 오류: {e}")
            break
    return users[:count]


async def fetch_readme_summary(client: httpx.AsyncClient, owner: str, repo: str) -> str:
    """레포 README 내용을 가져와 핵심 문구만 추출."""
    try:
        res = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/readme",
            headers=HEADERS,
        )
        await check_rate_limit(res.headers)
        await asyncio.sleep(0.3)
        if res.status_code != 200:
            return ""
        data = res.json()
        raw = base64.b64decode(data["content"]).decode("utf-8", errors="ignore")
        return extract_readme_summary(raw)
    except Exception:
        return ""


async def fetch_dep_packages(
    client: httpx.AsyncClient, owner: str, repo: str, main_lang: str
) -> list[str]:
    """레포의 의존성 파일에서 패키지명 목록 추출."""
    candidates = DEP_FILES.get(main_lang, [])
    for filename in candidates:
        try:
            res = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}/contents/{filename}",
                headers=HEADERS,
            )
            await check_rate_limit(res.headers)
            await asyncio.sleep(0.3)
            if res.status_code != 200:
                continue
            data = res.json()
            if data.get("encoding") == "base64":
                content = base64.b64decode(data["content"]).decode("utf-8", errors="ignore")
            else:
                content = data.get("content", "")
            pkgs = parse_dependencies(filename, content)
            if pkgs:
                return pkgs
        except Exception:
            continue
    return []


async def collect_user(client: httpx.AsyncClient, username: str) -> dict | None:
    try:
        # 1. 레포 목록 (fork 제외)
        repos_res = await client.get(
            f"https://api.github.com/users/{username}/repos",
            params={"sort": "pushed", "per_page": 30, "type": "owner"},
            headers=HEADERS,
        )
        await check_rate_limit(repos_res.headers)
        await asyncio.sleep(0.5)

        if repos_res.status_code != 200:
            return None

        repos_raw = [r for r in repos_res.json() if not r.get("fork")]
        if not repos_raw:
            return None

        # 2. 언어 통계 (상위 15개 레포)
        tech_stack: dict[str, int] = {}
        for repo in repos_raw[:15]:
            try:
                langs_res = await client.get(repo["languages_url"], headers=HEADERS)
                await check_rate_limit(langs_res.headers)
                for lang, bytes_ in langs_res.json().items():
                    tech_stack[lang] = tech_stack.get(lang, 0) + bytes_
                await asyncio.sleep(0.3)
            except Exception:
                continue

        if not tech_stack:
            return None

        main_lang = max(tech_stack, key=tech_stack.get)

        # 3. 상위 5개 레포(stars 순)에서 README + 의존성 수집
        top_repos = sorted(repos_raw, key=lambda r: r["stargazers_count"], reverse=True)[:5]
        repos_enriched = []
        for repo in top_repos:
            readme = await fetch_readme_summary(client, username, repo["name"])
            deps = await fetch_dep_packages(client, username, repo["name"], main_lang)
            repos_enriched.append({
                "name": repo["name"],
                "description": repo.get("description") or "",
                "topics": repo.get("topics", []),
                "stars": repo["stargazers_count"],
                "readme_summary": readme,
                "dependencies": deps,
            })

        # 나머지 레포는 기본 정보만
        other_repos = [
            {
                "name": r["name"],
                "description": r.get("description") or "",
                "topics": r.get("topics", []),
                "stars": r["stargazers_count"],
                "readme_summary": "",
                "dependencies": [],
            }
            for r in repos_raw
            if r["name"] not in {rr["name"] for rr in repos_enriched}
        ]

        all_repos = repos_enriched + other_repos
        all_topics = list({t for r in repos_raw for t in r.get("topics", [])})

        return {
            "github_username": username,
            "tech_stack": tech_stack,
            "main_lang": main_lang,
            "all_topics": all_topics,
            "activity": calc_activity(repos_raw),
            "repos": all_repos,
        }

    except Exception as e:
        print(f"  [SKIP] {username}: {e}")
        return None


# ---------------------------------------------------------------------------
# 메인
# ---------------------------------------------------------------------------

async def main() -> None:
    OUTPUT_PATH.parent.mkdir(exist_ok=True)

    # 0. Rate limit 현황 출력
    async with httpx.AsyncClient(timeout=30) as client:
        await show_rate_limit(client)

    # 1. 유저명 수집 (쿼리당 약 20명씩, 합쳐서 TARGET_COUNT명)
    print(f"[1/2] 유저 목록 수집 (목표: {TARGET_COUNT}명)...")
    usernames: set[str] = set()
    per_query = max(TARGET_COUNT // len(SEARCH_QUERIES) + 5, 20)

    async with httpx.AsyncClient(timeout=30) as client:
        for query in SEARCH_QUERIES:
            if len(usernames) >= TARGET_COUNT * 1.5:
                break
            print(f"  쿼리: {query}")
            users = await search_users(client, query, count=per_query)
            usernames.update(users)
            print(f"  누적 유저: {len(usernames)}명")

    targets = list(usernames)[:TARGET_COUNT]
    print(f"\n[2/2] {len(targets)}명 데이터 수집 시작 (README + 의존성 포함)...")

    # 기존 데이터 로드 (있으면 이어서 추가)
    if OUTPUT_PATH.exists():
        with open(OUTPUT_PATH) as f:
            collected: list[dict] = json.load(f)
        existing_usernames = {d["github_username"] for d in collected}
        print(f"  기존 데이터 {len(collected)}개 로드. 중복 유저는 스킵합니다.")
    else:
        collected = []
        existing_usernames: set[str] = set()

    async with httpx.AsyncClient(timeout=30) as client:
        for i, username in enumerate(targets):
            if username in existing_usernames:
                print(f"  [{i+1}/{len(targets)}] {username} ... 스킵 (이미 수집됨)")
                continue

            print(f"  [{i+1}/{len(targets)}] {username} ...", end=" ", flush=True)
            data = await collect_user(client, username)
            if data:
                collected.append(data)
                existing_usernames.add(username)
                has_readme = sum(1 for r in data["repos"] if r.get("readme_summary"))
                has_deps = sum(1 for r in data["repos"] if r.get("dependencies"))
                print(f"완료 (readme:{has_readme}개, deps:{has_deps}개)")
            else:
                print("스킵")

            # 20개마다 중간 저장
            if len(collected) % 20 == 0:
                with open(OUTPUT_PATH, "w") as f:
                    json.dump(collected, f, ensure_ascii=False, indent=2)
                print(f"  [SAVE] 중간 저장 ({len(collected)}개)")

    with open(OUTPUT_PATH, "w") as f:
        json.dump(collected, f, ensure_ascii=False, indent=2)

    print(f"\n완료: 총 {len(collected)}개 저장됨")
    print(f"저장 위치: {OUTPUT_PATH.resolve()}")


if __name__ == "__main__":
    asyncio.run(main())
