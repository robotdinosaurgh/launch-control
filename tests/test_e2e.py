r"""Gate A browser acceptance tests (GA-11b): the real launcher, the real UI and the installed Microsoft
Edge, through Playwright. Each class gets its own launcher and data folder. Synthetic data only.

Run alone: .venv\Scripts\python.exe -m unittest discover -s tests -p test_e2e.py -v
(LC_E2E_HEADED=1 shows the browser; LC_E2E=0 skips these tests.)"""

import datetime
import json
import pathlib
import re
import shutil
import sqlite3
import time

from e2e_support import E2ECase, expect, fx
from fixtures.github_export import closed, issue, milestone, pages, pull


def current_month():
    return datetime.date.today().strftime("%Y-%m")


def previous_month():
    first = datetime.date.today().replace(day=1)
    return (first - datetime.timedelta(days=1)).strftime("%Y-%m")


def import_fixture(case):
    """Seed the synthetic Phase I project through the API (for tests whose subject is not the import)."""
    archive = case.b64(fx.build_archive())
    pv = case.api("v1/imports/preview", "POST", {"archive": archive})
    r = case.api("v1/imports/commit", "POST", {"archive": archive, "digest": pv["digest"]})
    case.page.reload()
    case.select_project("Example Game")
    return r["id"]


def task_by_ref(case, p, ref):
    return next(t for t in case.items(f"v1/projects/{p}/tasks") if t["external_id"] == ref)


def section(case, heading):
    """Titles of the task cards under an Overview heading, up to the next heading."""
    return case.page.evaluate(
        """h => { const out = []; let on = false;
          for (const n of document.getElementById('view').children) {
            if (n.tagName === 'H2') on = n.textContent === h;
            else if (on && n.tagName === 'ARTICLE') out.push(n.querySelector('h3').textContent.trim()); }
          return out }""",
        heading,
    )


def card(case, ref):
    return case.page.locator("#view article").filter(has=case.page.get_by_role("heading", name=re.compile(rf"^{ref} ")))


class ProjectsAndImport(E2ECase):
    """LC-04 projects, LC-07 import."""

    def test_blank_project_task_and_two_projects_stay_separate(self):
        self.new_project("Alpha")
        self.nav("Tasks")
        self.click("New task")
        self.field("title").fill("Write the design brief")
        self.form().get_by_role("button", name="Save").click()
        expect(self.form()).to_be_hidden()
        expect(self.page.get_by_role("heading", name="Write the design brief")).to_be_visible()
        self.new_project("Beta")
        expect(self.page.get_by_text("Showing 0 of 0 tasks")).to_be_visible()
        self.select_project("Alpha")
        expect(self.page.get_by_text("Showing 1 of 1 tasks")).to_be_visible()

    def test_a_project_from_the_template(self):
        """LC-19a: the New project form offers the shipped template, and says what it holds."""
        self.click("New project")
        expect(self.form()).to_contain_text("Indie game, from prototype to release:")
        expect(self.field("template")).to_have_value("")  # blank, unless chosen
        self.field("name").fill("Sample game")
        self.field("template").select_option(label="Template: Indie game, from prototype to release")
        self.form().get_by_role("button", name="Save").click()
        expect(self.form()).to_be_hidden()
        expect(self.page.locator("#projects option:checked")).to_have_text("Sample game")
        self.nav("Tasks")
        expect(self.page.get_by_text("Showing 28 of 28 tasks")).to_be_visible()
        expect(self.page.get_by_role("heading", name="Write a one-page pitch")).to_be_visible()
        self.nav("Release")
        expect(self.page.locator("#view")).to_contain_text("Release candidate")
        self.nav("Resources")
        expect(self.page.locator("#view")).to_contain_text("How to use this template")

    def test_a_slow_response_from_an_earlier_switch_is_not_shown(self):
        """D-031 (independent review L5): switching projects twice quickly must not end with the first
        project's data under the second project's name, whichever response arrives last."""
        self.new_project("Slow project")
        self.nav("Tasks")
        self.click("New task")
        self.field("title").fill("Only in the slow project")
        self.form().get_by_role("button", name="Save").click()
        expect(self.form()).to_be_hidden()
        self.new_project("Fast project")
        slow = next(p["id"] for p in self.items("v1/projects") if p["name"] == "Slow project")
        # Hold the slow project's task responses for 1.5 s in the page.
        self.page.evaluate(
            """id => { window.held = 0; const f = window.fetch;
               window.fetch = (u, o) => String(u).includes('/projects/' + id + '/tasks')
               ? (window.held++, new Promise(r => setTimeout(r, 1500)).then(() => f(u, o))) : f(u, o) }""",
            slow,
        )
        self.page.locator("#projects").select_option(label="Slow project")
        self.wait_until(
            lambda: self.page.evaluate("window.held") > 0, "not requested"
        )  # the slow project's load is in flight
        self.select_project("Fast project")
        expect(self.page.get_by_text("Showing 0 of 0 tasks")).to_be_visible()
        self.page.wait_for_timeout(2500)  # the held response has arrived by now
        expect(self.page.locator("#projects option:checked")).to_have_text("Fast project")
        expect(self.page.get_by_text("Showing 0 of 0 tasks")).to_be_visible()
        expect(self.page.get_by_text("Only in the slow project")).to_have_count(0)
        self.assertGreater(self.page.evaluate("window.held"), 0)  # the race really happened

    def test_import_preview_duplicate_clone_and_isolation(self):
        path = self.archive_file()
        self.import_archive(path)
        expect(self.ask().locator("h2")).to_have_text("Import this archive?")
        expect(self.ask()).to_contain_text("67 tasks, 9 gates, 19 months, 5 recurring tasks and 8 guides")
        self.ask().get_by_role("button", name="Import").click()
        expect(self.page.locator("#projects option:checked")).to_have_text("Example Game")
        self.nav("Tasks")
        expect(self.page.get_by_text("Showing 67 of 67 tasks")).to_be_visible()
        first = self.page.locator("#projects").input_value()
        count = len(self.project_ids())

        # The same archive again: Cancel opens the existing project and imports nothing.
        self.import_archive(path)
        expect(self.ask().locator("h2")).to_have_text("Already imported")
        expect(self.ask().get_by_role("button", name="Cancel")).to_be_focused()
        self.ask().get_by_role("button", name="Cancel").click()
        expect(self.page.locator("#projects")).to_have_value(first)
        self.assertEqual(len(self.project_ids()), count)

        # A deliberate copy has the same external ids and stays separate.
        self.import_archive(path)
        self.ask().get_by_role("button", name="Import a copy").click()
        expect(self.ask().locator("h2")).to_have_text("Import this archive?")
        self.ask().get_by_role("button", name="Import").click()
        expect(self.page.locator("#projects")).not_to_have_value(first)
        clone = self.page.locator("#projects").input_value()
        self.assertEqual(len(self.project_ids()), count + 1)
        self.nav("Tasks")
        card(self, "T001").get_by_role("button", name="Edit").click()
        self.field("title").fill("Renamed in the copy")
        self.form().get_by_role("button", name="Save").click()
        expect(self.page.get_by_role("heading", name="T001 Renamed in the copy")).to_be_visible()
        self.assertEqual(task_by_ref(self, clone, "T001")["title"], "Renamed in the copy")
        self.assertEqual(task_by_ref(self, first, "T001")["title"], "Example task 1")

    def test_malformed_archive_is_refused_and_changes_nothing(self):
        before = self.project_ids()
        path = self.archive_file(fx.build_archive(project_json_text='{"schema_version": "1.0", "project": '))
        with self.page.expect_file_chooser() as chooser:
            self.click("Import Phase I ZIP")
        chooser.value.set_files(str(path))
        expect(self.notice()).to_contain_text("ref ")
        expect(self.ask()).to_be_hidden()
        self.assertEqual(self.project_ids(), before)

    def test_archived_project_can_be_exported_and_unarchived(self):
        self.new_project("Gamma")
        p = self.page.locator("#projects").input_value()
        self.api(f"v1/projects/{p}/tasks", "POST", {"title": "Kept task"})
        self.nav("Overview")
        self.click("Archive project")
        expect(self.ask().get_by_role("button", name="Cancel")).to_be_focused()
        self.ask().get_by_role("button", name="Archive").click()
        expect(self.notice()).to_contain_text("Archived “Gamma”")
        expect(self.page.locator("#projects option", has_text="Gamma")).to_have_count(0)

        self.nav("Archived projects")
        item = self.page.locator("#view article").filter(has_text="Gamma")
        path = self.export("Readable JSON (cannot be imported)", button="Export: Gamma")
        self.assertRegex(path.name, r"^launch-control-gamma-\d{8}\.json$")
        exported = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(exported["format"], "launch-control-project-export")
        self.assertIsNotNone(exported["project"]["archived_at"])
        self.assertEqual([t["title"] for t in exported["tables"]["tasks"]], ["Kept task"])

        item.get_by_role("button", name="Unarchive").click()
        expect(self.page.locator("#projects option:checked")).to_have_text("Gamma")
        expect(self.page.locator("#view h1")).to_have_text("Overview")


class ProjectSettings(E2ECase):
    """GB-4 (D-033 point 4): the Settings page, hidden pages, and archived projects in the restore preview."""

    def save(self):
        self.form().get_by_role("button", name="Save").click()

    def test_settings_are_edited_validated_and_kept(self):
        self.new_project("Configured")
        self.nav("Settings")
        page = self.page.locator("#view article")
        expect(page).to_contain_text("USD")
        self.click("Edit project")
        for name, value in {
            "stage": "Prototype",
            "platforms": "Windows\n\n Steam Deck ",
            "team_size": "2",
            "currency": "eur",
            "release_start_month": "2031-06",
            "release_end_month": "2031-04",
        }.items():
            self.field(name).fill(value)
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("ends before it starts")
        expect(self.field("release_end_month")).to_be_focused()
        expect(self.field("stage")).to_have_value("Prototype")
        self.field("release_end_month").fill("2031-08")
        self.save()
        expect(self.form()).to_be_hidden()
        for text in ("Prototype", "Windows, Steam Deck", "EUR", "2031-06 to 2031-08"):
            expect(page).to_contain_text(text)
        self.page.reload()
        expect(page).to_contain_text("Windows, Steam Deck")

    def test_hidden_pages_leave_the_menu_of_that_project_only(self):
        self.new_project("All pages")
        self.new_project("Fewer pages")
        menu = self.page.locator("#nav")
        self.nav("Roadmap")
        self.nav("Settings")
        self.click("Edit project")
        self.form().get_by_role("checkbox", name="Roadmap").check()
        self.save()
        expect(self.form()).to_be_hidden()
        expect(menu.get_by_role("button", name="Roadmap")).to_have_count(0)
        expect(self.page.locator("#view article")).to_contain_text("Hidden pagesRoadmap")
        self.select_project("All pages")
        self.nav("Roadmap")
        # The remembered page does not exist in the other project: its Overview is shown, and marked in the menu.
        self.select_project("Fewer pages")
        expect(self.page.locator("#view h1")).to_have_text("Overview")
        expect(menu.locator("[aria-current=page]")).to_have_text("Overview")
        self.nav("Settings")
        self.click("Edit project")
        self.form().get_by_role("checkbox", name="Roadmap").uncheck()
        self.save()
        expect(menu.get_by_role("button", name="Roadmap")).to_be_visible()

    def test_restore_preview_marks_archived_projects(self):
        self.new_project("Put away")
        self.nav("Overview")
        self.click("Archive project")
        self.ask().get_by_role("button", name="Archive").click()
        expect(self.notice()).to_contain_text("Archived “Put away”")
        self.click("Create backup")
        expect(self.notice()).to_contain_text("Backup saved")
        self.check_newest_backup()
        expect(self.ask()).to_contain_text("(1 archived)")
        expect(self.ask()).to_contain_text("Put away [archived]")
        self.ask().get_by_role("button", name="Cancel").click()
        expect(self.ask()).to_be_hidden()


class CalendarCase(E2ECase):
    """Helpers for the Calendar page, with a new project for each test."""

    def this_month(self):
        return current_month()

    def setUp(self):
        super().setUp()
        self.month = self.this_month()
        self.nav("Overview")  # the data is added in the background; opening the Calendar then loads it
        self.new_project(self._testMethodName)
        self.p = self.page.locator("#projects").input_value()
        self.url = f"v1/projects/{self.p}"
        self.calendar = self.page.locator("#calendar")

    def entry(self, text):
        return self.calendar.get_by_role("button").filter(has_text=text)

    def day(self, n):
        return self.calendar.locator(f"[data-date='{self.month}-{n:02}']")

    def drag(self, text, to):
        self.entry(text).hover()
        self.page.mouse.down()
        box = self.day(to).bounding_box()
        self.page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=12)
        self.page.mouse.up()
        expect(self.ask().locator("h2")).to_have_text("Change the date?")


class CalendarClockChange(CalendarCase):
    """Its own browser session, because the test clock applies to all of it."""

    def this_month(self):
        self.page.clock.install(time=datetime.datetime(2031, 10, 15, 12, tzinfo=datetime.timezone.utc))
        self.page.reload()
        return "2031-10"

    def test_dragging_to_another_day_keeps_the_clock_time_where_the_event_is(self):
        """Berlin's clocks go back on 2031-10-26, whatever this browser's own zone does: 15:00 there stays 15:00."""
        times = {"start_local": "2031-10-22T15:00", "end_local": "2031-10-22T16:00", "timezone": "Europe/Berlin"}
        i = self.api(f"{self.url}/events", "POST", {"title": "Call", **times})["id"]
        self.nav("Calendar")
        self.page.set_viewport_size({"width": 1280, "height": 1300})  # the whole month is in view
        self.drag("Call", 29)
        expect(self.ask()).to_contain_text("to 2031-10-29 15:00 Europe/Berlin")
        self.ask().get_by_role("button", name="Change date").click()
        get = lambda: self.api(f"{self.url}/events/{i}")  # noqa: E731
        self.wait_until(lambda: get()["revision"] == 2, "not saved")
        self.assertEqual((get()["start_local"], get()["end_local"]), ("2031-10-29T15:00", "2031-10-29T16:00"))
        self.assertEqual((times["start_local"][-5:], get()["start_utc"]), ("15:00", "2031-10-29T14:00:00Z"))


class CalendarPage(CalendarCase):
    """LC-08a (D-039): dates on the calendar, by mouse and by keyboard. Dates are in the current month."""

    def test_dragging_asks_first_and_moves_only_that_task(self):
        a = self.api(f"{self.url}/tasks", "POST", {"title": "Trailer", "due_date": f"{self.month}-10"})["id"]
        b = {"title": "Upload", "due_date": f"{self.month}-11", "dependencies": [a]}
        self.api(f"{self.url}/tasks", "POST", b)
        due = lambda: {t["title"]: t["due_date"][-2:] for t in self.items(f"{self.url}/tasks")}  # noqa: E731
        self.nav("Calendar")
        self.drag("Trailer", 17)
        expect(self.ask()).to_contain_text(f"from {self.month}-10 to {self.month}-17")
        self.ask().get_by_role("button", name="Cancel").click()
        expect(self.ask()).to_be_hidden()
        self.assertEqual(due(), {"Trailer": "10", "Upload": "11"})
        self.drag("Trailer", 17)  # it went back, so it can be dragged from its old day again
        expect(self.ask()).to_contain_text(f"from {self.month}-10 to {self.month}-17")
        self.ask().get_by_role("button", name="Change date").click()
        expect(self.ask()).to_be_hidden()
        self.wait_until(lambda: due()["Trailer"] == "17", "not saved")
        self.assertEqual(due(), {"Trailer": "17", "Upload": "11"})

    def test_a_refused_drag_goes_back_and_says_why(self):
        t = self.api(f"{self.url}/tasks", "POST", {"title": "Trailer", "due_date": f"{self.month}-10"})["id"]
        self.nav("Calendar")
        expect(self.entry("Trailer")).to_be_visible()
        self.api(f"{self.url}/tasks/{t}", "PATCH", {"revision": 1, "title": "Changed in another tab"})
        self.drag("Trailer", 17)
        self.ask().get_by_role("button", name="Change date").click()
        expect(self.notice()).to_contain_text("changed elsewhere")
        self.assertEqual(self.api(f"{self.url}/tasks/{t}")["due_date"], f"{self.month}-10")

    def test_multi_day_event_keeps_its_length_and_timed_event_its_clock_time(self):
        expo = {"title": "Expo", "start_date": f"{self.month}-08", "end_date": f"{self.month}-09"}
        e = self.api(f"{self.url}/events", "POST", expo)["id"]
        call = {"title": "Call", "timezone": "Asia/Tokyo"}
        call |= {"start_local": f"{self.month}-11T21:30", "end_local": f"{self.month}-11T22:30"}
        c = self.api(f"{self.url}/events", "POST", call)["id"]
        self.nav("Calendar")
        self.drag("Expo", 15)
        self.ask().get_by_role("button", name="Change date").click()
        get = lambda i: self.api(f"{self.url}/events/{i}")  # noqa: E731
        self.wait_until(lambda: get(e)["revision"] == 2, "not saved")
        days = (
            datetime.date.fromisoformat(get(e)["end_date"]) - datetime.date.fromisoformat(get(e)["start_date"])
        ).days
        self.assertEqual(days, 1)
        self.drag("Call", 18)
        expect(self.ask()).to_contain_text("Asia/Tokyo")
        self.ask().get_by_role("button", name="Change date").click()
        self.wait_until(lambda: get(c)["revision"] == 2, "not saved")
        hours = (
            lambda x: (  # noqa: E731
                datetime.datetime.fromisoformat(x["end_local"]) - datetime.datetime.fromisoformat(x["start_local"])
            ).seconds
            / 3600
        )
        self.assertEqual(hours(get(c)), 1)
        self.assertEqual(get(c)["timezone"], "Asia/Tokyo")

    def test_keyboard_route_and_month_only_work(self):
        """Everything a drag does can be done with the keyboard, and a month is never shown as a day."""
        self.api(f"{self.url}/tasks", "POST", {"title": "Someday soon", "planning_month": self.month})
        self.api(f"{self.url}/milestones", "POST", {"title": "Slice", "target_month": self.month})
        self.nav("Calendar")
        months = self.page.locator("#monthonly")
        expect(months.get_by_role("button")).to_have_count(2)
        expect(self.calendar.get_by_text("Someday soon")).to_have_count(0)
        months.get_by_role("button", name="Task: Someday soon").focus()
        self.page.keyboard.press("Enter")
        self.field("due_date").fill(f"{self.month}-20")
        self.page.keyboard.press("Enter")
        expect(self.form()).to_be_hidden()
        expect(self.entry("Someday soon")).to_be_visible()
        expect(months.get_by_role("button")).to_have_count(1)
        self.entry("Someday soon").focus()
        self.page.keyboard.press("Enter")
        expect(self.form().locator("h2")).to_have_text("Edit task")
        self.page.keyboard.press("Escape")
        expect(self.entry("Someday soon")).to_be_focused()
        months.get_by_role("button", name="Milestone: Slice").click()
        self.field("target_date").fill(f"{self.month}-21")
        self.form().get_by_role("button", name="Save").click()
        expect(self.entry("Milestone: Slice")).to_be_visible()

    def test_event_form_asks_which_hour_when_the_clocks_go_back(self):
        self.nav("Calendar")
        self.click("New event")
        self.field("title").fill("Night build")
        self.field("end_local").fill("04:00")
        self.form().get_by_role("button", name="Save").click()
        expect(self.page.locator("#formerror")).to_contain_text("Enter when the event starts")
        self.field("start_date").fill("2031-10-26")
        self.form().get_by_role("button", name="Save").click()
        expect(self.page.locator("#formerror")).to_contain_text("Enter a start time too")
        self.field("start_local").fill("02:30")
        self.field("timezone").select_option("Europe/Berlin")
        self.form().get_by_role("button", name="Save").click()
        expect(self.ask().locator("h2")).to_have_text("Which start time?")
        self.page.keyboard.press("Escape")
        expect(self.form()).to_be_visible()
        self.assertEqual(self.items(f"{self.url}/events"), [])
        self.form().get_by_role("button", name="Save").click()
        self.ask().locator("select").select_option("1")
        self.ask().get_by_role("button", name="Use this time").click()
        expect(self.form()).to_be_hidden()
        saved = self.items(f"{self.url}/events")[0]
        self.assertEqual((saved["start_utc"], saved["end_utc"]), ("2031-10-26T01:30:00Z", "2031-10-26T03:00:00Z"))

    def test_views_and_archiving_an_event(self):
        self.api(f"{self.url}/events", "POST", {"title": "Expo", "kind": "Festival", "start_date": f"{self.month}-15"})
        self.nav("Calendar")
        expect(self.entry("Festival: Expo")).to_be_visible()
        for view in ("Week", "Agenda"):
            self.calendar.get_by_text(view, exact=True).click()
        expect(self.calendar.get_by_text("Festival: Expo")).to_be_visible()
        self.calendar.get_by_text("Festival: Expo").click()
        self.click("Archive event")
        expect(self.ask().get_by_role("button", name="Cancel")).to_be_focused()
        self.ask().get_by_role("button", name="Cancel").click()
        expect(self.form()).to_be_visible()
        self.click("Archive event")
        self.ask().get_by_role("button", name="Archive event").click()
        expect(self.form()).to_be_hidden()
        expect(self.calendar.get_by_text("Festival: Expo")).to_have_count(0)


