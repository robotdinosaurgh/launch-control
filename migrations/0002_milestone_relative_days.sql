-- LC-08d (D-042): a milestone can be counted from the release day, as tasks and events already can.
ALTER TABLE milestones ADD COLUMN relative_days INTEGER;
