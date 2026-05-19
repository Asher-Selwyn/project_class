"""
test_skills.py - Skill 目录发现、选择提示词和读取测试。
"""

from __future__ import annotations

from pathlib import Path

from agent.skills import SkillConfig, SkillManager, load_skills


def write_skill(root: Path, folder: str, text: str) -> Path:
    skill_dir = root / folder
    skill_dir.mkdir(parents=True, exist_ok=True)
    path = skill_dir / "skill.md"
    path.write_text(text, encoding="utf-8")
    return path


class TestSkillDiscovery:
    def test_discovers_skill_folders(self, tmp_path: Path):
        write_skill(
            tmp_path / "skills",
            "python-coder",
            """---
name: python-coder
description: 面向 Python 代码任务的工程实现 Skill
---
# Python Coder

优先写可测试的 Python 代码。
""",
        )
        (tmp_path / "skills" / "not-a-skill").mkdir()

        skills = load_skills(tmp_path / "skills")

        assert len(skills) == 1
        assert skills[0].name == "python-coder"
        assert skills[0].description == "面向 Python 代码任务的工程实现 Skill"
        assert skills[0].path.name == "skill.md"

    def test_ignores_markdown_files_outside_skill_folder(self, tmp_path: Path):
        skills_root = tmp_path / "skills"
        skills_root.mkdir()
        (skills_root / "plain.md").write_text("# Plain\n\n不是 skill。", encoding="utf-8")

        assert load_skills(skills_root) == []

    def test_description_falls_back_to_heading(self, tmp_path: Path):
        write_skill(tmp_path / "skills", "plain-skill", "# Plain Skill\n\n直接分析项目结构。")

        skills = load_skills(tmp_path / "skills")

        assert skills[0].name == "plain-skill"
        assert skills[0].description == "Plain Skill"


class TestSkillPromptAndRead:
    def test_build_selection_prompt_contains_names_and_descriptions(self, tmp_path: Path):
        skills_root = tmp_path / "skills"
        write_skill(skills_root, "python-coder", "---\ndescription: Python 代码\n---\nbody")
        write_skill(skills_root, "project-analyst", "---\ndescription: 项目分析\n---\nbody")
        manager = SkillManager(SkillConfig(dir=str(skills_root)))

        prompt = manager.build_selection_prompt("请分析这个项目")

        assert "请分析这个项目" in prompt
        assert "python-coder - Python 代码" in prompt
        assert "project-analyst - 项目分析" in prompt
        assert "只返回一个 Skill 名称" in prompt

    def test_resolve_choice_by_model_output(self, tmp_path: Path):
        skills_root = tmp_path / "skills"
        write_skill(skills_root, "python-coder", "---\ndescription: Python 代码\n---\nbody")
        manager = SkillManager(SkillConfig(dir=str(skills_root)))

        selected = manager.resolve_choice("我选择 python-coder")

        assert selected is not None
        assert selected.name == "python-coder"

    def test_resolve_none_choice(self, tmp_path: Path):
        skills_root = tmp_path / "skills"
        write_skill(skills_root, "python-coder", "---\ndescription: Python 代码\n---\nbody")
        manager = SkillManager(SkillConfig(dir=str(skills_root)))

        assert manager.resolve_choice("none") is None

    def test_read_selected_skill_content(self, tmp_path: Path):
        skills_root = tmp_path / "skills"
        write_skill(skills_root, "python-coder", "# Python Coder\n\n完整 skill 内容。")
        manager = SkillManager(SkillConfig(dir=str(skills_root)))
        skill = manager.available_skills()[0]

        assert "完整 skill 内容" in manager.read_skill(skill)