class MarketingDates(CalendarCase):
    """LC-12b (D-053): campaigns and posts on the calendar and the Overview. Dates are in the current month."""

    def content(self, title="Boss trailer", **body):
        return self.api(f"{self.url}/content", "POST", {"title": title, **body})["id"]

    def post(self, content, platform, **body):
        return self.api(f"{self.url}/posts", "POST", {"content_id": content, "platform": platform, **body})["id"]

    def confirm(self):
        self.ask().get_by_role("button", name="Change date").click()

    def test_dragging_a_campaign_moves_both_days_and_no_post(self):
        body = {"title": "Demo", "start_date": f"{self.month}-08", "end_date": f"{self.month}-09", "status": "active"}
        a = self.api(f"{self.url}/campaigns", "POST", body)["id"]
        last = {"title": "Teaser", "end_date": f"{self.month}-11"}
        b = self.api(f"{self.url}/campaigns", "POST", last)["id"]
        i = self.post(self.content(campaign_id=a), "YouTube", scheduled_date=f"{self.month}-08")
        get = lambda x: self.api(f"{self.url}/campaigns/{x}")  # noqa: E731
        self.nav("Calendar")
        self.drag("Campaign: Demo (active)", 15)
        expect(self.ask()).to_contain_text("Its posts keep their dates.")
        self.ask().get_by_role("button", name="Cancel").click()
        expect(self.ask()).to_be_hidden()
        self.assertEqual(get(a)["revision"], 1)
        self.drag("Campaign: Demo (active)", 15)
        self.confirm()
        self.wait_until(lambda: get(a)["revision"] == 2, "not saved")
        first, end = (datetime.date.fromisoformat(get(a)[k]) for k in ("start_date", "end_date"))
        self.assertEqual((end - first).days, 1)
        self.assertNotEqual(first.isoformat(), body["start_date"])
        self.assertEqual(self.api(f"{self.url}/posts/{i}")["scheduled_date"], f"{self.month}-08")
        self.drag("Campaign ends: Teaser", 18)
        self.confirm()
        self.wait_until(lambda: get(b)["revision"] == 2, "not saved")
        self.assertEqual((get(b)["start_date"], get(b)["end_date"]), (None, f"{self.month}-18"))

    def test_the_agenda_shows_a_campaign_once_with_its_days(self):
        """Also one that started before the month and goes on after it."""
        days = {"start_date": "2020-01-01", "end_date": "2150-01-01"}
        self.api(f"{self.url}/campaigns", "POST", {"title": "Always on", **days})
        days = {"start_date": f"{self.month}-05", "end_date": f"{self.month}-25"}
        self.api(f"{self.url}/campaigns", "POST", {"title": "Demo", **days})
        self.nav("Calendar")
        expect(self.entry("Campaign: Demo").first).to_be_visible()
        self.calendar.get_by_text("Agenda", exact=True).click()
        expect(self.entry("Campaign: Demo")).to_have_count(1)
        expect(self.entry("Campaign: Demo")).to_contain_text(f"{self.month}-05 to {self.month}-25")
        expect(self.entry("Always on")).to_have_count(1)
        self.entry("Always on").click()
        expect(self.field("start_date")).to_have_value("2020-01-01")

    def test_a_post_is_moved_then_published_from_the_calendar(self):
        when = {"scheduled_local": f"{self.month}-11T21:30", "timezone": "Asia/Tokyo"}
        i = self.post(self.content(), "YouTube", **when)
        get = lambda: self.api(f"{self.url}/posts/{i}")  # noqa: E731
        self.nav("Calendar")
        self.drag("YouTube post: Boss trailer", 18)
        expect(self.ask()).to_contain_text("Asia/Tokyo")
        self.confirm()
        self.wait_until(lambda: get()["revision"] == 2, "not saved")
        self.assertEqual((get()["scheduled_local"][10:], get()["timezone"]), ("T21:30", "Asia/Tokyo"))
        self.assertNotEqual(get()["scheduled_local"], when["scheduled_local"])
        self.entry("YouTube post: Boss trailer").focus()
        self.page.keyboard.press("Enter")
        expect(self.form().locator("h2")).to_have_text("Edit post: Boss trailer")
        today = datetime.date.today().isoformat()
        self.field("published_date").fill(today)
        self.form().get_by_role("button", name="Save").click()
        expect(self.form()).to_be_hidden()
        published = self.entry("YouTube post published: Boss trailer")
        expect(published).to_be_visible()
        expect(self.entry("YouTube post: Boss trailer")).to_have_count(0)
        # A publication is a record: it can be opened, but not dragged.
        published.hover()
        self.page.mouse.down()
        box = self.day(17 if today[-2:] != "17" else 10).bounding_box()
        self.page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=12)
        self.page.mouse.up()
        self.page.wait_for_timeout(300)
        expect(self.ask()).to_be_hidden()
        self.assertEqual(get()["published_date"], today)

    def test_the_overview_shows_what_comes_next(self):
        view = self.page.locator("#view")
        heading = view.get_by_role("heading", name="Marketing", exact=True)
        self.nav("Overview")
        expect(view.get_by_role("heading", name="Next milestone")).to_be_visible()
        expect(heading).to_have_count(0)
        a = self.api(f"{self.url}/campaigns", "POST", {"title": "Demo", "start_date": "2150-06-01"})["id"]
        self.api(f"{self.url}/campaigns", "POST", {"title": "Over", "status": "finished"})
        i = self.content(campaign_id=a)
        self.post(i, "Reddit", scheduled_date="2020-05-01")
        self.post(i, "Bluesky", scheduled_date="2150-06-03")
        self.post(i, "YouTube", scheduled_local="2150-06-02T18:00", timezone="Europe/Berlin")
        self.post(i, "Discord", published_date="2020-05-01")
        self.nav("Tasks")
        self.nav("Overview")
        expect(heading).to_be_visible()
        expect(view).to_contain_text("One post has a planned day or time that has passed.")
        expect(view.get_by_role("list", name="Campaigns").get_by_role("listitem")).to_have_text(
            ["Demo · Planned · 2150-06-01 to open · 1 of 4 posts published"]
        )
        expect(view.get_by_role("list", name="Planned posts").get_by_role("listitem")).to_have_text(
            ["2150-06-02 18:00 Europe/Berlin · YouTube: Boss trailer", "2150-06-03 · Bluesky: Boss trailer"]
        )
        # A project that hides the Marketing page has neither the notice nor the list on its Overview.
        rev = self.api(self.url)["revision"]
        self.api(self.url, "PATCH", {"hidden_modules": ["marketing"], "revision": rev})
        self.page.reload()
        expect(view.get_by_role("heading", name="Next milestone")).to_be_visible()
        expect(heading).to_have_count(0)
        expect(view).not_to_contain_text("planned day or time that has passed")


class RecurringTasks(E2ECase):
    """LC-08b (D-040): a schedule is set by the user, and tasks are created only after showing their days."""

    def setUp(self):
        super().setUp()
        self.nav("Overview")
        self.new_project(self._testMethodName)
        self.p = self.page.locator("#projects").input_value()
        self.url = f"v1/projects/{self.p}"

    def rule(self, title):
        return self.page.locator("article.recurring").filter(has_text=title)

    def save(self, name="Save"):
        self.form().get_by_role("button", name=name).click()

    def test_set_a_schedule_create_tasks_and_ask_again(self):
        self.api(f"{self.url}/recurrences", "POST", {"title": "Devlog", "cadence": "every 2-4 weeks"})
        self.nav("Roadmap")
        expect(self.rule("Devlog")).to_contain_text("No schedule yet · “every 2-4 weeks”")
        expect(self.rule("Devlog").get_by_role("button")).to_have_count(1)  # no tasks without a schedule
        self.click("Set schedule: Devlog")
        self.field("interval_days").fill("2")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("Enter the first day too")
        expect(self.field("anchor_date")).to_be_focused()
        self.field("anchor_date").fill("2031-01-06")
        self.save()
        expect(self.rule("Devlog")).to_contain_text("Every 2 weeks from 2031-01-06 · “every 2-4 weeks”")
        self.click("Create tasks: Devlog")
        expect(self.field("start")).to_have_value("2031-01-06")
        expect(self.field("end")).to_have_value("2031-02-03")
        self.save("Show days")
        expect(self.ask()).to_contain_text("Create 3 tasks?")
        expect(self.ask()).to_contain_text("2031-01-06, 2031-01-20, 2031-02-03")
        self.ask().get_by_role("button", name="Cancel").click()
        expect(self.form()).to_be_visible()
        self.assertEqual(self.items(f"{self.url}/tasks"), [])
        self.save("Show days")
        self.ask().get_by_role("button", name="Create tasks").click()
        expect(self.form()).to_be_hidden()
        expect(self.notice()).to_contain_text("Created 3 tasks")
        self.click("Create tasks: Devlog")
        self.save("Show days")
        expect(self.page.locator("#formerror")).to_contain_text("already has its task")
        self.field("end").fill("2031-02-17")
        self.save("Show days")
        expect(self.ask()).to_contain_text("Create 1 task?")
        expect(self.ask()).to_contain_text("3 other days in this period already have their tasks")
        self.page.keyboard.press("Enter")
        expect(self.form()).to_be_hidden()
        self.assertEqual(
            sorted(t["due_date"] for t in self.items(f"{self.url}/tasks")),
            ["2031-01-06", "2031-01-20", "2031-02-03", "2031-02-17"],
        )
        self.nav("Tasks")
        expect(self.page.locator("#view article").filter(has_text="recurring")).to_have_count(4)

    def test_new_edit_and_archive(self):
        self.nav("Roadmap")
        self.click("New recurring task")
        self.field("title").fill("Check the store page")
        self.field("interval_days").fill("10")
        self.field("unit").select_option("1")
        self.field("anchor_date").fill("2031-01-06")
        self.save()
        rule = self.rule("Check the store page")
        expect(rule).to_contain_text("Every 10 days from 2031-01-06")
        rule.get_by_role("button", name="Edit").click()
        expect(self.field("interval_days")).to_have_value("10")
        expect(self.field("unit")).to_have_value("1")
        self.field("interval_days").fill("1")
        self.field("unit").select_option("7")
        self.save()
        expect(rule).to_contain_text("Every week from 2031-01-06")
        rule.get_by_role("button", name="Create tasks").click()
        self.field("end").fill("")
        self.save("Show days")
        expect(self.page.locator("#formerror")).to_contain_text("Enter the last day")
        self.field("end").fill("2031-01-06")
        self.save("Show days")
        self.ask().get_by_role("button", name="Create tasks").click()
        expect(self.form()).to_be_hidden()
        rule.get_by_role("button", name="Edit").click()
        self.click("Archive recurring task")
        expect(self.ask().get_by_role("button", name="Cancel")).to_be_focused()
        self.ask().get_by_role("button", name="Archive recurring task").click()
        expect(rule).to_have_count(0)
        self.assertEqual([t["title"] for t in self.items(f"{self.url}/tasks")], ["Check the store page"])


class ReleaseDates(CalendarCase):
    """LC-08c (D-041): tasks counted from the release move only after the change was shown."""

    def save(self, name="Save"):
        self.form().get_by_role("button", name=name).click()

    def due(self):
        return {t["title"]: t["due_date"] for t in self.items(f"{self.url}/tasks")}

    def test_tentative_dates_then_a_release_day_then_another(self):
        self.click("Edit project")
        self.field("preferred_release_month").fill("2031-06")
        self.save()
        expect(self.form()).to_be_hidden()
        self.api(f"{self.url}/tasks", "POST", {"title": "Fixed", "due_date": "2031-06-20"})
        self.nav("Tasks")
        self.click("New task")
        self.field("title").fill("Hotfix")
        self.field("relative_days").fill("7")
        self.save()
        card = self.page.locator("#view article").filter(has_text="Hotfix")
        expect(card).to_contain_text("7 days after release")
        expect(card).to_contain_text("Tentative: between 2031-06-08 and 2031-07-07")
        self.nav("Roadmap")
        section = self.page.locator("#release")
        expect(section).to_contain_text("tentative until a release day is planned")
        self.click("Plan release day")
        self.field("day").fill("2031-06-10")
        self.save("Show changes")
        expect(self.ask()).to_contain_text("“Hotfix”: between 2031-06-08 and 2031-07-07 (tentative) → 2031-06-17")
        expect(self.ask()).not_to_contain_text("“Fixed”")
        self.ask().get_by_role("button", name="Cancel").click()
        self.assertIsNone(self.due()["Hotfix"])
        self.save("Show changes")
        self.ask().get_by_role("button", name="Set planned day").click()
        expect(self.form()).to_be_hidden()
        expect(self.notice()).to_contain_text("Planned release day set to 2031-06-10. Dates changed: 1.")
        expect(section).to_contain_text("Planned release day: 2031-06-10")
        self.assertEqual(self.due(), {"Fixed": "2031-06-20", "Hotfix": "2031-06-17"})
        section.locator("summary").click()
        section.get_by_role("button", name="Edit").click()
        self.field("due_date").fill("2031-08-01")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("counted from the release")
        self.field("due_date").fill("2031-06-17")
        self.field("relative_days").fill("-3")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(section).to_contain_text("3 days before release")
        self.assertEqual(self.due()["Hotfix"], "2031-06-07")
        self.nav("Overview")
        expect(self.page.locator(".stats")).to_contain_text("2031-06-10")

    def test_a_milestone_follows_the_release_until_it_has_passed(self):
        self.nav("Roadmap")
        self.click("New milestone")
        self.field("title").fill("Support review")
        self.field("relative_days").fill("30")
        self.save()
        gate = self.page.locator("#view article").filter(has_text="Support review")
        expect(gate).to_contain_text("unscheduled · 30 days after release")

        def release(day):
            self.page.locator("#release > button").first.click()
            self.field("day").fill(day)
            self.save("Show changes")

        release("2031-06-10")
        expect(self.ask()).to_contain_text("Milestone “Support review”: no date → 2031-07-10")
        self.ask().get_by_role("button", name="Set planned day").click()
        expect(gate).to_contain_text("target 2031-07-10 · 30 days after release")
        gate.get_by_role("button", name="Edit").click()
        self.field("target_date").fill("2031-08-01")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("counted from the release")
        self.field("target_date").fill("2031-07-10")
        self.field("relative_days").fill("31")
        self.save()
        expect(gate).to_contain_text("target 2031-07-11 · 31 days after release")
        gate.get_by_role("button", name="Review: Support review").click()
        self.field("decision").select_option("passed")
        self.field("evidence").fill("Report")
        self.field("review_note").fill("Done")
        self.save()
        expect(gate).to_contain_text("passed")
        release("2031-07-01")
        expect(self.ask()).to_contain_text("No dates change.")
        self.ask().get_by_role("button", name="Set planned day").click()
        expect(self.form()).to_be_hidden()
        expect(gate).to_contain_text("target 2031-07-11")
        gate.get_by_role("button", name="Review: Support review").click()
        self.field("decision").select_option("pending")
        self.field("review_note").fill("Passed too early")
        self.save()
        expect(self.notice()).to_contain_text("its target is now 2031-08-01")
        expect(gate).to_contain_text("target 2031-08-01")

    def test_changing_the_preferred_month_shows_tentative_tasks_first(self):
        self.api(f"{self.url}/tasks", "POST", {"title": "Hotfix", "relative_days": 0})
        self.click("Edit project")
        self.field("preferred_release_month").fill("2031-06")
        self.save()
        expect(self.ask()).to_contain_text("“Hotfix”: no date → between 2031-06-01 and 2031-06-30 (tentative)")
        self.ask().get_by_role("button", name="Cancel").click()
        expect(self.form()).to_be_visible()
        self.assertIsNone(self.api(self.url)["preferred_release_month"])
        self.save()
        self.ask().get_by_role("button", name="Change month").click()
        expect(self.form()).to_be_hidden()
        self.assertEqual(self.api(self.url)["preferred_release_month"], "2031-06")

    def test_a_task_counted_from_the_release_cannot_be_dragged(self):
        body = {"release_date": f"{self.month}-10"}
        found = self.api(f"{self.url}/rebaseline/preview", "POST", body)
        body |= {"digest": found["digest"], "revision": found["revision"]}
        self.api(f"{self.url}/rebaseline/commit", "POST", body)
        self.api(f"{self.url}/tasks", "POST", {"title": "Stream", "relative_days": 0})
        self.nav("Calendar")
        expect(self.entry("Task: Stream, on release day")).to_be_visible()
        self.entry("Stream").hover()
        self.page.mouse.down()
        box = self.day(17).bounding_box()
        self.page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=12)
        self.page.mouse.up()
        self.page.wait_for_timeout(300)
        expect(self.ask()).to_be_hidden()
        self.assertEqual(self.due(), {"Stream": f"{self.month}-10"})


