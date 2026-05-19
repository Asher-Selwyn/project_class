"""
长期记忆模块。

长期记忆保存在项目根目录的 memory.md 中，并在 Agent 启动/运行时注入
system prompt。用户显式要求“记住”时，才会追加写入。
"""

from __future__ import annotations

import re
from pathlib import Path


MEMORY_FILE_NAME = "memory.md"

_NEGATIVE_PATTERNS = (
    "不要记住",
    "不用记住",
    "别记住",
    "不必记住",
    "不要帮我记住",
    "别帮我记住",
    "do not remember",
    "don't remember",
    "dont remember",
    "please do not remember",
    "please don't remember",
    "please dont remember",
)

_REMEMBER_TRIGGERS = (
    "please remember that",
    "please remember",
    "remember that",
    "remember:",
    "remember",
    "请帮我记住",
    "帮我记住",
    "麻烦记住",
    "请你记住",
    "请记住",
    "青记住",
    "以后请记得",
    "以后记得",
    "请你记得",
    "请牢记",
    "牢记",
    "记住",
)


def read_memory(memory_path: Path) -> str:
    """读取 memory.md 内容；不存在或为空时返回空字符串。"""
    if not memory_path.exists() or not memory_path.is_file():
        return ""
    return memory_path.read_text(encoding="utf-8", errors="replace").strip()


def format_memory_for_prompt(memory_path: Path) -> str:
    """将长期记忆格式化为可追加到 system prompt 的段落。"""
    memory = read_memory(memory_path)
    if not memory:
        return ""
    return (
        "\n\n## 长期记忆\n"
        "以下内容来自项目根目录 memory.md，请在回答中合理参考：\n"
        f"{memory}"
    )


def extract_memory_from_user_input(user_input: str) -> str | None:
    """
    从用户显式记忆请求中提取要保存的内容。

    规则保持简单：命中触发词后，保存触发词后面的文本；如果触发词后没有
    文本，则保存整句。否定表达不写入。
    """
    text = user_input.strip()
    if not text:
        return None

    lower_text = text.casefold()
    if any(pattern in lower_text or pattern in text for pattern in _NEGATIVE_PATTERNS):
        return None

    for trigger in _REMEMBER_TRIGGERS:
        haystack = lower_text if _is_ascii(trigger) else text
        needle = trigger.casefold() if _is_ascii(trigger) else trigger
        idx = haystack.find(needle)
        if idx < 0:
            continue

        after = text[idx + len(trigger):].strip()
        after = after.lstrip("：:，,。.!！ \t\r\n")
        return after or text

    return None


def append_memory(memory_path: Path, memory: str) -> bool:
    """
    以 Markdown bullet 追加长期记忆。

    Returns:
        True 表示实际写入；False 表示内容为空或已存在完全相同的记忆。
    """
    item = _normalize_memory_item(memory)
    if not item:
        return False

    existing_text = read_memory(memory_path)
    existing_items = {
        _normalize_memory_item(line)
        for line in existing_text.splitlines()
        if _normalize_memory_item(line)
    }
    if item in existing_items:
        return False

    memory_path.parent.mkdir(parents=True, exist_ok=True)
    prefix = "" if not existing_text else "\n"
    if memory_path.exists():
        with open(memory_path, "a", encoding="utf-8") as f:
            f.write(f"{prefix}- {item}\n")
    else:
        memory_path.write_text(f"- {item}\n", encoding="utf-8")
    return True


def _normalize_memory_item(value: str) -> str:
    value = value.strip()
    value = re.sub(r"^[-*]\s+", "", value)
    return re.sub(r"\s+", " ", value).strip()


def _is_ascii(value: str) -> bool:
    return all(ord(ch) < 128 for ch in value)
