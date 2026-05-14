import os
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class GitHubTool:
    """
    GitHub API wrapper.
    Zero LLM calls. Pure API requests.
    Fetches repos, commits, issues, PRs.
    """

    def __init__(self, token: Optional[str] = None):
        self.token = token or os.getenv(
            "GITHUB_TOKEN", ""
        )
        self.headers = {
            "Authorization": f"token {self.token}",
            "Accept": "application/vnd.github.v3+json"
        } if self.token else {}
        self.base_url = "https://api.github.com"

    def get_repos(self, limit: int = 10) -> list:
        """Fetches repositories (including private if token allows)."""
        try:
            import requests
            # Use /user/repos for authenticated access (includes private)
            url = f"{self.base_url}/user/repos" if self.token else f"{self.base_url}/users/MO-NASSER9/repos"
            resp = requests.get(
                url,
                headers=self.headers,
                params={"sort": "updated", "per_page": limit, "affiliation": "owner"},
                timeout=10
            )
            resp.raise_for_status()
            return [
                self._normalize_repo(r)
                for r in resp.json()
            ]
        except Exception as e:
            logger.error(f"GitHub repos failed: {e}")
            return []

    def get_commits(self, repo: str,
                    limit: int = 10) -> list:
        """Fetches recent commits for owner/repo."""
        try:
            import requests
            resp = requests.get(
                f"{self.base_url}/repos/{repo}/commits",
                headers=self.headers,
                params={"per_page": limit},
                timeout=10
            )
            resp.raise_for_status()
            return [
                self._normalize_commit(c)
                for c in resp.json()
            ]
        except Exception as e:
            logger.error(f"GitHub commits failed: {e}")
            return []

    def get_issues(self, repo: str,
                   state: str = "open",
                   limit: int = 10) -> list:
        """Fetches issues for owner/repo."""
        try:
            import requests
            resp = requests.get(
                f"{self.base_url}/repos/{repo}/issues",
                headers=self.headers,
                params={"state": state,
                        "per_page": limit},
                timeout=10
            )
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.error(f"GitHub issues failed: {e}")
            return []

    def _normalize_repo(self, r: dict) -> dict:
        return {
            "name": r.get("name", ""),
            "full_name": r.get("full_name", ""),
            "description": r.get("description", ""),
            "url": r.get("html_url", ""),
            "stars": r.get("stargazers_count", 0),
            "language": r.get("language", ""),
            "updated_at": r.get("updated_at", ""),
            "open_issues": r.get("open_issues_count", 0)
        }

    def _normalize_commit(self, c: dict) -> dict:
        return {
            "sha": c.get("sha", "")[:7],
            "message": c.get("commit", {})
                        .get("message", "")
                        .split("\n")[0],
            "author": c.get("commit", {})
                       .get("author", {})
                       .get("name", ""),
            "date": c.get("commit", {})
                     .get("author", {})
                     .get("date", ""),
            "url": c.get("html_url", "")
        }

    def get_repo_summary(self, repo_owner: str, repo_name: str) -> str:
        """Fetches repository information and README from GitHub."""
        try:
            import requests
            import base64
            url = f"{self.base_url}/repos/{repo_owner}/{repo_name}"
            res = requests.get(url, headers=self.headers, timeout=10)
            if res.status_code != 200:
                return f"Failed to fetch repository data. Status code: {res.status_code}"
                
            data = res.json()
            desc = data.get("description", "No description")
            stars = data.get("stargazers_count", 0)
            language = data.get("language", "Unknown")
            
            readme_url = f"{self.base_url}/repos/{repo_owner}/{repo_name}/readme"
            readme_res = requests.get(readme_url, headers=self.headers, timeout=10)
            readme_content = "No README found."
            
            if readme_res.status_code == 200:
                readme_data = readme_res.json()
                if "content" in readme_data:
                    readme_content = base64.b64decode(readme_data["content"]).decode('utf-8')
                    if len(readme_content) > 10000:
                        readme_content = readme_content[:10000] + "\n...[Truncated]"
            
            return (
                f"Repository: {repo_owner}/{repo_name}\n"
                f"Description: {desc}\n"
                f"Stars: {stars}\n"
                f"Language: {language}\n\n"
                f"README:\n{readme_content}"
            )
        except Exception as e:
            logger.error(f"GitHub info failed: {e}")
            return f"An error occurred: {str(e)}"
