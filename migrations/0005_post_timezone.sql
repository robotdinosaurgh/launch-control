-- LC-12a (D-052): the time zone a post's planned time was entered in. Empty when only the day is planned.
ALTER TABLE posts ADD COLUMN timezone TEXT;
