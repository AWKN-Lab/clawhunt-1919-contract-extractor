"""合同编号、签约日期与服务期限的规则抽取器。

ClawHunt #1919（S5-DOC-011）：会员空间平台 · 文档自动化（合同字段识别）。

入口：``rule_extract_basic(structure)``，输出 contract_no、sign_date、
service_start、service_end 四个字段的候选列表，每个候选带 value、score、
char_start、char_end、conflict；service_end 的候选另带 end_date_derived。

``structure`` 接受两种形态：

- ``str``：合同全文（纯文本）。
- ``dict``：``{"text": 全文, "signing_page": 签署页文本（可选）,
  "first_paragraph": 首段文本（可选）}``。提供签署页时，签约日期优先
  在签署页里找「签订日期 / 签署日期」；提供首段时，首部落款回退规则
  在该首段里找。未提供时，两条规则都在全文里找。

规则清单（与 README 同步）：

R1 合同编号：锚点词「合同编号」「编号」「Contract No.」后 40 字符内
   匹配 ``[A-Z0-9\\-/]{6,32}``；取窗口内第一个通过排除规则的匹配。
R2 排除：纯数字长串、纯日期形（``2026-03-01`` / ``2026/03/01``）、
   电话号码样式（``138-1234-5678``、``010-12345678``、``13812345678``）
   一律不识别为合同编号。
R3 日期写法：``2026年3月1日``、``2026-03-01``、``2026.3.1``（含
   ``2026/3/1``）、中文大写日期「贰零贰陆年叁月壹日」等，统一输出 ISO 日期。
R4 中文大写日期：年份为四位大写/常用数字；月、日支持十 / 拾 / 廿 / 卅
   写法（如拾贰月、廿日、卅壹日）；非法日期（如 2026 年 2 月 30 日）不采纳。
R5 签约日期：优先取「签订日期 / 签署日期 / 签约日期」锚点后的第一个日期
   （score 0.95）；其次取首段中含「落款 / 签署 / 签订」的段落里的第一个日期
   （score 0.80）；两处都没有时不猜测，返回空列表。
R6 服务期限「自…起至…止」：起止日均为明示日期，end_date_derived=false。
R7 服务期限「为期 N 个月，自…起」：结束日 = 起始日 + N 个月 - 1 天，
   end_date_derived=true；N 支持阿拉伯数字与中文数字（一 / 三 / 十二个月），
   「为期一年」按 12 个月计。
R8 服务期限「服务期 / 服务期限 N 年 / N 个月」：就近取同一文本内的
   「自…起」起始日推算结束日（结束日 = 起始日 + N 个月 - 1 天，
   end_date_derived=true）；没有明示起始日时不推算。
R9 月份加法按日历月进位，月末截断（如 2026-01-31 + 1 个月 = 2026-02-28，
   再减 1 天得 2026-02-27）。
R10 同字段多候选且值不同时，每个候选写 conflict=true，供置信度计算降分；
    单候选或同值去重后写 conflict=false。

只用 Python 标准库；不读环境变量、不发网络请求、不含任何真实个人信息。
"""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

__all__ = ["rule_extract_basic", "parse_chinese_date", "add_months"]

# ---------------------------------------------------------------- 中文数字

_CN_DIGITS = {
    "零": 0, "一": 1, "二": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
    "壹": 1, "贰": 2, "叁": 3, "肆": 4, "伍": 5,
    "陆": 6, "柒": 7, "捌": 8, "玖": 9,
    "两": 2,  # 数量词，如「两年」「两个月」
}
_CN_NUM_CHARS = "".join(_CN_DIGITS) + "十拾廿卅"


def _cn_number(text: str):
    """解析 1~31 的中文数字（如 三、十二、拾贰、廿、廿一、卅壹），失败返回 None。"""
    if not text:
        return None
    if len(text) == 1:
        if text in _CN_DIGITS:
            return _CN_DIGITS[text]
        if text in ("十", "拾"):
            return 10
        if text == "廿":
            return 20
        if text == "卅":
            return 30
        return None
    for sep in ("十", "拾"):
        if sep in text:
            head, _, tail = text.partition(sep)
            tens = 1 if head == "" else _CN_DIGITS.get(head)
            ones = 0 if tail == "" else _CN_DIGITS.get(tail)
            if tens is None or ones is None:
                return None
            return tens * 10 + ones
    if text[0] == "廿":
        if len(text) == 2 and text[1] in _CN_DIGITS:
            return 20 + _CN_DIGITS[text[1]]
        return None
    if text[0] == "卅":
        if len(text) == 2 and text[1] in _CN_DIGITS:
            return 30 + _CN_DIGITS[text[1]]
        return None
    return None


# ---------------------------------------------------------------- 日期解析

