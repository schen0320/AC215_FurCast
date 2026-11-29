"""Browser smoke tests for the React app in its MSW fixture mode."""

import os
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

    def test_failed_dashboard_requests_show_retry_and_a_clean_visit_recovers(self):
        self.open_page("/?mockError=1")
        message = self.page.get_by_role("alert").filter(has_text="Could not load the summary")
        expect(message).to_be_visible()
        message.get_by_role("button", name="Retry").click()
        expect(message).to_be_visible()
        self.open_page("/?animal=4810")
        expect(self.page.get_by_role("heading", name="Luna", exact=True)).to_be_visible()
        expect(message).to_have_count(0)
