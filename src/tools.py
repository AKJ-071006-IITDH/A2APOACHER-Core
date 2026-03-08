import os
from pathlib import Path
import requests
from langchain_core.tools import tool
from dotenv import load_dotenv

_env_path = Path(__file__).resolve().parent.parent / ".env"
if _env_path.exists():
    load_dotenv(_env_path)
USE_LIVE_APIS = True
MAX_CANDIDATES = int(os.getenv("MAX_CANDIDATES", 15))
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

@tool
def search_github_candidates(skills: list, location: str) -> list:
    """Agent 1: Searches GitHub directly for candidates based on skills and location."""
    
    print(f"🟢 [Agent 1] Hitting live GitHub Search API for {location}...")
    headers = {"Authorization": f"token {GITHUB_TOKEN}"}
    
    # Use the first skill as the primary language query, default to python if empty
    primary_skill = skills[0] if skills else "python"
    query = f"language:{primary_skill} location:{location}"
    url = f"https://api.github.com/search/users?q={query}&per_page={MAX_CANDIDATES}"
    
    try:
        response = requests.get(url, headers=headers)
        if response.status_code != 200:
            print(f"⚠️ GitHub Search Error: {response.text}")
            return []
            
        users = response.json().get("items", [])
        clean_results = []
        
        for user in users:
            username = user.get("login")
            profile_url = user.get("html_url")
            
            # Fetch detailed profile to grab their actual Name and Company
            user_resp = requests.get(f"https://api.github.com/users/{username}", headers=headers)
            if user_resp.status_code == 200:
                profile_data = user_resp.json()
                clean_results.append({
                    "name": profile_data.get("name") or username,
                    "company_name": profile_data.get("company") or "Independent / Open Source",
                    "github_username": username,
                    "profile_url": profile_url
                })
        return clean_results
    except Exception as e:
        print(f"⚠️ Error during GitHub Search: {e}")
        return []

@tool
def calculate_github_score(github_username: str) -> dict:
    """Agent 2: Calculates a normalized capability score (0-100) based on
    GitHub repos, top repositories, and open source contributions."""
    import math

    empty_result = {"score": 0.0, "top_repos": [], "oss_contributions": 0}

    if not USE_LIVE_APIS:
        dummy_score = 95.5 if "alice" in github_username else 45.0
        return {"score": dummy_score, "top_repos": [], "oss_contributions": 0}

    print(f"🟢 [Agent 2] Evaluating GitHub API score for {github_username}...")
    headers = {"Authorization": f"token {GITHUB_TOKEN}"}

    try:
        # Fetch up to 100 repos (sorted by updated)
        response = requests.get(
            f"https://api.github.com/users/{github_username}/repos?per_page=100&sort=updated",
            headers=headers,
        )
        if response.status_code != 200:
            return empty_result

        repos = response.json()
        if not repos:
            return empty_result

        # --- Gather raw metrics ---
        total_stars = 0
        total_forks = 0
        forked_repos = 0  # repos that are forks → proxy for OSS contributions
        repo_details = []

        for repo in repos:
            stars = repo.get("stargazers_count", 0)
            forks = repo.get("forks_count", 0)
            total_stars += stars
            total_forks += forks
            if repo.get("fork", False):
                forked_repos += 1
            repo_details.append({
                "name": repo.get("full_name", repo.get("name", "")),
                "stars": stars,
                "forks": forks,
                "language": repo.get("language"),
                "url": repo.get("html_url", ""),
                "is_fork": repo.get("fork", False),
            })

        # Top 5 repositories by stars
        top_repos = sorted(repo_details, key=lambda r: r["stars"], reverse=True)[:5]
        top_repo_stars = top_repos[0]["stars"] if top_repos else 0
        public_repo_count = len(repos)

        # --- Weighted normalized score (0-100) ---
        # Each component uses log scaling for diminishing returns.
        def log_norm(value: float, reference: float, max_points: float) -> float:
            """Log-scaled score: approaches max_points as value → reference."""
            if value <= 0:
                return 0.0
            return min(math.log(1 + value) / math.log(1 + reference) * max_points, max_points)

        star_score   = log_norm(total_stars,   10_000, 30)  # up to 30 pts
        fork_score   = log_norm(total_forks,    5_000, 20)  # up to 20 pts
        top_repo_sc  = log_norm(top_repo_stars, 5_000, 20)  # up to 20 pts
        oss_score    = log_norm(forked_repos,      50, 15)  # up to 15 pts
        activity_sc  = log_norm(public_repo_count, 100, 15) # up to 15 pts

        final_score = round(star_score + fork_score + top_repo_sc + oss_score + activity_sc, 2)
        # Clamp to [0, 100]
        final_score = max(0.0, min(100.0, final_score))

        print(f"   ⭐ Stars={total_stars}  🍴 Forks={total_forks}  "
              f"🔀 OSS contributions={forked_repos}  📦 Repos={public_repo_count}  "
              f"🏆 Top repo stars={top_repo_stars}  → Score={final_score}/100")

        return {
            "score": final_score,
            "top_repos": top_repos,
            "oss_contributions": forked_repos,
        }
    except Exception as e:
        print(f"⚠️ Error scoring {github_username}: {e}")
        return empty_result