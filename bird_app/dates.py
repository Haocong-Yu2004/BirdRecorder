"""日期文本的规范化。

数据库里的日期一律按 `YYYY-MM-DD` 存储；此前日期是自由文本，`2024-6-1`
这种写法会让排序和“加新”判定（按字符串比较）出错，因此统一在这里收口。
"""

import re
from datetime import date as _date, time as _time
from typing import Optional

_TIME_SUFFIX = (
    r"(?:(?:\s+|T)(?P<time>\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?"
    r"(?:Z|[+-]\d{2}:\d{2})?))?"
)
_PATTERNS = (
    re.compile(r"(?P<year>\d{4})\s*(?P<sep>[-/.])\s*(?P<month>\d{1,2})"
               r"\s*(?P=sep)\s*(?P<day>\d{1,2})" + _TIME_SUFFIX),
    re.compile(r"(?P<year>\d{4})\s*年\s*(?P<month>\d{1,2})\s*月\s*"
               r"(?P<day>\d{1,2})\s*日?" + _TIME_SUFFIX),
)


def normalize_date(text: str) -> Optional[str]:
    """把用户输入的日期规范成 `YYYY-MM-DD`；无法识别时返回 None。"""
    if not text:
        return None
    value = str(text).strip()
    match = None
    for pattern in _PATTERNS:
        match = pattern.fullmatch(value)
        if match:
            break
    if not match:
        return None
    year, month, day = (int(match.group(g)) for g in ("year", "month", "day"))
    try:
        # 接受明确的时间格式，但不能把非法时间或任意后缀静默截掉。
        if match.group("time"):
            _time.fromisoformat(match.group("time").replace("Z", "+00:00"))
        return _date(year, month, day).isoformat()
    except ValueError:
        return None
