import logging
from typing import Any, Dict, List
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from automation.scrapers.base import BaseScraper, SelectorNotFoundError

logger = logging.getLogger(__name__)


class UnstopJobsScraper(BaseScraper):
    """Scraper for publicly accessible Unstop fresher jobs and internships."""

    def fetch(self, url: str) -> str:
        try:
            response = requests.get(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (compatible; JobResearchBot/1.0)"
                },
                timeout=20,
            )
            response.raise_for_status()
            return response.text

        except requests.Timeout as exc:
            raise TimeoutError("Unstop request timed out") from exc

    def parse(self, content: str) -> List[Dict[str, Any]]:
        soup = BeautifulSoup(content, "html.parser")

        # Select publicly displayed job cards.
        cards = soup.select(
            "[data-testid*='job'], .job-card, .opportunity-card"
        )

        if not cards:
            raise SelectorNotFoundError(
                "No Unstop job cards found. The page structure may have changed."
            )

        results = []

        for card in cards:
            title_element = card.select_one(
                "h2, h3, [data-testid*='title']"
            )

            if not title_element:
                continue

            title = title_element.get_text(" ", strip=True)

            organization_element = card.select_one(
                "[data-testid*='company'], .company-name, .organization-name"
            )

            link_element = card.select_one("a[href]")

            description_element = card.select_one(
                ".description, [data-testid*='description']"
            )

            results.append({
                "organization_name": (
                    organization_element.get_text(" ", strip=True)
                    if organization_element else None
                ),
                "title": title,
                "description": (
                    description_element.get_text(" ", strip=True)
                    if description_element else ""
                ),
                "experience_min": None,
                "experience_max": None,
                "salary_text": None,
                "location": None,
                "source_url": (
                    urljoin(self.base_url, link_element["href"])
                    if link_element else self.base_url
                ),
                "source_name": "unstop_jobs",
            })

        return results
        return results



from automation.scrapers.registry import register_scraper

register_scraper("unstop_jobs", UnstopJobsScraper)
