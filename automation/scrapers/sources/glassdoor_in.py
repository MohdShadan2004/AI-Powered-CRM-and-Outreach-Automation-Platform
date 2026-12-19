
"""Glassdoor India public job-listing scraper."""

import re
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional

import requests

from automation.scrapers.base import (
    BaseScraper,
    RateLimitedError,
)
from automation.scrapers.normalizer import (
    normalize_experience,
    normalize_location,
)


class _HTMLNode:
    """Lightweight HTML node."""

    def __init__(self, tag: str, attrs: dict):
        self.tag = tag
        self.attrs = dict(attrs)
        self.children = []
        self.parts = []

    @property
    def text(self) -> str:
        values = list(self.parts)
        for child in self.children:
            values.append(child.text)
        return " ".join(" ".join(values).split())

    def find_all(self, predicate):
        found = []
        if predicate(self):
            found.append(self)
        for child in self.children:
            found.extend(child.find_all(predicate))
        return found


class _JobHTMLParser(HTMLParser):
    """Build a lightweight HTML tree."""

    VOID_TAGS = {
        "area", "base", "br", "col", "embed", "hr",
        "img", "input", "link", "meta", "param",
        "source", "track", "wbr",
    }

    def __init__(self):
        super().__init__()
        self.root = _HTMLNode("document", {})
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = _HTMLNode(tag, attrs)
        self.stack[-1].children.append(node)

        if tag not in self.VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(_HTMLNode(tag, attrs))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        self.stack[-1].parts.append(data)


class GlassdoorIndiaScraper(BaseScraper):
    """Scrape publicly accessible Glassdoor India listings."""

    SOURCE_ID = "glassdoor_in"
    BASE_URL = (
        "https://www.glassdoor.co.in/Job/india-jobs-SRCH_IL.0,5_IN115.htm"
    )

    def __init__(
        self,
        source_id: str = SOURCE_ID,
        base_url: str = BASE_URL,
        snapshot_dir: str = "snapshots",
    ):
        super().__init__(
            source_id=source_id,
            base_url=base_url,
            snapshot_dir=snapshot_dir,
        )

    def fetch(self, url: str) -> str:
        """Fetch a public page and handle rate limiting."""

        self.is_rate_limited = False

        response = requests.get(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (compatible; JobListingResearch/1.0)"
                )
            },
            timeout=20,
        )

        if response.status_code == 429:
            self.is_rate_limited = True
            raise RateLimitedError(
                "Glassdoor rate limit reached (HTTP 429)."
            )

        response.raise_for_status()
        return response.text

    @staticmethod
    def _attribute_matches(node: _HTMLNode, names: tuple) -> bool:
        values = [
            node.attrs.get("data-test", ""),
            node.attrs.get("data-testid", ""),
            node.attrs.get("class", ""),
            node.attrs.get("itemprop", ""),
        ]

        return any(
            name.lower() in value.lower()
            for value in values
            for name in names
        )

    @staticmethod
    def _first_text(
        card: _HTMLNode,
        selectors: tuple,
    ) -> Optional[str]:
        matches = card.find_all(
            lambda node: GlassdoorIndiaScraper._attribute_matches(
                node, selectors
            )
        )

        for node in matches:
            value = node.text.strip()
            if value:
                return value

        return None

    @staticmethod
    def _first_url(card: _HTMLNode) -> Optional[str]:
        links = card.find_all(
            lambda node: node.tag == "a" and node.attrs.get("href")
        )

        for link in links:
            href = link.attrs["href"].strip()

            if "/job-listing/" in href.lower() or "/job/" in href.lower():
                if href.startswith("//"):
                    return "https:" + href

                if href.startswith("/"):
                    return "https://www.glassdoor.co.in" + href

                return href

        return None

    @staticmethod
    def _is_entry_level(
        title: str,
        experience: Optional[str],
    ) -> bool:
        """Avoid false matches and reject experienced roles."""

        title_text = title.lower().strip()

        excluded_patterns = (
            r"\bsenior\b",
            r"\bsr\.?\b",
            r"\blead\b",
            r"\bprincipal\b",
            r"\bmanager\b",
            r"\bdirector\b",
            r"\bhead\b",
            r"\bexperienced\b",
        )

        if any(
            re.search(pattern, title_text)
            for pattern in excluded_patterns
        ):
            return False

        experience_range = normalize_experience(experience)

        if experience_range and experience_range[1] > 1:
            return False

        entry_pattern = (
            r"\b(?:fresher|entry[\s-]+level|junior|graduate|"
            r"trainee|intern(?:ship)?)\b"
        )

        title_is_entry_level = bool(
            re.search(entry_pattern, title_text)
        )

        experience_is_entry_level = (
            experience_range is not None
            and experience_range[1] <= 1
        )

        return title_is_entry_level or experience_is_entry_level

    def parse(self, content: str) -> List[Dict[str, Any]]:
        """Parse job cards into standardized dictionaries."""

        parser = _JobHTMLParser()
        parser.feed(content)
        root = parser.root

        cards = root.find_all(
            lambda node: (
                node.tag in ("li", "article", "div")
                and self._attribute_matches(
                    node,
                    ("jobListing", "job-listing", "jobCard", "job-card"),
                )
            )
        )

        results = []
        seen_urls = set()

        for card in cards:
            title = self._first_text(
                card, ("job-title", "jobTitle", "title")
            )

            organization = self._first_text(
                card,
                (
                    "employer-name",
                    "employerName",
                    "company-name",
                    "companyName",
                ),
            )

            location = self._first_text(
                card, ("location", "job-location", "jobLocation")
            )

            description = self._first_text(
                card, ("job-description", "jobDescription", "description")
            )

            experience_text = self._first_text(
                card, ("experience", "seniority", "job-experience")
            )

            salary_text = self._first_text(
                card, ("salary", "salary-estimate", "salaryEstimate")
            )

            source_url = self._first_url(card)

            if not title or not organization:
                continue

            if not self._is_entry_level(title, experience_text):
                continue

            if source_url and source_url in seen_urls:
                continue

            if source_url:
                seen_urls.add(source_url)

            experience_min = None
            experience_max = None

            if experience_text:
                experience_range = normalize_experience(experience_text)

                if experience_range:
                    experience_min, experience_max = experience_range

            normalized_location = (
                normalize_location(location) if location else None
            )

            if isinstance(normalized_location, tuple):
                normalized_location = normalized_location[0]
            elif isinstance(normalized_location, dict):
                normalized_location = normalized_location.get(
                    "location", location
                )

            results.append({
                "organization_name": organization,
                "title": title,
                "description": description or "",
                "experience_min": experience_min,
                "experience_max": experience_max,
                "salary_text": salary_text,
                "location": normalized_location or location,
                "source_url": source_url,
                "source_name": self.SOURCE_ID,
            })

        return results


# Register scraper with the central registry.
from automation.scrapers.registry import register_scraper

register_scraper("glassdoor_in", GlassdoorIndiaScraper)
