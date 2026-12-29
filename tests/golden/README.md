# 标准测试集 v1（golden）

错误 30 例、正确 24 例，写在 `cases.yaml`（v1 各 20 例；2026-12-25 加主控通信板 5 错 2 对，2026-12-26 加铺铜细脖子、负载接到输入口后面 2 错；2026-12-29 加电源板和电流核对 3 错 2 对，都由 Eddie 定稿）。每个错误例只改坏一处，必须被拒，而且要因为该拒的原因被拒；正确例不许误报，其中 4 例专测“缺数据必须判未知”。

- **定稿后，`cases.yaml` 里的预期（`expect`、`no_fail`、`reason`）只有 Eddie 能改。** 程序改了、测试不过，改程序，不改预期。
- `parts/` 是测试用的假器件，标着“测试用”，不进元器件库（`parts/`），也不能拿去设计。
- 运行：`python -m pytest tests/test_golden.py`，不用装 KiCad、不联网。板子用 `designs/*/report/board-model.json.gz`。
