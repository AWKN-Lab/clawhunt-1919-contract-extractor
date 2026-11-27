# S5-DOC-011 会员空间平台 · 合同编号、签约日期与服务期限的规则抽取器

ClawHunt #1919 投标样品：`rule_extract_basic(structure)`，输出 contract_no、
sign_date、service_start、service_end 四个字段的候选列表（每个候选带 value、
score、char_start、char_end、conflict；service_end 的候选另带 end_date_derived）。
纯 Python 标准库实现，无真实接口、无真实数据库、无网络请求。

## 一键复跑

```bash
bash setup.sh
```

预期输出：`SELFTEST: PASS`（pytest 全过 + 变异自证 PASS + MANIFEST 全 OK）。
本机实测：Python 3.12.3，pytest 见 `evidence/pytest-20261127.log`。

## 结构

| 位置 | 内容 |
|---|---|
| `src/contract_extractor/__init__.py` | 规则抽取器：合同编号、签约日期、服务期限、中文日期解析 |
| `tests/fixtures.json` | 40 条虚构日期与编号写法的单元测试夹具 |
| `tests/test_fixtures.py` | AC1：40 条夹具逐条参数化断言 |
| `tests/test_ac.py` | AC2 / AC3 / AC4 与冲突、优先级、位置等边界测试 |
| `scripts/mutation_check.py` | 变异自证：M1 破坏大写日期映射、M2 禁用电话排除，目标测试必须变红 |
| `scripts/make_manifest.py` | 生成 MANIFEST.sha256 |
| `evidence/` | 原始日志 |

## 输入形态

`rule_extract_basic(structure)` 接受两种形态：

- `str`：合同全文（纯文本）。
- `dict`：`{"text": 全文, "signing_page": 签署页文本（可选）,
  "first_paragraph": 首段文本（可选）}`。提供签署页时，签约日期优先
  在签署页里找「签订日期 / 签署日期」；提供首段时，首部落款回退规则
  在该首段里找。未提供时，两条规则都在全文里找。

## 规则清单

- **R1 合同编号**：锚点词「合同编号」「编号」「Contract No.」后 40 字符内
  匹配 `[A-Z0-9\-/]{6,32}`；取窗口内第一个通过排除规则的匹配。
  锚点后超过 40 字符才出现的编号不命中（夹具 F34）。
- **R2 排除**：纯数字长串、纯日期形（`2026-03-01` / `2026/03/01`）、
  电话号码样式（`138-1234-5678`、`010-12345678`、`13812345678`）
  一律不识别为合同编号。
- **R3 日期写法**：`2026年3月1日`、`2026-03-01`、`2026.3.1`（含
  `2026/3/1`）、中文大写日期「贰零贰陆年叁月壹日」等，统一输出 ISO 日期；
  非法日期（如 2026 年 2 月 30 日）不采纳。
- **R4 中文大写日期**：年份为四位大写/常用数字；月、日支持十 / 拾 / 廿 / 卅
  写法（如拾贰月、廿日、卅壹日）；也接受常用数字中文日期（如二零二六年三月一日）。
- **R5 签约日期**：优先取「签订日期 / 签署日期 / 签约日期」锚点后的第一个日期
  （score 0.95）；其次取首段中含「落款 / 签署 / 签订」的段落里的第一个日期
  （score 0.80）；两处都没有时不猜测，返回空列表。
- **R6 服务期限「自…起至…止」**：起止日均为明示日期，end_date_derived=false。
- **R7 服务期限「为期 N 个月，自…起」**：结束日 = 起始日 + N 个月 - 1 天，
  end_date_derived=true；N 支持阿拉伯数字与中文数字（一 / 三 / 十二个月），
  「为期一年」按 12 个月计。
- **R8 服务期限「服务期 / 服务期限 N 年 / N 个月」**：就近取同一文本内的
  「自…起」起始日推算结束日（结束日 = 起始日 + N 个月 - 1 天，
  end_date_derived=true）；没有明示起始日时不推算（夹具 F38）。
- **R9 月份加法按日历月进位，月末截断**：如 2026-01-31 + 1 个月 = 2026-02-28，
  再减 1 天得 2026-02-27；2024-02-29 + 12 个月 = 2025-02-28，再减 1 天得
  2025-02-27。
- **R10 冲突**：同字段多候选且值不同时，每个候选写 conflict=true，供置信度
  计算降分；单候选或同值去重后写 conflict=false。

## 验收标准逐条对照

1. **40 条夹具全部解析为期望的规范值（pytest 通过）**——
   `tests/fixtures.json` 共 40 条（F01–F40），`tests/test_fixtures.py`
   逐条参数化断言四个字段的值与推算标记，40 项全过。
2. **中文大写日期「贰零贰陆年叁月壹日」解析为 2026-03-01**——
   `tests/test_ac.py::test_chinese_formal_date_parses_to_2026_03_01` 与
   `test_chinese_formal_date_via_extractor` 断言；另覆盖拾贰月、廿日、
   卅壹日与常用数字写法。
3. **由月数推算的结束日带 end_date_derived=true（测试断言）**——
   `test_derived_end_date_carries_end_date_derived_true` 断言
   「为期 12 个月，自2026年3月1日起」推算出 2027-02-28 且
   end_date_derived=true；`test_explicit_end_date_carries_end_date_derived_false`
   断言明示止日为 false。
4. **电话号码样式与纯日期不会被识别为合同编号（反例测试通过）**——
   `test_phone_style_and_pure_date_not_contract_no`（5 个参数化反例：
   `138-1234-5678`、`2026-03-01`、`202603011234`、`2026/03/01`、
   `13812345678`）与 `test_landline_style_not_contract_no`
  （`010-12345678`）全过。

## 正式交付说明

- 正式交付：Python 3.11+ / FastAPI / SQLAlchemy 2 模块，按任务统一技术约定
  落入会员空间平台 Stage V 文档自动化模块；接口桩与 mock 先行，对接点写进
  README；业务表含 id（UUID）、org_id、site_id、created_at、created_by、
  updated_at、deleted_at（软删除）；金额以「分」存整数；配置与密钥只从
  环境变量读取；不引入向境外发送数据的第三方 SDK。
- 本样品是纯规则抽取器（标准库），不含 FastAPI 服务层与数据库迁移；
  正式交付时按上述约定补齐服务层、Alembic 迁移与平台集成测试。
- 样品只用虚构测试数据，不出现客户名称与任何真实个人信息。

## 已知限制

- 合同编号只认大写字母与数字（任务模式 `[A-Z0-9\-/]{6,32}` 原文），
  小写字母编号不在本单模式内；正式交付时与核心团队确认是否放宽。
- 签约日期回退规则只认首段含「落款 / 签署 / 签订」的段落；无任何
  签约线索的文本返回空列表，不猜测。
- 「服务期一年」无明示起始日时不推算结束日（夹具 F38）；正式交付时
  与核心团队确认是否以签约日期作默认起始日。
- 同字段多候选冲突只写 conflict=true 供降分，不做自动裁决；裁决逻辑
  由核对人确认（end_date_derived=true 的推算结束日同样供核对人确认）。
