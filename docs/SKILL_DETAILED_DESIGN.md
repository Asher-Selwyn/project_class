# ReAct Agent 支持 Skill 功能详细设计

## 1. 设计背景

当前项目是一个 Python ReAct Agent CLI，已经具备以下基础能力：

- 使用 DeepSeek/OpenAI 兼容接口调用大模型；
- 支持 Function Calling 形式的工具调用；
- 支持文件读写、目录切换、Shell 执行、文件搜索等工具；
- 支持 Session 持久化和恢复；
- 支持交互式 CLI 和单条消息模式。

原有系统的问题是：所有行为约束都集中在一个固定 system prompt 中。如果希望 Agent 在“写代码”“做项目分析”“用某个人物视角回答”等不同场景下切换工作方式，只能不断修改系统提示词，扩展性差，也不方便课堂演示。

因此本次新增 Skill 功能：把某一类任务的思考方式、表达方式和执行规范封装成独立 `skill.md`，由 Agent 在每轮任务前自动选择并加载。

## 2. 设计目标

Skill 功能要解决三个问题：

1. 如何发现 Skill：通过遍历 `skills` 目录，找到包含 `skill.md` 的文件夹，每个文件夹就是一个 Skill。
2. 如何创建提示词：先把所有 Skill 的名字和描述发给大模型，让大模型选择一个最合适的 Skill。
3. 如何执行 Skill：大模型选中 Skill 后，Agent 读取该 Skill 的完整 `skill.md`，作为临时 system 消息发给大模型，再进入原有 ReAct Loop。

核心原则：

- Skill 是提示词能力包，不是工具；
- 每轮任务最多选择一个 Skill；
- Skill 内容只临时注入本轮模型上下文，不写入 Session 历史；
- 不破坏原有工具调用、Session 保存、流式输出逻辑。

## 3. Skill 目录规范

Skill 根目录由 `config.yaml` 配置，默认为：

```yaml
skills:
  enabled: true
  dir: "skills"
```

项目内 Skill 目录结构如下：

```text
skills/
  python-coder/
    skill.md
  project-analyst/
    skill.md
  presentation-writer/
    skill.md
  zhangxuefeng-perspective/
    skill.md
```

发现规则：

- 遍历 `skills` 目录；
- 只有包含 `skill.md` 的文件夹才会被识别为 Skill；
- 普通 `.md` 文件不会被识别；
- Skill 名称优先读取 `skill.md` frontmatter 中的 `name`，否则使用文件夹名；
- Skill 描述优先读取 frontmatter 中的 `description`，否则使用 Markdown 一级标题。

`skill.md` 示例：

```markdown
---
name: zhangxuefeng-perspective
description: 张雪峰的思维框架与表达方式，用于教育选择、职业规划等问题分析。
---

# 张雪峰 · 思维操作系统

这里写完整的角色、工作流、表达风格和回答规则。
```

## 4. 核心流程设计

### 4.1 阶段一：发现 Skill

代码位置：`agent/skills.py`

核心函数：

```python
def load_skills(directory: Path) -> list[Skill]:
    if not directory.exists():
        return []

    skills = []
    for path in sorted(directory.rglob("skill.md")):
        if path.is_file():
            skills.append(_parse_skill(path))
    return skills
```

`Skill` 数据结构：

```python
@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    path: Path
```

这里保留 `path`，是为了模型选中 Skill 后可以精确读取对应的 `skill.md`。

### 4.2 阶段二：创建选择提示词

代码位置：`SkillManager.build_selection_prompt()`

Agent 不会一开始把所有 Skill 的完整内容都塞进上下文，而是先构造一个轻量选择提示词：

