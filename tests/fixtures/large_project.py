"""Synthetic projects of the size the spec asks for (§9): 10 projects with 10,000 tasks each and 50,000 reports (LC-18b).

grow() adds rows to a project made by full_project.build(), straight into the database: through the API it would take
hours. What it writes is what the app writes. `python scripts/measure_performance.py` shows that by exporting the project,
which checks every value against the rules of services/portable_rules.py. The same seed gives the same rows."""

import datetime
import json
import random
import uuid

from fixtures import full_project
from launch_control.services.feedback import text_hash

WORDS = (
    "the a game level boss map player sword menu save load crash music sound slow fast hard easy fun boring great bad"
    " after before when while never always sometimes button screen text font colour enemy turn card deck run lost won"
    " Über größer ölig naïve café 日本語 игра update patch build version controller keyboard mouse settings option price"
).split()
STREAMS = ("Art", "Code", "Design", "Audio", "Marketing", "Production", "Testing", "Writing")
SOURCES = ("Steam", "Discord", "Email", "Forum", "Playtest", "Press")
CATEGORIES = ("bug", "usability", "onboarding", "balance", "content", "presentation", "performance", "praise")


def _many(c, table, found):
    """Insert rows that have the same columns."""
    found = list(found)
    if found:
        marks = ",".join("?" for _ in found[0])
        c.executemany(
            f"INSERT INTO {table} ({','.join(found[0])}) VALUES ({marks})", [tuple(r.values()) for r in found]
        )


