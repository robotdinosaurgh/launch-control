r"""Accessibility of the whole UI (LC-18a): every page and the forms it opens, with a synthetic project that has rows in
every table, in the installed Microsoft Edge. Contrast, names, headings, reflow at 200% and 400% zoom, and the keyboard.

Run alone: .venv\Scripts\python.exe -m unittest discover -s tests -p test_accessibility.py -v"""

import pathlib
import re

import httpx
from e2e_support import E2ECase, expect
from fixtures import full_project

AUDIT = (pathlib.Path(__file__).resolve().parent / "accessibility_audit.js").read_text(encoding="utf-8")

# A 1280 px window; the same window at 200% zoom, where a page has half the width and height; and at 400%.
FULL, ZOOM_200, ZOOM_400 = (1280, 900), (640, 450), (320, 450)

# Buttons that act at once, save a file or open a file chooser, instead of opening a form.
ACTS = re.compile(r"(Archive|Create|Done|Download|Export|Import|Open|Show more|Start|Stop|Unarchive|Use)\b")

# What has the focus: whether it can be seen, and its number in the order in which the focus came by.
FOCUS = """() => {
  const e = document.activeElement
  if (!e || e === document.body) return null
  window.__focused ??= new Map()
  const known = window.__focused.has(e)
  if (!known) window.__focused.set(e, window.__focused.size)
  const r = e.getBoundingClientRect()
  const x = Math.min(Math.max(r.left + r.width / 2, 1), innerWidth - 1)
  const y = Math.min(Math.max(r.top + Math.min(r.height / 2, 20), 1), innerHeight - 1)
  const top = document.elementFromPoint(x, y)
  const s = getComputedStyle(e)
  return {
    known, what: `${e.tagName} ${e.ariaLabel ?? e.innerText ?? ''}`.slice(0, 60),
    ring: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2,
    seen: r.bottom > 0 && r.top < innerHeight && !!top && (e.contains(top) || top.contains(e)),
  }
}"""
STOPS = """() => [...document.querySelectorAll('#view :is(a[href],button,input,select,textarea,summary,[tabindex="0"])')]
  .filter(e => !e.disabled && e.tabIndex >= 0 && e.checkVisibility({ visibilityProperty: true })).length"""


