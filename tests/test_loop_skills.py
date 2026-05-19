"""
test_loop_skills.py - AgentLoop 的 Skill 选择与执行前置流程测试。
"""

from __future__ import annotations

from pathlib import Path

from agent.config import AgentConfig, SkillConfig
from agent.loop import AgentLoop
from agent.llm import _BlockingLLMResponse
from tests.conftest import make_blocking_completion


class RecordingLLM:
    def __init__(self):
        self.messages_seen: list[list[dict]] = []
        self._responses = [
            _BlockingLLMResponse(make_blocking_completion("python-coder")),
            _BlockingLLMResponse(make_blocking_completion("已按 skill 回答")),
        ]

    def chat_blocking(self, messages, tools=None):
        self.messages_seen.append(messages)
        return self._responses.pop(0)


def test_loop_selects_skill_before_react_call(
    default_config: AgentConfig,
    empty_session,
    tmp_path: Path,
):
    skills_dir = tmp_path / "skills"
    skill_dir = skills_dir / "python-coder"
    skill_dir.mkdir(parents=True)
    (skill_dir / "skill.md").write_text(
        """---
name: python-coder
description: 面向 Python 代码任务的工程实现 Skill
---
# Python Coder

写代码前先说明设计，再给出可运行实现。
""",
        encoding="utf-8",
    )
    default_config.skills = SkillConfig(enabled=True, dir=str(skills_dir))
    llm = RecordingLLM()
    loop = AgentLoop(default_config, empty_session, llm)  # type: ignore[arg-type]

    result = loop.run("请用 Python 写一个排序函数")

    assert result == "已按 skill 回答"
    assert len(llm.messages_seen) == 2
    selection_messages = llm.messages_seen[0]
    assert "python-coder - 面向 Python 代码任务的工程实现 Skill" in selection_messages[-1]["content"]
    react_messages = llm.messages_seen[1]
    assert any("[Skill: python-coder]" in m.get("content", "") for m in react_messages)
    assert any("写代码前先说明设计" in m.get("content", "") for m in react_messages)
    assert not any("[Skill: python-coder]" in m.get("content", "") for m in empty_session.messages)


class NoSkillLLM:
    def __init__(self):
        self.messages_seen: list[list[dict]] = []
        self._responses = [
            _BlockingLLMResponse(make_blocking_completion("none")),
            _BlockingLLMResponse(make_blocking_completion("普通回答")),
        ]

    def chat_blocking(self, messages, tools=None):
        self.messages_seen.append(messages)
        return self._responses.pop(0)


def test_loop_continues_without_skill_when_model_selects_none(
    default_config: AgentConfig,
    empty_session,
    tmp_path: Path,
):
    skills_dir = tmp_path / "skills"
    skill_dir = skills_dir / "python-coder"
    skill_dir.mkdir(parents=True)
    (skill_dir / "skill.md").write_text("---\ndescription: Python 代码\n---\nbody", encoding="utf-8")
    default_config.skills = SkillConfig(enabled=True, dir=str(skills_dir))
    llm = NoSkillLLM()
    loop = AgentLoop(default_config, empty_session, llm)  # type: ignore[arg-type]

    result = loop.run("你好")

    assert result == "普通回答"
    assert len(llm.messages_seen) == 2
    assert not any("[Skill:" in m.get("content", "") for m in llm.messages_seen[1])
