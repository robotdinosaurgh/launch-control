"""Synthetic entries in the form of GitHub's REST API (LC-16b). The repository and the people do not exist."""

import json

REPO = "example-studio/example-game"
WEB = f"https://github.com/{REPO}"
# An account as GitHub puts it into every entry. Nothing of it may be stored.
PERSON = {"login": "synthetic-person", "id": 1, "html_url": "https://github.com/synthetic-person", "type": "User"}


def milestone(number, title="Alpha", repo=REPO, **more):
    return {
        "html_url": f"https://github.com/{repo}/milestone/{number}",
        "number": number,
        "title": title,
        "description": "Playable from start to end",
        "state": "open",
        "creator": PERSON,
        "open_issues": 1,
        "due_on": "2031-04-30T07:00:00Z",
        "updated_at": "2031-01-01T10:00:00Z",
        "closed_at": None,
        **more,
    }


def issue(number, title="Map has no legend", labels=("bug",), repo=REPO, **more):
    return {
        "url": f"https://api.github.com/repos/{repo}/issues/{number}",
        "html_url": f"https://github.com/{repo}/issues/{number}",
        "number": number,
        "title": title,
        "user": PERSON,
        "assignees": [PERSON],
        "labels": [x if isinstance(x, dict) else {"id": n, "name": x, "color": "d73a4a"} for n, x in enumerate(labels)],
        "state": "open",
        "state_reason": None,
        "milestone": None,
        "created_at": "2031-01-01T09:00:00Z",
        "updated_at": "2031-01-01T10:00:00Z",
        "closed_at": None,
        "body": "Open the map.\r\nThere is no legend.",
        "reactions": {"total_count": 0},
        **more,
    }


def closed(reason="completed", day="2031-02-01"):
    stamp = f"{day}T12:00:00Z"
    return {"state": "closed", "state_reason": reason, "closed_at": stamp, "updated_at": stamp}


def pull(number, **more):
    url = f"{WEB}/pull/{number}"
    return {**issue(number, "A pull request", labels=()), "html_url": url, "pull_request": {"html_url": url}, **more}


def pages(*lists):
    """The file that `gh api --paginate` writes: one list after another."""
    return "\n".join(json.dumps(x) for x in lists).encode()
