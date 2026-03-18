import urllib.request
import json
from pprint import pprint

def main():
    username = "rladidgus"
    req = urllib.request.Request(f"https://api.github.com/users/{username}/repos", headers={"User-Agent": "Mozilla/5.0"})
    
    try:
        with urllib.request.urlopen(req) as response:
            data = json.loads(response.read().decode())
            print(f"Total repos: {len(data)}")
            
            top_repos = sorted(data, key=lambda r: r.get("stargazers_count", 0), reverse=True)[:10]
            for r in top_repos:
                desc = r.get("description")
                topics = r.get("topics", [])
                print(f"- {r['name']} (stars: {r.get('stargazers_count', 0)}) | Lang: {r.get('language')} | Desc: {desc} | Topics: {topics}")
    except Exception as e:
        print(f"Failed: {e}")

if __name__ == "__main__":
    main()
