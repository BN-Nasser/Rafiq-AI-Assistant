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
        self.token = os.getenv("GITHUB_TOKEN", "")
        self.headers = {
            "Authorization": f"token {self.token}",
            "Accept": "application/vnd.github.v3+json"
        } if self.token else {}
        self.base_url = "https://api.github.com"

    async def list_repos(self, limit: int = 50):
        """Lists user repositories."""
        url = f"{self.base_url}/user/repos"
        # Remove affiliation='owner' to see ALL repos (collab, org, etc.)
        resp = await asyncio.to_thread(requests.get, url, headers=self.headers, params={"sort": "updated", "per_page": limit}, timeout=10)
        resp.raise_for_status()
        return resp.json()

    async def get_repo_summary(self, owner: str, repo: str):
        """Gets basic info and README."""
        url = f"{self.base_url}/repos/{owner}/{repo}"
        res = await asyncio.to_thread(requests.get, url, headers=self.headers, timeout=10)
        if res.status_code != 200:
            return {"error": f"Failed to fetch repo. Status: {res.status_code}"}
        
        data = res.json()
        readme_url = f"{self.base_url}/repos/{owner}/{repo}/readme"
        readme_res = await asyncio.to_thread(requests.get, readme_url, headers=self.headers, timeout=10)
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
        resp = await asyncio.to_thread(requests.post, url, headers=self.headers, json=payload, timeout=10)
        resp.raise_for_status()
        return resp.json()

    async def get_tree(self, owner: str, repo: str, branch: str = "main"):
        """Fetches recursive file tree."""
        ref_url = f"{self.base_url}/repos/{owner}/{repo}/git/ref/heads/{branch}"
        ref_resp = await asyncio.to_thread(requests.get, ref_url, headers=self.headers, timeout=10)
        if ref_resp.status_code != 200:
            branch = "master"
            ref_url = f"{self.base_url}/repos/{owner}/{repo}/git/ref/heads/{branch}"
            ref_resp = await asyncio.to_thread(requests.get, ref_url, headers=self.headers, timeout=10)
            if ref_resp.status_code != 200:
                return {"error": "Branch not found"}

        sha = ref_resp.json()["object"]["sha"]
        tree_url = f"{self.base_url}/repos/{owner}/{repo}/git/trees/{sha}?recursive=1"
        tree_resp = await asyncio.to_thread(requests.get, tree_url, headers=self.headers, timeout=10)
        return tree_resp.json().get("tree", [])

    async def get_file(self, owner: str, repo: str, path: str):
        """Reads file content."""
        url = f"{self.base_url}/repos/{owner}/{repo}/contents/{path}"
        resp = await asyncio.to_thread(requests.get, url, headers=self.headers, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        if "content" in data:
            return base64.b64decode(data["content"]).decode('utf-8')
        return {"error": "File not found or binary"}

github_tool = GitHubMCPTool()