```text
你需要为用户当前任务选择一个最合适的 Skill。

用户任务：
用张雪峰视角说说普通家庭选专业为什么要现实一点

可用 Skill：
1. presentation-writer - 面向课堂汇报和 PPT 讲解的表达 Skill
2. project-analyst - 面向项目结构理解和详细设计讲解的分析 Skill
3. python-coder - 面向 Python 代码任务的工程实现 Skill
4. zhangxuefeng-perspective - 张雪峰的思维框架与表达方式...

请只返回一个 Skill 名称；如果没有合适 Skill，返回 none。
```

这样做有两个好处：

- 节省上下文，不会每轮都发送所有 Skill 全文；
- 选择过程可解释，演示时能清楚说明“先路由，再执行”。

### 4.3 阶段三：执行 Skill

代码位置：`AgentLoop._activate_skills()`

执行流程：

```text
用户输入
  -> AgentLoop._activate_skills(user_input)
  -> SkillManager.build_selection_prompt(user_input)
  -> LLM 选择一个 Skill 名称或 none
  -> SkillManager.resolve_choice(model_output)
  -> SkillManager.read_skill(selected_skill)
  -> 生成临时 system message
  -> 进入原有 ReAct Loop
```

临时注入的消息格式：

```text
[系统-Skill]
[Skill: zhangxuefeng-perspective]
描述：张雪峰的思维框架与表达方式...
完整 skill.md：
...
```

关键点：这个 Skill 消息不追加到 `session.messages`，只在本轮发送给大模型。这样不会污染历史，也不会导致 Session 文件越来越大。

## 5. Agent Loop 集成设计

原有流程：

```text
user input
  -> append user message
  -> LLM.chat(messages, tools)
  -> tool_calls?
  -> execute_tool()
  -> final answer
```

新增 Skill 后：

```text
user input
  -> ensure system prompt
  -> activate skill
      -> discover available skills
      -> ask LLM to choose one skill
      -> read selected skill.md
  -> append user message
  -> LLM.chat(messages + temporary skill message, tools)
  -> tool_calls?
  -> execute_tool()
  -> final answer
```

代码落点：

- `agent/loop.py: _activate_skills()`：负责 Skill 选择；
- `agent/loop.py: _messages_for_llm()`：负责把临时 Skill 消息插入实际请求；
- `agent/loop.py: last_active_skill_names`：保留最近一次选中的 Skill 名称，便于后续调试或 CLI 展示。

## 6. 张雪峰蒸馏 Skill 安装

本项目已经安装张雪峰蒸馏 Skill：

```text
skills/zhangxuefeng-perspective/skill.md
```

它的作用是：当用户输入中出现“张雪峰视角”“张雪峰怎么看”“用张雪峰角度”等表达时，模型会在 Skill 选择阶段优先选择 `zhangxuefeng-perspective`，随后 Agent 读取完整 `skill.md` 并注入上下文。

演示命令：

```bash
python main.py --no-stream --message "用张雪峰视角，用三句话说说普通家庭选专业为什么要现实一点"
```


## 7. CLI 展示设计

代码位置：`agent/cli.py`

新增命令：

```text
/skills
```

输出内容：

- Skill 是否启用；
- Skill 根目录；
- 已发现 Skill 的名称；
- Skill 描述；
- `skill.md` 文件路径。


## 8. 测试设计

新增测试文件：

```text
tests/test_skills.py
tests/test_loop_skills.py
```

覆盖点：

- 能发现 `skills/<name>/skill.md`；
- 普通 Markdown 文件不会被误识别；
- 能从 frontmatter 或标题提取名称和描述；
- 能创建包含所有 Skill 名称和描述的选择提示词；
- 能解析模型返回的 Skill 名称；
- 能读取被选中 Skill 的完整 `skill.md`；
- AgentLoop 会先选择 Skill，再进入正式 ReAct 调用；
- 当模型返回 `none` 时，Agent 能按无 Skill 正常回答。

验证命令：

```bash
python -m pytest tests/test_skills.py tests/test_loop_skills.py
```

全量验证：

```bash
python -m pytest
```

当前验证结果：`124 passed`。

