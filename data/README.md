# Data

`corpus/units.{en,de}.jsonl` are derived from Regulation (EU) 2024/1689 (the AI Act), obtained from the
Publications Office of the European Union (Cellar). © European Union, https://eur-lex.europa.eu/. Reuse
is authorised provided the source is acknowledged (Commission Decision 2011/833/EU). Only the acts
published in the Official Journal are authentic.

The corpus combines two official documents:

| Part | Source | `version` |
|---|---|---|
| Articles and annexes | Consolidated version of 27 July 2026, CELEX `02024R1689-20260727`, which includes Regulation (EU) 2026/1744 ("Digital Omnibus on AI", OJ L 24.7.2026) | `cons-2026-07-27` |
| Recitals | Official Journal text, CELEX `32024R1689` (consolidated texts carry no recitals) | `oj-2024` |

Each unit's `amended` field is `inserted`, `replaced` or empty, taken from the official ▼M1 / ▼B
markers of the consolidated text (EN markup is authoritative, so DE and EN agree). Where the two
language versions mark a unit differently, `corpus/amended_conflicts.json` records both values
(currently 2 units: `art-3-pt-40`, `art-6-1b`), so the choice stays visible and reviewable. Consolidated texts
are documentation only; they are not legally binding.

`raw/` (downloads) and `index/` (built search indexes) are not committed. `kompass fetch && kompass
build` reproduces both.