class AccessibilityCase(E2ECase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        try:
            cls.fill()
        except BaseException:
            cls.tearDownClass()  # unittest does not, and a browser left open breaks the next class
            raise

    @classmethod
    def fill(cls):
        page = cls.context.new_page()
        page.goto(cls.server.origin + "/")
        origin = cls.server.origin
        with httpx.Client(
            base_url=origin,
            headers={"origin": origin, "x-csrf": page.evaluate("localStorage.getItem('lc_csrf')")},
            cookies={c["name"]: c["value"] for c in cls.context.cookies()},
            timeout=60,
        ) as c:
            cls.project = full_project.build(c)
            revision = c.get(f"/api/v1/projects/{cls.project}").json()["revision"]
            changed = {"hidden_modules": [], "revision": revision}
            c.patch(f"/api/v1/projects/{cls.project}", json=changed).raise_for_status()
            for name in ("Old one", "Old two"):  # for the page with the archived projects
                old = c.post("/api/v1/projects", json={"name": name}).json()["id"]
                c.post(f"/api/v1/projects/{old}/archive", json={"revision": 1}).raise_for_status()
        page.evaluate("id => localStorage.setItem('lc_project', id)", cls.project)
        page.close()

    def setUp(self):
        super().setUp()
        self.open_requests = 0
        self.page.on("request", lambda r: self.count(1))
        self.page.on("requestfinished", lambda r: self.count(-1))
        self.page.on("requestfailed", lambda r: self.count(-1))
        self.pages = self.page.locator("#nav button").all_inner_texts()
        self.assertEqual(len(self.pages), 21)

    def count(self, n):
        self.open_requests += n

    def settle(self):
        """Wait until the page has asked for nothing for a moment: what it loads is then on the screen."""
        quiet = 0
        while quiet < 4:
            self.page.wait_for_timeout(25)
            quiet = 0 if self.open_requests > 0 else quiet + 1

    def window(self, size):
        self.page.set_viewport_size({"width": size[0], "height": size[1]})

    def open(self, name):
        self.nav(name)
        self.settle()


class EveryPage(AccessibilityCase):
    def check(self, where):
        for problem in self.page.evaluate(AUDIT):
            self.found.setdefault(problem, []).append(where)

    def report(self):
        self.assertEqual([f"{what}  [{', '.join(where[:3])}]" for what, where in self.found.items()], [])

    def test_the_audit_finds_planted_problems(self):
        # A check that never fails proves nothing.
        self.assertEqual(self.page.evaluate(AUDIT), [])
        planted = """() => {
          const box = document.createElement('div')
          box.innerHTML = `<p id="twice">Faint</p><p id="twice">Twice</p><h5>Deep</h5>
            <button></button><button aria-label="Other">Text</button><button>Same</button><button>Same</button>
            <input aria-label="Edge"><input aria-label="Tiny" type="checkbox"><table><tr><td>1</td></tr></table>
            <a href="/" aria-describedby="nowhere">Link</a><div>Wide</div>`
          // One by one: the Content-Security-Policy refuses style attributes.
          box.querySelector('p').style.color = '#555566'
          box.querySelector('[aria-label=Edge]').style.borderColor = '#25364a'
          Object.assign(box.querySelector('[aria-label=Tiny]').style, { width: '9px', height: '9px' })
          box.querySelector('div').style.width = '3000px'
          document.querySelector('#view').append(box)
        }"""
        self.page.evaluate(planted)
        rules = {problem.split(":")[0] for problem in self.page.evaluate(AUDIT)}
        self.assertEqual(
            rules,
            {
                "text contrast", "field edge", "no name", "name without its text", "same name", "duplicate id",
                "broken aria-describedby", "heading level skipped", "table without headings", "table without a name",
                "small target", "page scrolls sideways",
            },
        )  # fmt: skip

    def test_pages(self):
        self.found = {}
        for size in (FULL, ZOOM_200, ZOOM_400):
            self.window(size)
            for name in self.pages:
                self.open(name)
                folded = self.page.locator("#view details:not([open]) > summary")
                while folded.count():
                    folded.first.click()
                self.settle()
                self.check(f"{name} at {size[0]} px")
        self.report()

    def test_forms_at_200_percent_zoom(self):
        self.found = {}
        self.window(ZOOM_200)
        opened = set()
        for name in self.pages:
            self.open(name)
            tried = set()
            buttons = self.page.locator("#view button:not(#calendar button)")
            for n in range(buttons.count()):
                if n >= buttons.count():
                    break  # a button changed what is on the page
                button = buttons.nth(n)
                text = re.sub(r"\d+", "", button.inner_text())
                if text in tried or ACTS.match(text) or not button.is_visible():
                    continue
                tried.add(text)
                button.click()
                self.settle()
                dialog = self.page.locator("dialog[open]")
                if dialog.count():
                    title = dialog.last.locator("h2").first.inner_text()
                    opened.add((name, title))
                    self.check(f"{name}: {title}")
                    self.page.keyboard.press("Escape")
                    expect(dialog).to_have_count(0)
                else:
                    self.check(f"{name} after {text}")
        self.report()
        # Every page with forms was really tried: a renamed button must not make this test check less.
        self.assertGreaterEqual(len(opened), 60, sorted(opened))


class Keyboard(AccessibilityCase):
    def test_every_control_is_reached_and_seen(self):
        self.window(ZOOM_200)
        problems = []
        for name in self.pages:
            self.open(name)
            expect(self.page.locator("#view h1")).to_be_focused()
            self.page.evaluate("() => { window.__focused = new Map() }")
            stops = self.page.evaluate(STOPS)
            reached = 0
            while True:
                self.page.keyboard.press("Tab")
                at = self.page.evaluate(FOCUS)
                if at is None or at["known"] or at["what"].startswith("A Skip"):
                    break
                reached += 1
                if not (at["ring"] and at["seen"]):
                    problems.append((name, at))
            if reached != stops:
                problems.append((name, f"{reached} of {stops} controls reached"))
        self.assertEqual(problems, [])

    def test_a_page_starts_at_the_top_of_a_zoomed_window(self):
        self.window(ZOOM_200)
        for name in ("Tasks", "Calendar", "Roadmap"):
            self.open(name)
            expect(self.page).to_have_title(f"{name} · Launch Control")
            self.assertLess(self.page.locator("#view h1").bounding_box()["y"], 100, name)

    def test_a_message_is_seen_wherever_the_page_is_scrolled(self):
        said = self.page.locator(".said")
        for size in (FULL, ZOOM_200):
            self.window(size)
            self.open("Roadmap")
            button = self.page.get_by_role("button", name="Create backup")
            button.focus()
            self.page.mouse.move(size[0] - 50, size[1] - 50)
            self.page.evaluate("scrollTo(0, document.documentElement.scrollHeight)")
            button.evaluate("e => e.click()")  # the window stays where it is
            expect(self.notice()).to_contain_text("Backup saved: manual-")
            expect(said).to_be_in_viewport(ratio=1)
            # Moving back up the page, what has the focus is never behind the message.
            self.page.locator("#view button").last.focus()
            for _ in range(30):
                self.page.keyboard.press("Shift+Tab")
                at = self.page.evaluate(FOCUS)
                self.assertTrue(at["seen"], at)
            # Dismiss gives the focus back to where it was.
            last = self.page.locator("#view button").last
            last.focus()
            self.click("Dismiss")
            expect(self.notice()).to_have_text("")
            expect(last).to_be_focused()

    def test_a_message_does_not_follow_to_another_page(self):
        self.click("Create backup")
        expect(self.notice()).to_contain_text("Backup saved: manual-")
        self.open("Risks")
        expect(self.notice()).to_have_text("")

    def test_a_refused_field_is_tied_to_its_message(self):
        self.open("Tasks")
        self.click("New task")
        self.form().get_by_role("button", name="Save").click()
        expect(self.field("title")).to_be_focused()
        expect(self.field("title")).to_have_accessible_description(re.compile("title"))

    def test_the_calendar_opens_as_an_agenda_in_a_narrow_window(self):
        for size, view in ((ZOOM_200, "Agenda"), (FULL, "Month")):
            self.window(size)
            self.open("Tasks")
            self.open("Calendar")
            chosen = self.page.locator("#calendar").get_by_role("tab", selected=True)
            expect(chosen).to_have_text(view)
