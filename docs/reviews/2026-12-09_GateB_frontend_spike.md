# Gate B frontend spike: React + TypeScript + Vite (GB-1)

Date: 2026-12-09. Question (D-002, D-033 point 6): should the UI move from dependency-free JavaScript to React, TypeScript and Vite before LC-08 (Calendar)?

**Recommendation: adopt it.** The owner decides (§5). Nothing from the spike is in the repository: no code, dependency, API or schema change.

## 1. What was built
A throwaway slice in a temporary folder, run against the unmodified backend and the real launcher, with synthetic data, in Microsoft Edge:
- **Tasks:** search, status filter, board/list, filters saved per project, the edit form (title, status and completion note only) with server field errors, the discard check, and the waiver dialog when completing a blocked task.
- **Calendar:** FullCalendar month, week and list views; month-only tasks listed apart, never placed on a day; dragging asks for confirmation.

313 lines of strict TypeScript. Not built: Overview, Roadmap, Resources, import, backup/restore, project forms, weekly or timed events.

**Tools (owner-approved download, outside the repository):** Node 24.24.0 (SHA-256 checked against nodejs.org), react and react-dom 19.3.1, @fullcalendar/react 7.1.5 (with @full-ui/headless-calendar 7.1.5 and temporal-polyfill 1.0.9), vite 8.4.2, @vitejs/plugin-react 6.3.1, typescript 7.0.2, @types/react 19.3.3, @types/react-dom 19.3.0. Install scripts were disabled.

## 2. Results

| Check | Result |
|---|---|
| Existing Content-Security-Policy, unchanged | No violations on either page. FullCalendar 7 adds no `<style>` tags |
| Network | No request left the app's own origin in the Tasks and Calendar runs |
| Task flow | Search keeps focus; filter survives reload; Escape asks before discarding; a blank title is refused with the field marked; completing a blocked task asks for and saves a waiver |
| Calendar drag | Cancelling puts the task back; so does a refused save, with the server's message shown |
| Type check / build | 1.6 s / 1.4 s |
| Build without network | Yes, from the npm cache; output was byte-identical from a second folder with a space and a non-ASCII name (same machine) |
| Size | Main 231 kB (73 kB gzip); calendar, loaded on demand, 256 kB (73 kB gzip) plus 17 kB CSS. Current `ui.js`: one unminified file, no build |
| Packages | 31 installed (9 runtime); `npm audit`: 0 known vulnerabilities |
| Licences | MIT, Apache-2.0, BSD-3-Clause, ISC; MPL-2.0 for lightningcss (build tool, not shipped). Full review stays with LC-19 |

**10,000-task project,** medians of 3 runs on the owner's PC:

| | Current UI | React slice |
|---|---|---|
| Open the Tasks page | 2.1 s | 2.0 s |
| Type a letter that matches every task | 656 to 755 ms | 38 to 43 ms |
| Narrow to a few matches | 70 ms | 101 ms |
| Clear the search | 559 ms | 329 ms |

Opening is equally slow in both, because the whole project is loaded and drawn. React does not fix that; pagination (D-032) does.

**Type checking the current UI instead:** `tsc --checkJs` on `static/ui.js` reports 222 errors, mostly missing annotations and possibly-null elements. Keeping plain JavaScript with type checks would still need Node as a development tool, and the calendar would still be ours to write.

## 3. What the spike found for the next tickets
1. **The API describes no responses.** None of the 27 operations has a typed success response, so client types were hand-written. Generated types (spec §2) need Pydantic response models; that belongs in the API contract ticket (D-032).
2. **`openapi-typescript` 7.13.0 requires TypeScript 5**, but the current TypeScript is 7.0.2. The contract ticket must choose: pin TypeScript 5, or another generator.
3. **Pagination moves rules to the server.** Task order, "blocked", search and counts are worked out in the browser from the whole project. With pages, the server must do this, and "overdue" depends on the user's local date, so the client has to send it.
4. **Due dates cannot be edited.** `tasks.due_date` exists in the database but no request accepts it. LC-08 needs it in the API; no schema change is needed.
5. **FullCalendar needs work to meet our rules:** its default theme is white on our dark page, calendar tasks were not reachable by keyboard as configured, and dragging is mouse-only, so a date field in the task form stays the keyboard route.
6. **Browser tests:** existing tests call the global `api()` from `ui.js` for setup; a port needs a replacement for that helper. Most selectors can stay if element ids are kept.

## 4. Costs of adopting
- Node 24 becomes a **development** tool, and CI gains install, type check and build steps. Users still need only Python, if the compiled files ship with the app.
- An npm lock file and 31 packages to keep patched, next to the Python locks.
- The remaining pages must be ported (`ui.js` is 611 lines) before new features, with the existing browser tests as the safety net.

## 5. Decisions for the owner
**Outcome: React adopted by the owner on 2026-12-09 (D-035).**

1. **Adopt React + TypeScript + Vite?** Recommended: yes. Gate B adds Calendar, Budget, Assets, Risks and Reviews; the calendar alone would be a large hand-written component, and type checks catch client/API mismatches. Alternative: keep plain JavaScript and write the calendar by hand.
2. **If yes, how do compiled files reach users?** Recommended: commit the compiled files, with CI rebuilding them and failing on any difference, so `start.bat` keeps working from a plain copy without Node. CI's Windows runner must first confirm the identical-build result. Alternative: compile only for releases.
3. **Order.** Recommended: GB-2 API contract, response models, pagination and the Python type checker, with the current UI adjusted to match; GB-3 port the UI with no behaviour change; GB-4 project settings (D-033 point 4); then LC-08.

## 6. Not verified
Other browsers, screen readers, 200% zoom, building on another machine or in CI, the owner's private project, and a Python type checker (not run; its choice is part of GB-2).
