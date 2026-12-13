-- LC-15b (D-062): until now the release day was planned or past, and never meant that the game was released (D-041).
-- So each stored day is a planned day. From here on, an actual release day is one that the user recorded.
UPDATE projects SET planned_release_date=actual_release_date, actual_release_date=NULL WHERE actual_release_date IS NOT NULL;
