from unittest.mock import Mock, patch

import pytest

from automation.scrapers.base import RateLimitedError
from pathlib import Path

from automation.scrapers.sources.glassdoor_in import (
    GlassdoorIndiaScraper,
)
from automation.scrapers import registry


FIXTURE_PATH = (
    Path(__file__).parent
    / "fixtures"
    / "glassdoor_in_sample.html"
)


def test_glassdoor_parses_job_listings():
    html = FIXTURE_PATH.read_text(encoding="utf-8")
    scraper = GlassdoorIndiaScraper()
    jobs = scraper.parse(html)

    assert len(jobs) == 2

    first_job = jobs[0]

    assert first_job["organization_name"] == "ABC Technologies"
    assert first_job["title"] == "Python Developer - Fresher"
    assert "Entry-level Python developer" in first_job["description"]
    assert first_job["experience_min"] == 0
    assert first_job["experience_max"] == 0
    assert first_job["salary_text"] == "₹3L - ₹5L per year"
    assert "Noida" in str(first_job["location"])
    assert first_job["source_url"].startswith(
        "https://www.glassdoor.co.in/"
    )
    assert first_job["source_name"] == "glassdoor_in"


def test_glassdoor_parses_second_job():
    html = FIXTURE_PATH.read_text(encoding="utf-8")
    scraper = GlassdoorIndiaScraper()
    jobs = scraper.parse(html)

    second_job = jobs[1]

    assert second_job["organization_name"] == "XYZ Solutions"
    assert second_job["title"] == "Junior Data Analyst"
    assert second_job["experience_min"] == 0
    assert second_job["experience_max"] == 1
    assert second_job["source_name"] == "glassdoor_in"


def test_glassdoor_handles_empty_html():
    scraper = GlassdoorIndiaScraper()
    assert scraper.parse("") == []


# New test 1: Experienced roles should be excluded.
def test_glassdoor_excludes_senior_roles():
    html = FIXTURE_PATH.read_text(encoding="utf-8")
    html = html.replace(
        "Python Developer - Fresher",
        "Senior Python Developer",
    )

    jobs = GlassdoorIndiaScraper().parse(html)

    assert all("senior" not in job["title"].lower() for job in jobs)


# New test 2: Glassdoor scraper should be registered.
def test_glassdoor_registered_in_central_registry():
    assert registry.is_source_approved("glassdoor_in")
    assert (
        registry._SCRAPER_CLASS_MAP["glassdoor_in"]
        is GlassdoorIndiaScraper
    )


# New test 3: Duplicate job listings should be removed.
def test_glassdoor_removes_duplicate_listings():
    html = FIXTURE_PATH.read_text(encoding="utf-8")

    jobs = GlassdoorIndiaScraper().parse(html + html)

    urls = [
        job["source_url"]
        for job in jobs
        if job["source_url"]
    ]

    assert len(urls) == len(set(urls))


# New test 4: Missing optional fields should not crash parsing.
def test_glassdoor_handles_missing_fields():
    html = """
    <div data-test="jobListing">
        <a data-test="job-title">Python Developer Fresher</a>
        <div data-test="employer-name">Test Company</div>
    </div>
    """

    jobs = GlassdoorIndiaScraper().parse(html)

    assert len(jobs) == 1
    assert jobs[0]["title"] == "Python Developer Fresher"
    assert jobs[0]["organization_name"] == "Test Company"
    assert jobs[0]["description"] == ""
    assert jobs[0]["experience_min"] is None
    assert jobs[0]["experience_max"] is None
def test_glassdoor_handles_rate_limiting():
    scraper = GlassdoorIndiaScraper()

    mock_response = Mock()
    mock_response.status_code = 429

    with patch(
        "automation.scrapers.sources.glassdoor_in.requests.get",
        return_value=mock_response,
    ):
        with pytest.raises(RateLimitedError):
            scraper.fetch("https://www.glassdoor.co.in/jobs")

    assert scraper.is_rate_limited is True


def test_glassdoor_experience_filtering():
    scraper = GlassdoorIndiaScraper()

    # Entry-level experience should be accepted.
    assert scraper._is_entry_level("Python Developer", "0-1 years")
    assert scraper._is_entry_level("Python Developer", "1 year")

    # Experienced roles should be rejected.
    assert not scraper._is_entry_level("Python Developer", "2-4 years")
    assert not scraper._is_entry_level("Senior Developer", "0-1 years")

    # Avoid false matches.
    assert not scraper._is_entry_level("International Developer", None)