_ARABIC_YMD = re.compile(r"(?<!\d)(\d{4})年(\d{1,2})月(\d{1,2})日")
_ARABIC_SEP = re.compile(r"(?<!\d)(\d{4})[-./](\d{1,2})[-./](\d{1,2})(?!\d)")
_FORMAL = re.compile(
    "([%s]{4})年([%s]{1,3})月([%s]{1,3})日"
    % (_CN_DIGITS and "".join(_CN_DIGITS), _CN_NUM_CHARS, _CN_NUM_CHARS)
)


def _valid_date(year: int, month: int, day: int):
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _iso_from_ymd(year: int, month: int, day: int):
    parsed = _valid_date(year, month, day)
    return parsed.isoformat() if parsed else None


def parse_chinese_date(text: str):
    """解析一段中文大写/常用数字日期（如 贰零贰陆年叁月壹日），返回 ISO 日期或 None。"""
    match = _FORMAL.search(text)
    if not match:
        return None
    year_chars, month_chars, day_chars = match.groups()
    year = int("".join(str(_CN_DIGITS[c]) for c in year_chars))
    month = _cn_number(month_chars)
    day = _cn_number(day_chars)
    if month is None or day is None:
        return None
    return _iso_from_ymd(year, month, day)


def _date_at(text: str, pos: int):
    """在 text[pos] 处锚定匹配一个日期，返回 (end_pos, iso) 或 None。"""
    match = _FORMAL.match(text, pos)
    if match:
        year_chars, month_chars, day_chars = match.groups()
        year = int("".join(str(_CN_DIGITS[c]) for c in year_chars))
        month = _cn_number(month_chars)
        day = _cn_number(day_chars)
        if month is not None and day is not None:
            iso = _iso_from_ymd(year, month, day)
            if iso:
                return match.end(), iso
        return None
    match = _ARABIC_YMD.match(text, pos)
    if match:
        iso = _iso_from_ymd(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        return (match.end(), iso) if iso else None
    match = _ARABIC_SEP.match(text, pos)
    if match:
        iso = _iso_from_ymd(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        return (match.end(), iso) if iso else None
    return None


def _find_date_tokens(text: str):
    """找出文本内全部日期 token：[(start, end, iso)]，按位置排序，去重叠。"""
    found = []
    for regex, kind in ((_FORMAL, "formal"), (_ARABIC_YMD, "ymd"), (_ARABIC_SEP, "sep")):
        for match in regex.finditer(text):
            if kind == "formal":
                year_chars, month_chars, day_chars = match.groups()
                year = int("".join(str(_CN_DIGITS[c]) for c in year_chars))
                month = _cn_number(month_chars)
                day = _cn_number(day_chars)
                iso = _iso_from_ymd(year, month, day) if month is not None and day is not None else None
            else:
                iso = _iso_from_ymd(int(match.group(1)), int(match.group(2)), int(match.group(3)))
            if iso:
                found.append((match.start(), match.end(), iso))
    found.sort(key=lambda item: (item[0], item[1]))
    deduped = []
    for token in found:
        if deduped and token[0] < deduped[-1][1]:
            continue
        deduped.append(token)
    return deduped


def add_months(day: date, months: int) -> date:
    """日历月加法，月末截断（如 2026-01-31 + 1 个月 = 2026-02-28）。"""
    total = (day.month - 1) + months
    year = day.year + total // 12
    month = total % 12 + 1
    clamped = min(day.day, calendar.monthrange(year, month)[1])
    return date(year, month, clamped)


def _derive_end(start_iso: str, months: int) -> str:
    start = date.fromisoformat(start_iso)
    return (add_months(start, months) - timedelta(days=1)).isoformat()


# ---------------------------------------------------------------- 合同编号

_CONTRACT_ANCHORS = ("合同编号", "Contract No.", "编号")
_CONTRACT_NO_RE = re.compile(r"[A-Z0-9][A-Z0-9\-/]{5,31}")
_DATE_SHAPED_RE = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}$")
_PHONE_RE = re.compile(r"^(?:1\d{2}-\d{4}-\d{4}|\d{3,4}-\d{7,8}|\d{3}-\d{3,4}-\d{4})$")
_ANCHOR_WINDOW = 40


def _excluded_contract_no(candidate: str) -> bool:
    """R2：纯数字长串、纯日期形、电话号码样式一律不识别为合同编号。"""
    if candidate.isdigit():
        return True
    if _DATE_SHAPED_RE.match(candidate):
        return True
    if _PHONE_RE.match(candidate):
        return True
    return False


def _extract_contract_no(text: str):
    used_spans = []
    anchors = []
    for anchor in _CONTRACT_ANCHORS:
        start = 0
        while True:
            idx = text.find(anchor, start)
            if idx == -1:
                break
            end = idx + len(anchor)
            # 「编号」是「合同编号」的子串：落在已登记锚点内的出现不重复计。
            if any(idx < used_end and end > used_start for used_start, used_end in used_spans):
                start = end
                continue
            used_spans.append((idx, end))
            anchors.append((idx, end))
            start = end
    anchors.sort()
    candidates = []
    seen_values = set()
    for _, anchor_end in anchors:
        window = text[anchor_end:anchor_end + _ANCHOR_WINDOW]
        for match in _CONTRACT_NO_RE.finditer(window):
            raw = match.group(0).rstrip("-/")
            if len(raw) < 6:
                continue
            if _excluded_contract_no(raw):
                continue
            if raw in seen_values:
                break
            seen_values.add(raw)
            candidates.append({
                "value": raw,
                "score": 0.90,
                "char_start": anchor_end + match.start(),
                "char_end": anchor_end + match.start() + len(raw),
            })
            break
    return candidates


# ---------------------------------------------------------------- 签约日期

_SIGN_ANCHORS = ("签订日期", "签署日期", "签约日期")


def _date_after_anchor(text: str, score: float):
    """在 text 里找签约锚点后 40 字符内的第一个日期，返回候选或 None。"""
    for anchor in _SIGN_ANCHORS:
        start = 0
        while True:
            idx = text.find(anchor, start)
            if idx == -1:
                break
            window_start = idx + len(anchor)
            window = text[window_start:window_start + _ANCHOR_WINDOW]
            tokens = _find_date_tokens(window)
            if tokens:
                token_start, token_end, iso = tokens[0]
                return {
                    "value": iso,
                    "score": score,
                    "char_start": window_start + token_start,
                    "char_end": window_start + token_end,
                }
            start = window_start
    return None


def _first_paragraph(text: str) -> str:
    chunk = text.split("\n\n", 1)[0]
    return chunk if chunk.strip() else text[:400]


def _extract_sign_date(text: str, signing_page=None, first_paragraph=None):
    # R5 优先：签署页的「签订日期 / 签署日期」。
    if signing_page:
        candidate = _date_after_anchor(signing_page, 0.95)
        if candidate:
            base = text.find(signing_page)
            if base != -1:
                candidate["char_start"] += base
                candidate["char_end"] += base
            return [candidate]
    candidate = _date_after_anchor(text, 0.95)
    if candidate:
        return [candidate]
    # R5 其次：首段中含「落款 / 签署 / 签订」的段落里的第一个日期。
    paragraph = first_paragraph if first_paragraph is not None else _first_paragraph(text)
    if paragraph and any(word in paragraph for word in ("落款", "签署", "签订")):
        tokens = _find_date_tokens(paragraph)
        if tokens:
            token_start, token_end, iso = tokens[0]
            base = text.find(paragraph)
            offset = base if base != -1 else 0
            return [{
                "value": iso,
                "score": 0.80,
                "char_start": offset + token_start,
                "char_end": offset + token_end,
            }]
    return []


# ---------------------------------------------------------------- 服务期限

_MONTHS_NUM_RE = r"([0-9]+|[一二两三四五六七八九十拾壹贰叁肆伍陆柒捌玖廿卅]+)"


def _parse_months(number_text: str, unit: str):
    if number_text.isdigit():
        number = int(number_text)
    else:
        number = _cn_number(number_text)
        if number is None:
            return None
    if "年" in unit:
        return number * 12
    return number


def _find_self_starts(text: str):
    """找出全部「自 <日期> 起」出现：[(anchor_pos, date_start, date_end, iso)]。"""
    starts = []
    for match in re.finditer("自", text):
        pos = match.end()
        while pos < len(text) and text[pos] in " \t":
            pos += 1
        found = _date_at(text, pos)
        if not found:
            continue
        date_end, iso = found
        after = date_end
        while after < len(text) and text[after] in " \t":
            after += 1
        if after < len(text) and text[after] == "起":
            starts.append((match.start(), pos, date_end, iso))
    return starts


def _extract_service_period(text: str):
    starts = []
    ends = []
    seen_start_values = set()
    seen_end_values = set()

    def add_start(iso, start_pos, end_pos, score):
        if iso in seen_start_values:
            return
        seen_start_values.add(iso)
        starts.append({
            "value": iso, "score": score,
            "char_start": start_pos, "char_end": end_pos,
        })

    def add_end(iso, start_pos, end_pos, score, derived):
        if iso in seen_end_values:
            return
        seen_end_values.add(iso)
        ends.append({
            "value": iso, "score": score,
            "char_start": start_pos, "char_end": end_pos,
            "end_date_derived": derived,
        })

    self_starts = _find_self_starts(text)
    explicit_end_starts = set()

    # R6：自…起至…止（明示结束日）。
    for anchor_pos, date_start, date_end, start_iso in self_starts:
        add_start(start_iso, date_start, date_end, 0.90)
        after_qi = date_end
        while after_qi < len(text) and text[after_qi] in " \t":
            after_qi += 1
        search_from = after_qi + 1
        segment = text[search_from:search_from + 60]
        zhi = re.search(r"至\s*", segment)
        if not zhi:
            continue
        pos = search_from + zhi.end()
        while pos < len(text) and text[pos] in " \t":
            pos += 1
        found = _date_at(text, pos)
        if not found:
            continue
        end_end, end_iso = found
        after = end_end
        while after < len(text) and text[after] in " \t":
            after += 1
        if after < len(text) and text[after] == "止":
            add_end(end_iso, pos, end_end, 0.90, False)
            explicit_end_starts.add(start_iso)

    # R7：为期 N 个月/年，自…起（推算结束日）。
    for match in re.finditer(r"为期\s*" + _MONTHS_NUM_RE + r"\s*(个\s*月|年)", text):
        months = _parse_months(match.group(1), match.group(2))
        if months is None:
            continue
        segment = text[match.end():match.end() + 60]
        zi = re.search(r"自\s*", segment)
        if not zi:
            continue
        pos = match.end() + zi.end()
        while pos < len(text) and text[pos] in " \t":
            pos += 1
        found = _date_at(text, pos)
        if not found:
            continue
        date_end, start_iso = found
        after = date_end
        while after < len(text) and text[after] in " \t":
            after += 1
        if after >= len(text) or text[after] != "起":
            continue
        add_start(start_iso, pos, date_end, 0.85)
        if start_iso not in explicit_end_starts:
            add_end(_derive_end(start_iso, months), match.start(), date_end, 0.85, True)

    # R8：服务期 / 服务期限 N 年 / N 个月（就近取「自…起」起始日推算）。
    for match in re.finditer(
        r"服务期(?:限)?\s*(?:为)?\s*" + _MONTHS_NUM_RE + r"\s*(个\s*月|年)", text
    ):
        months = _parse_months(match.group(1), match.group(2))
        if months is None:
            continue
        nearest = None
        for anchor_pos, date_start, date_end, start_iso in self_starts:
            distance = abs(anchor_pos - match.start())
            if distance <= 120 and (nearest is None or distance < nearest[0]):
                nearest = (distance, anchor_pos, date_start, date_end, start_iso)
        if nearest is None:
            continue
        _, _, date_start, date_end, start_iso = nearest
        add_start(start_iso, date_start, date_end, 0.85)
        if start_iso not in explicit_end_starts:
            add_end(_derive_end(start_iso, months), match.start(), date_end, 0.85, True)

    # 只有「服务自…起」而无结束信息时，起始日仍作为候选。
    for match in re.finditer(r"服务自\s*", text):
        pos = match.end()
        while pos < len(text) and text[pos] in " \t":
            pos += 1
        found = _date_at(text, pos)
        if not found:
            continue
        date_end, start_iso = found
        after = date_end
        while after < len(text) and text[after] in " \t":
            after += 1
        if after < len(text) and text[after] == "起":
            add_start(start_iso, pos, date_end, 0.85)

    starts.sort(key=lambda item: item["char_start"])
    ends.sort(key=lambda item: item["char_start"])
    return starts, ends


# ---------------------------------------------------------------- 入口

def _mark_conflict(candidates):
    """R10：同字段多候选且值不同时，每个候选写 conflict=true。"""
    values = {item["value"] for item in candidates}
    conflict = len(values) > 1
    for item in candidates:
        item["conflict"] = conflict
    return candidates


def rule_extract_basic(structure):
    """抽取合同编号、签约日期与服务期限。

    ``structure`` 为合同全文（str）或 dict（{"text", "signing_page"?,
    "first_paragraph"?}）。返回 dict，四个键各为候选列表。
    """
    if isinstance(structure, dict):
        text = structure.get("text", "") or ""
        signing_page = structure.get("signing_page")
        first_paragraph = structure.get("first_paragraph")
    else:
        text = structure if isinstance(structure, str) else ""
        signing_page = None
        first_paragraph = None

    contract_no = _mark_conflict(_extract_contract_no(text))
    sign_date = _mark_conflict(_extract_sign_date(text, signing_page, first_paragraph))
    service_start, service_end = _extract_service_period(text)
    service_start = _mark_conflict(service_start)
    service_end = _mark_conflict(service_end)

    return {
        "contract_no": contract_no,
        "sign_date": sign_date,
        "service_start": service_start,
        "service_end": service_end,
    }
