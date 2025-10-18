from typing import Any, Optional, List, Dict
import requests
from bs4 import BeautifulSoup, Comment
from urllib.parse import urlparse, urljoin
from urllib.robotparser import RobotFileParser
from src.article.tools.tools import SearchTool
from langchain_community.utilities import DuckDuckGoSearchAPIWrapper

class WebSearchTools(SearchTool):
    """
    Free web search tool for AI agents using DuckDuckGo.
    """

    DEFAULT_USER_AGENT = "Mozilla/5.0 (compatible; WebSearchBot/1.0; +https://example.com)"

    def __init__(self, user_agent: Optional[str] = None):
        self.search_api = DuckDuckGoSearchAPIWrapper()
        self.user_agent = user_agent or self.DEFAULT_USER_AGENT
        self.headers = {"User-Agent": self.user_agent}

    def search(self, query: str, top_k: int = 1) -> List[Dict[str, str]]:
        """
        Search the web using DuckDuckGo and return top results.

        Returns:
            List[dict]: [{"title": ..., "link": ..., "snippet": ...}, ...]
        """
        raw_results = self.search_api.results(query, max_results=top_k)
        results = []
        for r in raw_results[:top_k]:
            # results.append({
            #     "title": r.get("title"),
            #     "link": r.get("link"),
            #     "snippet": r.get("snippet") or ""
            # })
            results.append(r.get("title"))
        return results

    def can_fetch(self, url: str) -> bool:
        """
        Check robots.txt if the URL can be fetched.
        """
        parsed = urlparse(url)
        robots_url = urljoin(f"{parsed.scheme}://{parsed.netloc}", "/robots.txt")
        rp = RobotFileParser()
        rp.set_url(robots_url)
        try:
            rp.read()
            return rp.can_fetch(self.user_agent, url)
        except Exception:
            # If robots.txt can't be fetched, disallow by default
            return False

    def get_page_content(self, url: str) -> str:
        """
        Fetch page content safely, respecting robots.txt, and clean it for LLM consumption.
        """
        if not self.can_fetch(url):
            return f"Fetching disallowed by robots.txt: {url}"

        try:
            resp = requests.get(url, headers=self.headers, timeout=10)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            # Remove script, style, header/footer, nav, aside
            for tag in soup(["script", "style", "header", "footer", "nav", "aside"]):
                tag.decompose()

            # Remove HTML comments
            for comment in soup.findAll(text=lambda text: isinstance(text, Comment)):
                comment.extract()

            # Extract cleaned text
            text = soup.get_text(separator="\n")
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            return "\n".join(lines)

        except Exception as e:
            return f"Failed to fetch page: {e}"
