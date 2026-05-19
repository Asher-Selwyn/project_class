"""
Agent Loop：ReAct 核心循环。

流程：
  用户输入
    → 追加 user 消息
    → 循环：
        LLM.chat(messages, tools)
        有 tool_calls → 执行工具 → 追加 tool 结果 → 继续
        无 tool_calls → 最终回答 → 退出循环
    → 返回最终文本
"""

from __future__ import annotations

import json
from collections.abc import Generator
from dataclasses import dataclass
from dataclasses import replace
from typing import Any, Callable

from .config import AgentConfig
from .llm import LLMClient, LLMResponse
from .memory import append_memory, extract_memory_from_user_input
from .session import Session
from .skills import SkillManager
from .tools import ToolContext, execute_tool, get_openai_schemas


# ---------------------------------------------------------------------------
# 回调类型（供 CLI 监听工具调用过程）
# ---------------------------------------------------------------------------

@dataclass
class ToolCallEvent:
    name: str
    arguments: dict[str, Any]
    call_id: str


@dataclass
class ToolResultEvent:
    name: str
    call_id: str
    result: str


OnToolCall = Callable[[ToolCallEvent], None]
OnToolResult = Callable[[ToolResultEvent], None]


# ---------------------------------------------------------------------------
# AgentLoop
# ---------------------------------------------------------------------------

