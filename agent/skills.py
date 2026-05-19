"""
Skill 发现、选择提示词构造和内容读取。

Skill 目录结构固定为 skills/<skill-name>/skill.md。Agent 先把所有
Skill 的名称和描述发给模型选择一个，再读取被选中 Skill 的完整内容。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .config import SkillConfig


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    path: Path


def load_skills(directory: Path) -> list[Skill]:
    """遍历 skills 目录，返回所有包含 skill.md 的文件夹。"""
    if not directory.exists():
        return []

    skills: list[Skill] = []
    for path in sorted(directory.rglob("skill.md")):
        if not path.is_file():
            continue
        skills.append(_parse_skill(path))
    return skills


class SkillManager:
    def __init__(self, config: SkillConfig) -> None:
        self._config = config
        self._skills = load_skills(Path(config.dir)) if config.enabled else []

    @property
    def skills(self) -> list[Skill]:
        return self.available_skills()

    def available_skills(self) -> list[Skill]:
        return list(self._skills)

    def build_selection_prompt(self, user_input: str) -> str:
        """构造只包含 Skill 名称和描述的选择提示词。"""
        lines = [
            "你需要为用户当前任务选择一个最合适的 Skill。",
            "",
            "用户任务：",
            user_input,
            "",
            "可用 Skill：",
        ]
        for index, skill in enumerate(self._skills, 1):
            lines.append(f"{index}. {skill.name} - {skill.description}")
        lines.extend([
            "",
            "请只返回一个 Skill 名称；如果没有合适 Skill，返回 none。",
        ])
        return "\n".join(lines)

    def resolve_choice(self, model_output: str) -> Skill | None:
        """把模型返回的文本解析为 Skill；返回 none 或无法匹配时不选 Skill。"""
        output = model_output.strip()
        if not output:
            return None
        lowered = output.casefold()
        if lowered in {"none", "no", "null", "无", "不选择"}:
            return None

        for skill in self._skills:
            if output == skill.name:
                return skill

        for skill in self._skills:
            if skill.name.casefold() in lowered:
                return skill
        return None

    def read_skill(self, skill: Skill) -> str:
        """读取被选中 Skill 的完整 skill.md 内容。"""
        return skill.path.read_text(encoding="utf-8", errors="replace")


def _parse_skill(path: Path) -> Skill:
    raw = path.read_text(encoding="utf-8", errors="replace")
    metadata, body = _split_frontmatter(raw)
    default_name = path.parent.name
    name = str(metadata.get("name") or default_name).strip() or default_name
    description = str(metadata.get("description") or _first_heading(body) or name).strip()
    return Skill(name=name, description=description, path=path)


def _split_frontmatter(raw: str) -> tuple[dict[str, Any], str]:
    if not raw.startswith("---"):
        return {}, raw
    closing = raw.find("\n---", 3)
    if closing == -1:
        return {}, raw
    metadata_text = raw[3:closing].strip()
    metadata = yaml.safe_load(metadata_text) or {}
    body = raw[closing + len("\n---") :].lstrip()
    return metadata, body


def _first_heading(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip()
    return ""
