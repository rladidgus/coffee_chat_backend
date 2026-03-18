import httpx
from fastapi import APIRouter, HTTPException
from datetime import datetime, timedelta
from typing import List

router = APIRouter()

@router.get("/topics", summary="실시간 트렌딩 토픽 가져오기")
async def get_trending_topics(limit: int = 15):
    """
    최근 7일간 별(Star)을 가장 많이 받은 레포지토리들을 검색해
    현재 가장 핫한 "트렌딩 토픽"을 추출합니다.
    (무료 서드파티 API들의 서버 중단 이슈를 피하기 위해, GitHub 공식 Search API를 내부적으로 활용)
    """
    # 최근 7일 동안 생성된 레포지토리 기준 (최신 트렌드 반영)
    past_date = (datetime.utcnow() - timedelta(days=7)).strftime("%Y-%m-%d")
    url = f"https://api.github.com/search/repositories?q=created:>{past_date}&sort=stars&order=desc&per_page=100"
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(
                url, 
                headers={
                    "Accept": "application/vnd.github.v3+json", 
                    "User-Agent": "CoffeeChat-Backend"
                },
                timeout=10.0
            )
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPError as e:
            raise HTTPException(status_code=500, detail=f"GitHub API 통신 오류: {str(e)}")

    # 토픽 취합 및 카운트
    topic_counts = {}
    for repo in data.get("items", []):
        for topic in repo.get("topics", []):
            topic_counts[topic] = topic_counts.get(topic, 0) + 1
            
    # 등장이 많은 순으로 정렬
    sorted_topics = sorted(topic_counts.items(), key=lambda x: x[1], reverse=True)
    
    # 상위 N개 리턴
    return {
        "message": "실시간 트렌딩 토픽을 성공적으로 가져왔습니다.",
        "topics": [{"name": t[0], "count": t[1]} for t in sorted_topics[:limit]]
    }