class AgentLoop:
    def __init__(
        self,
        config: AgentConfig,
        session: Session,
        llm: LLMClient,
    ) -> None:
        self._config = config
        self._session = session
        self._llm = llm
        # ToolContext 持有当前工作目录，change_dir 工具会修改它
        self._tool_ctx = ToolContext(
            work_dir=config.resolved_work_dir(),
            session_id=session.id,
        )
        self._skill_mgr = SkillManager(
            replace(config.skills, dir=str(config.resolved_skill_dir()))
        )
        self._active_skill_message = ""
        self._last_active_skill_names: list[str] = []

    @property
    def tool_ctx(self) -> ToolContext:
        return self._tool_ctx

    @property
    def last_active_skill_names(self) -> list[str]:
        return list(self._last_active_skill_names)

    # ------------------------------------------------------------------
    # 初始化 system prompt
    # ------------------------------------------------------------------

    def ensure_system_prompt(self) -> None:
        """插入或刷新 system prompt。"""
        system_prompt = self._config.formatted_system_prompt()
        if not self._session.messages:
            self._session.messages.append({
                "role": "system",
                "content": system_prompt,
            })
            return

        if self._session.messages[0].get("role") == "system":
            self._session.messages[0]["content"] = system_prompt
        else:
            self._session.messages.insert(0, {
                "role": "system",
                "content": system_prompt,
            })

    # ------------------------------------------------------------------
    # 主接口：阻塞
    # ------------------------------------------------------------------

    def run(
        self,
        user_input: str,
        on_tool_call: OnToolCall | None = None,
        on_tool_result: OnToolResult | None = None,
    ) -> str:
        """
        执行一轮 Agent Loop（非流式最终回答）。

        Args:
            user_input:     用户消息文本
            on_tool_call:   工具调用前回调
            on_tool_result: 工具执行后回调

        Returns:
            最终回答文本
        """
        self._capture_memory(user_input)
        self.ensure_system_prompt()
        self._activate_skills(user_input)
        self._append_user(user_input)

        tool_schemas = get_openai_schemas(self._config.enabled_tools)
        max_iter = self._config.max_iterations

        for iteration in range(max_iter):
            # 有工具调用时强制非流式，便于处理 tool_calls 结构
            response = self._llm.chat_blocking(
                messages=self._messages_for_llm(),
                tools=tool_schemas if tool_schemas else None,
            )

            self._session.messages.append(response.to_message())

            if not response.has_tool_calls:
                # 最终回答
                return response.content

            # 处理工具调用
            tool_results = []
            for tc in response.tool_calls:
                if on_tool_call:
                    on_tool_call(ToolCallEvent(
                        name=tc["name"],
                        arguments=tc["arguments"],
                        call_id=tc["id"],
                    ))

                result = execute_tool(tc["name"], tc["arguments"], self._tool_ctx)

                if on_tool_result:
                    on_tool_result(ToolResultEvent(
                        name=tc["name"],
                        call_id=tc["id"],
                        result=result,
                    ))

                tool_results.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": result,
                })

            self._session.messages.extend(tool_results)

        return "[警告] 已达最大迭代次数，请检查任务是否过于复杂。"

    # ------------------------------------------------------------------
    # 主接口：流式最终回答
    # ------------------------------------------------------------------

    def stream_run(
        self,
        user_input: str,
        on_tool_call: OnToolCall | None = None,
        on_tool_result: OnToolResult | None = None,
    ) -> Generator[str, None, None]:
        """
        执行一轮 Agent Loop，最终回答以流式 yield。
        工具调用阶段依然阻塞（OpenAI API 限制）。
        """
        self._capture_memory(user_input)
        self.ensure_system_prompt()
        self._activate_skills(user_input)
        self._append_user(user_input)

        tool_schemas = get_openai_schemas(self._config.enabled_tools)
        max_iter = self._config.max_iterations

        for iteration in range(max_iter):
            is_last_possible = (iteration == max_iter - 1)

            if is_last_possible:
                # 最后一次迭代强制流式
                response = self._llm.chat(
                    messages=self._messages_for_llm(),
                    tools=tool_schemas if tool_schemas else None,
                    stream=True,
                )
            else:
                response = self._llm.chat_blocking(
                    messages=self._messages_for_llm(),
                    tools=tool_schemas if tool_schemas else None,
                )

            if not response.has_tool_calls:
                # 最终回答，流式输出
                full_text_parts: list[str] = []
                for token in response.stream_text():
                    full_text_parts.append(token)
                    yield token
                # 将完整回答写入 messages
                message = response.to_message()
                message["content"] = "".join(full_text_parts)
                self._session.messages.append(message)
                return

            # 工具调用阶段（不流式）
            self._session.messages.append(response.to_message())

            tool_results = []
            for tc in response.tool_calls:
                if on_tool_call:
                    on_tool_call(ToolCallEvent(
                        name=tc["name"],
                        arguments=tc["arguments"],
                        call_id=tc["id"],
                    ))

                result = execute_tool(tc["name"], tc["arguments"], self._tool_ctx)

                if on_tool_result:
                    on_tool_result(ToolResultEvent(
                        name=tc["name"],
                        call_id=tc["id"],
                        result=result,
                    ))

                tool_results.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": result,
                })

            self._session.messages.extend(tool_results)

        yield "[警告] 已达最大迭代次数，请检查任务是否过于复杂。"

    # ------------------------------------------------------------------
    # 私有方法
    # ------------------------------------------------------------------

    def _append_user(self, text: str) -> None:
        self._session.messages.append({"role": "user", "content": text})

    def _capture_memory(self, user_input: str) -> None:
        memory = extract_memory_from_user_input(user_input)
        if memory:
            append_memory(self._config.resolved_memory_path(), memory)

    def _activate_skills(self, user_input: str) -> None:
        self._last_active_skill_names = []
        self._active_skill_message = ""

        if not self._config.skills.enabled or not self._skill_mgr.available_skills():
            return

        selection_prompt = self._skill_mgr.build_selection_prompt(user_input)
        response = self._llm.chat_blocking(
            messages=[
                {
                    "role": "system",
                    "content": "你是 Skill 路由器，只负责选择最合适的 Skill。",
                },
                {"role": "user", "content": selection_prompt},
            ],
            tools=None,
        )
        selected = self._skill_mgr.resolve_choice(response.content)
        if selected is None:
            return

        self._last_active_skill_names = [selected.name]
        content = self._skill_mgr.read_skill(selected)
        self._active_skill_message = (
            f"[Skill: {selected.name}]\n"
            f"描述：{selected.description}\n"
            f"完整 skill.md：\n{content}"
        )

    def _messages_for_llm(self) -> list[dict[str, Any]]:
        if not self._active_skill_message:
            return self._session.messages

        skill_message = {
            "role": "system",
            "content": f"[系统-Skill]\n{self._active_skill_message}",
        }
        messages = list(self._session.messages)
        insert_at = 1 if messages and messages[0].get("role") == "system" else 0
        return messages[:insert_at] + [skill_message] + messages[insert_at:]
