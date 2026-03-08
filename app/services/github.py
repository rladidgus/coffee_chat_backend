import httpx
import asyncio
from collections import defaultdict

GITHUB_API_URL = "https://api.github.com"

async def get_github_user(access_token: str) -> dict | None:
    """GitHub API에서 유저 정보를 가져옵니다."""
    headers = {"Authorization": f"Bearer {access_token}"}
    
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{GITHUB_API_URL}/user", headers=headers)
        if response.status_code == 200:
            return response.json()
        return None

async def get_github_languages(username: str) -> tuple[dict, str | None]:
    """사용자의 공개 저장소를 분석하여 전체 언어 비중과 주 사용 언어를 반환합니다."""
    headers = {"Accept": "application/vnd.github.v3+json"}
    
    async with httpx.AsyncClient() as client:
        # 1. 저장소 목록 가져오기 (최대 30개 최근)
        repos_res = await client.get(
            f"{GITHUB_API_URL}/users/{username}/repos?sort=pushed&per_page=30", 
            headers=headers
        )
        
        if repos_res.status_code != 200:
            return {}, None
            
        repos = repos_res.json()
        tech_stack = defaultdict(int)
        
        # 2. 각 저장소의 언어 데이터 수집 (병렬 처리로 속도 향상)
        async def fetch_repo_lang(repo_name: str):
            res = await client.get(f"{GITHUB_API_URL}/repos/{username}/{repo_name}/languages", headers=headers)
            if res.status_code == 200:
                for lang, bytes_count in res.json().items():
                    tech_stack[lang] += bytes_count

        tasks = [fetch_repo_lang(repo["name"]) for repo in repos if not repo["fork"]]
        await asyncio.gather(*tasks)

        # 3. 주 사용 언어 찾기
        tech_stack_dict = dict(tech_stack)
        main_lang = max(tech_stack_dict, key=tech_stack_dict.get) if tech_stack_dict else None

        return tech_stack_dict, main_lang


async def get_github_repos_for_analysis(username: str) -> tuple[list[dict], list[str], str]:
    """AI 분석용 레포 목록, all_topics, activity를 반환합니다."""
    from datetime import datetime, timezone

    headers = {"Accept": "application/vnd.github.v3+json"}

    async with httpx.AsyncClient() as client:
        res = await client.get(
            f"{GITHUB_API_URL}/users/{username}/repos?sort=pushed&per_page=100",
            headers=headers,
        )
        if res.status_code != 200:
            return [], [], "정보 없음"

        raw_repos = [r for r in res.json() if not r.get("fork")]

    repos = [
        {
            "name": r["name"],
            "description": r.get("description") or "",
            "topics": r.get("topics") or [],
            "stars": r.get("stargazers_count", 0),
        }
        for r in raw_repos
    ]

    all_topics = list({t for r in repos for t in r["topics"]})

    # 최근 1년 활성 레포 비율
    now = datetime.now(timezone.utc)
    one_year_ago = now.replace(year=now.year - 1)
    active = sum(
        1 for r in raw_repos
        if r.get("pushed_at") and datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00")) >= one_year_ago
    )
    total = len(raw_repos) or 1
    activity = f"최근 1년간 활성 레포 {active}개 / 전체 {total}개"

    return repos, all_topics, activity
