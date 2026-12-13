"""A synthetic project with rows in every table, made through the API like a user's own (LC-17)."""

import base64
import datetime
import json

from fixtures import github_export as gh
from fixtures import synthetic_phase1 as fx

PDF = b"%PDF-1.7 synthetic receipt"
PNG = b"\x89PNG\r\n\x1a\nsynthetic picture"
NOTE = "Written permission, ünïcode".encode()
PATH = r"C:\Users\synthetic-person\Game art\hero sprite.png"
DAY = "2026-01-05"  # in the past, so it can be recorded
MONDAY = "2026-01-05"
RULES = {"labels": {"bug": "issue"}, "others": "task", "milestones": "import", "closed": "import"}
REPORT = "I lost my run after accidentally ending turn."


def b64(data):
    return base64.b64encode(data).decode()


def build(c):
    """Make the project with the test client c and return its ID. Raises when any step is refused."""

    def send(method, path, code=201, /, **body):
        r = c.request(method, f"{url}/{path}", json=body)
        if r.status_code != code:
            raise AssertionError(f"{method} {path}: {r.status_code} {r.text}")
        return r.json()

    def post(path, code=201, /, **body):
        return send("POST", path, code, **body)

    url = "/api/v1/imports"
    archive = b64(fx.build_archive())
    p = post("commit", archive=archive, digest=post("preview", 200, archive=archive)["digest"])["id"]
    url = f"/api/v1/projects/{p}"

    def items(path):
        return c.get(f"{url}/{path}").json()["items"]

    # Plan
    first, second, *_ = items("milestones")
    tasks = items("tasks?sort=created")
    parent = post("tasks", title="Parent “ünï 🎮”", due_date="2031-05-01", description="# Text\n<b>kept</b>")["id"]
    child = post("tasks", title="Child", parent_id=parent, milestone_id=first["id"], dependencies=[parent])["id"]
    send("PATCH", f"tasks/{child}", 200, waivers={parent: "It can start before"}, revision=1)
    post("tasks", title="From the release", relative_days=-7)
    send("PATCH", f"tasks/{tasks[0]['id']}", 200, pinned_rank=1, revision=tasks[0]["revision"])
    finished = {"completion_note": "Played it through", "revision": tasks[0]["revision"] + 1}
    post(f"tasks/{tasks[0]['id']}/complete", 200, **finished)
    review = {"decision": "passed", "evidence": "A video", "review_note": "Good", "revision": first["revision"]}
    post(f"milestones/{first['id']}/review", 200, **review)
    rule = post("recurrences", title="Back up the build", interval_days=7, anchor_date="2031-01-06")["id"]
    post(f"recurrences/{rule}/tasks", 200, start="2031-01-01", end="2031-01-31", revision=1)
    post("events", title="Fair", start_date="2031-03-01", end_date="2031-03-03")
    times = {"start_local": "2031-03-01T10:00", "end_local": "2031-03-01T11:30", "timezone": "Europe/Berlin"}
    post("events", title="Talk", **times)
    # Produce
    budget = c.get(f"{url}/budget").json()
    send("PATCH", "budget", 200, budget="5000.50", revision=budget["revision"])
    post("allocations", category="Art", amount="1000", currency="USD")
    paid = {"original_currency": "EUR", "original_amount": "90.10", "conversion_note": "Bank rate"}
    e = post("expenses", date=DAY, category="Art", amount="100", currency="USD", vendor="Someone", **paid)["id"]
    post("expenses", date=DAY, kind="refund", category="Art", amount="10.05", currency="USD", excluded=True)
    post(f"expenses/{e}/receipts", filename="receipt ü.pdf", content=b64(PDF))
    asset = post(
        "assets", name="Hero", path_hint=PATH, license="CC0", source_url="https://example.com/hero", task_ids=[child]
    )
    a = asset["id"]
    post(f"assets/{a}/evidence", filename="license.txt", content=b64(NOTE))
    post(f"assets/{a}/review", 200, decision="cleared", review_note="Read the license", revision=2)
    send("PATCH", f"assets/{a}", 200, license="CC-BY", revision=3)  # takes the clearance back
    post(
        "risks",
        title="Scope",
        likelihood=4,
        impact=5,
        rationale="Two people",
        review_date="2031-02-01",
        task_ids=[child],
    )
    r = post(
        "resources", title="Style guide", body_markdown="# One\n", tags=["art"], source_url="https://example.com/"
    )["id"]
    send("PATCH", f"resources/{r}", 200, body_markdown="# Two\r\n", revision=1)
    post(f"resources/{r}/files", filename="sheet.png", content=b64(PNG))
    w = post("reviews", week_start=MONDAY, lessons="Sleep", priorities=["One", "Two"], minutes_worked=600)["id"]
    post(f"reviews/{w}/finish", 200, revision=1)
    post("reviews", week_start="2026-01-12", blockers="None")
    d = post("decisions", question="Engine?", decision="A", decision_date=DAY, milestone_ids=[second["id"]])["id"]
    newer = {"decision": "B", "supersedes_id": d, "supersedes_revision": 1, "task_ids": [child]}
    post("decisions", question="Engine again?", **newer)
    # Promote
    campaign = post("campaigns", title="Announcement", start_date="2031-02-01", status="active")["id"]
    content = post("content", title="Trailer", campaign_id=campaign, asset_ids=[a], status="ready")["id"]
    results = {"published_date": DAY, "results_date": DAY, "views": 1200, "likes": 0, "results_note": "Small"}
    post("posts", content_id=content, platform="Video site", url="https://example.com/v", **results)
    planned = {"scheduled_local": "2031-03-01T10:00", "timezone": "America/New_York"}
    post("posts", content_id=content, platform="Forum", **planned)
    post("posts", content_id=content, platform="Newsletter", scheduled_date="2031-03-02")
    creator = post("creators", name="Synthetic Streamer", contact="someone@example.com")["id"]
    post("outreach", creator_id=creator, date=DAY, channel="Email", message="Hello")
    send("PATCH", f"creators/{creator}", 200, opted_out=True, revision=1)
    # Release
    issue = post("issues", title="Crash on save", severity="critical", reproduction="Save twice", task_ids=[child])[
        "id"
    ]
    post("issues", title="It crashes", duplicate_id=issue, severity="minor")
    post(f"issues/{issue}/files", filename="crash.txt", content=b64(NOTE))
    session = {"tester_code": "T-07", "consent_note": "Yes", "duration_minutes": 45, "replay": True, "rating": 4}
    post("playtests", session_date=DAY, observed="Got lost", reported="Fun", issue_ids=[issue], **session)
    theme = post("themes", title="Saving")["id"]
    f = post("feedback", source="Forum", source_id="77", original_text=REPORT, received_date=DAY)["id"]
    asked = post(f"feedback/{f}/analysis-preview", 200)
    answer = {
        "summary": "The player lost a run.",
        "sentiment": "mixed",
        "categories": ["usability"],
        "evidence": ["I lost my run"],
        "issue_hypothesis": None,
        "proposed_action": "Ask first.",
        "severity": "major",
        "confidence": "low",
        "uncertainty": "One report.",
    }
    ai = {"digest": asked["digest"], "provider": "Some AI", "answer": json.dumps(answer)}
    made = post(f"feedback/{f}/analyses", **ai)["id"]
    judged = {"status": "approved", "categories": ["bug"], "severity": "major", "proposed_action": "Ask first"}
    links = {"theme_ids": [theme], "task_ids": [child], "issue_ids": [issue]}
    send("PATCH", f"feedback/{f}", 200, analysis_id=made, analysis_revision=1, revision=1, **judged, **links)
    post("feedback", source="Email", original_text="Nice")
    post("metrics", metric="Wishlists", observed_date=DAY, value="40", unit="wishlists", source="Store")
    rate = {"value": "3.5", "unit": "sales", "denominator": "70", "denominator_unit": "visits"}
    post("metrics", metric="Sales", observed_date=DAY, source="Store", **rate)
    post("metrics", metric="Wishlists", observed_date="2026-01-06", unit="wishlists", source="Store")
    post("release-checks", title="Saves work", status="done", evidence="Tested")
    post("release-checks", title="Page is live", kind="launch", relative_days=0)
    post("release-checks", title="Crash reports", kind="support", relative_days=1)
    post("time-sessions", day=DAY, duration_minutes=30, task_id=child)
    worked = {"start_local": f"{DAY}T09:00", "end_local": f"{DAY}T10:00", "timezone": "Europe/Berlin"}
    post("time-sessions", notes="Morning", **worked)
    post("timer", notes="Running")
    entries = {"content": b64(gh.pages([gh.issue(12)], [gh.milestone(3)])), "rules": RULES}
    seen = post("github-import/preview", 200, **entries)
    post("github-import/commit", **entries, digest=seen["digest"])
    # Archived records are part of a project too.
    gone = post("risks", title="Over")["id"]
    c.delete(f"{url}/risks/{gone}", params={"revision": 1}).raise_for_status()
    project = c.get(url).json()
    settings = {"release_gate_id": second["id"], "hidden_modules": ["time"], "platforms": ["PC", "Konsole ü"]}
    send_settings = {**settings, "preferred_release_month": "2031-06", "revision": project["revision"]}
    r = c.patch(url, json=send_settings)
    if r.status_code != 200:
        raise AssertionError(r.text)
    return p


