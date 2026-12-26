# Adapter regression suite

`test_recorded_replies.py` runs every reply file `tests/integrations/<adapter>/replies/<case>.json` through the translation
function named in the file and compares the neutral model with the expectation (`paths`, or `raises`). Add a case by adding a
file; no code change. Documentation values only, never data of a real device. The sign-in, pause and allow-list behaviour of
each adapter stays in its own tests under `tests/integrations/<adapter>/`.
