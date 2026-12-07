# Example sessions

Three sessions saved by a test script against the AI service in demo mode, so you can see the folder layout,
`session.json` and `api-log.jsonl` with real API responses. The audio files are test tones, not speech.

| Folder ending | What happened |
|---|---|
| `...f905dc74-...` | Normal session: three answers, summary confirmed, doctor summary, rating |
| `...4830eea1-...` | Patient corrected the summary once, then confirmed version 2 |
| `...0c3f2053-...` | `/alert` raised an urgent alert; doctor summary without confirmation |

`python apps/booth/tools/check_session.py --all apps/booth/examples` passes all three.
