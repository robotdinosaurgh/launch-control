-- LC-15 (D-061): the planned release day, apart from the day the game was released. Existing days stay where they are.
ALTER TABLE projects ADD COLUMN planned_release_date TEXT;
-- The list an entry belongs to: gate, launch (the launch day) or support (after the release).
ALTER TABLE release_checks ADD COLUMN kind TEXT NOT NULL DEFAULT 'gate';
-- Days from the release, as for tasks and milestones. Empty for an entry without a day.
ALTER TABLE release_checks ADD COLUMN relative_days INTEGER;
