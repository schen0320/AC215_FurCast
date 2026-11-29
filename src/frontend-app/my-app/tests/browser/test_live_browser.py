"""Check the real local BFF response against the values shown in the React UI."""

import math
import os
from pathlib import Path
import unittest
from urllib.parse import quote, urlsplit

from playwright.sync_api import expect, sync_playwright


class LiveBrowserTest(unittest.TestCase):
    def test_dashboard_displays_model_predictions_from_local_api(self):
        base = os.environ.get("FURCAST_FRONTEND_URL", "http://127.0.0.1:3000").rstrip("/")
        animal_id = quote(os.environ.get("FURCAST_E2E_ANIMAL_ID", "4810"), safe="")
        path = f"/api/v1/animals/{animal_id}"
        loopback = {"localhost", "127.0.0.1", "::1"}
        self.assertIn(urlsplit(base).hostname, loopback)

        with sync_playwright() as driver:
            chromium = os.environ.get("FURCAST_CHROMIUM_EXECUTABLE")
            options = {"executable_path": chromium} if chromium else {}
            browser = driver.chromium.launch(**options)
            context = browser.new_context(service_workers="block", viewport={"width": 1440, "height": 1000})
            page = context.new_page()

            def local_animal_response(response):
                url = urlsplit(response.url)
                return url.hostname in loopback and url.path == path and response.request.method == "GET"

            with page.expect_response(local_animal_response) as request:
                page.goto(f"{base}/?animal={animal_id}", wait_until="domcontentloaded")
            response = request.value
            self.assertEqual(response.status, 200, response.text())
            animal = response.json()
            prediction = animal["predictions"]
            adoption, stay = prediction["adoption30d"], prediction["remainingStay"]
            for output in (adoption, stay):
                self.assertEqual(output["status"], "ok")
                self.assertEqual(output["sourceInfo"]["source"], "model")

            probability = adoption["pAdoptNext30"]
            self.assertTrue(0 <= probability <= 1)
            if 0 < probability < 0.005:
                probability_label = "<1%"
            elif 0.995 < probability < 1:
                probability_label = ">99%"
            else:
                probability_label = f"{math.floor(probability * 100 + 0.5)}%"
            lower_bound = stay["exceedsPredictionWindow"]
            days = stay["lowerBoundDays"] if lower_bound else stay["estimatedDays"]
            self.assertIsInstance(days, int)
            unit = "day" if days == 1 else "days"
            stay_label = f"{'≥' if lower_bound else '≈'} {days} {unit}"

            heading = page.get_by_role("heading", name=animal["name"], exact=True)
            panel = page.locator("aside").filter(has=heading)
            expect(heading).to_be_visible()
            expect(panel.get_by_text("Adoption in the next 30 days", exact=True)).to_be_visible()
            expect(panel.get_by_text(probability_label, exact=True)).to_be_visible()
            expect(panel.get_by_text("Estimated stay", exact=True)).to_be_visible()
            expect(panel.get_by_text(stay_label, exact=True)).to_be_visible()

            screenshot = os.environ.get("FURCAST_E2E_SCREENSHOT")
            if screenshot:
                Path(screenshot).parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=screenshot, full_page=True)
            browser.close()