class TasksFlow(E2ECase):
    """LC-05 tasks: filters, board persistence, completion waiver, stale revision, cycles."""

    def setUp(self):
        super().setUp()
        # Each test starts without saved filters (they are what test_filters... checks).
        self.page.evaluate(
            "Object.keys(localStorage).filter(k => k.startsWith('lc_view:')).forEach(k => localStorage.removeItem(k))"
        )
        if not any(p["name"] == "Example Game" for p in self.items("v1/projects")):
            import_fixture(self)
        self.select_project("Example Game")
        self.p = self.page.locator("#projects").input_value()

    def test_filters_and_board_persist_per_project(self):
        self.nav("Tasks")
        search = self.page.get_by_role("searchbox", name="Search tasks")
        search.fill("task 1")
        expect(search).to_be_focused()
        expect(self.page.get_by_text("Showing 11 of 67 tasks (filtered)")).to_be_visible()
        self.page.get_by_role("combobox", name="Filter by status").select_option("not_started")
        self.click("Board view")
        expect(self.page.get_by_role("region", name="not started")).to_be_visible()

        self.page.reload()
        expect(self.page.locator("#view h1")).to_have_text("Tasks")
        expect(search).to_have_value("task 1")
        expect(self.page.get_by_role("button", name="List view")).to_be_visible()
        expect(self.page.get_by_text(re.compile(r"Showing \d+ of 67 tasks \(filtered\)"))).to_be_visible()

        # Another project starts with no filters; this one's come back when switching back.
        self.new_project("Filterless")
        expect(search).to_have_value("")
        expect(self.page.get_by_text("Showing 0 of 0 tasks")).to_be_visible()
        expect(self.page.get_by_role("button", name="Board view")).to_be_visible()
        self.select_project("Example Game")
        expect(search).to_have_value("task 1")
        self.click("Clear filters")
        expect(self.page.get_by_text("Showing 67 of 67 tasks")).to_be_visible()
        self.click("List view")

    def test_completing_a_blocked_task_needs_a_waiver(self):
        self.nav("Tasks")
        card(self, "T002").get_by_role("button", name="Edit").click()
        self.field("status").select_option("done")
        self.field("completion_note").fill("Shipped in build 12")
        self.form().get_by_role("button", name="Save").click()
        expect(self.ask().locator("h2")).to_have_text("Waiver needed")
        # A blank note is refused in the dialog; Escape cancels and nothing is saved.
        self.ask().get_by_role("button", name="Waive and continue").click()
        expect(self.ask()).to_contain_text("Enter a waiver note, or cancel.")
        self.page.keyboard.press("Escape")
        expect(self.ask()).to_be_hidden()
        expect(self.form()).to_be_visible()
        self.assertEqual(task_by_ref(self, self.p, "T002")["status"], "not_started")
        # With a note for each unmet predecessor the task completes and the waivers are stored.
        self.form().get_by_role("button", name="Save").click()
        for _ in range(10):  # one waiver dialog per unmet predecessor, then the save
            self.wait_until(lambda: self.ask().is_visible() or not self.form().is_visible(), "not settled")
            if not self.ask().is_visible():
                break
            self.ask().locator("textarea").fill("Covered by the vendor asset")
            self.ask().get_by_role("button", name="Waive and continue").click()
        expect(self.form()).to_be_hidden()
        t = task_by_ref(self, self.p, "T002")
        self.assertEqual(t["status"], "done")
        deps = self.dependencies(self.p, t["id"])
        self.assertTrue(deps and all(d["waiver_note"] == "Covered by the vendor asset" for d in deps))

    def test_stale_edit_is_refused_and_the_form_keeps_the_input(self):
        self.nav("Tasks")
        card(self, "T020").get_by_role("button", name="Edit").click()
        t = task_by_ref(self, self.p, "T020")
        self.api(
            f"v1/projects/{self.p}/tasks/{t['id']}",
            "PATCH",
            {"title": "Changed in another tab", "revision": t["revision"]},
        )
        self.field("workstream").fill("Changed here")
        self.form().get_by_role("button", name="Save").click()
        expect(self.page.locator("#formerror")).to_contain_text("changed elsewhere")
        expect(self.form()).to_be_visible()
        expect(self.field("workstream")).to_have_value("Changed here")
        self.assertEqual(task_by_ref(self, self.p, "T020")["title"], "Changed in another tab")
        # Leaving the changed form asks first.
        self.form().get_by_role("button", name="Cancel").click()
        expect(self.ask().locator("h2")).to_have_text("Discard changes?")
        self.ask().get_by_role("button", name="Discard changes").click()
        expect(self.form()).to_be_hidden()

    def test_long_lists_load_by_page_and_stay_open_after_an_edit(self):
        """D-037: the page shows 100 tasks at a time; saving keeps the pages that were open."""
        self.new_project("Long list")
        p = self.page.locator("#projects").input_value()
        for n in range(105):
            self.api(f"v1/projects/{p}/tasks", "POST", {"title": f"Job {n:03}"})
        self.page.reload()  # the tasks were not added in this page
        cards = self.page.locator("#view article")
        self.nav("Tasks")
        expect(self.page.get_by_text("Showing 105 of 105 tasks")).to_be_visible()
        expect(cards).to_have_count(100)
        self.click("Show more (100 of 105 shown)")
        expect(cards).to_have_count(105)
        expect(self.page.get_by_role("button", name="Show more")).to_have_count(0)
        last = cards.last.locator("h3").inner_text()
        cards.last.get_by_role("button", name="Edit").click()
        self.field("blocker").fill("Waiting for the vendor")
        self.form().get_by_role("button", name="Save").click()
        expect(self.form()).to_be_hidden()
        expect(self.page.get_by_text("Blocked: Waiting for the vendor")).to_be_visible()
        expect(cards).to_have_count(105)
        self.assertEqual(cards.last.locator("h3").inner_text(), last)
        # The board pages each column by itself, and a search starts again at the first page.
        self.click("Board view")
        column = self.page.get_by_role("region", name="not started")
        expect(column.get_by_role("heading", name="not started (105)")).to_be_visible()
        column.get_by_role("button", name="Show more (100 of 105 shown)").click()
        expect(column.locator("article")).to_have_count(105)
        self.page.get_by_role("searchbox", name="Search tasks").fill("job 10")
        expect(self.page.get_by_text("Showing 5 of 105 tasks (filtered)")).to_be_visible()
        expect(column.locator("article")).to_have_count(5)

    def test_a_form_saved_before_the_task_list_arrives_keeps_its_links(self):
        """The choices for parent and predecessors load after the form opens; saving early must not clear them."""
        t = task_by_ref(self, self.p, "T003")
        before = [d["predecessor_id"] for d in self.dependencies(self.p, t["id"])]
        self.assertTrue(before)
        self.nav("Tasks")
        expect(card(self, "T003")).to_be_visible()
        self.page.evaluate(
            """() => { const f = window.fetch; window.held = 0;
               window.fetch = (u, o) => String(u).includes('sort=created')
               ? (window.held++, new Promise(r => setTimeout(r, 3000)).then(() => f(u, o))) : f(u, o) }"""
        )
        card(self, "T003").get_by_role("button", name="Edit").click()
        self.field("workstream").fill("Saved early")
        self.form().get_by_role("button", name="Save").click()
        expect(self.form()).to_be_hidden()
        self.assertEqual(self.page.evaluate("window.held"), 1)
        after = task_by_ref(self, self.p, "T003")
        self.assertEqual(after["workstream"], "Saved early")
        self.assertEqual([d["predecessor_id"] for d in after["dependencies"]], before)
        self.assertEqual((after["parent_id"], after["milestone_id"]), (t["parent_id"], t["milestone_id"]))

    def test_dependency_cycle_is_refused_in_the_form(self):
        self.nav("Tasks")
        t003 = task_by_ref(self, self.p, "T003")
        card(self, "T001").get_by_role("button", name="Edit").click()
        self.field("dependencies").select_option([t003["id"]])
        self.form().get_by_role("button", name="Save").click()
        expect(self.page.locator("#formerror")).to_contain_text("cycle")
        expect(self.field("dependencies")).to_have_attribute("aria-invalid", "true")
        self.assertEqual(self.dependencies(self.p, task_by_ref(self, self.p, "T001")["id"]), [])


class OverviewAndGates(E2ECase):
    """LC-06: task order with month precision and pins, blocked tasks apart, gate reviews."""

    def test_overview_order_month_precision_pins_and_blocked(self):
        self.new_project("Ordering")
        p = self.page.locator("#projects").input_value()
        add = lambda **b: self.api(f"v1/projects/{p}/tasks", "POST", b)["id"]  # noqa: E731
        add(title="P0 this month", priority="P0", planning_month=current_month())
        add(title="P3 last month", priority="P3", planning_month=previous_month())
        add(title="Pinned second", priority="P3", pinned_rank=2)
        add(title="Pinned first", priority="P3", pinned_rank=1)
        add(title="P0 unscheduled", priority="P0")
        add(title="Waiting on vendor", priority="P0", blocker="Vendor contract")
        self.page.reload()
        self.nav("Overview")
        expect(self.page.get_by_text("Top 5 of 5 ready tasks", exact=False)).to_be_visible()
        self.assertEqual(
            section(self, "Ready priorities"),
            ["Pinned first", "Pinned second", "P3 last month", "P0 this month", "P0 unscheduled"],
        )
        self.assertEqual(section(self, "Blocked"), ["Waiting on vendor"])
        overdue = self.page.locator("#view article").filter(has=self.page.locator(".badge", has_text="Overdue"))
        expect(overdue.locator("h3")).to_have_text(["P3 last month"])  # this month is not overdue yet
        expect(self.page.locator("#view article").filter(has_text="Waiting on vendor")).to_contain_text(
            "Blocked: Vendor contract"
        )

    def test_gate_review_needs_evidence_and_keeps_history(self):
        self.new_project("Gated")
        self.nav("Roadmap")
        self.click("New milestone")
        self.field("title").fill("Vertical slice")
        self.field("acceptance_criteria").fill("Playable level with final art")
        self.form().get_by_role("button", name="Save").click()
        gate = self.page.locator("#view article").filter(has_text="Vertical slice")
        expect(gate).to_contain_text("pending")
        gate.get_by_role("button", name="Review").click()
        self.field("decision").select_option("passed")
        self.field("review_note").fill("Looks done")
        self.form().get_by_role("button", name="Save").click()
        expect(self.page.locator("#formerror")).not_to_be_empty()
        expect(self.form()).to_be_visible()
        self.field("evidence").fill("Build 14 playtest recording")
        self.form().get_by_role("button", name="Save").click()
        expect(self.form()).to_be_hidden()
        expect(gate).to_contain_text("passed")
        expect(gate).to_contain_text("Evidence: Build 14 playtest recording")
        gate.get_by_role("button", name="History").click()
        expect(gate.locator("li")).to_have_count(1)
        expect(gate.locator("li")).to_contain_text("pending → passed")
        expect(gate.locator("li")).to_contain_text("Note: Looks done")


class BudgetPage(E2ECase):
    """LC-09a: amounts go in and come out exactly, refunds and exclusions, and overspending in words."""

    def stat(self, label):
        return self.page.locator("#view .stats article").filter(
            has=self.page.locator("small").first.get_by_text(label, exact=True)
        )

    def save(self):
        self.form().get_by_role("button", name="Save").click()

    def row(self, table, text):
        return self.page.get_by_role("region", name=table, exact=True).locator("tbody tr").filter(has_text=text)

    def test_budget_allocation_expense_refund_and_exclusion(self):
        self.new_project("Money")
        self.nav("Budget")
        expect(self.stat("Budget")).to_contain_text("Not chosen")
        self.click("Set budget")
        self.field("budget").fill("1,000")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("Enter an amount like 1250.50")
        expect(self.field("budget")).to_have_attribute("aria-invalid", "true")
        self.field("budget").fill("1000")
        self.save()
        expect(self.stat("Remaining")).to_contain_text("1,000.00 USD")

        self.click("New allocation")
        self.field("category").fill("Art")
        self.field("amount").fill("50.10")
        self.save()
        expect(self.row("Categories", "Art")).to_contain_text("50.10 USD")

        self.click("New expense")
        self.field("category").fill("art")
        self.field("amount").fill("60.30")
        self.field("vendor").fill("Studio")
        self.field("original_currency").fill("jpy")
        self.field("original_amount").fill("9000")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(self.row("Categories", "Art")).to_contain_text("-10.20 USD (over)")
        expect(self.row("Expenses", "Studio")).to_contain_text("Paid 9,000 JPY")

        self.click("New expense")
        self.field("kind").select_option("refund")
        self.field("category").fill("Art")
        self.field("amount").fill("0.10")
        self.field("vendor").fill("Returned")
        self.save()
        expect(self.row("Expenses", "Returned")).to_contain_text("-0.10 USDRefund")
        expect(self.stat("Spent")).to_contain_text("60.20 USD")
        expect(self.stat("Spent")).to_contain_text("60.30 USD less 0.10 USD refunds")

        # Excluding the expense leaves only the refund in the totals.
        self.click("Edit expense:", exact=False)
        expect(self.field("original_currency")).to_have_value("JPY")
        self.form().get_by_role("checkbox").check()
        self.save()
        expect(self.form()).to_be_hidden()
        expect(self.stat("Spent")).to_contain_text("-0.10 USD")
        expect(self.stat("Excluded")).to_contain_text("60.30 USD")
        expect(self.stat("Remaining")).to_contain_text("1,000.10 USD")
        self.page.get_by_role("combobox", name="Filter expenses").select_option("excluded")
        expect(self.page.get_by_text("Showing 1 of 1 entry (filtered)")).to_be_visible()
        self.nav("Overview")
        expect(self.stat("Budget remaining")).to_contain_text("1,000.10 USD")

    def test_archiving_asks_first_and_stops_counting(self):
        self.new_project("Archive money")
        p = self.page.locator("#projects").input_value()
        body = {"date": "2031-05-01", "category": "Art", "amount": "12", "currency": "USD"}
        self.api(f"v1/projects/{p}/expenses", "POST", body)
        self.nav("Budget")
        self.click("Edit expense: 2031-05-01 Art")
        self.click("Archive expense")
        expect(self.ask().get_by_role("button", name="Cancel")).to_be_focused()
        self.ask().get_by_role("button", name="Cancel").click()
        expect(self.form()).to_be_visible()
        self.click("Archive expense")
        self.ask().get_by_role("button", name="Archive expense").click()
        expect(self.notice()).to_have_text("Archived the expense of 12.00 USD.")
        expect(self.stat("Spent")).to_contain_text("0.00 USD")

    def test_long_list_pages_and_a_narrow_window_does_not_scroll_sideways(self):
        self.new_project("Many expenses")
        p = self.page.locator("#projects").input_value()
        self.page.evaluate(
            """async ([p]) => { for (let i = 0; i < 105; i++) await fetch(`/api/v1/projects/${p}/expenses`, {
              method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF': localStorage.getItem('lc_csrf')},
              body: JSON.stringify({date: '2031-05-01', category: 'Art', amount: '1.01', currency: 'USD',
                vendor: 'Vendor ' + i, purpose: 'A longer note about what this was for'})}) }""",
            [p],
        )
        self.page.set_viewport_size({"width": 768, "height": 900})
        self.nav("Budget")
        expect(self.stat("Spent")).to_contain_text("106.05 USD")
        rows = self.page.get_by_role("region", name="Expenses", exact=True).locator("tbody tr")
        expect(rows).to_have_count(100)
        self.click("Show more (100 of 105 shown)")
        expect(rows).to_have_count(105)
        width = self.page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        self.assertLessEqual(width[0], width[1])
        self.page.get_by_role("searchbox", name="Search expenses").fill("vendor 10")
        expect(rows).to_have_count(6)  # 10 and 100 to 104


class ScenarioPanel(E2ECase):
    """LC-09c: try a budget and costs, see the result, and save nothing."""

    def test_try_costs_without_saving(self):
        self.new_project("What if")
        p = self.page.locator("#projects").input_value()
        self.api(f"v1/projects/{p}/budget", "PATCH", {"budget": "1000", "revision": 1})
        self.api(f"v1/projects/{p}/allocations", "POST", {"category": "Art", "amount": "600", "currency": "USD"})
        self.nav("Budget")
        before = self.api(f"v1/projects/{p}/budget")
        self.click("Try a scenario")
        panel = self.page.get_by_role("region", name="Try a scenario")
        cost = lambda n: panel.get_by_role("group", name=f"Cost {n}")  # noqa: E731
        cost(1).get_by_label("Category").fill("art")
        cost(1).get_by_label("Amount").fill("700.50")
        panel.get_by_role("button", name="Add cost").click()
        panel.get_by_role("button", name="Add cost").click()
        cost(3).get_by_label("Category").fill("Travel")  # the blank second row is ignored
        self.page.keyboard.press("Enter")
        expect(panel.get_by_role("alert")).to_contain_text("Enter an amount for each cost")
        expect(cost(3).get_by_label("Amount")).to_be_focused()
        self.page.keyboard.type("5,5")
        self.page.keyboard.press("Enter")
        expect(panel.get_by_role("alert")).to_contain_text("Enter an amount like 1250.50")
        expect(cost(3).get_by_label("Amount")).to_have_attribute("aria-invalid", "true")
        cost(3).get_by_label("Amount").fill("100")
        self.page.keyboard.press("Enter")
        row = lambda name: panel.locator("tr").filter(has_text=name)  # noqa: E731
        expect(row("Remaining").first).to_contain_text("1,000.00 USD199.50 USD")
        expect(row("Left if every allocation")).to_contain_text("400.00 USD199.50 USD")
        expect(row("Art")).to_contain_text("-100.50 USD (over)")

        # Changing an input takes the old answer away until it is calculated again.
        panel.get_by_label("Budget to try").fill("800")
        expect(panel.get_by_role("table")).to_have_count(0)
        self.page.keyboard.press("Enter")
        expect(row("Remaining").first).to_contain_text("-0.50 USD (over)")
        cost(3).get_by_role("button", name="Remove cost 3").click()
        expect(panel.get_by_role("group")).to_have_count(2)
        self.assertEqual(self.api(f"v1/projects/{p}/budget"), before)
        self.click("Close scenario")
        expect(panel).to_be_hidden()


