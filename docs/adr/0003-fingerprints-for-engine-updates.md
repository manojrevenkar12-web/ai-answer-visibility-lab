# 0003 Answer fingerprints say when the engine changed

A model update changes answer length and how many brands an answer lists, across all
prompts at once. Testing those distributions week over week flags the engine-week, so
alerts can say "engine update" instead of "your brand". Held-out: cause right 85% of the
time, against 51% for a rule based on how many brands moved.
