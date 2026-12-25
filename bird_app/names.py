"""鸟种名称的规范化工具。

- 空白：鸟名里不应有空格（实测名录 1641 条里的中文鸟名没有一条含空白），
  因此“白 鹭”和“白鹭”必须视为同一个鸟种，存储时也统一去掉空白；
- 异体字：名录中部分鸟名存在新旧两种写法（如 小鸊鷉 / 小䴙䴘），统一为常用写法，
  避免同一个鸟种因字形差异被当成两个物种统计。
"""

import re

_ORD_MAP = {
    0x9DC9: 0x4D18,  # 鷉 -> 䴘
    0x9E0A: 0x4D19,  # 鸊 -> 䴙
}

_WHITESPACE = re.compile(r"\s+")


def clean_display_name(name: str) -> str:
    """存储用的名称：去掉所有空白（含全角空格），保留用户输入的字形。"""
    return _WHITESPACE.sub("", (name or "").replace("\u3000", " "))


def normalize_species_name(name: str) -> str:
    """匹配名录用的名称：去空白 + 统一异体字。"""
    return clean_display_name(name).translate(_ORD_MAP)


def species_key(name: str) -> str:
    """判定“同一个鸟种”的比较键：忽略空白、字形差异与大小写。"""
    return normalize_species_name(name).casefold()