class ReceiptFiles(E2ECase):
    """LC-09b: attach, download and remove a receipt, and a backup that brings its file back."""

    def test_receipt_roundtrip_through_a_backup(self):
        content = b"%PDF-1.7 synthetic receipt"
        path = pathlib.Path(self.tmp.name) / "Rechnung März.pdf"
        path.write_bytes(content)
        fake = pathlib.Path(self.tmp.name) / "fake.pdf"
        fake.write_bytes(b"<html>not a receipt</html>")
        self.new_project("Receipts")
        p = self.page.locator("#projects").input_value()
        body = {"date": "2031-05-01", "category": "Art", "amount": "12", "currency": "USD", "vendor": "Studio"}
        self.api(f"v1/projects/{p}/expenses", "POST", body)
        self.nav("Budget")
        self.click("Receipts (0): 2031-05-01 Studio")
        dialog = self.page.get_by_role("dialog", name="Receipts")
        dialog.locator("input[type=file]").set_input_files(str(fake))
        expect(dialog.get_by_role("status")).to_contain_text("Only PDF, PNG, JPEG, WebP and HEIC")
        dialog.locator("input[type=file]").set_input_files(str(path))
        expect(dialog.get_by_role("status")).to_have_text("Attached “Rechnung März.pdf”.")
        expect(dialog.locator("li")).to_contain_text("Rechnung März.pdf")
        dialog.get_by_role("button", name="Close").click()
        expect(self.page.get_by_role("button", name="Receipts (1): 2031-05-01 Studio")).to_be_visible()

        self.click("Create backup")
        expect(self.notice()).to_contain_text("(with 1 attached file)")
        shutil.rmtree(self.server.data / "blobs")
        self.click("Receipts (1): 2031-05-01 Studio")
        dialog.get_by_role("button", name="Download Rechnung März.pdf").click()
        expect(dialog.get_by_role("status")).to_contain_text("missing or damaged")
        self.page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()

        self.check_newest_backup()
        expect(self.ask()).to_contain_text("Attached files: 1")
        self.ask().locator("input").fill("RESTORE")
        self.ask().get_by_role("button", name="Restore").click()
        expect(self.notice()).to_contain_text("The replaced data is in pre-restore-")
        self.nav("Budget")
        self.click("Receipts (1): 2031-05-01 Studio")
        with self.page.expect_download() as download:
            dialog.get_by_role("button", name="Download Rechnung März.pdf").click()
        self.assertEqual(download.value.suggested_filename, "Rechnung März.pdf")
        self.assertEqual(pathlib.Path(download.value.path()).read_bytes(), content)

        dialog.get_by_role("button", name="Remove Rechnung März.pdf").click()
        expect(self.ask().get_by_role("button", name="Cancel")).to_be_focused()
        self.ask().get_by_role("button", name="Remove receipt").click()
        expect(dialog).to_contain_text("No receipts yet.")


MARKDOWN = r"""# Store page **plan**

Intro with *care*, `x < y`, snake_case_name, 2 * 3 * 4 and \*stars\*.
A [guide](https://example.com/a_(b)?x=1 "t"), <https://example.com/auto> and https://example.com/bare.

- [x] Capsule art
- [ ] Trailer
  - Nested *point*

3. third
4. fourth

> Quoted **text**

| Task | Cost |
|:-----|-----:|
| Art \| UI | `5` |

```html
<b>not bold</b>
```

Last
----
in
2031. Then
"""

HOSTILE = """<script>window.hit = 1</script>
<img src=x onerror="window.hit = 1">

[a](javascript:window.hit=1) [b](data:text/html,x) [c](JaVaScRiPt:x) [d](//example.com) [e](02_Other_guide.md)
<javascript:window.hit=1> ![p](https://example.com/p.png) ![q](q.png)
"""


class ResourcePages(E2ECase):
    """LC-11a: Markdown is shown formatted but never as HTML, every text is kept, and search finds the line."""

    def add(self, title, text, **body):
        self.nav("Overview")  # the page shown last is remembered, and an open list does not load again by itself
        p = self.page.locator("#projects").input_value()
        return self.api(f"v1/projects/{p}/resources", "POST", {"title": title, "body_markdown": text, **body})["id"]

    def read(self, title):
        self.click(f"Read: {title}")
        expect(self.page.get_by_role("heading", name=title, exact=True, level=2)).to_be_focused()
        return self.page.locator(".markdown")

    def test_markdown_is_formatted(self):
        self.new_project("Formatted")
        self.add("Plan", MARKDOWN)
        self.nav("Resources")
        text = self.read("Plan")
        expect(text.locator("h3")).to_have_text("Store page plan")
        expect(text.locator("h3 strong")).to_have_text("plan")
        intro = text.locator("p").first
        expect(intro.locator("em")).to_have_text("care")
        expect(intro.locator("code")).to_have_text("x < y")
        expect(intro).to_contain_text("snake_case_name, 2 * 3 * 4 and *stars*.")
        links = text.get_by_role("link")
        self.assertEqual(
            [a.get_attribute("href") for a in links.all()],
            ["https://example.com/a_(b)?x=1", "https://example.com/auto", "https://example.com/bare"],
        )
        for a in links.all():
            self.assertEqual((a.get_attribute("rel"), a.get_attribute("target")), ("noopener noreferrer", "_blank"))
        self.assertEqual(text.locator("ul > li").count(), 3)
        expect(text.get_by_role("img", name="Not done")).to_have_count(1)
        expect(text.locator("ul ul li")).to_have_text("Nested point")
        expect(text.locator("ol")).to_have_attribute("start", "3")
        expect(text.locator("blockquote strong")).to_have_text("text")
        self.assertEqual(text.locator("td").all_inner_texts(), ["Art | UI", "5"])
        expect(text.locator("pre")).to_have_text("<b>not bold</b>")
        expect(text.locator("h4")).to_have_text("Last")
        expect(text.locator("p").last).to_contain_text("2031. Then")

    def test_hostile_markdown_stays_text_and_slow_text_is_quick(self):
        self.new_project("Hostile")
        self.add("Attack", HOSTILE)
        n = 20_000
        slow = ["[" * n, "*a " * n, "`" * n + "a", "**a " * n, "_a" * n, "[a](" * n, "> " * n, "<" * n, "~~x" * n]
        slow += ["- " * n, "|" * n + "\n" + "|-" * n, "#" + " #" * n + "x", "-" + " " * n + "x", "`a``" * n]
        self.add("Slow", "\n\n".join(slow))
        asked = []
        self.page.on("request", lambda r: r.url.startswith(self.server.origin) or asked.append(r.url))
        self.nav("Resources")
        text = self.read("Attack")
        expect(text).to_contain_text("<script>window.hit = 1</script>")
        expect(text).to_contain_text("a (javascript:window.hit=1)")
        expect(text).to_contain_text("e (02_Other_guide.md)")
        self.assertEqual(
            [a.get_attribute("href") for a in text.get_by_role("link").all()], ["https://example.com/p.png"]
        )
        self.assertEqual(text.locator("script, img").count(), 0)
        self.assertIsNone(self.page.evaluate("() => window.hit ?? null"))
        self.assertEqual(asked, [], "nothing is loaded from another address")
        self.click("Back to the list")
        expect(self.page.get_by_role("button", name="Read: Attack", exact=True)).to_be_focused()
        started = time.monotonic()
        self.read("Slow")
        expect(text).to_contain_text("*a *a")
        self.assertLess(time.monotonic() - started, 5)

    def test_write_preview_version_search_and_archive(self):
        path = pathlib.Path(self.tmp.name) / "price list.txt"
        path.write_bytes(b"Synthetic prices")
        self.new_project("Guides")
        p = self.page.locator("#projects").input_value()
        self.api(f"v1/projects/{p}/tasks", "POST", {"title": "Set the price"})
        self.add("Other", "Nothing here", tags=["law"])
        self.nav("Resources")
        self.click("New resource")
        self.field("title").fill("Pricing")
        self.field("body_markdown").fill("# First\n\nA regional price")
        preview = self.form().get_by_role("button", name="Preview")
        preview.click()
        expect(self.form().get_by_role("region", name="Preview").locator("h3")).to_have_text("First")
        expect(self.field("body_markdown")).to_be_hidden()
        preview.click()
        self.field("tags").fill("Steam, steam")
        self.field("task_ids").select_option(label="Set the price")
        save = self.form().get_by_role("button", name="Save")
        save.click()
        expect(self.page.locator("#formerror")).to_contain_text("only once")
        expect(self.field("body_markdown")).to_have_value("# First\n\nA regional price")
        self.field("tags").fill(" Steam , money,")
        save.click()

        # The new resource opens by itself. Then its text changes, and the earlier one comes back.
        view = self.page.locator("#view")
        expect(view.get_by_role("heading", name="Pricing", exact=True)).to_be_visible()
        expect(view).to_contain_text("Tags: Steam, money")
        expect(view).to_contain_text("Set the price (not started)")
        versions = self.page.get_by_label("Version", exact=True)
        expect(versions).to_have_count(0)
        self.click("Edit")
        self.field("body_markdown").fill("Second")
        save.click()
        text = self.page.locator(".markdown")
        expect(text).to_have_text("Second")
        versions.select_option(index=1)
        expect(text.locator("h3")).to_have_text("First")
        self.click("Use this text")
        self.ask().get_by_role("button", name="Use this text").click()
        expect(self.notice()).to_contain_text("is the current one again")
        expect(versions).to_have_value("")
        expect(text.locator("h3")).to_have_text("First")
        expect(versions.locator("option")).to_have_count(3)

        self.click("Files (0)")
        dialog = self.page.get_by_role("dialog", name="Files")
        dialog.locator("input[type=file]").set_input_files(str(path))
        with self.page.expect_download() as download:
            dialog.get_by_role("button", name="Download price list.txt").click()
        self.assertEqual(pathlib.Path(download.value.path()).read_bytes(), b"Synthetic prices")
        dialog.get_by_role("button", name="Close").click()
        expect(self.page.get_by_role("button", name="Files (1)")).to_be_visible()

        self.click("Back to the list")
        rows = self.page.get_by_role("region", name="Resources", exact=True).locator("tbody tr")
        expect(rows).to_have_count(2)
        self.page.get_by_label("Search resources").fill("REGIONAL")
        expect(rows).to_have_count(1)
        expect(rows.first).to_contain_text("A regional price")
        self.page.get_by_label("Search resources").fill("")
        self.page.get_by_label("Filter by tag").select_option("law")
        expect(rows).to_have_count(1)
        expect(rows.first).to_contain_text("Other")
        self.page.get_by_label("Filter by tag").select_option("")
        self.click("Read: Pricing")
        self.click("Edit")
        self.click("Archive resource")
        self.ask().get_by_role("button", name="Archive resource").click()
        expect(self.notice()).to_contain_text("Archived “Pricing”")
        expect(rows).to_have_count(1)


class RiskRegister(E2ECase):
    """LC-10c: the score follows likelihood and impact, and resolved risks stay in the list."""

    def test_score_order_review_date_and_archive(self):
        self.new_project("Risky")
        p = self.page.locator("#projects").input_value()
        self.api(f"v1/projects/{p}/tasks", "POST", {"title": "Hire a second artist"})
        self.api(f"v1/projects/{p}/risks", "POST", {"title": "Small thing", "likelihood": 1, "impact": 2})
        save = self.form().get_by_role("button", name="Save")
        self.nav("Risks")
        self.click("New risk")
        self.field("title").fill("Lead artist leaves")
        self.field("likelihood").select_option("4")
        self.field("rationale").fill("It happened before")
        self.field("review_date").fill("2020-01-01")
        self.field("task_ids").select_option(label="Hire a second artist")
        save.click()
        expect(self.form()).to_be_hidden()
        rows = self.page.get_by_role("region", name="Risks", exact=True).locator("tbody tr")
        expect(rows.nth(1)).to_contain_text("Not scored")
        self.click("Edit: Lead artist leaves")
        self.field("impact").select_option("5")
        save.click()
        expect(rows.first).to_contain_text("20")
        expect(rows.first).to_contain_text("It happened before")
        expect(rows.first).to_contain_text("Hire a second artist (not started)")
        warning = self.page.get_by_text("One risk has a review date that has passed.")
        expect(warning).to_be_visible()
        self.nav("Overview")
        stats = self.page.locator("#view .stats article")
        expect(stats.filter(has_text="Unresolved risks").locator("strong")).to_have_text("2")
        expect(stats.filter(has_text="Highest risk score").locator("strong")).to_have_text("20")
        expect(warning).to_be_visible()

        self.nav("Risks")
        self.click("Edit: Lead artist leaves")
        self.field("status").select_option("resolved")
        save.click()
        expect(warning).to_have_count(0)
        expect(rows.nth(1)).to_contain_text("Resolved")
        self.page.get_by_label("Filter risks").select_option("unresolved")
        expect(rows).to_have_count(1)
        self.click("Edit: Small thing")
        self.click("Archive risk")
        self.ask().get_by_role("button", name="Archive risk").click()
        expect(self.notice()).to_contain_text("Archived “Small thing”")
        expect(rows).to_have_count(0)


class DecisionLog(E2ECase):
    """LC-11b: a superseded decision stays in the list, unchanged and linked to the one that replaced it."""

    def test_decide_supersede_and_archive(self):
        self.new_project("Decisive")
        p = self.page.locator("#projects").input_value()
        self.api(f"v1/projects/{p}/tasks", "POST", {"title": "Port the prototype"})
        self.api(f"v1/projects/{p}/milestones", "POST", {"title": "Vertical slice"})
        save = self.form().get_by_role("button", name="Save")
        self.nav("Decisions")
        self.click("New decision")
        self.field("question").fill("Which engine?")
        self.field("decision_date").fill("2020-01-01")
        save.click()
        expect(self.form()).to_contain_text("A decision date needs a decision.")
        self.field("decision").fill("Unity")
        self.field("rationale").fill("We know it")
        self.field("revisit_date").fill("2020-06-01")
        self.field("milestone_ids").select_option(label="Vertical slice")
        self.field("task_ids").select_option(label="Port the prototype")
        save.click()
        expect(self.form()).to_be_hidden()
        rows = self.page.get_by_role("region", name="Decisions", exact=True).locator("tbody tr")
        expect(rows.first).to_contain_text("Vertical slice (pending)")
        expect(rows.first).to_contain_text("Port the prototype (not started)")
        warning = self.page.get_by_text("One decision or open question has a revisit date that has passed.")
        expect(warning).to_be_visible()
        self.nav("Overview")
        expect(warning).to_be_visible()

        self.nav("Decisions")
        self.click("Supersede: Which engine?")
        expect(self.field("question")).to_have_value("Which engine?")
        expect(self.field("rationale")).to_have_value("")
        save.click()
        expect(self.form()).to_contain_text("needs the new decision")
        self.field("decision").fill("Godot")
        save.click()
        expect(self.notice()).to_contain_text("Superseded “Which engine?”")
        expect(rows).to_have_count(2)
        expect(rows.first).to_contain_text("Supersedes: Unity (2020-01-01)")
        expect(rows.first).to_contain_text("Vertical slice (pending)")
        expect(rows.nth(1)).to_contain_text("By: Godot")
        expect(rows.nth(1)).to_contain_text("We know it")
        expect(rows.nth(1).get_by_role("button")).to_have_count(0)
        expect(warning).to_have_count(0)

        self.page.get_by_label("Filter decisions").select_option("decided")
        expect(rows).to_have_count(1)
        self.click("Edit: Which engine?")
        self.click("Archive decision")
        expect(self.ask()).to_contain_text("becomes the current one again")
        self.ask().get_by_role("button", name="Archive decision").click()
        expect(self.notice()).to_contain_text("Archived “Which engine?”")
        expect(rows).to_have_count(1)
        expect(rows.first).to_contain_text("Unity")
        expect(warning).to_be_visible()


