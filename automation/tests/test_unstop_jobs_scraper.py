from pathlib import Path

import pytest

from automation.scrapers.base import SelectorNotFoundError
from automation.scrapers.sources.unstop_jobs import UnstopJobsScraper


@pytest.fixture
def scraper():
    return UnstopJobsScraper(
        source_id="unstop_jobs",
        base_url="https://unstop.com",
    )


@pytest.fixture
def sample_html():
    fixture_path = (
        Path(__file__).parent
        / "fixtures"
        / "unstop_sample.html"
    )
    return fixture_path.read_text(encoding="utf-8")


def test_parse_unstop_jobs(scraper, sample_html):
    results = scraper.parse(sample_html)

    assert len(results) == 2

    assert results[0]["title"] == "Python Developer Intern"
    assert results[0]["organization_name"] == "ABC Technologies"
    assert results[0]["source_name"] == "unstop_jobs"

    assert results[1]["title"] == "Data Analyst Fresher"
    assert results[1]["organization_name"] == "XYZ Solutions"


def test_parse_job_source_urls(scraper, sample_html):
    results = scraper.parse(sample_html)

    assert results[0]["source_url"] == (
        "https://unstop.com/jobs/python-developer-intern"
    )


def test_parse_without_job_cards_raises_error(scraper):
    with pytest.raises(SelectorNotFoundError):
        scraper.parse("<html><body>No jobs found</body></html>")