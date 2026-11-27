# ACCEPTANCE-EVIDENCE.md — #1919 验收证据（逐字内联）

样品仓：https://github.com/AWKN-Lab/clawhunt-1919-contract-extractor
一键复跑：`bash setup.sh` → `SELFTEST: PASS`

## AC1：40 条夹具全部解析为期望的规范值（pytest 通过）

- 夹具：`tests/fixtures.json` 共 40 条（F01–F40），覆盖合同编号三种锚点、
  三种日期写法、中文大写日期、三种服务期限写法、5 个电话/日期反例、
  锚点 40 字符窗口内外、新旧编号冲突、两段服务期、闰日与月末截断。
- 测试：`tests/test_fixtures.py` 逐条参数化断言四个字段的值与推算标记，40 项全过。

## AC2：中文大写日期「贰零贰陆年叁月壹日」解析为 2026-03-01

- `parse_chinese_date("贰零贰陆年叁月壹日")` 返回 `2026-03-01`。
- 测试：`tests/test_ac.py::test_chinese_formal_date_parses_to_2026_03_01`、
  `test_chinese_formal_date_via_extractor` 全过；另覆盖拾贰月（2026-12-05）、
  廿日（2026-01-20）、卅壹日（2026-01-31）与常用数字写法（二零二六年三月一日）。
- 变异 M1（中文数字「贰」由 2 改 9）：
  `test_chinese_formal_date_parses_to_2026_03_01` 变红，1 failed。

## AC3：由月数推算的结束日带 end_date_derived=true（测试断言）

- 「为期 12 个月，自2026年3月1日起」推算出 2027-02-28，
  end_date_derived=true；明示止日「自2026年3月1日起至2027年2月28日止」
  的 end_date_derived=false。
- 推算规则（写入 README）：结束日 = 起始日 + N 个月 - 1 天；月份加法按日历月
  进位，月末截断（2026-01-31 + 1 个月 = 2026-02-28，再减 1 天得 2026-02-27）。
- 测试：`test_derived_end_date_carries_end_date_derived_true`、
  `test_explicit_end_date_carries_end_date_derived_false`、
  `test_add_months_clamps_month_end` 全过。

## AC4：电话号码样式与纯日期不会被识别为合同编号（反例测试通过）

- 反例原文：`138-1234-5678`、`2026-03-01`、`202603011234`、`2026/03/01`、
  `13812345678`、`010-12345678`，置于「合同编号：」锚点后，contract_no 均为空列表。
- 测试：`test_phone_style_and_pure_date_not_contract_no`（5 个参数化反例）与
  `test_landline_style_not_contract_no` 全过。
- 变异 M2（电话排除判定改恒假）：
  `test_phone_style_and_pure_date_not_contract_no[138-1234-5678]` 变红，1 failed。

## 一键复跑原始输出

```
60 passed in 0.09s
MUTATION CHECK: PASS
SELFTEST: PASS
```

完整日志：`evidence/pytest-20261127.log`、`evidence/mutation-20261127.log`、
`evidence/selftest-setup-sh-20261127.log`。

## 已知限制

- 本样品是纯规则抽取器（Python 标准库），不含 FastAPI 服务层与数据库迁移；
  正式交付时按任务统一技术约定（Python 3.11+ / FastAPI / SQLAlchemy 2 /
  Alembic / PostgreSQL 16）补齐。
- 合同编号只认大写字母与数字（任务模式原文）；「服务期一年」无明示起始日时
  不推算结束日；同字段多候选冲突只写 conflict=true 供降分，不做自动裁决。
  详见 README「已知限制」。