class MarketingPage(E2ECase):
    """LC-12a: one piece of content with a post for each platform, planned and published by the user."""

    def test_campaign_content_posts_and_archive(self):
        self.new_project("Promoted")
        p = self.page.locator("#projects").input_value()
        self.api(f"v1/projects/{p}/assets", "POST", {"name": "Key art"})
        view = self.page.locator("#view")
        save = self.form().get_by_role("button", name="Save")
        self.nav("Marketing")
        self.click("New campaign")
        self.field("title").fill("Demo launch")
        self.field("start_date").fill("2020-05-02")
        self.field("end_date").fill("2020-05-01")
        save.click()
        expect(self.form()).to_contain_text("The campaign ends before it starts")
        self.field("end_date").fill("2020-05-31")
        save.click()
        expect(self.form()).to_be_hidden()
        self.page.get_by_label("Filter by campaign").select_option(label="Demo launch")
        self.click("New content")
        expect(self.field("campaign_id").locator("option:checked")).to_have_text("Demo launch")
        self.field("title").fill("Boss trailer")
        self.field("asset_ids").select_option(label="Key art (rights: Unknown)")
        save.click()
        card = self.page.get_by_role("article", name="Boss trailer")
        expect(card).to_contain_text("Idea · Campaign: Demo launch")
        expect(card).to_contain_text("Key art (rights: Unknown)")

        # A time that happens twice is asked about, not guessed.
        self.click("New post: Boss trailer")
        self.field("platform").fill("YouTube")
        self.field("scheduled_local").fill("02:30")
        self.field("timezone").select_option("Europe/Berlin")
        save.click()
        expect(self.form()).to_contain_text("Enter the planned day too")
        self.field("scheduled_date").fill("2020-10-25")
        save.click()
        expect(self.ask()).to_contain_text("Which planned time?")
        self.ask().get_by_label("Time").select_option("1")
        self.ask().get_by_role("button", name="Use this time").click()
        expect(self.form()).to_be_hidden()
        rows = self.page.get_by_role("region", name="Posts: Boss trailer").locator("tbody tr")
        expect(rows).to_contain_text(["YouTube"])
        expect(rows.first).to_contain_text("2020-10-25 02:30")
        expect(rows.first).to_contain_text("Europe/Berlin")
        self.assertEqual(self.items(f"v1/projects/{p}/posts")[0]["scheduled_utc"], "2020-10-25T01:30:00Z")
        expect(rows.first).to_contain_text("Planned time passed")
        warning = view.get_by_text("One post has a planned day or time that has passed.")
        expect(warning).to_contain_text("Launch Control never posts for you")
        self.click("New post: Boss trailer")
        self.field("platform").fill("Reddit")
        save.click()
        expect(rows).to_have_count(2)
        expect(rows.nth(1)).to_contain_text("Not planned yet")

        # Editing a post keeps which of the two equal times was meant.
        self.click("Edit post: Boss trailer, YouTube")
        self.field("views").fill("0")
        save.click()
        expect(self.form()).to_contain_text("Results need the day it was published")
        self.field("published_date").fill("2020-10-26")
        self.field("clicks").fill("1200")
        self.field("url").fill("https://example.com/trailer")
        save.click()
        expect(self.form()).to_be_hidden()
        expect(rows.first).to_contain_text("0 views, 1,200 clicks")
        expect(rows.first.get_by_role("link")).to_have_attribute("href", "https://example.com/trailer")
        self.assertEqual(
            self.items(f"v1/projects/{p}/posts?state=published")[0]["scheduled_utc"], "2020-10-25T01:30:00Z"
        )
        expect(warning).to_have_count(0)
        campaigns = self.page.get_by_role("region", name="Campaigns", exact=True)
        expect(campaigns).to_contain_text("1 of 2")

        self.click("Edit campaign: Demo launch")
        self.click("Archive campaign")
        self.ask().get_by_role("button", name="Archive campaign").click()
        expect(self.form()).to_contain_text("still has one piece of content")
        self.form().get_by_role("button", name="Cancel").click()
        self.click("Edit: Boss trailer")
        self.click("Archive content")
        expect(self.ask()).to_contain_text("Its 2 posts leave the list")
        self.ask().get_by_role("button", name="Archive content").click()
        expect(self.notice()).to_contain_text("Archived “Boss trailer”")
        expect(card).to_have_count(0)
        self.click("Edit campaign: Demo launch")
        self.click("Archive campaign")
        self.ask().get_by_role("button", name="Archive campaign").click()
        expect(view).to_contain_text("No campaigns yet.")
        # The archived campaign is not left behind as a filter nobody can see.
        expect(view).to_contain_text("No content yet.")


class CreatorsPage(E2ECase):
    """LC-12c (D-054): the AI policy, contacts recorded by the user, follow-ups and the opt-out."""

    def test_policy_contact_follow_up_and_opt_out(self):
        self.new_project("Outreach")
        view = self.page.locator("#view")
        save = self.form().get_by_role("button", name="Save")
        suggested = view.get_by_role("list", name="Suggested outreach")
        self.nav("Creators")
        expect(view).to_contain_text("No creators yet.")
        self.click("New creator")
        self.field("name").fill("Ada Plays")
        self.field("contact").fill("ada@example.com")
        save.click()
        card = self.page.get_by_role("article", name="Ada Plays")
        expect(card).to_contain_text("Games made with AI: Unknown (look it up before you write)")
        expect(suggested).to_contain_text("Ada Plays · not contacted yet · Games made with AI: Unknown")
        self.click("Edit: Ada Plays")
        self.field("ai_policy").select_option("conditions")
        save.click()
        expect(self.form()).to_contain_text("Enter where the AI policy is stated")
        self.field("policy_source").fill("https://example.com/about")
        self.field("policy_checked_date").fill("2020-05-01")
        save.click()
        expect(self.form()).to_be_hidden()
        expect(card).to_contain_text("Has conditions")
        expect(card.get_by_role("link")).to_have_attribute("href", "https://example.com/about")
        self.click("Edit: Ada Plays")
        self.field("policy_source").fill("https://example.com/about Disclose generated art.")
        save.click()
        expect(card).to_contain_text("Disclose generated art.")  # a link would hide it

        # A draft is not a contact: the user sends it, then enters the day.
        self.click("New contact: Ada Plays")
        self.field("channel").fill("Email")
        self.field("message").fill("Hello Ada")
        save.click()
        expect(self.form()).to_be_hidden()
        expect(card).to_contain_text("Draft, not sent")
        expect(card).to_contain_text("Not contacted yet")
        self.click("Edit contact: Ada Plays, draft")
        self.field("date").fill("2020-05-02")
        self.field("followup_date").fill("2020-05-01")
        save.click()
        expect(self.form()).to_contain_text("The follow-up is before the contact")
        self.field("followup_date").fill("2020-05-09")
        save.click()
        expect(self.form()).to_be_hidden()
        expect(card).to_contain_text("Last contact 2020-05-02")
        expect(suggested).to_contain_text("follow up since 2020-05-09")
        notice = view.get_by_text("One creator is due for a follow-up.")
        self.nav("Overview")
        expect(notice).to_contain_text("Launch Control never sends anything")

        # The opt-out ends all suggestions, and taking it back is asked about.
        self.nav("Creators")
        self.click("Edit: Ada Plays")
        self.form().get_by_label("They do not want to be contacted").check()
        save.click()
        expect(self.form()).to_be_hidden()
        expect(card).to_contain_text("Opted out")
        expect(suggested).to_have_count(0)
        expect(self.page.get_by_role("button", name="New contact: Ada Plays")).to_have_count(0)
        self.nav("Overview")
        expect(view.get_by_role("heading", name="Next milestone")).to_be_visible()
        expect(notice).to_have_count(0)
        self.nav("Creators")
        self.click("Edit: Ada Plays")
        self.click("Archive creator")
        self.ask().get_by_role("button", name="Archive creator").click()
        expect(self.form()).to_contain_text("This creator opted out. The entry stays")
        self.form().get_by_label("They do not want to be contacted").uncheck()
        save.click()
        expect(self.ask().get_by_role("button", name="Cancel")).to_be_focused()
        self.ask().get_by_role("button", name="Cancel").click()
        expect(self.form()).to_be_visible()
        save.click()
        self.ask().get_by_role("button", name="Remove opt-out").click()
        expect(self.form()).to_be_hidden()
        expect(suggested).to_contain_text("Ada Plays")

        self.click("Edit contact: Ada Plays, 2020-05-02")
        self.click("Archive entry")
        self.ask().get_by_role("button", name="Archive entry").click()
        expect(card).to_contain_text("Not contacted yet")
        self.click("Edit: Ada Plays")
        self.click("Archive creator")
        self.ask().get_by_role("button", name="Archive creator").click()
        expect(view).to_contain_text("No creators yet.")


class WeeklyReviews(E2ECase):
    """LC-11c: a draft follows the project; a finished review keeps its figures, and its texts can be corrected."""

    def test_draft_finish_correct_and_archive(self):
        self.new_project("Reviewed")
        p = self.page.locator("#projects").input_value()
        view = self.page.locator("#view")
        done = {"title": "Boss fight", "status": "done", "completion_note": "shown", "acceptance_criteria": "works"}
        self.api(f"v1/projects/{p}/tasks", "POST", done)
        save = self.form().get_by_role("button", name="Save")
        self.nav("Reviews")
        self.click("New weekly review")
        self.field("accomplishments").fill("The boss works")
        self.field("hours").fill("a lot")
        save.click()
        expect(self.form()).to_contain_text("Enter the hours worked as 12.5 or 12:30")
        self.field("hours").fill("12.5")
        self.field("priority0").fill("Port the menus")
        self.field("priority2").fill("Sleep")
        save.click()
        expect(self.form()).to_be_hidden()
        expect(view).to_contain_text("Draft. The figures follow your changes")
        expect(view).to_contain_text("12:30")
        expect(view).to_contain_text("1. Port the menus\n2. Sleep")
        expect(view).to_contain_text("Tasks completed (1)")
        expect(view.get_by_role("listitem").filter(has_text="Boss fight")).to_be_visible()

        self.click("Finish review")
        expect(self.ask()).to_contain_text("This week is not over yet")
        self.ask().get_by_role("button", name="Finish review").click()
        expect(self.notice()).to_contain_text("Finished the review of")
        expect(view.get_by_role("button", name="Finish review")).to_have_count(0)
        self.api(f"v1/projects/{p}/tasks", "POST", {**done, "title": "Too late"})
        self.click("Edit")
        self.field("accomplishments").fill("The boss works well")
        save.click()
        expect(view).to_contain_text("The boss works well")
        expect(view).to_contain_text("Tasks completed (1)")
        expect(view).not_to_contain_text("Too late")

        self.nav("Overview")
        expect(view.get_by_role("listitem").filter(has_text="Port the menus")).to_be_visible()
        self.click("Open reviews")
        rows = self.page.get_by_role("region", name="Weekly reviews", exact=True).locator("tbody tr")
        expect(rows.first).to_contain_text("Finished")
        rows.first.get_by_role("button").click()
        self.click("Edit")
        self.click("Archive review")
        self.ask().get_by_role("button", name="Archive review").click()
        expect(self.notice()).to_contain_text("Archived the review of")
        expect(view).to_contain_text("No weekly reviews yet.")
        self.click("New weekly review")
        save.click()
        expect(self.form()).to_contain_text("The review of this week was archived")
        self.form().get_by_role("button", name="Cancel").click()
        self.page.get_by_label("Filter reviews").select_option("archived")
        rows.first.get_by_role("button", name="Bring back").click()
        expect(self.notice()).to_contain_text("Brought back the review of")
        self.page.get_by_label("Filter reviews").select_option("")
        expect(rows.first).to_contain_text("The boss works well")


class AssetRights(E2ECase):
    """LC-10a: rights are unknown until a review clears them, and a changed license takes that back."""

    def row(self, text):
        return self.page.get_by_role("region", name="Assets", exact=True).locator("tbody tr").filter(has_text=text)

    def save(self, name="Save"):
        self.form().get_by_role("button", name=name).click()

    def test_evidence_review_and_a_changed_license(self):
        path = pathlib.Path(self.tmp.name) / "LICENSE"
        path.write_bytes("Synthetic license ©".encode())
        self.new_project("Rights")
        p = self.page.locator("#projects").input_value()
        self.api(f"v1/projects/{p}/tasks", "POST", {"title": "Replace placeholder art"})
        self.nav("Assets")
        expect(self.page.get_by_text("No assets yet.")).to_be_visible()
        self.click("New asset")
        self.field("name").fill("Forest tiles")
        self.field("source_url").fill("javascript:alert(1)")
        self.field("task_ids").select_option(label="Replace placeholder art")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("enter a web address")
        expect(self.field("source_url")).to_have_attribute("aria-invalid", "true")
        self.field("source_url").fill("https://example.com/tiles")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(self.row("Forest tiles")).to_contain_text("Unknown")
        expect(self.row("Forest tiles")).to_contain_text("Missing")
        expect(self.row("Forest tiles")).to_contain_text("Replace placeholder art (not started)")
        expect(self.page.get_by_text("Assets without cleared rights: 1.")).to_be_visible()
        link = self.row("Forest tiles").get_by_role("link", name="example.com")
        expect(link).to_have_attribute("rel", "noopener noreferrer")

        # Without a license it cannot be cleared; the form keeps what was typed.
        self.click("Review: Forest tiles")
        self.field("decision").select_option("cleared")
        self.field("review_note").fill("Looks fine")
        self.save("Record review")
        expect(self.page.locator("#formerror")).to_contain_text("Enter the license or permission")
        expect(self.field("review_note")).to_have_value("Looks fine")
        self.form().get_by_role("button", name="Cancel").click()
        self.ask().get_by_role("button", name="Discard changes").click()

        self.click("Edit: Forest tiles")
        self.field("license").fill("CC BY 4.0")
        self.save()
        self.click("Evidence (0): Forest tiles")
        dialog = self.page.get_by_role("dialog", name="License evidence")
        dialog.locator("input[type=file]").set_input_files(str(path))
        expect(dialog.locator("ul li")).to_contain_text("LICENSE.txt")
        expect(dialog).to_contain_text("No reviews recorded yet.")
        dialog.get_by_role("button", name="Close").click()
        self.click("Review: Forest tiles")
        self.field("decision").select_option("cleared")
        self.field("review_note").fill("License allows commercial use")
        self.save("Record review")
        expect(self.row("Forest tiles")).to_contain_text("Cleared")
        expect(self.page.get_by_text("Assets without cleared rights")).to_have_count(0)

        self.click("Edit: Forest tiles")
        self.field("license").fill("Personal use only")
        self.save()
        expect(self.notice()).to_contain_text("Its rights need a review again.")
        expect(self.row("Forest tiles")).to_contain_text("Needs review")
        self.click("Evidence (1): Forest tiles")
        history = dialog.locator("ol li")
        expect(history).to_have_count(2)
        expect(history.first).to_contain_text("Taken back because this changed: license")
        expect(history.last).to_contain_text("License: CC BY 4.0. Evidence files: LICENSE.txt.")
        with self.page.expect_download() as download:
            dialog.get_by_role("button", name="Download LICENSE.txt").click()
        self.assertEqual(pathlib.Path(download.value.path()).read_bytes(), path.read_bytes())
        self.page.keyboard.press("Escape")
        self.nav("Overview")
        stat = self.page.locator("#view .stats article").filter(has_text="Assets without cleared rights")
        expect(stat).to_contain_text("1")

    def test_release_gate_needs_cleared_rights_or_a_reason(self):
        self.new_project("Release gate")
        p = self.page.locator("#projects").input_value()
        self.api(f"v1/projects/{p}/assets", "POST", {"name": "Forest tiles"})
        self.api(f"v1/projects/{p}/milestones", "POST", {"title": "Public release"})
        self.page.reload()
        nothing = self.page.locator("#view .warn").filter(has_text="No release gate is chosen")
        expect(nothing).to_contain_text("nothing checks one asset without cleared rights")
        self.nav("Roadmap")
        expect(nothing).to_be_visible()
        self.click("Choose release gate")
        self.field("release_gate_id").select_option(label="Public release")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(nothing).to_have_count(0)
        section = self.page.get_by_role("region", name="Release gate")
        expect(section).to_contain_text("Without cleared rights now: one asset.")

        gate = self.page.locator("#view article").filter(has_text="Public release")
        expect(gate).to_contain_text("release gate · pending")
        gate.get_by_role("button", name="Review").click()
        expect(self.form()).to_contain_text("Forest tiles (unknown)")
        self.field("decision").select_option("passed")
        self.field("evidence").fill("Build 90")
        self.field("review_note").fill("Ready")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("Assets without cleared rights: “Forest tiles”")
        expect(self.field("asset_reason")).to_have_attribute("aria-invalid", "true")
        self.field("asset_reason").fill("Replaced in the launch patch")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(gate).to_contain_text("passed")
        gate.get_by_role("button", name="History").click()
        expect(gate.locator("li")).to_contain_text("Passed without cleared rights for: Forest tiles (unknown)")
        expect(gate.locator("li")).to_contain_text("Reason: Replaced in the launch patch")
        warning = "“Public release” is passed, with one asset without cleared rights now."
        expect(section).to_contain_text(warning)
        self.nav("Overview")
        expect(self.page.get_by_text(warning)).to_be_visible()

    def test_removing_evidence_filters_and_archiving(self):
        self.new_project("Many assets")
        p = self.page.locator("#projects").input_value()
        url = f"v1/projects/{p}/assets"
        i = self.api(url, "POST", {"name": "Song", "license": "Own work"})["id"]
        self.api(f"{url}/{i}/evidence", "POST", {"filename": "a.txt", "content": "YQ=="})
        self.api(f"{url}/{i}/review", "POST", {"decision": "cleared", "review_note": "ours", "revision": 2})
        for n in range(102):
            self.api(url, "POST", {"name": f"Sprite {n} with a longer name", "origin": "Asset store", "license": "X"})
        self.page.set_viewport_size({"width": 768, "height": 900})
        self.nav("Assets")
        rows = self.page.get_by_role("region", name="Assets", exact=True).locator("tbody tr")
        expect(rows).to_have_count(100)
        self.click("Show more (100 of 103 shown)")
        expect(rows).to_have_count(103)
        expect(rows.last).to_contain_text("Song")
        width = self.page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        self.assertLessEqual(width[0], width[1])
        rights = self.page.get_by_role("combobox", name="Filter by rights")
        rights.select_option("cleared")
        expect(rows).to_have_count(1)
        self.click("Evidence (1): Song")
        dialog = self.page.get_by_role("dialog", name="License evidence")
        dialog.get_by_role("button", name="Remove a.txt").click()
        expect(self.ask()).to_contain_text("they will need a review again")
        self.ask().get_by_role("button", name="Remove evidence").click()
        expect(dialog.get_by_role("status")).to_have_text("Removed “a.txt”. Its rights need a review again.")
        expect(dialog).to_contain_text("Needs review")
        dialog.get_by_role("button", name="Close").click()
        expect(rows).to_have_count(0)
        rights.select_option("unresolved")
        self.page.get_by_role("searchbox", name="Search assets").fill("song")
        expect(rows).to_have_count(1)
        self.click("Edit: Song")
        self.click("Archive asset")
        expect(self.ask().get_by_role("button", name="Cancel")).to_be_focused()
        self.ask().get_by_role("button", name="Archive asset").click()
        expect(self.notice()).to_have_text("Archived “Song”.")
        expect(rows).to_have_count(0)
        expect(self.page.get_by_text("Assets without cleared rights: 102.")).to_be_visible()


