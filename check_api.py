import os
import asyncio
import httpx
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()
token = os.getenv('GITHUB_TOKEN', '')
headers = {'Authorization': f'token {token}', 'Accept': 'application/vnd.github+json'}

async def check():
    try:
        async with httpx.AsyncClient() as c:
            r = await c.get('https://api.github.com/rate_limit', headers=headers)
            r.raise_for_status()
            d = r.json()['rate']
            reset = datetime.fromtimestamp(d['reset']).strftime('%H:%M:%S')
            print(f'✅ 허용: {d["limit"]}회 | 남은 횟수: {d["remaining"]}회 | 초기화: {reset}')
    except Exception as e:
        print(f'❌ 에러 발생: {e}')

if __name__ == "__main__":
    asyncio.run(check())