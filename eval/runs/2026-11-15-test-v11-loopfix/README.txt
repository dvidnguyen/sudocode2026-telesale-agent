test_v1_1 sau đợt sửa lặp 2026-11-15 (J032 bị loại, J047 sinh lại bằng luna). --parallel 4.
J033, J034 crash ở full vì runner che biến customer (đã sửa, test tests/test_run_eval.py::test_seed_history_scenario_runs_in_full); chạy lại riêng 2 kịch bản (full_J033_J034.jsonl) rồi ghép vào full.jsonl. Bản gốc có crash: full.crashed.jsonl.
