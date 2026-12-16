import asyncio
import os
import requests
import base64
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

class GitHubMCPTool:
    """
    GitHub tool for the MCP Gateway.
    Provides repository management, analysis, and creation.
    Strictly forbids deletion.
    """
    def __init__(self):
        self.base_url = "https://api.github.com"

    def _headers(self) -> Dict[str, str]:
        """Read the token at call time: the env file is loaded after imports."""
        token = os.getenv("GITHUB_TOKEN") or os.getenv("GITHUB_PAT") or ""
        if not token:
            return {}
        return {
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3+json",
        }

    @staticmethod
    def _error(resp, action: str) -> Dict[str, Any]:
        """Turn a failed HTTP response into an error dict instead of raising."""
        try:
            detail = resp.json().get("message", "")
        except Exception:
            detail = ""
        msg = f"{action} failed: HTTP {resp.status_code}"
        if detail:
            msg += f" ({detail})"
        return {"error": msg}

    async def list_repos(self, limit: int = 50):
        """Lists user repositories."""
        url = f"{self.base_url}/user/repos"
        # Remove affiliation='owner' to see ALL repos (collab, org, etc.)
        resp = await asyncio.to_thread(requests.get, url, headers=self._headers(), params={"sort": "updated", "per_page": limit}, timeout=10)
        if resp.status_code != 200:
            return self._error(resp, "Listing repositories")
        return resp.json()

    async def get_repo_summary(self, owner: str, repo: str):
        """Gets basic info and README."""
        url = f"{self.base_url}/repos/{owner}/{repo}"
        res = await asyncio.to_thread(requests.get, url, headers=self._headers(), timeout=10)
        if res.status_code != 200:
            return self._error(res, "Reading repository")
        
        data = res.json()
        readme_url = f"{self.base_url}/repos/{owner}/{repo}/readme"
        readme_res = await asyncio.to_thread(requests.get, readme_url, headers=self._headers(), timeout=10)
        readme = ""
        if readme_res.status_code == 200:
            readme = base64.b64decode(readme_res.json()["content"]).decode('utf-8')[:5000]
            
        return {
            "name": data.get("full_name"),
            "description": data.get("description"),
            "stars": data.get("stargazers_count"),
            "readme": readme
        }

    async def create_repo(self, name: str, description: str = "", private: bool = False):
        """Creates a new repository."""
        url = f"{self.base_url}/user/repos"
        payload = {"name": name, "description": description, "private": private, "auto_init": True}
        resp = await asyncio.to_thread(requests.post, url, headers=self._headers(), json=payload, timeout=10)
        if resp.status_code not in (200, 201):
            return self._error(resp, "Creating repository")
        return resp.json()

    async def get_tree(self, owner: str, repo: str, branch: str = "main"):
        """Fetches recursive file tree."""
        ref_url = f"{self.base_url}/repos/{owner}/{repo}/git/ref/heads/{branch}"
        ref_resp = await asyncio.to_thread(requests.get, ref_url, headers=self._headers(), timeout=10)
        if ref_resp.status_code != 200:
            branch = "master"
            ref_url = f"{self.base_url}/repos/{owner}/{repo}/git/ref/heads/{branch}"
            ref_resp = await asyncio.to_thread(requests.get, ref_url, headers=self._headers(), timeout=10)
            if ref_resp.status_code != 200:
                return {"error": "Branch not found"}

        try:
            sha = ref_resp.json()["object"]["sha"]
        except (ValueError, KeyError, TypeError):
            return {"error": "Unexpected response from GitHub while resolving the branch"}

        tree_url = f"{self.base_url}/repos/{owner}/{repo}/git/trees/{sha}?recursive=1"
        tree_resp = await asyncio.to_thread(requests.get, tree_url, headers=self._headers(), timeout=10)
        if tree_resp.status_code != 200:
            # An empty list here would read as "this repository has no files".
            return self._error(tree_resp, "Reading the repository tree")
        try:
            tree = tree_resp.json().get("tree")
        except ValueError:
            return {"error": "Unexpected response from GitHub while reading the tree"}
        if not isinstance(tree, list):
            return {"error": "Unexpected response from GitHub while reading the tree"}
        return tree

    async def get_file(self, owner: str, repo: str, path: str):
        """Reads file content."""
        url = f"{self.base_url}/repos/{owner}/{repo}/contents/{path}"
        resp = await asyncio.to_thread(requests.get, url, headers=self._headers(), timeout=10)
        if resp.status_code != 200:
            return self._error(resp, "Reading file")
        data = resp.json()
        if "content" in data:
            return base64.b64decode(data["content"]).decode('utf-8')
        return {"error": "File not found or binary"}

github_tool = GitHubMCPTool()
