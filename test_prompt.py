from app.services.github import get_github_repos_for_analysis
from app.services.ai_analysis import build_prompt
import asyncio

tech_stack = {'CSS': 36777, 'HTML': 68806, 'Java': 7072, 'Shell': 448, 'Python': 336270, 'Dockerfile': 1046, 'JavaScript': 106781, 'TypeScript': 3730}

async def main():
    repos, all_topics, activity = await get_github_repos_for_analysis("rladidgus")
    prompt = build_prompt(tech_stack, repos, all_topics, activity)
    print("PROMPT:")
    print(prompt)

if __name__ == "__main__":
    asyncio.run(main())
