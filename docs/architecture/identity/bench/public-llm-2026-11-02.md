# Identity on BTC public sample: `llm`

Date: 2026-11-02 · calls: 15 (ASR variants counted separately) · customer turns: 45 · decider calls: 43 · failed calls: 0 · timeout: 10.0s

- Calls ending on the right customer: **15 / 15**
- Unexpected state changes (e.g. a known customer turned into mismatch): **0**
- Decider latency: p50 1243 ms · p95 1955 ms · max 7875 ms

| Scenario | Call | Turns | Identity | Start | End | Expected | OK |
|---|---|---|---|---|---|---|---|
| SAMPLE-01 | call_1 | text | phone | known | known C001 | C001 | ✅ |
| SAMPLE-01 | call_2 | text | phone | known | known C001 | C001 | ✅ |
| SAMPLE-02 | call_1 | text | phone | known | known C007 | C007 | ✅ |
| SAMPLE-02 | call_2 | text | phone | known | known C007 | C007 | ✅ |
| SAMPLE-03 | call_1 | text | phone | known | known C012 | C012 | ✅ |
| SAMPLE-03 | call_2 | text | phone | known | known C012 | C012 | ✅ |
| SAMPLE-04 | call_1 | text | fb_id | unknown | known C017 | C017 | ✅ |
| SAMPLE-04 | call_2 | text | phone | known | known C017 | C017 | ✅ |
| SAMPLE-05 | call_1 | text | phone | known | known C023 | C023 | ✅ |
| SAMPLE-05 | call_2 | text | phone | known | known C023 | C023 | ✅ |
| SAMPLE-06 | call_1 | text | phone | known | known C030 | C030 | ✅ |
| SAMPLE-06 | call_1 | asr | phone | known | known C030 | C030 | ✅ |
| SAMPLE-06 | call_2 | text | phone | known | known C030 | C030 | ✅ |
| SAMPLE-06 | call_2 | asr | phone | known | known C030 | C030 | ✅ |
| SAMPLE-07 | call_1 | text | phone | known | known C041 | C041 | ✅ |

Notes: the test set has no agent replies, so the decider sees `agent_asked` empty. Public sample has no shared-phone or stranger cases; those are in `cases.jsonl`.