class _Maker:
    def __init__(self, c, p, today, seed):
        self.c, self.p, self.today, self.r = c, p, today, random.Random(seed)

    def id(self):
        return str(uuid.UUID(int=self.r.getrandbits(128), version=4))

    def text(self, low, high):
        return " ".join(self.r.choices(WORDS, k=self.r.randint(low, high))).capitalize() + "."

    def day(self, first, last):
        return (self.today + datetime.timedelta(days=self.r.randint(first, last))).isoformat()

    def copies(self, table, n, change=lambda n, row: {}):
        """n more rows like the ones the project has, with what change(number, row) says."""
        sql = f"SELECT * FROM {table} WHERE project_id=? AND archived_at IS NULL ORDER BY rowid"
        there = [dict(r) for r in self.c.execute(sql, (self.p,))]
        if there:
            like = (there[i % len(there)] for i in range(n))
            _many(
                self.c, table, ({**x, "id": self.id(), "external_id": None, **change(i, x)} for i, x in enumerate(like))
            )

    # The two that the spec gives a size for ---------------------------------------
    def tasks(self, n):
        milestones = [r[0] for r in self.c.execute("SELECT id FROM milestones WHERE project_id=?", (self.p,))]
        made, r = [], self.r
        for i in range(n):
            status = r.choices(("done", "not_started", "in_progress", "blocked", "canceled"), (50, 30, 10, 5, 5))[0]
            dated = r.random()
            made.append(
                {
                    "id": self.id(),
                    "project_id": self.p,
                    "external_id": f"L{i}",
                    "title": f"Task {i} {self.text(3, 8)}",
                    "description": self.text(10, 80),
                    "workstream": r.choice(STREAMS),
                    "priority": r.choices(("P0", "P1", "P2", "P3"), (10, 40, 35, 15))[0],
                    "status": status,
                    "due_date": self.day(-400, 400) if dated < 0.5 else None,
                    "planning_month": self.day(-400, 400)[:7] if dated >= 0.7 else None,
                    "relative_days": r.randint(-200, 30) if 0.5 <= dated < 0.7 else None,
                    "estimate_minutes": r.choice((None, 30, 60, 240, 480)),
                    "acceptance_criteria": self.text(5, 20),
                    "completion_note": self.text(3, 12) if status == "done" else None,
                    "blocker": self.text(3, 8) if status == "blocked" else None,
                    "milestone_id": r.choice(milestones) if milestones and r.random() < 0.6 else None,
                }
            )
        _many(self.c, "tasks", made)
        ids = [t["id"] for t in made]
        # A task waits for earlier ones only, so there is no circle.
        edges = {(ids[i], ids[r.randrange(max(0, i - 200), i)]) for i in range(1, n) for _ in range(r.randint(0, 2))}
        _many(
            self.c,
            "task_dependencies",
            ({"project_id": self.p, "task_id": t, "predecessor_id": before} for t, before in sorted(edges)),
        )
        self._audit("task", "task.completed", [t["id"] for t in made if t["status"] == "done"])
        return ids

    def feedback(self, n, tasks, issues):
        """n reports: half of them reviewed, with themes and links, and some with an answer of an AI."""
        r = self.r
        themes = [self.id() for _ in range(30)]
        _many(self.c, "themes", ({"id": t, "project_id": self.p, "title": f"Theme {i}"} for i, t in enumerate(themes)))
        reports, analyses, grouped, linked, judged = [], [], [], [], []
        for i in range(n):
            f, text = self.id(), self.text(6, 90)
            source = r.choices(SOURCES, (60, 15, 8, 8, 5, 4))[0]
            reports.append(
                {
                    "id": f,
                    "project_id": self.p,
                    "source": source,
                    "source_id": f"{source}-{i}" if r.random() < 0.8 else None,
                    "received_at": self.day(-900, 0) if r.random() < 0.95 else None,
                    "build": f"0.{r.randint(1, 40)}",
                    "language": r.choice(("en", "de", "ja", None)),
                    "original_text": text,
                    "visibility": "unknown",
                    "content_hash": text_hash(text),
                }
            )
            if r.random() < 0.1:
                answer = {
                    "summary": self.text(5, 20),
                    "sentiment": "mixed",
                    "categories": ["bug"],
                    "evidence": [text[:20].strip()],
                    "issue_hypothesis": None,
                    "proposed_action": None,
                    "severity": None,
                    "confidence": "low",
                    "uncertainty": self.text(3, 9),
                }
                analyses.append(self._analysis(f, answer, "ai_pasted", "new"))
            if r.random() < 0.5:
                status = r.choice(("proposed", "approved", "no_action", "verified"))
                review = {
                    "categories": sorted(r.sample(CATEGORIES, r.randint(1, 2)), key=CATEGORIES.index),
                    "sentiment": r.choice(("positive", "mixed", "negative", None)),
                    "severity": r.choices(("critical", "major", "minor", "trivial", None), (3, 15, 30, 12, 40))[0],
                    "proposed_action": self.text(3, 10),
                    "review_note": self.text(3, 10),
                }
                analyses.append(self._analysis(f, review, "manual", status))
                judged.append(f)
                grouped += [(f, t) for t in r.sample(themes, r.randint(0, 2))]
                for kind, ids in (("task", tasks), ("issue", issues)):
                    if ids and r.random() < 0.1:
                        linked.append((f, kind, r.choice(ids)))
        _many(self.c, "feedback", reports)
        for namespace in ("ai_pasted", "manual"):
            _many(self.c, "analyses", (a for a in analyses if a["source_namespace"] == namespace))
        grouped = ({"project_id": self.p, "feedback_id": f, "theme_id": t} for f, t in grouped)
        _many(self.c, "feedback_themes", grouped)
        link = {"project_id": self.p, "from_type": "feedback"}
        _many(
            self.c,
            "entity_links",
            ({"id": self.id(), **link, "from_id": f, "to_type": k, "to_id": t, "relation": k} for f, k, t in linked),
        )
        self._audit("feedback", "feedback.reviewed", judged)

    def _analysis(self, report, result, namespace, disposition):
        manual = namespace == "manual"
        return {
            "id": self.id(),
            "project_id": self.p,
            "source_namespace": namespace,
            "external_id": report if manual else None,
            "feedback_id": report,
            "provider": "manual" if manual else "Some AI",
            "prompt_version": None if manual else "feedback-1",
            "result_json": json.dumps(result, ensure_ascii=False, sort_keys=True),
            "disposition": disposition,
        }

    def _audit(self, kind, action, ids):
        one = {"project_id": self.p, "action": action, "entity_type": kind}
        _many(
            self.c,
            "audit_events",
            (
                {
                    "id": self.id(),
                    "created_at": f"{self.day(-700, 0)} 12:00:00",
                    **one,
                    "entity_id": i,
                    "detail_json": json.dumps({"after": {"status": "proposed"}, "before": {"status": "new"}}),
                }
                for i in ids
            ),
        )

    # Everything else: no size is given, so a lot for one developer ------------------
    def others(self, n, tasks):
        def named(column):
            return lambda i, x: {column: f"{x[column]} {i} {self.text(2, 6)}"}

        def link(kind, table, to, ids):
            found = self.c.execute(f"SELECT id FROM {table} WHERE project_id=?", (self.p,)).fetchall()
            one = {"project_id": self.p, "from_type": kind, "to_type": to, "relation": to}
            _many(
                self.c,
                "entity_links",
                ({"id": self.id(), **one, "from_id": f, "to_id": t} for (f,) in found for t in self.r.sample(ids, 1)),
            )

        r = self.r
        self.copies("milestones", n // 50, named("title"))
        self.copies("recurrences", n // 100, named("title"))
        self.copies("events", n // 4, named("title"))
        self.copies("allocations", n // 100, named("category"))
        self.copies(
            "expenses",
            n * 2,
            lambda i, x: {"date": self.day(-900, 0), "vendor": self.text(1, 3), "amount_minor": r.randint(1, 99_999)},
        )
        self.copies("assets", n, named("name"))
        self.copies("risks", n // 10, named("title"))
        self.copies("resources", n // 10, lambda i, x: {**named("title")(i, x), "body_markdown": self.text(200, 900)})
        self.copies("decisions", n // 10, lambda i, x: {**named("question")(i, x), "supersedes_id": None})
        self.copies("campaigns", n // 50, named("title"))
        self.copies("content_items", n // 2, named("title"))
        items = [x[0] for x in self.c.execute("SELECT id FROM content_items WHERE project_id=?", (self.p,))]
        self.copies("posts", n, lambda i, x: {"content_id": r.choice(items)})
        self.copies("creators", n, named("name"))
        people = [x[0] for x in self.c.execute("SELECT id FROM creators WHERE project_id=?", (self.p,))]
        self.copies("outreach", n, lambda i, x: {"creator_id": r.choice(people), "date": self.day(-700, 0)})
        self.copies("playtests", n // 4, lambda i, x: {"tester_code": f"T-{i}", "observed": self.text(10, 60)})
        self.copies(
            "issues", n, lambda i, x: {**named("title")(i, x), "duplicate_id": None, "reproduction": self.text(10, 40)}
        )
        first = self.today - datetime.timedelta(days=2 * n)
        self.copies(
            "metrics",
            n * 5,
            lambda i, x: {
                "metric": f"Metric {i % 20}",
                "observed_date": (first + datetime.timedelta(days=i // 20)).isoformat(),
                "value": float(r.randint(0, 5000)),
                "denominator": None,
                "unit": "people",
            },
        )
        self.copies("release_checks", n // 20, named("title"))
        self.copies("weekly_reviews", n // 20, self._week)
        self.copies("time_sessions", n * 2, self._session)
        for kind, table in (("risk", "risks"), ("decision", "decisions"), ("issue", "issues"), ("asset", "assets")):
            if tasks:
                # Not for those that full_project linked: a link is there only once.
                sql = f"DELETE FROM entity_links WHERE project_id=? AND from_type='{kind}' AND to_type='task'"
                self.c.execute(sql, (self.p,))
                link(kind, table, "task", tasks)

    def _week(self, i, x):
        monday = datetime.date.fromisoformat(full_project.MONDAY) - datetime.timedelta(weeks=i + 1)
        return {"week_start": monday.isoformat(), "lessons": self.text(10, 40)}

    def _session(self, i, x):
        start = f"{self.day(-700, -1)}T{self.r.randint(6, 20):02}:00:00Z"
        end = start.replace(":00:00Z", ":45:00Z")
        return {"started_at": start, "ended_at": end, "duration_minutes": 45, "notes": self.text(2, 8)}


def grow(c, p, *, tasks, reports, records, seed=18, today=None):
    """Add this many tasks and reports to project p, and for the other modules a number that follows from `records`."""
    m = _Maker(c, p, today or datetime.date.today(), seed)
    made = m.tasks(tasks)
    if records:
        m.others(records, made)
    if reports:
        issues = [r[0] for r in c.execute("SELECT id FROM issues WHERE project_id=?", (p,))]
        m.feedback(reports, made, issues)


def more_projects(c, n, *, tasks, reports, seed=180):
    """n other projects with tasks and reports only: what one project shows must not take longer because of them."""
    for k in range(n):
        p = str(uuid.UUID(int=seed + k, version=4))
        c.execute("INSERT INTO projects (id,name) VALUES (?,?)", (p, f"Other project {k}"))
        grow(c, p, tasks=tasks, reports=reports, records=0, seed=seed + k)