class IssueTracker(E2ECase):
    """LC-13a: closing needs a verification, duplicates stay linked, and critical issues stop the release gate."""

    def save(self):
        self.form().get_by_role("button", name="Save").click()

    def test_report_duplicate_verify_and_the_release_gate(self):
        self.new_project("Defects")
        p = self.page.locator("#projects").input_value()
        self.api(f"v1/projects/{p}/tasks", "POST", {"title": "Rework autosave"})
        self.nav("Issues")
        expect(self.page.get_by_text("No issues yet.")).to_be_visible()
        self.click("New issue")
        self.field("title").fill("Run is lost after quitting")
        self.field("reproduction").fill("Start a run, then quit")
        self.field("expected").fill("The run continues")
        self.field("actual").fill("<b>The run is gone</b>")
        self.field("task_ids").select_option(label="Rework autosave")
        self.save()
        expect(self.form()).to_be_hidden()
        rows = self.page.get_by_role("region", name="Issues", exact=True).locator("tbody tr")
        expect(rows.first).to_contain_text("Actual: <b>The run is gone</b>")
        expect(rows.first).to_contain_text("Rework autosave (not started)")
        unrated = self.page.get_by_text("Issues without a severity: 1.")
        expect(unrated).to_be_visible()

        # A worse report cannot disappear behind a lesser original.
        self.click("New issue")
        self.field("title").fill("Autosave missing")
        self.field("severity").select_option("critical")
        self.field("duplicate_id").select_option(label="Run is lost after quitting (Not rated, Open)")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("raise its severity first")
        expect(self.field("duplicate_id")).to_have_attribute("aria-invalid", "true")
        self.field("severity").select_option("unrated")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(rows).to_have_count(2)
        expect(rows.first).to_contain_text("Also reported as: Autosave missing")
        expect(rows.last).to_contain_text("Duplicate of “Run is lost after quitting”")
        self.click("Edit: Run is lost after quitting")
        self.field("severity").select_option("critical")
        self.save()
        critical = self.page.get_by_text("Unresolved critical issues: 1.")
        expect(critical).to_be_visible()
        expect(unrated).to_have_count(0)

        path = pathlib.Path(self.tmp.name) / "crash.log"
        path.write_bytes(b"Synthetic log")
        self.click("Evidence (0): Run is lost after quitting")
        dialog = self.page.get_by_role("dialog", name="Evidence")
        dialog.locator("input[type=file]").set_input_files(str(path))
        with self.page.expect_download() as download:
            dialog.get_by_role("button", name="Download crash.log.txt").click()
        self.assertEqual(pathlib.Path(download.value.path()).read_bytes(), b"Synthetic log")
        dialog.get_by_role("button", name="Close").click()

        gate = self.api(f"v1/projects/{p}/milestones", "POST", {"title": "Public release"})["id"]
        revision = self.api(f"v1/projects/{p}")["revision"]
        self.nav("Overview")
        stat = self.page.locator("#view .stats article").filter(has_text="Critical issues")
        expect(stat.locator("strong")).to_have_text("1")
        expect(self.page.get_by_text("so nothing checks one unresolved critical issue.")).to_be_visible()
        self.api(f"v1/projects/{p}", "PATCH", {"release_gate_id": gate, "revision": revision})
        self.page.reload()
        self.nav("Roadmap")
        section = self.page.get_by_role("region", name="Release gate")
        expect(section).to_contain_text("Still in the game: one unresolved critical issue.")
        article = self.page.locator("#view article").filter(has_text="Public release")
        article.get_by_role("button", name="Review").click()
        self.field("decision").select_option("passed")
        self.field("evidence").fill("Build 1.0")
        self.field("review_note").fill("Ready")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("“Run is lost after quitting” (open)")
        expect(self.field("asset_reason")).to_have_count(0)
        self.field("issue_reason").fill("Fixed in the day-one patch")
        self.save()
        expect(self.form()).to_be_hidden()
        article.get_by_role("button", name="History").click()
        expect(article.locator("li")).to_contain_text(
            "Passed with unresolved critical issues: Run is lost after quitting (open)"
        )
        expect(article.locator("li")).to_contain_text("Reason: Fixed in the day-one patch")
        warning = section.get_by_text("is passed, with one unresolved critical issue now.")
        expect(warning).to_be_visible()

        self.nav("Issues")
        self.click("Edit: Run is lost after quitting")
        self.field("status").select_option("verified")
        self.save()
        expect(self.field("verification")).to_have_attribute("aria-invalid", "true")
        self.field("verification").fill("Ten runs on build 1.0.1")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(critical).to_have_count(0)
        status = self.page.get_by_label("Filter by status")
        status.select_option("unresolved")
        expect(rows).to_have_count(0)
        status.select_option("verified")
        expect(rows).to_have_count(1)
        self.click("Edit: Run is lost after quitting")
        self.click("Archive issue")
        self.ask().get_by_role("button", name="Archive issue").click()
        expect(self.page.locator("#formerror")).to_contain_text("Other issues are duplicates of this one")
        self.form().get_by_role("button", name="Cancel").click()
        status.select_option("duplicates")
        self.click("Edit: Autosave missing")
        self.click("Archive issue")
        self.ask().get_by_role("button", name="Archive issue").click()
        expect(self.notice()).to_have_text("Archived “Autosave missing”.")
        expect(rows).to_have_count(0)
        self.nav("Roadmap")
        expect(section).to_contain_text(
            "checks the rights of assets, critical issues and the release checklist before it can pass."
        )
        expect(warning).to_have_count(0)


class PlaytestSessions(E2ECase):
    """LC-13b: observed apart from reported, the sample size, linked issues, and a report read before it is saved."""

    def save(self):
        self.form().get_by_role("button", name="Save").click()

    def test_plan_record_and_report(self):
        self.new_project("Playtests")
        p = self.page.locator("#projects").input_value()
        self.api(f"v1/projects/{p}/issues", "POST", {"title": "Map has no legend", "severity": "major"})
        self.nav("Playtests")
        expect(self.page.get_by_text("No sessions yet.")).to_be_visible()
        expect(self.page.get_by_role("region", name="Sample: all builds")).to_have_count(0)
        self.click("New session")
        self.field("hypothesis").fill("Do they find the map?")
        self.field("build").fill("0.4")
        self.save()
        expect(self.form()).to_be_hidden()
        rows = self.page.get_by_role("region", name="Playtest sessions").locator("tbody tr")
        expect(rows.first).to_contain_text("Planned")
        sample = self.page.get_by_role("region", name="Sample: all builds")
        expect(sample).to_contain_text("0 sessions with 0 testers")

        # It took place: a name is refused as a code, and nothing typed is lost.
        self.click("Edit: planned session")
        self.field("session_date").fill("2026-05-04")
        self.field("tester_code").fill("Anna")
        self.field("observed").fill("Anna got lost\n<b>twice</b>")
        self.field("reported").fill("It was easy")
        self.field("replay").select_option("no")
        self.field("rating").select_option("4")
        self.field("issue_ids").select_option(label="Map has no legend (Major, Open)")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("not a name")
        expect(self.field("tester_code")).to_have_attribute("aria-invalid", "true")
        self.field("tester_code").fill("T-07")
        self.save()
        expect(self.form()).to_be_hidden()
        cells = rows.first.locator("td")
        expect(cells.nth(2)).to_contain_text("<b>twice</b>")
        expect(cells.nth(2)).to_contain_text("Played again unasked: no")
        expect(cells.nth(2)).not_to_contain_text("easy")
        expect(cells.nth(3)).to_contain_text("It was easy")
        expect(cells.nth(3)).to_contain_text("Rating: 4 of 5")
        expect(cells.nth(4)).to_contain_text("Map has no legend (Major, Open)")
        expect(sample).to_contain_text("1 session with 1 tester")
        expect(sample).to_contain_text("0 of 1, noted in 1 of 1 sessions")
        expect(sample).to_contain_text("4 from 1 session, noted in 1 of 1 sessions")
        expect(sample).to_contain_text("Not noted")  # the time played

        # Without a consent note there is nothing to report.
        missing = self.page.get_by_text("Sessions without a consent note: 1.")
        expect(missing).to_be_visible()
        report = self.page.get_by_role("region", name="Redacted report: all builds")
        report.get_by_role("button", name="Make report").click()
        expect(report.get_by_role("alert")).to_contain_text("no session with a consent note")
        self.click("Edit: T-07, 2026-05-04")
        self.field("consent_note").fill("Agreed on paper")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(missing).to_have_count(0)

        report.get_by_role("button", name="Make report").click()
        text = report.get_by_role("region", name="Report", exact=True)
        expect(text).to_contain_text("Anna got lost")
        expect(text).to_contain_text("Tester 1, 2026-05, build 0.4")
        words = report.get_by_label("Names and other words to remove")
        words.fill("Anna\nBerta")
        expect(text).to_have_count(0)  # it no longer answers what is on the screen
        report.get_by_role("button", name="Make report").click()
        expect(text).to_contain_text("[removed] got lost")
        expect(report).to_contain_text("1 passage removed")
        expect(report).to_contain_text("Not found, perhaps spelled differently: Berta.")
        shown = text.locator("pre").text_content()
        with self.page.expect_download() as download:
            report.get_by_role("button", name="Save report").click()
        self.assertRegex(download.value.suggested_filename, r"^playtest-report-\d{8}\.txt$")
        saved = pathlib.Path(download.value.path()).read_bytes().decode("utf-8")
        self.assertEqual(saved, shown)
        for secret in ("Anna", "T-07", "2026-05-04", "Agreed on paper"):
            self.assertNotIn(secret, saved)

        # The sample, the list and the report follow the build.
        body = {"session_date": "2026-05-05", "tester_code": "T-08", "build": "0.5"}
        self.api(f"v1/projects/{p}/playtests", "POST", body)
        self.page.reload()
        expect(sample).to_contain_text("2 sessions with 2 testers")
        self.page.get_by_label("Filter by build").select_option("0.5")
        expect(self.page.get_by_role("region", name="Sample: build 0.5")).to_contain_text("1 session with 1 tester")
        expect(self.page.get_by_role("region", name="Redacted report: build 0.5")).to_be_visible()
        expect(rows).to_have_count(1)
        self.click("Edit: T-08, 2026-05-05")
        self.click("Archive session")
        self.ask().get_by_role("button", name="Archive session").click()
        expect(self.notice()).to_have_text("Archived a session (T-08, 2026-05-05).")
        expect(rows).to_have_count(0)


class FeedbackReview(E2ECase):
    """LC-13c: the original text kept, duplicates asked about, a review by hand, and a task only on request."""

    def save(self):
        self.form().get_by_role("button", name="Save").click()

    def test_record_review_and_make_a_task(self):
        self.new_project("Feedback")
        p = self.page.locator("#projects").input_value()
        self.api(f"v1/projects/{p}/issues", "POST", {"title": "Turn ends by accident", "severity": "critical"})
        self.nav("Feedback")
        expect(self.page.get_by_text("No feedback yet.")).to_be_visible()
        self.click("New theme")
        self.field("title").fill("Ending a turn")
        self.save()
        expect(self.form()).to_be_hidden()

        text = "Great game!\n<b>I lost my run</b> after accidentally ending turn."
        self.click("New feedback")
        self.field("original_text").fill(text)
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("source")
        self.field("source").fill("Steam review")
        self.field("received_date").fill("2026-05-04")
        self.save()
        expect(self.form()).to_be_hidden()
        reports = self.page.locator("#view article")
        expect(reports).to_have_count(1)
        expect(reports.first.locator("pre")).to_have_text(text)  # shown as text, never as HTML
        expect(reports.first).to_contain_text("Not reviewed")

        # The same text again: the user decides, and cancelling keeps what was typed.
        self.click("New feedback")
        self.field("original_text").fill(text.upper())
        self.field("source").fill("Discord")
        self.save()
        expect(self.ask()).to_contain_text("already recorded (Steam review, 2026-05-04)")
        self.ask().get_by_role("button", name="Cancel").click()
        expect(self.form()).to_be_visible()
        expect(self.field("original_text")).to_have_value(text.upper())
        expect(reports).to_have_count(1)
        self.save()
        self.ask().get_by_role("button", name="Add as another report").click()
        expect(self.form()).to_be_hidden()
        expect(reports).to_have_count(2)

        # The review: the original can be read in the form, but not changed.
        steam = self.page.get_by_role("article", name="Steam review, Great game!")
        expect(steam).to_contain_text("Same text in 1 other report.")
        steam.get_by_role("button", name="Review:").click()
        expect(self.field("original_text")).to_have_value(text)
        expect(self.field("original_text")).not_to_be_editable()
        self.form().get_by_label("Bug").check()
        self.form().get_by_label("Praise").check()
        self.field("sentiment").select_option("positive")
        self.field("severity").select_option("critical")
        self.field("theme_ids").select_option(label="Ending a turn")
        self.field("status").select_option("approved")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("Enter the action")
        self.field("proposed_action").fill("Investigate a confirmation\nNot decided how")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(steam).to_contain_text("Bug, Praise · Positive · Severity: Critical")
        expect(steam).to_contain_text("no task or issue is linked yet")
        warning = self.page.get_by_text("Critical feedback without an issue: 1.")
        expect(warning).to_be_visible()
        self.assertEqual(self.items(f"v1/projects/{p}/tasks"), [], "a review never makes a task")
        theme = self.page.get_by_role("region", name="Themes").locator("tbody tr")
        expect(theme).to_contain_text("1 of 2")
        expect(theme).to_contain_text("Steam review: 1")

        # A task only when the user asks for it, and an issue by a link.
        steam.get_by_role("button", name="New task").click()
        expect(self.ask().locator("[name=value]")).to_have_value("Investigate a confirmation")
        self.ask().get_by_role("button", name="Make task").click()
        expect(self.notice()).to_have_text("Made the task “Investigate a confirmation”.")
        expect(steam).to_contain_text("Investigate a confirmation (not started)")
        self.assertEqual(len(self.items(f"v1/projects/{p}/tasks")), 1)
        steam.get_by_role("button", name="Review:").click()
        self.field("issue_ids").select_option(label="Turn ends by accident (Critical, Open)")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(steam).to_contain_text("Turn ends by accident (Critical, Open)")
        expect(warning).to_have_count(0)

        self.page.get_by_label("Filter by category").select_option("bug")
        expect(reports).to_have_count(1)
        self.page.get_by_label("Filter by category").select_option("")
        self.page.get_by_label("Filter by theme").select_option(label="Ending a turn")
        expect(reports).to_have_count(1)
        self.page.get_by_label("Filter by theme").select_option("")
        expect(reports).to_have_count(2)

        # Removing a text for privacy keeps the review.
        steam.get_by_role("button", name="Remove text").click()
        expect(self.ask().get_by_role("button", name="Cancel")).to_be_focused()
        self.ask().get_by_role("button", name="Remove text").click()
        expect(self.notice()).to_have_text("Removed the text of a report.")
        removed = self.page.get_by_role("article", name="Steam review, text removed")
        expect(removed).to_contain_text("The text was removed for privacy.")
        expect(removed).to_contain_text("Bug, Praise")
        expect(theme).to_contain_text("1 of 2")
        self.assertFalse(any("lost my run" in x["original_text"] for x in self.items(f"v1/projects/{p}/feedback")))

        self.page.get_by_role("article", name="Discord").get_by_role("button", name="Details").click()
        self.click("Archive report")
        self.ask().get_by_role("button", name="Archive report").click()
        expect(reports).to_have_count(1)


class AiSuggestions(E2ECase):
    """LC-14a: the user sees the text, takes it to an AI, and pastes the answer, which is only a suggestion."""

    def test_ask_paste_use_and_reject(self):
        requests = []
        self.page.on("request", lambda r: requests.append(r.url))
        self.new_project("Suggestions")
        p = self.page.locator("#projects").input_value()
        text = "I lost my run. Ask Anna Lee!\n<b>Great game</b> otherwise."
        body = {"source": "Email", "original_text": text, "author_label": "Anna Lee", "visibility": "private"}
        i = self.api(f"v1/projects/{p}/feedback", "POST", body)["id"]
        self.api(f"v1/projects/{p}/feedback/{i}", "PATCH", {"sentiment": "negative", "revision": 1})
        self.nav("Feedback")
        report = self.page.get_by_role("article", name="Email, I lost my run")

        # The author is offered as a word to remove, and the form shows what the AI gets.
        report.get_by_role("button", name="Ask an AI").click()
        expect(self.field("remove")).to_have_value("Anna Lee")
        self.field("remove").fill("Anna Lee\nBob")
        self.click("Show the text")
        sent = self.field("sent")
        expect(sent).to_have_value(re.compile(r"I lost my run\. Ask \[removed\]!\\n<b>Great game</b> otherwise\."))
        expect(sent).not_to_be_editable()
        left = self.form().get_by_role("region", name="Report for the AI")
        expect(left).to_have_text('"I lost my run. Ask [removed]!' + '\\n<b>Great game</b> otherwise."')
        expect(self.form()).to_contain_text("1 passage removed. Not found, perhaps spelled differently: Bob.")
        expect(self.form()).to_contain_text("written to you in private")
        self.page.evaluate(
            "() => { navigator.clipboard.writeText = t => { window.copied = t; return Promise.resolve() } }"
        )
        self.click("Copy text")
        expect(self.form().get_by_text("Copied.")).to_be_visible()
        self.assertEqual(self.page.evaluate("() => window.copied"), sent.input_value())

        # An answer that cannot be used stays in the form, with the reason.
        answer = {
            "summary": "A run was lost. <img src=x onerror=alert(1)>",
            "sentiment": "mixed",
            "categories": ["bug"],
            "evidence": ["I lost my run."],
            "issue_hypothesis": None,
            "proposed_action": "Look into lost runs",
            "severity": "critical",
            "confidence": "low",
            "uncertainty": "How the run was lost.",
        }
        self.field("provider").fill("Some AI")
        self.field("answer").fill(json.dumps({**answer, "evidence": ["I lost my save."]}))
        self.click("Check and keep answer")
        expect(self.page.locator("#formerror")).to_contain_text("excerpt 1 under “evidence” is not in the text")
        expect(self.field("answer")).to_be_focused()
        self.click("Change the words")
        expect(self.ask()).to_contain_text("What you entered here is lost")
        self.ask().get_by_role("button", name="Cancel").click()
        expect(self.field("provider")).to_have_value("Some AI")
        self.click("Change the words")
        self.ask().get_by_role("button", name="Discard answer").click()
        expect(self.field("remove")).to_have_value("Anna Lee\nBob")
        self.field("remove").fill("Anna Lee")
        self.click("Show the text")
        expect(self.form()).not_to_contain_text("Not found")
        self.field("provider").fill("Some AI")
        self.field("answer").fill("```json\n" + json.dumps(answer) + "\n```")
        self.click("Check and keep answer")
        expect(self.form()).to_be_hidden()
        expect(report.get_by_text("Suggestion by an AI: not decided")).to_be_visible()
        expect(report).to_contain_text("<img src=x onerror=alert(1)>")  # shown as text
        expect(report).to_contain_text("“I lost my run.”")
        stored = self.api(f"v1/projects/{p}/feedback/{i}")
        self.assertEqual((stored["status"], stored["severity"], stored["sentiment"]), ("new", None, "negative"))

        # The review starts with the suggestion, but keeps what the user had judged. Cancelling changes nothing.
        report.get_by_role("button", name="Use in review").click()
        expect(self.form()).to_contain_text(
            "Filled in from the suggestion of an AI: categories, severity, proposed action, status."
        )
        expect(self.field("sentiment")).to_have_value("negative")
        expect(self.field("severity")).to_have_value("critical")
        expect(self.field("status")).to_have_value("proposed")
        expect(self.form().get_by_label("Bug")).to_be_checked()
        self.form().get_by_role("button", name="Cancel").click()
        expect(self.form()).to_be_hidden()
        self.assertIsNone(self.api(f"v1/projects/{p}/feedback/{i}")["severity"])
        report.get_by_role("button", name="Use in review").click()
        self.field("severity").select_option("major")
        self.form().get_by_role("button", name="Save").click()
        expect(self.form()).to_be_hidden()
        expect(report.get_by_text("Suggestion by an AI: used in your review")).to_be_visible()
        expect(report).to_contain_text("Bug · Negative · Severity: Major")
        self.assertEqual(self.items(f"v1/projects/{p}/tasks"), [])

        # A second answer stands beside the first, and can be rejected.
        report.get_by_role("button", name="Ask an AI").click()
        self.click("Show the text")
        self.field("provider").fill("Some AI")
        self.field("answer").fill(json.dumps({**answer, "summary": "Another view."}))
        self.click("Check and keep answer")
        expect(self.form()).to_be_hidden()
        report.get_by_role("button", name="Reject").click()
        expect(self.notice()).to_have_text("Rejected the suggestion. It stays with the report.")
        expect(report.get_by_text("Suggestion by an AI: rejected")).to_be_visible()
        expect(report.locator("details")).to_have_count(2)
        self.assertEqual([u for u in requests if not u.startswith(self.server.origin)], [])


