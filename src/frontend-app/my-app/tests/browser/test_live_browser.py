"""Exercise the local React, nginx, BFF and Gateway stack through the staff UI."""

import math
import os
from pathlib import Path
import re
import unittest
from urllib.parse import quote, urlsplit

from playwright.sync_api import expect, sync_playwright

from identity import EMAIL, PASSWORD, firebase_response


class LiveBrowserTest(unittest.TestCase):
    def test_staff_intake_displays_predictions_from_local_api(self):
        base = os.getenv("FURCAST_FRONTEND_URL", "http://127.0.0.1:3000").rstrip("/")
        self.assertIn(urlsplit(base).hostname, {"127.0.0.1", "localhost", "::1"})
        real = os.getenv("FURCAST_E2E_REAL_MODELS") == "1"
        timeout = 150_000 if real else 20_000
        name = "MS4 Test Pug"
        photo = Path(__file__).resolve().parents[2] / "public" / "animals" / "4810.jpg"

        with sync_playwright() as driver:
            browser = driver.chromium.launch()
            context = browser.new_context(service_workers="block", viewport={"width": 1440, "height": 1000})
            self.assertEqual(context.request.get(f"{base}/api/v1/animals").status, 401)
            if real:
                email = os.environ["FURCAST_E2E_EMAIL"]
                password = os.environ["FURCAST_E2E_PASSWORD"]
            else:
                email, password = EMAIL, PASSWORD
                context.route("https://identitytoolkit.googleapis.com/**", firebase_response)
                context.route("https://securetoken.googleapis.com/**", firebase_response)
            page = context.new_page()
            page.set_default_timeout(timeout)

            page.goto(base, wait_until="domcontentloaded")
            page.get_by_label("Email", exact=True).fill(email)
            page.get_by_label("Password", exact=True).fill(password)
            page.get_by_role("button", name="Sign in", exact=True).click()
            expect(page.get_by_role("heading", name="Today's Priorities")).to_be_visible(timeout=timeout)
            page.get_by_role("link", name="New Intake", exact=True).click()

            with page.expect_file_chooser() as chooser:
                page.get_by_role("button", name="Add photo", exact=True).click()
            chooser.value.set_files(photo)
            expect(page.get_by_text(re.compile(r"^\d+ / 100$")).first).to_be_visible(timeout=timeout)
            expect(page.get_by_role("heading", name="Breed", exact=True)).to_be_visible(timeout=timeout)

            attributes = page.locator("#intake-step-2")
            expect(attributes.get_by_role("listitem").filter(has_text=re.compile(r"^1\. .+\d+%$"))).to_be_visible()
            attributes.get_by_role("button", name="Edit", exact=True).click()
            attributes.get_by_role("combobox", name=re.compile(r"^Species\b")).select_option("Dog")
            attributes.get_by_label("Age", exact=True).fill("2")
            attributes.get_by_role("button", name="Looks good", exact=True).click()
            details = page.locator("#intake-step-3")
            details.get_by_role("button", name="Edit", exact=True).click()
            details.get_by_label("Name", exact=True).fill(name)
            details.get_by_role("combobox", name=re.compile(r"^Sex at intake\b")).select_option("Female")
            details.get_by_role("button", name="Save & draft description (template)").click()
            page.locator("#intake-step-4").get_by_role("button", name="Looks good", exact=True).click()

            def publishes_intake(response):
                url = urlsplit(response.url)
                return (url.netloc == urlsplit(base).netloc and url.path.startswith("/api/v1/intakes/")
                        and url.path.endswith("/publish") and response.request.method == "POST")

            with page.expect_response(publishes_intake, timeout=timeout) as published:
                page.get_by_role("button", name="Publish", exact=True).click()
            response = published.value
            self.assertEqual(response.status, 201, response.text())
            animal = response.json()
            self.assertEqual(animal["name"], name)
            self.assertEqual(animal["predictions"]["photoScore"]["status"], "ok")
            self.assertEqual(animal["predictions"]["breed"]["status"], "ok")
            expect(page.get_by_role("heading", name=f"{name} has been published")).to_be_visible()

            animal_id = quote(animal["id"], safe="")
            path = f"/api/v1/animals/{animal_id}"
            with page.expect_response(lambda res: res.url == f"{base}{path}" and res.request.method == "GET") as detail:
                page.goto(f"{base}/?animal={animal_id}", wait_until="domcontentloaded")
            self.assertEqual(detail.value.status, 200, detail.value.text())
            saved = detail.value.json()
            self.assertEqual(saved["name"], name)
            self.assertEqual(context.request.get(f"{base}{saved['photoUrl']}").body(), photo.read_bytes())
            adoption = saved["predictions"]["adoption30d"]
            stay = saved["predictions"]["remainingStay"]
            for result in (adoption, stay):
                self.assertEqual(result["status"], "ok")
                self.assertEqual(result["sourceInfo"]["source"], "model")
            probability = adoption["pAdoptNext30"]
            self.assertTrue(0 <= probability <= 1)
            if not real:
                self.assertAlmostEqual(probability, .6)
                self.assertEqual(stay["estimatedDays"], 14)
            if 0 < probability < .005:
                probability_label = "<1%"
            elif .995 < probability < 1:
                probability_label = ">99%"
            else:
                probability_label = f"{math.floor(probability * 100 + .5)}%"
            lower_bound = stay["exceedsPredictionWindow"]
            days = stay["lowerBoundDays"] if lower_bound else stay["estimatedDays"]
            self.assertIsInstance(days, int)
            unit = "day" if days == 1 else "days"
            stay_label = f"{'At least ' if lower_bound else ''}{days} {unit}"

            heading = page.get_by_role("heading", name=name, exact=True)
            panel = page.locator("aside").filter(has=heading)
            expect(heading).to_be_visible()
            expect(panel.get_by_text(probability_label, exact=True)).to_be_visible()
            expect(panel.get_by_text(stay_label, exact=True)).to_be_visible()
            screenshot = os.getenv("FURCAST_E2E_SCREENSHOT")
            if screenshot:
                Path(screenshot).parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=screenshot, full_page=True)
            context.close()
            browser.close()
