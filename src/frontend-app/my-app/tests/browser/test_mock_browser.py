"""Browser smoke tests for the React app in its MSW fixture mode."""

import os
from pathlib import Path
import re
import unittest
from urllib.parse import urljoin

from playwright.sync_api import expect, sync_playwright


BASE_URL = os.environ.get("FURCAST_FRONTEND_URL", "http://127.0.0.1:4173")


class MockBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        driver = sync_playwright().start()
        cls.addClassCleanup(driver.stop)
        executable = os.environ.get("FURCAST_CHROMIUM_EXECUTABLE")
        args = {"executable_path": executable} if executable else {}
        cls.browser = driver.chromium.launch(**args)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        context = self.browser.new_context(viewport={"width": 1440, "height": 1000})
        self.addCleanup(context.close)
        self.page = context.new_page()
        # Save the source tests' actual browser activity for CI diagnosis.
        if report_dir := os.environ.get("FURCAST_BROWSER_REPORT_DIR"):
            report = Path(report_dir)
            report.mkdir(parents=True, exist_ok=True)
            context.tracing.start(screenshots=True, snapshots=True, sources=True)
            def save_evidence():
                try:
                    self.page.screenshot(path=str(report / f"{self._testMethodName}.png"), full_page=True)
                finally:
                    context.tracing.stop(path=str(report / f"{self._testMethodName}.zip"))
            self.addCleanup(save_evidence)

    def open_page(self, path):
        self.page.goto(urljoin(BASE_URL, path), wait_until="domcontentloaded")

    def test_animal_deep_link_loads_details_and_can_close(self):
        self.open_page("/?animal=4810")
        expect(self.page.get_by_role("heading", name="Today's Priorities")).to_be_visible()
        expect(self.page.get_by_role("heading", name="Luna", exact=True)).to_be_visible()
        self.page.get_by_role("button", name="Close panel").click()
        expect(self.page.get_by_role("heading", name="Luna", exact=True)).to_have_count(0)

    def test_monitoring_link_selects_dashboard_review_filter(self):
        self.open_page("/monitoring")
        expect(self.page.get_by_role("heading", name="Model Monitoring")).to_be_visible()
        self.page.get_by_role("link", name=re.compile(r"Need manual review: .*Show on dashboard")).click()
        expect(self.page.get_by_text("Needs review (outside model range or model error)")).to_be_visible()
        self.page.get_by_role("button", name="Clear status filter").click()
        expect(self.page.get_by_text("Needs review (outside model range or model error)")).to_have_count(0)

    def test_new_intake_upload_displays_photo_score_and_breed_results(self):
        self.open_page("/")
        self.page.get_by_role("link", name="New Intake", exact=True).click()
        expect(self.page.get_by_role("heading", name="New Friend Profile")).to_be_visible()

        rate_button = self.page.get_by_role("button", name="Rate photos & estimate breed")
        expect(rate_button).to_be_disabled()
        fixture = Path(__file__).resolve().parents[2] / "public" / "animals" / "4810.jpg"
        with self.page.expect_file_chooser() as upload:
            self.page.get_by_role("button", name="Add photo", exact=True).click()
        upload.value.set_files(fixture)

        photo_card = self.page.get_by_role("button").filter(
            has=self.page.get_by_role("img", name=fixture.name, exact=True)
        )
        expect(photo_card.get_by_text("Not rated", exact=True)).to_be_visible()
        rate_button.click()
        expect(self.page.get_by_role("button", name=re.compile(r"Analyzing photos"))).to_be_disabled()
        expect(photo_card.get_by_text(re.compile(r"^\d+ / 100$"))).to_be_visible()

        breed_results = self.page.get_by_role("heading", name="Breed model", exact=True)
        expect(breed_results).to_be_visible()
        expect(self.page.get_by_role("listitem").filter(has_text=re.compile(r"^1\. .+\d+%$"))).to_be_visible()

    def test_failed_dashboard_requests_show_retry_and_a_clean_visit_recovers(self):
        self.open_page("/?mockError=1")
        message = self.page.get_by_role("alert").filter(has_text="Could not load the summary")
        expect(message).to_be_visible()
        message.get_by_role("button", name="Retry").click()
        expect(message).to_be_visible()
        self.open_page("/?animal=4810")
        expect(self.page.get_by_role("heading", name="Luna", exact=True)).to_be_visible()
        expect(message).to_have_count(0)