class KeyboardAndAccessibility(E2ECase):
    """LC-04 keyboard navigation: skip link, page navigation, forms and dialogs without a mouse."""

    def test_keyboard_only_flow(self):
        kb = self.page.keyboard
        # The skip link is the first stop in the tab order, just before the project switcher.
        self.page.locator("#projects").focus()
        kb.press("Shift+Tab")
        expect(self.page.locator(".skip")).to_be_focused()
        expect(self.page.locator(".skip")).to_be_in_viewport()
        kb.press("Enter")
        expect(self.page.locator("#view h1")).to_be_focused()
        self.assertFalse(self.page.url.endswith("#view"), "the skip link does not change the address")

        # New project, entirely from the keyboard.
        self.page.get_by_role("button", name="New project").focus()
        kb.press("Enter")
        expect(self.page.get_by_role("dialog", name="New project")).to_be_visible()
        expect(self.field("name")).to_be_focused()
        kb.type("Keyboard project")
        kb.press("Enter")
        expect(self.form()).to_be_hidden()
        expect(self.page.locator("#projects option:checked")).to_have_text("Keyboard project")

        # Page navigation moves focus to the page heading and marks the current page.
        self.page.locator("#nav").get_by_role("button", name="Tasks").focus()
        kb.press("Enter")
        expect(self.page.locator("#view h1")).to_be_focused()
        expect(self.page.locator("#nav [aria-current=page]")).to_have_text("Tasks")

        # Tab reaches New task; Escape on a changed form asks, with Cancel focused.
        kb.press("Tab")
        expect(self.page.get_by_role("button", name="New task")).to_be_focused()
        kb.press("Enter")
        expect(self.page.get_by_role("dialog", name="New task")).to_be_visible()
        kb.type("Draft")
        kb.press("Escape")
        expect(self.page.get_by_role("dialog", name="Discard changes?")).to_be_visible()
        expect(self.ask().get_by_role("button", name="Cancel")).to_be_focused()
        kb.press("Enter")
        expect(self.ask()).to_be_hidden()
        expect(self.field("title")).to_have_value("Draft")
        kb.press("Escape")
        expect(self.ask()).to_be_visible()
        kb.press("Tab")
        expect(self.ask().get_by_role("button", name="Discard changes")).to_be_focused()
        kb.press("Enter")
        expect(self.form()).to_be_hidden()
        expect(self.page.get_by_text("Showing 0 of 0 tasks")).to_be_visible()

    def test_focus_ring_is_visible_and_layout_fits_narrow_window(self):
        self.page.get_by_role("button", name="New project").focus()
        self.page.keyboard.press("Shift+Tab")
        self.page.keyboard.press("Tab")
        outline = self.page.evaluate("getComputedStyle(document.activeElement).outlineStyle")
        self.assertEqual(outline, "solid")
        # 640 px wide is a 1280 px window at 200% zoom: nothing scrolls sideways.
        self.page.set_viewport_size({"width": 640, "height": 800})
        self.nav("Tasks")
        width = self.page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        self.assertLessEqual(width[0], width[1])


class ReleaseReadiness(E2ECase):
    """LC-15b: a planned day is not a release, what blocks the release is listed, and an open check stops the gate."""

    def save(self, name="Save"):
        self.form().get_by_role("button", name=name, exact=True).click()

    def test_plan_checklist_gate_and_release(self):
        today = datetime.date.today()
        planned, released = ((today - datetime.timedelta(days=n)).isoformat() for n in (5, 3))
        self.new_project("Release")
        url = f"v1/projects/{self.page.locator('#projects').input_value()}"
        gate = self.api(f"{url}/milestones", "POST", {"title": "Public release"})["id"]
        self.api(f"{url}/tasks", "POST", {"title": "Support review", "relative_days": 30})
        self.api(f"{url}/assets", "POST", {"name": "Main font"})
        self.api(f"{url}/issues", "POST", {"title": "Save is lost", "severity": "critical"})
        self.nav("Release")
        blocks = self.page.get_by_role("region", name="What blocks the release")
        expect(blocks).to_contain_text("Unresolved critical issues: 1")
        expect(blocks).to_contain_text("Main font (unknown)")
        section = self.page.get_by_role("region", name="Release gate")
        expect(section).to_contain_text("No release gate is chosen")
        section.get_by_role("button", name="Choose release gate").click()
        self.field("release_gate_id").select_option(gate)
        self.save()
        expect(section).to_contain_text("Public release")

        # The checklist: done needs evidence, and nothing typed is lost.
        self.click("New check")
        self.field("title").fill("Old saves load")
        self.field("status").select_option("done")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("Say what shows that this check is done")
        expect(self.field("evidence")).to_have_attribute("aria-invalid", "true")
        self.field("status").select_option("open")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(blocks).to_contain_text("Required checks still open: 1")
        rows = self.page.get_by_role("region", name="Checks", exact=True).locator("tbody tr")
        expect(rows).to_have_count(1)
        section.get_by_role("button", name="Review").click()
        expect(self.form()).to_contain_text("This gate cannot pass yet.")
        self.field("decision").select_option("passed")
        self.field("evidence").fill("Build 1.0")
        self.field("review_note").fill("Go")
        self.field("asset_reason").fill("Bought, receipt to come")
        self.field("issue_reason").fill("Fixed on day one")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text(
            "Required release checks are still open: “Old saves load”"
        )
        self.form().get_by_role("button", name="Cancel").click()
        self.ask().get_by_role("button", name="Discard changes").click()
        self.click("Edit: Old saves load")
        self.field("status").select_option("waived")
        self.field("waiver_note").fill("First release, no old saves")
        self.save()
        expect(rows.first).to_contain_text("Waived")
        expect(blocks).not_to_contain_text("Required checks still open")
        section.get_by_role("button", name="Review").click()
        self.field("decision").select_option("passed")
        self.field("evidence").fill("Build 1.0")
        self.field("review_note").fill("Go")
        self.field("asset_reason").fill("Bought, receipt to come")
        self.field("issue_reason").fill("Fixed on day one")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(section).to_contain_text(
            "is passed, with one asset without cleared rights and one unresolved critical issue now."
        )

        # A planned day that has passed is asked about, never taken for the release.
        release = self.page.locator("#release")
        self.click("Plan release day")
        self.field("day").fill(planned)
        self.save("Show changes")
        self.ask().get_by_role("button", name="Set planned day").click()
        expect(release).to_contain_text(f"The planned release day {planned} has passed.")
        self.assertIsNone(self.api(url)["actual_release_date"])
        self.nav("Overview")
        expect(self.page.locator("#view")).to_contain_text(f"The planned release day {planned} has passed.")
        expect(self.page.locator(".stats")).to_contain_text("Planned release")
        self.nav("Release")
        self.click("Record release")
        expect(self.field("day")).to_have_value(planned)
        self.field("day").fill((today + datetime.timedelta(days=2)).isoformat())
        self.save("Show changes")
        expect(self.page.locator("#formerror")).to_contain_text("This day has not come yet")
        self.field("day").fill(released)
        self.save("Show changes")
        expect(self.ask()).to_contain_text(f"Record that the game was released on {released}?")
        expect(self.ask()).to_contain_text("“Support review”")
        self.ask().get_by_role("button", name="Record release").click()
        expect(self.notice()).to_have_text(f"Release recorded for {released}. Dates changed: 1.")
        expect(release).to_contain_text(f"Released on {released}. Planned release day: {planned}.")
        expect(release.get_by_role("button", name="Change planned day")).to_have_count(0)
        self.click("Correct release")
        self.field("day").fill("")
        self.save("Show changes")
        self.ask().get_by_role("button", name="Take back release").click()
        expect(self.notice()).to_contain_text("Release taken back.")
        expect(release).to_contain_text(f"Planned release day: {planned}")
        self.nav("Roadmap")
        card = self.page.locator("#view article").filter(has_text="Public release")
        card.get_by_role("button", name="History").click()
        expect(card).to_contain_text("Passed with waived release checks: Old saves load (First release, no old saves)")


class LaunchAndSupport(E2ECase):
    """LC-15c: launch steps and support reviews get their day from the release, and show when it has passed."""

    def save(self, name="Save"):
        self.form().get_by_role("button", name=name, exact=True).click()

    def test_steps_reviews_release_and_calendar(self):
        today = datetime.date.today()
        day = lambda n: (today + datetime.timedelta(days=n)).isoformat()  # noqa: E731
        self.new_project("Launch")
        url = f"v1/projects/{self.page.locator('#projects').input_value()}"
        self.nav("Release")
        launch = self.page.get_by_role("region", name="Launch-day checklist")
        support = self.page.get_by_role("region", name="Support reviews")
        expect(launch).to_contain_text("No steps yet.")
        for title, days in (("Press the release button", None), ("Upload the build", "-1")):
            self.click("New launch step")
            self.field("title").fill(title)
            if days:
                self.field("relative_days").fill(days)
            self.save()
            expect(self.form()).to_be_hidden()
        rows = launch.locator("tbody tr")
        expect(rows).to_have_count(2)
        expect(rows.first).to_contain_text("Upload the build")
        expect(rows.first).to_contain_text("1 day before release")
        expect(rows.last).to_contain_text("On release day")

        # A review belongs after the release, and what was typed stays.
        self.click("New support review")
        self.field("title").fill("Crash reports")
        self.field("relative_days").fill("0")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("at least 1 day after the release")
        self.field("relative_days").fill("1")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(support).to_contain_text("1 day after release")

        # The preview of the release names them, and nothing has a day before it is confirmed.
        self.click("Record release")
        self.field("day").fill(day(-2))
        self.save("Show changes")
        expect(self.ask()).to_contain_text("3 dates change:")
        expect(self.ask()).to_contain_text(f"Launch step “Upload the build”: no date → {day(-3)}")
        expect(self.ask()).to_contain_text(f"Support review “Crash reports”: no date → {day(-1)}")
        self.ask().get_by_role("button", name="Record release").click()
        expect(self.notice()).to_have_text(f"Release recorded for {day(-2)}. Dates changed: 3.")
        expect(support).to_contain_text(day(-1))
        expect(support).to_contain_text("Day passed")

        # One press for a launch step; a review needs what it found.
        self.click("Done: Upload the build")
        expect(self.notice()).to_have_text("Done: “Upload the build”.")
        expect(self.page.get_by_role("button", name="Done: Upload the build")).to_have_count(0)
        expect(rows.first).not_to_contain_text("Day passed")
        self.nav("Overview")
        view = self.page.locator("#view")
        expect(view).to_contain_text("One launch step is still open after its day.")
        expect(view).to_contain_text("One support review is still open after its day.")
        self.nav("Calendar")
        calendar = self.page.locator("#calendar")
        calendar.get_by_text("Agenda", exact=True).click()
        entry = calendar.get_by_text("Support review: Crash reports, 1 day after release")
        if day(-1)[:7] != day(0)[:7]:
            self.click("Previous Month")
        entry.click()
        self.field("status").select_option("done")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("Say what this review found")
        self.field("evidence").fill("Two crashes, both known")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(entry).to_have_count(0)
        found = self.items(f"{url}/release-checks?kind=support")
        self.assertEqual([(x["status"], x["evidence"]) for x in found], [("done", "Two crashes, both known")])


class AnalyticsObservations(E2ECase):
    """LC-15a: not known is not zero, rates with their denominator, a chart that the keyboard reads, and an import in
    which every row is accounted for."""

    def save(self):
        self.form().get_by_role("button", name="Save").click()

    def test_record_chart_and_import(self):
        self.new_project("Analytics")
        self.nav("Analytics")
        expect(self.page.get_by_text("No observations yet.")).to_be_visible()
        self.click("New observation")
        self.field("metric").fill("Wishlist additions")
        self.field("source").fill("Synthetic Store")
        self.field("observed_date").fill("2025-03-01")
        self.field("value").fill("1,200")
        self.field("unit").fill("wishlists")
        self.field("denominator").fill("1000")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("enter a plain number such as 1234.5")
        self.field("value").fill("1200")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("Say what the value is counted from")
        expect(self.field("denominator_unit")).to_have_attribute("aria-invalid", "true")
        self.field("denominator_unit").fill("visits")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("it must be from 0 to 1000")
        self.field("value").fill("120")
        self.save()
        expect(self.form()).to_be_hidden()
        rows = self.page.get_by_role("region", name="Observations", exact=True).locator("tbody tr")
        expect(rows).to_have_count(1)
        expect(rows.first).to_contain_text("12% of 1,000 visits")

        # A file with other headings: the columns are chosen, the rest is the same for every row.
        box = self.page.get_by_role("region", name="Import a CSV file")
        lines = ["Day;Adds;Seen", "2025-03-01;120;1000", "2025-03-02;;900", "2025-03-03;90;900", "04.03.2025;1;1"]
        file = {"name": "adds.csv", "mimeType": "text/csv", "buffer": "\n".join(lines).encode()}
        chooser = box.get_by_label("CSV file, at most 1 MB and 5,000 rows")
        chooser.set_input_files(file)
        expect(box.get_by_role("alert")).to_have_text("Say where these come from: Value, Metric, Unit, Source")
        box.locator("[name=value]").select_option("Adds")
        box.get_by_label("Metric for every row").fill("wishlist ADDITIONS")
        box.get_by_label("Unit for every row").fill("wishlists")
        box.get_by_label("Source for every row").fill("Synthetic Store")
        box.locator("[name=denominator]").select_option("Seen")
        box.locator("[name=denominator_unit]").select_option(label="The same for every row")
        box.get_by_label("Counted from: what for every row").fill("visits")
        box.get_by_role("button", name="Check file").click()
        status = box.get_by_role("status")
        expect(status).to_contain_text("4 rows: 2 new (1 without a value), 1 already there, 1 rejected.")
        rejected = box.get_by_role("region", name="Rejected rows").locator("tbody tr")
        expect(rejected).to_have_text(
            ["5observed date: write the day as year-month-day, such as 2031-04-3004.03.2025 | 1 | 1"]
        )
        expect(rows).to_have_count(1)  # nothing is imported yet
        go = box.get_by_role("button", name="Import 2 observations and leave out 1 rejected row")
        box.get_by_label("Unit for every row").fill("adds")
        expect(go).to_have_count(0)  # the check no longer answers what is on the screen
        box.get_by_label("Unit for every row").fill("wishlists")
        go.click()
        expect(self.notice()).to_contain_text("Imported 2 observations (1 already there, 1 rejected and left out).")
        expect(rows).to_have_count(3)
        expect(rows.nth(1)).to_contain_text("Not known")
        expect(rows.nth(1)).to_contain_text("No rate: value not known, 900 visits")

        # The chart has a gap, not a zero, and the arrow keys read it.
        panel = self.page.get_by_role("region", name="Wishlist additions")
        expect(panel).to_contain_text("Not known: 1 of 3 observations. The line has a gap there.")
        expect(panel.locator("polyline")).to_have_count(2)
        panel.get_by_role("button", name="Rate").click()
        chart = panel.get_by_role("group", name="Chart of Wishlist additions, wishlists out of visits, in percent")
        chart.focus()
        expect(chart.get_by_role("status")).to_have_text("10% of 900 visits2025-03-03")
        self.page.keyboard.press("ArrowLeft")
        expect(chart.get_by_role("status")).to_contain_text("No rate: value not known")
        self.page.keyboard.press("Home")
        expect(chart.get_by_role("status")).to_contain_text("12% of 1,000 visits")

        # The same file again adds nothing.
        chooser.set_input_files(file)
        expect(box.get_by_role("heading", name="Columns of “adds.csv”")).to_be_visible()
        box.get_by_role("button", name="Cancel import").click()
        self.click("Edit: Wishlist additions, 2025-03-02")
        self.click("Archive observation")
        self.ask().get_by_role("button", name="Archive observation").click()
        expect(self.notice()).to_contain_text("Archived an observation")
        expect(rows).to_have_count(2)
        self.page.set_viewport_size({"width": 640, "height": 800})
        width = self.page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        self.assertLessEqual(width[0], width[1])