def lists(c, p, today=None):
    """Every list and page of a project: {path: answer}. A page that cannot be shown raises."""
    today = today or datetime.date.today().isoformat()
    url = f"/api/v1/projects/{p}"
    paths = [
        "", "/tasks?sort=created", "/milestones", "/months", "/recurrences", "/events", "/budget", "/expenses",
        "/assets", "/risks", "/resources", "/resource-tags", "/reviews", "/reviews?archived=true", "/decisions",
        "/campaigns", "/content", "/posts", "/creators", "/outreach", "/playtests", "/playtest-summary", "/issues",
        "/feedback", "/feedback-summary", "/themes", "/metrics", "/metric-series", "/metric-chart?metric=Wishlists&source=Store&unit=wishlists",
        "/release-checks?kind=gate", "/release-checks?kind=launch", "/release-checks?kind=support", "/time-sessions",
        "/time-summary", "/time-by-task", "/timer", "/calendar?start=2031-01-01&end=2031-12-31",
        "/calendar?start=2026-01-01&end=2026-12-31", "/calendar?start=2031-01-01&end=2031-12-31&precision=month",
    ]  # fmt: skip
    found = {}

    def read(path):
        r = c.get(url + path)
        if r.status_code != 200:
            raise AssertionError(f"{path}: {r.status_code} {r.text}")
        found[path] = r.json()
        return found[path]

    for path in paths:
        read(path)
    for x in found["/milestones"]["items"]:
        read(f"/milestones/{x['id']}/reviews")
    for x in found["/assets"]["items"]:
        read(f"/assets/{x['id']}/reviews")
    for x in found["/resources"]["items"]:
        read(f"/resources/{x['id']}")
        read(f"/resources/{x['id']}/versions")
    for x in found["/reviews"]["items"]:
        read(f"/reviews/{x['id']}?today={today}")
    return found
