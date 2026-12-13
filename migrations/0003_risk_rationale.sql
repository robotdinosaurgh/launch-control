-- LC-10c (D-048): why a risk has its likelihood and impact. Spec 01 asks for it, and the first schema had no place for it.
ALTER TABLE risks ADD COLUMN rationale TEXT;