class TimeTracking(E2ECase):
    """LC-16a: a timer that a reload does not stop, sessions by hand, and a warning about two at the same time."""

    def save(self):
        self.form().get_by_role("button", name="Save").click()

    def fill(self, **values):
        for name, value in values.items():
            self.field(name).fill(value)

    def test_the_timer_does_not_wait_for_the_tasks(self):
        self.new_project("Many tasks")
        p = self.page.locator("#projects").input_value()
        self.api(f"v1/projects/{p}/tasks", "POST", {"title": "Draw the map"})
        held = []
        self.page.route("**/tasks?open=true*", lambda route: held.append(route))
        self.nav("Time")
        timer = self.page.get_by_role("region", name="Timer")
        choice = timer.get_by_label("Task for the timer")
        expect(choice.locator("option")).to_have_text(["No task (the list is loading…)"])
        expect(timer.get_by_role("button", name="Start timer")).to_be_enabled()
        self.assertEqual(len(held), 1)
        held[0].continue_()
        expect(choice.locator("option")).to_have_text(["No task", "Draw the map"])

    def test_timer_sessions_and_overlaps(self):
        self.new_project("Timed")
        p = self.page.locator("#projects").input_value()
        self.api(f"v1/projects/{p}/tasks", "POST", {"title": "Draw the map", "estimate_minutes": 120})
        self.nav("Time")
        expect(self.page.get_by_text("No time recorded in this period.")).to_be_visible()
        timer = self.page.get_by_role("region", name="Timer")
        timer.get_by_label("Task for the timer").select_option("Draw the map")
        timer.get_by_label("Note for the timer").fill("<b>legend</b>")
        self.click("Start timer")
        expect(timer).to_contain_text("Draw the map: <b>legend</b>")

        # A reload and another tab show the same timer, and neither can start a second one.
        self.page.reload()
        expect(timer.get_by_role("heading", name="Timer: running")).to_be_visible()
        other = self.context.new_page()
        self.addCleanup(other.close)
        other.goto(self.server.origin + "/")
        expect(other.get_by_role("button", name="Stop timer")).to_be_visible()
        expect(other.get_by_role("button", name="Start timer")).to_have_count(0)

        # The start is corrected; the time counts from what is stored.
        self.click("Edit timer")
        began = datetime.datetime.now() - datetime.timedelta(minutes=90)
        self.fill(day=f"{began:%Y-%m-%d}", start_local=f"{began:%H:%M}")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(timer.locator("strong")).to_have_text(re.compile(r"^1:3[0-2]$"))
        self.nav("Overview")
        expect(self.page.locator("#view")).to_contain_text("The timer has been running since")
        self.nav("Time")
        # The other tab has the timer as it was before the correction: it is told so, and nothing is recorded.
        other.get_by_role("button", name="Stop timer").click()
        expect(other.locator("#notice")).to_contain_text("changed elsewhere")
        self.click("Stop timer")
        expect(self.notice()).to_have_text(re.compile(r"^Recorded 1:3[0-2]\.$"))
        expect(timer.get_by_role("heading", name="Timer: not running")).to_be_visible()
        self.page.get_by_label("Period").select_option("All time")
        rows = self.page.get_by_role("region", name="Sessions", exact=True).locator("tbody tr")
        expect(rows).to_have_count(1)
        task = self.page.get_by_role("region", name="Time by task").locator("tbody tr")
        expect(task).to_contain_text("Draw the map")
        expect(task).to_contain_text("2:00")  # the estimate

        # By hand: what is wrong is said in the form, and nothing typed is lost.
        self.click("New session")
        self.fill(day="2026-05-04", start_local="14:00", end_local="13:00", duration_minutes="a lot")
        self.save()
        expect(self.form()).to_contain_text("Enter the hours worked as 12.5 or 12:30")
        self.fill(duration_minutes="1:30")
        self.save()
        expect(self.page.locator("#formerror")).to_contain_text("past midnight")
        expect(self.field("end_local")).to_be_focused()
        self.fill(end_local="16:00")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(rows).to_have_count(2)
        expect(rows.nth(1)).to_contain_text("2026-05-04, 14:00 to 16:00")
        expect(rows.nth(1).locator("td").nth(1)).to_have_text("1:30")

        # Two at the same time: a question first, and Cancel goes back to the form.
        self.click("New session")
        self.fill(day="2026-05-04", start_local="15:30", end_local="17:00", notes="Also this")
        self.save()
        expect(self.ask()).to_contain_text("2026-05-04 14:00 to 2026-05-04 16:00")
        expect(self.ask().get_by_role("button", name="Cancel")).to_be_focused()
        self.ask().get_by_role("button", name="Cancel").click()
        expect(self.field("notes")).to_have_value("Also this")
        self.assertEqual(self.api(f"v1/projects/{p}/time-sessions")["total"], 2)
        self.save()
        self.ask().get_by_role("button", name="Save anyway").click()
        expect(self.form()).to_be_hidden()
        expect(rows).to_have_count(3)
        expect(rows.nth(1)).to_contain_text("Shares time with 2026-05-04, 14:00 to 16:00")
        expect(rows.nth(2)).to_contain_text("Shares time with 2026-05-04, 15:30 to 17:00")
        total = self.page.get_by_role("region", name="Recorded: All time")
        expect(total).to_contain_text("2 sessions at the same time as another")

        # An edit of the note asks nothing and keeps the break. Archiving ends the overlap.
        self.click("Edit: 2026-05-04, 14:00 to 16:00")
        expect(self.field("duration_minutes")).to_have_value("1:30")
        self.field("notes").fill("With a break")
        self.save()
        expect(self.form()).to_be_hidden()
        expect(rows.nth(2)).to_contain_text("With a break")
        expect(rows.nth(2).locator("td").nth(1)).to_have_text("1:30")
        self.click("Edit: 2026-05-04, 15:30 to 17:00")
        self.click("Archive session")
        self.ask().get_by_role("button", name="Archive session").click()
        expect(self.notice()).to_have_text("Archived a session (2026-05-04, 15:30 to 17:00).")
        expect(rows).to_have_count(2)
        expect(total).not_to_contain_text("at the same time")

        # Only a day, and a timer that is discarded.
        self.click("New session")
        self.fill(day="2026-05-03", duration_minutes="0.75")
        self.save()
        expect(rows.nth(2)).to_contain_text("2026-05-03")
        expect(rows.nth(2).locator("td").nth(1)).to_have_text("0:45")
        self.click("Start timer")
        self.click("Discard timer")
        self.ask().get_by_role("button", name="Discard timer").click()
        expect(self.notice()).to_have_text("Discarded the timer.")
        expect(rows).to_have_count(3)
        self.page.get_by_label("Search sessions").fill("with a BREAK")
        expect(rows).to_have_count(1)
        self.page.set_viewport_size({"width": 640, "height": 800})
        width = self.page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        self.assertLessEqual(width[0], width[1])

    def test_the_weekly_review_shows_the_time_but_leaves_the_hours_to_the_user(self):
        self.new_project("Timed week")
        p = self.page.locator("#projects").input_value()
        today = f"{datetime.date.today():%Y-%m-%d}"
        self.api(f"v1/projects/{p}/time-sessions", "POST", {"day": today, "duration_minutes": 45})
        self.nav("Reviews")
        self.click("New weekly review")
        self.save()
        view = self.page.locator("#view")
        expect(view).to_contain_text("0:45 on the Time page")
        self.click("Edit")
        expect(self.form().get_by_label("the Time page has 0:45")).to_have_value("")


class GithubImport(E2ECase):
    """LC-16b: a file from GitHub, what each item becomes, and a conflict that the user settles."""

    def send(self, *entries):
        file = {"name": "github.json", "mimeType": "application/json", "buffer": pages(list(entries))}
        self.box.get_by_label("File from GitHub (JSON)").set_input_files(file)

    def test_import_and_settle_a_conflict(self):
        self.new_project("Tracked")
        p = self.page.locator("#projects").input_value()
        self.nav("Issues")
        self.box = self.page.get_by_role("region", name="Import from GitHub")
        status = self.box.get_by_role("status")
        alpha = milestone(1)
        first = [issue(1, "<b>Map</b> has no legend"), issue(2, "Draw the map", labels=(), milestone=alpha), pull(3)]
        first.append(issue(4, "Old crash", **closed()))
        self.send(*first)
        expect(self.box).to_contain_text("example-studio/example-game: 3 issues and 1 milestone in “github.json”")
        expect(self.box).to_contain_text("1 pull request in the file will not be imported.")
        self.box.get_by_role("button", name="Check file").click()
        expect(self.box.get_by_role("alert")).to_contain_text("Choose what the issues without")
        self.box.get_by_label("Label “bug” (2)").select_option("Issue (a defect)")
        self.box.get_by_label("Issues without a rule").select_option("Task")
        self.box.get_by_role("button", name="Check file").click()
        expect(status).to_contain_text("3 new, 0 changed on GitHub, 0 the same, 1 left out. Nothing is imported yet.")
        # Another choice makes the answer out of date, so it cannot be imported any more.
        self.box.get_by_label("Closed on GitHub").select_option("Import too")
        expect(self.box.get_by_role("button", name="Import 3 new items")).to_have_count(0)
        self.box.get_by_role("button", name="Check file").click()
        new = self.box.get_by_role("region", name="New from GitHub").locator("tbody tr")
        expect(new).to_have_count(4)
        expect(new.nth(0)).to_contain_text("2031-04-30")
        expect(new.nth(1)).to_contain_text("<b>Map</b> has no legend")
        expect(new.nth(3)).to_contain_text("Fixed, not verified")
        issues = self.page.get_by_role("region", name="Issues", exact=True).locator("tbody tr")
        expect(issues).to_have_count(0)
        self.box.get_by_role("button", name="Import 4 new items").click()
        expect(self.notice()).to_contain_text(
            "2 issues, 1 task, 1 milestone; 0 items updated. Backup before the import"
        )
        expect(issues).to_have_count(2)

        # Changed on both sides. Mine stays unless I choose; a change only on GitHub is ticked in advance.
        found = {x["external_id"]: x for x in self.api(f"v1/projects/{p}/issues")["items"]}
        mine = {"title": "Legend missing", "revision": found["#1"]["revision"]}
        self.api(f"v1/projects/{p}/issues/{found['#1']['id']}", "PATCH", mine)
        later = "2031-03-01T10:00:00Z"
        self.send(
            issue(1, "Map needs a legend", body="Second report", updated_at=later),
            milestone(1, due_on="2031-06-15T07:00:00Z", updated_at=later),
        )
        expect(status).to_contain_text(
            "0 new, 2 changed on GitHub, 0 the same, 0 left out."
        )  # with the rules as before
        changes = self.box.get_by_role("region", name="Changed on GitHub").locator("tbody tr")
        expect(changes).to_have_count(3)
        ticks = {
            name: self.box.get_by_label(f"Take from GitHub: {name} of") for name in ("Title", "Text", "Target day")
        }
        expect(changes.filter(has_text="Target day of M1")).to_contain_text("2031-06-15")
        expect(changes.filter(has_text="Title of #1")).to_contain_text("Conflict: also changed here")
        expect(ticks["Title"]).not_to_be_checked()
        expect(ticks["Target day"]).not_to_be_checked()
        expect(ticks["Text"]).to_be_checked()
        ticks["Text"].uncheck()
        expect(self.box.get_by_role("button", name="Keep everything else as it is here")).to_be_visible()
        ticks["Text"].check()
        ticks["Title"].focus()
        self.page.keyboard.press("Space")
        self.box.get_by_role("button", name="Take 2 changes").click()
        expect(self.notice()).to_contain_text("; 1 item updated")
        expect(issues.filter(has_text="Map needs a legend")).to_contain_text("Second report")
        self.assertEqual(self.api(f"v1/projects/{p}/milestones")["items"][0]["target_date"], "2031-04-30")
        self.send({"message": "Not Found"})
        expect(self.box.get_by_role("alert")).to_contain_text("Entry 1 of the file is not an issue or a milestone")


class BackupsAndTransfer(E2ECase):
    """LC-17: a project saved as a file and brought in again, and the page with the backups."""

    def test_a_project_goes_out_and_comes_back_as_a_copy(self):
        self.new_project("Harbor")
        p = self.page.locator("#projects").input_value()
        self.api(f"v1/projects/{p}/tasks", "POST", {"title": "Build the pier"})
        body = {"date": "2031-05-01", "category": "Art", "amount": "12", "currency": "USD", "vendor": "Studio"}
        self.api(f"v1/projects/{p}/expenses", "POST", body)
        e = self.items(f"v1/projects/{p}/expenses")[0]["id"]
        pdf = {"filename": "pier.pdf", "content": self.b64(b"%PDF-1.7 synthetic")}
        self.api(f"v1/projects/{p}/expenses/{e}/receipts", "POST", pdf)
        self.nav("Overview")
        path = self.export("Project file with attached files")
        self.assertRegex(path.name, r"^launch-control-harbor-\d{8}\.launchcontrol\.zip$")
        expect(self.notice()).to_contain_text("with 1 attached file.")

        self.choose_project_file(path)
        expect(self.ask().locator("h2")).to_have_text("Import a separate copy?")
        expect(self.ask()).to_contain_text("This project is here already: “Harbor”.")
        expect(self.ask()).to_contain_text("1 tasks, 1 expenses")
        self.ask().get_by_role("button", name="Cancel").click()
        expect(self.ask()).to_be_hidden()
        self.assertEqual(len(self.project_ids()), 1)
        staging = self.server.data / "import-staging"
        self.wait_until(lambda: not list(staging.iterdir()), "the cancelled file is deleted")

        self.choose_project_file(path)
        name = self.ask().locator("input")
        expect(name).to_have_value("Harbor (copy)")
        name.fill("")
        self.ask().get_by_role("button", name="Import a copy").click()
        expect(self.ask()).to_contain_text("Enter a name for the copy")
        name.fill("Harbor 2")
        self.ask().get_by_role("button", name="Import a copy").click()
        expect(self.notice()).to_contain_text("Imported “Harbor 2”. Backup before the import: pre-import-")
        expect(self.page.locator("#projects option:checked")).to_have_text("Harbor 2")
        expect(self.page.locator("#view h1")).to_have_text("Overview")
        copy = self.page.locator("#projects").input_value()
        self.assertNotEqual(copy, p)
        self.assertEqual([t["title"] for t in self.items(f"v1/projects/{copy}/tasks")], ["Build the pier"])
        self.nav("Budget")
        self.click("Receipts (1): 2031-05-01 Studio")
        with self.page.expect_download() as download:
            self.page.get_by_role("button", name="Download pier.pdf").click()
        self.assertEqual(pathlib.Path(download.value.path()).read_bytes(), b"%PDF-1.7 synthetic")

    def test_files_that_cannot_be_imported_say_why(self):
        broken = pathlib.Path(self.tmp.name) / "broken.launchcontrol.zip"
        broken.write_bytes(b"not a zip")
        empty = pathlib.Path(self.tmp.name) / "empty.zip"
        empty.write_bytes(b"")
        count = len(self.project_ids())
        for path, words in (
            (self.archive_file(), "Use Import Phase I ZIP for it"),
            (broken, "This file is not a readable ZIP"),
            (empty, "This file is empty."),
        ):
            self.choose_project_file(path)
            expect(self.notice()).to_contain_text(words)
            expect(self.ask()).to_be_hidden()
        self.assertEqual(len(self.project_ids()), count)

    def test_the_page_lists_the_backups_and_where_they_are(self):
        self.nav("Backups and transfer")
        rows = self.page.get_by_role("region", name="Backups").locator("tbody tr")
        before = rows.count()
        self.click("Create backup")
        expect(self.notice()).to_contain_text("Backup saved: manual-")
        expect(rows).to_have_count(before + 1)
        expect(rows.first).to_contain_text("Made by you")
        # The page shows the folder resolved, as Windows names it in full: on CI the temporary folder is given in its
        # short form (RUNNER~1 for the account runneradmin), which the page does not show.
        expect(self.page.locator("#view dl")).to_contain_text(str((self.server.data / "backups").resolve()))


class FirstStart(E2ECase):
    """The Backups and transfer page is there before any project is, on a new computer."""

    def test_a_project_file_is_the_first_project(self):
        self.new_project("Traveller")
        self.nav("Overview")
        path = self.export("Project file without attached files")
        expect(self.notice()).to_contain_text("Attached files are not in it.")
        with sqlite3.connect(self.server.data / "workspace.sqlite") as c:  # as if it were another computer
            p = c.execute("SELECT id FROM projects").fetchone()[0]
            c.execute("DELETE FROM audit_events WHERE project_id=?", (p,))
            c.execute("DELETE FROM projects WHERE id=?", (p,))
        c.close()
        self.page.reload()
        expect(self.page.locator("#view h1")).to_be_visible()
        self.nav("Overview")
        expect(self.page.locator("#view")).to_contain_text("brought in under Backups and transfer")
        self.choose_project_file(path)
        expect(self.ask().locator("h2")).to_have_text("Import this project?")
        self.ask().get_by_role("button", name="Import").click()
        expect(self.notice()).to_contain_text("Imported “Traveller”")
        self.assertEqual(self.project_ids(), [p])
        expect(self.page.locator("#projects option:checked")).to_have_text("Traveller")


class RestoreAndQuit(E2ECase):
    """LC-02 restore through the UI, and Quit stopping the launcher. Runs in its own data folder."""

    def test_restore_then_quit(self):
        self.new_project("Keep")
        self.click("Create backup")
        expect(self.notice()).to_contain_text("Backup saved: manual-")
        self.new_project("Later")

        self.check_newest_backup()
        expect(self.ask()).to_contain_text("Backup: 1 projects")
        expect(self.ask()).to_contain_text("Current data: 2 projects")
        self.ask().locator("input").fill("restore")
        self.ask().get_by_role("button", name="Restore").click()
        expect(self.ask()).to_contain_text("Type RESTORE in capital letters")
        self.ask().locator("input").fill("RESTORE")
        self.ask().get_by_role("button", name="Restore").click()
        expect(self.notice()).to_contain_text("The replaced data is in pre-restore-")
        expect(self.page.locator("#projects option")).to_have_text(["Keep"])

        self.click("Quit")
        expect(self.ask().get_by_role("button", name="Cancel")).to_be_focused()
        self.ask().get_by_role("button", name="Stop").click()
        expect(self.page.get_by_role("heading", name="Launch Control has stopped")).to_be_visible()
        self.assertEqual(self.server.proc.wait(15), 0)
        self.assertIn("Launch Control stopped.", self.server.output())
