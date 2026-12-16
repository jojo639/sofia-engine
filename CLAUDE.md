# Rules for working on sofia-engine
- The rulebook is frozen and read by hash (`rulebook/lock.json`). Never edit rule text from here; changes go to the next protocol version in the project folder.
- Sealed records are never edited. A change is a new record version.
- Prompts (doc 05) carry no example from the acceptance events: BM-055/Hormuz, BM-007, 014, 021, 041, 066.
- Model use: Haiku 5.5 wherever a measured test allows; Reader A Sonnet 5.5. Log tokens and cost per run.
- Never set a record's `outcome` by hand: it is computed (protocol 8.1, P-8).
