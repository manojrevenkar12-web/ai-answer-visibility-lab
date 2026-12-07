# 0002 Intervals resample prompts, not calls

Calls of the same prompt share that prompt's effect on each brand, so they are not
independent. Intervals treat the prompt as the unit, within volume-weighted strata.
Held-out: call-level intervals raised false alerts 1.6x.
