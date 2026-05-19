"""
test_memory.py - 长期记忆读写与触发词解析测试。
"""

from __future__ import annotations

from agent.memory import append_memory, extract_memory_from_user_input, format_memory_for_prompt


class TestMemoryExtraction:
    def test_extracts_chinese_remember_phrase(self):
        assert extract_memory_from_user_input("请记住我喜欢简洁回答") == "我喜欢简洁回答"

    def test_extracts_english_remember_phrase(self):
        assert (
            extract_memory_from_user_input("please remember I prefer concise answers")
            == "I prefer concise answers"
        )

    def test_extracts_english_remember_that_phrase(self):
        assert (
            extract_memory_from_user_input("please remember that I prefer concise answers")
            == "I prefer concise answers"
        )

    def test_negative_phrase_returns_none(self):
        assert extract_memory_from_user_input("不要记住这个临时信息") is None


class TestMemoryFile:
    def test_append_memory_creates_markdown_bullet(self, tmp_path):
        memory_path = tmp_path / "memory.md"

        wrote = append_memory(memory_path, "我喜欢简洁回答")

        assert wrote is True
        assert memory_path.read_text(encoding="utf-8") == "- 我喜欢简洁回答\n"

    def test_append_memory_skips_exact_duplicate(self, tmp_path):
        memory_path = tmp_path / "memory.md"
        memory_path.write_text("- 我喜欢简洁回答\n", encoding="utf-8")

        wrote = append_memory(memory_path, "我喜欢简洁回答")

        assert wrote is False
        assert memory_path.read_text(encoding="utf-8") == "- 我喜欢简洁回答\n"

    def test_format_memory_for_prompt_omits_missing_file(self, tmp_path):
        assert format_memory_for_prompt(tmp_path / "memory.md") == ""
