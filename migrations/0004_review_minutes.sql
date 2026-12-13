-- LC-11c (D-051): the time worked in a week, typed in by the user. Spec 01 asks for it, and the first schema had no place for it.
ALTER TABLE weekly_reviews ADD COLUMN minutes_worked INTEGER CHECK(minutes_worked>=0);
