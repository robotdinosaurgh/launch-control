"""Synthetic Phase I archive generator for tests.

Produces a generic project with the same *shape* as the documented Phase I
format (docs/spec/02_Data_and_Import.md): 67 tasks, 9 gates, 19 months,
5 recurring rules, 8 numbered Markdown guides and 76 dependency edges.
Contains no private project data. Deterministic: same input, same bytes.
"""

import copy
import io
import json
import zipfile

TASK_COUNT = 67
GATE_COUNT = 9
RECURRENCE_COUNT = 5
GUIDE_COUNT = 8
# One chain edge per task after the first (66) plus these 10 skip edges = 76.
SKIP_EDGES = [(i, i - 3) for i in range(5, 65, 6)]
EDGE_COUNT = (TASK_COUNT - 1) + len(SKIP_EDGES)

PROJECT_ID = "EXAMPLE"
_FIXED_ZIP_TIME = (2030, 1, 1, 0, 0, 0)


def months(start_year=2030, start_month=1, count=19):
    out = []
    y, m = start_year, start_month
    for _ in range(count):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def task_id(i):
    return f"T{i + 1:03d}"


def build_source():
    """Return the project.json document as a Python dict."""
    month_list = months()
    gates = [
        {
            "id": f"G{g + 1}",
            "title": f"Example gate {g + 1}",
            "acceptance_criteria": f"Gate {g + 1} acceptance criteria.",
            "status": "pending",
        }
        for g in range(GATE_COUNT)
    ]
    deps = {i: [] for i in range(TASK_COUNT)}
    for i in range(1, TASK_COUNT):
        deps[i].append(task_id(i - 1))
    for i, pred in SKIP_EDGES:
        deps[i].append(task_id(pred))
    tasks = []
    for i in range(TASK_COUNT):
        gate_index = (i * GATE_COUNT) // TASK_COUNT
        tasks.append(
            {
                "id": task_id(i),
                "project_id": PROJECT_ID,
                "month": month_list[(i * len(month_list)) // TASK_COUNT],
                "workstream": ["Design", "Engineering", "Art", "Audio", "Marketing"][i % 5],
                "title": f"Example task {i + 1}",
                "acceptance_criteria": f"Task {i + 1} is verifiably complete.",
                "dependencies": deps[i],
                "priority": ["P0", "P1", "P2", "P3"][i % 4],
                "estimated_hours": [1, 2.5, 4, 8][i % 4],
                "status": "not_started",
                # Every third task has no gate; empty string means none.
                "gate": "" if i % 3 == 2 else f"G{gate_index + 1}",
            }
        )
    return {
        "schema_version": "1.0",
        "project": {
            "id": PROJECT_ID,
            "name": "Example Game",
            "studio": "Example Studio",
            "currency": "USD",
            "budget_min": 250,
            "budget_max": 750,
            "release_window": ["2031-06", "2031-07"],
            "preferred_release": "2031-06",
            "engine": "Example Engine",
            "platforms": ["Windows"],
            "north_star": "A synthetic project used only for automated tests.",
        },
        "milestones": gates,
        "months": [
            {"month": m, "phase": f"Phase {1 + k // 5}", "objective": f"Objective for {m}."}
            for k, m in enumerate(month_list)
        ],
        "tasks": tasks,
        "recurring_tasks": [
            {
                "id": f"R{r + 1}",
                "title": f"Example recurring activity {r + 1}",
                "cadence": ["weekly", "every 2-4 weeks", "monthly", "weekly", "quarterly"][r],
                "workstream": "Production",
                "acceptance_criteria": f"Recurring activity {r + 1} recorded.",
            }
            for r in range(RECURRENCE_COUNT)
        ],
        "notes": ["Synthetic fixture note one.", "Synthetic fixture note two."],
    }


def guide_files():
    return {
        f"0{n + 1}_Example_Guide_{n + 1}.md": f"# Example guide {n + 1}\n\nPlain text body for guide {n + 1}.\n"
        for n in range(GUIDE_COUNT)
    }


def build_archive(
    source=None,
    extra_files=None,
    project_json_text=None,
    guides=True,
    folder=None,
    folder_entry=True,
    compression=zipfile.ZIP_DEFLATED,
):
    """Return ZIP bytes. Pass `source` to mutate the document, or
    `project_json_text` to supply raw (possibly malformed) JSON. `folder` wraps every
    entry in one top-level folder, as Windows "Send to > Compressed folder" does."""
    src = build_source() if source is None else source
    text = project_json_text if project_json_text is not None else json.dumps(src, indent=2)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as z:
        if folder and folder_entry:
            z.writestr(zipfile.ZipInfo(folder + "/", date_time=_FIXED_ZIP_TIME), b"")

        def put(name, data):
            info = zipfile.ZipInfo(f"{folder}/{name}" if folder else name, date_time=_FIXED_ZIP_TIME)
            info.compress_type = compression
            z.writestr(info, data)

        put("project.json", text)
        if guides:
            for name, body in guide_files().items():
                put(name, body)
        for name, body in (extra_files or {}).items():
            put(name, body)
    return buf.getvalue()


def mutated_source(fn):
    """Return a deep copy of the default source after applying fn(source)."""
    src = copy.deepcopy(build_source())
    fn(src)
    return src
