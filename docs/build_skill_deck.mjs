import { pathToFileURL } from "node:url";

const artifactToolUrl = pathToFileURL(
  "C:/Users/ASUS/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs",
).href;

const {
  Presentation,
  PresentationFile,
  column,
  row,
  grid,
  panel,
  text,
  rule,
  fill,
  hug,
  fixed,
  wrap,
  fr,
} = await import(artifactToolUrl);

const presentation = Presentation.create({
  slideSize: { width: 1920, height: 1080 },
});

const theme = {
  ink: "#162033",
  muted: "#596273",
  blue: "#2563EB",
  teal: "#0F766E",
  amber: "#B45309",
  green: "#15803D",
  paper: "#FFFFFF",
  surface: "#F6F8FA",
  line: "#D5DCE6",
};

function title(textValue, subtitle) {
  return column(
    { name: "title-stack", width: fill, height: hug, gap: 16 },
    [
      text(textValue, {
        name: "slide-title",
        width: fill,
        height: hug,
        style: { fontSize: 54, bold: true, color: theme.ink },
      }),
      subtitle
        ? text(subtitle, {
            name: "slide-subtitle",
            width: wrap(1450),
            height: hug,
            style: { fontSize: 25, color: theme.muted },
          })
        : null,
      rule({ name: "title-rule", width: fixed(220), stroke: theme.blue, weight: 5 }),
    ].filter(Boolean),
  );
}

function bulletList(items, color = theme.ink) {
  return column(
    { name: "bullet-list", width: fill, height: hug, gap: 17 },
    items.map((item, i) =>
      row(
        { name: `bullet-${i + 1}`, width: fill, height: hug, gap: 16 },
        [
          text("•", {
            name: `dot-${i + 1}`,
            width: fixed(28),
            height: hug,
            style: { fontSize: 28, bold: true, color: theme.blue },
          }),
          text(item, {
            name: `bullet-text-${i + 1}`,
            width: fill,
            height: hug,
            style: { fontSize: 27, color },
          }),
        ],
      ),
    ),
  );
}

function codeBlock(value, size = 23) {
  return panel(
    {
      name: "code-surface",
      width: fill,
      height: hug,
      padding: { x: 28, y: 24 },
      fill: theme.surface,
      stroke: theme.line,
      borderRadius: 8,
    },
    text(value, {
      name: "code-text",
      width: fill,
      height: hug,
      style: { fontSize: size, color: "#1F2328", fontFamily: "Consolas" },
    }),
  );
}

function label(value, color = theme.teal) {
  return text(value, {
    name: "section-label",
    width: fill,
    height: hug,
    style: { fontSize: 27, bold: true, color },
  });
}

function addSlide(children) {
  const slide = presentation.slides.add();
  slide.compose(
    column(
      {
        name: "root",
        width: fill,
        height: fill,
        padding: { x: 86, y: 66 },
        gap: 34,
      },
      children,
    ),
    { frame: { left: 0, top: 0, width: 1920, height: 1080 }, baseUnit: 8 },
  );
}

addSlide([
  title("ReAct Agent 支持 Skill", "目录发现、模型选择、按需读取 skill.md 的能力扩展"),
  grid(
    { name: "cover-grid", width: fill, height: fill, columns: [fr(1.05), fr(0.95)], columnGap: 54 },
    [
      column(
        { name: "cover-copy", width: fill, height: hug, gap: 24 },
        [
          text("核心目标：让 Agent 在不同任务前自动装载合适的能力说明，而不是把所有提示词写死。", {
            name: "cover-claim",
            width: fill,
            height: hug,
            style: { fontSize: 41, bold: true, color: theme.ink },
          }),
          label("本次新增：张雪峰蒸馏 Skill 已安装到项目内"),
        ],
      ),
      codeBlock("skills/\n  python-coder/\n    skill.md\n  project-analyst/\n    skill.md\n  zhangxuefeng-perspective/\n    skill.md", 26),
    ],
  ),
]);

addSlide([
  title("原项目基线", "扩展点放在 ReAct Loop 前，原有工具链不被破坏"),
  grid(
    { name: "baseline-grid", width: fill, height: fill, columns: [fr(1), fr(1)], columnGap: 44 },
    [
      bulletList([
        "main.py：命令行参数、配置加载、Session 选择",
        "AgentLoop：user -> LLM -> tool_calls -> tool results -> final answer",
        "tools.py：read_file、write_file、shell、search_files 等工具注册",
        "session.py：对话历史 JSON 持久化",
      ]),
      codeBlock("用户输入\n  -> AgentLoop\n  -> LLM.chat(messages, tools)\n  -> execute_tool(...)\n  -> session.messages"),
    ],
  ),
]);

addSlide([
  title("Skill 的定位", "Skill 是能力提示词包，不是工具，也不是独立 Agent"),
  bulletList([
    "工具解决“能做什么动作”，例如读文件、写文件、执行命令",
    "Skill 解决“按什么方式思考和表达”，例如写代码、做项目分析、模拟某种表达风格",
    "每轮任务最多选择一个 Skill，降低上下文和冲突风险",
    "Skill 只临时注入本轮模型请求，不保存到 Session 历史",
  ]),
]);

addSlide([
  title("步骤一：发现 Skill", "遍历 skills 目录，包含 skill.md 的文件夹才是 Skill"),
  grid(
    { name: "discovery-grid", width: fill, height: fill, columns: [fr(1), fr(1)], columnGap: 48 },
    [
      codeBlock("def load_skills(directory):\n    for path in directory.rglob('skill.md'):\n        skills.append(Skill(\n            name=frontmatter_or_folder,\n            description=frontmatter_or_heading,\n            path=path,\n        ))"),
      bulletList([
        "普通 Markdown 文件不会被误识别",
        "name 优先读 frontmatter，默认使用文件夹名",
        "description 优先读 frontmatter，默认使用一级标题",
        "path 保存 skill.md 位置，便于后续完整读取",
      ]),
    ],
  ),
]);

addSlide([
  title("步骤二：创建选择提示词", "先把所有 Skill 的名字和描述带给大模型"),
  codeBlock("用户任务：用张雪峰视角说说普通家庭选专业为什么要现实一点\n\n可用 Skill：\n1. python-coder - 面向 Python 代码任务的工程实现 Skill\n2. project-analyst - 面向项目结构理解和详细设计讲解的分析 Skill\n3. zhangxuefeng-perspective - 张雪峰的思维框架与表达方式...\n\n请只返回一个 Skill 名称；如果没有合适 Skill，返回 none。", 22),
  label("选择阶段只做路由：不启用工具，也不发送所有 skill.md 全文。"),
]);

addSlide([
  title("步骤三：执行 Skill", "模型先选择一个 Skill，Agent 再读取完整 skill.md"),
  grid(
    { name: "execution-grid", width: fill, height: fill, columns: [fr(0.95), fr(1.05)], columnGap: 44 },
    [
      bulletList([
        "模型返回 zhangxuefeng-perspective",
        "Agent 解析名称并定位对应 skill.md",
        "读取完整 skill.md，生成临时 system 消息",
        "正式进入原有 ReAct Loop，可继续调用工具或直接回答",
      ]),
      codeBlock("[系统-Skill]\n[Skill: zhangxuefeng-perspective]\n描述：张雪峰的思维框架与表达方式...\n完整 skill.md：\n# 张雪峰 · 思维操作系统\n...\n\n用户原始问题仍作为 role=user"),
    ],
  ),
]);

addSlide([
  title("代码落点", "每个设计点都有明确文件和函数"),
  grid(
    { name: "code-map", width: fill, height: fill, columns: [fr(1), fr(1)], columnGap: 42 },
    [
      bulletList([
        "agent/config.py：SkillConfig、resolved_skill_dir()",
        "agent/skills.py：load_skills、build_selection_prompt、resolve_choice、read_skill",
        "agent/loop.py：_activate_skills、_messages_for_llm",
      ]),
      bulletList([
        "agent/cli.py：/skills 命令展示已发现 Skill",
        "skills/zhangxuefeng-perspective/skill.md：已安装的蒸馏 Skill",
        "tests/test_skills.py、tests/test_loop_skills.py：测试保护核心链路",
      ], theme.muted),
    ],
  ),
]);

addSlide([
  title("张雪峰 Skill 演示", "用人物视角类 Skill 展示能力切换效果"),
  grid(
    { name: "zhang-grid", width: fill, height: fill, columns: [fr(1), fr(1)], columnGap: 44 },
    [
      codeBlock("python main.py --no-stream --message \"用张雪峰视角，用三句话说说普通家庭选专业为什么要现实一点\"", 22),
      bulletList([
        "模型在选择阶段命中 zhangxuefeng-perspective",
        "Agent 读取完整 skill.md 注入上下文",
        "最终回答体现该 Skill 的表达规则",
        "课堂说明：这是风格模拟，不代表本人观点",
      ]),
    ],
  ),
]);

addSlide([
  title("上台演示顺序", "先确定性验证，再跑真实模型，最后给备用路径"),
  grid(
    { name: "demo-grid", width: fill, height: fill, columns: [fr(1), fr(1)], columnGap: 42 },
    [
      codeBlock("python -m pytest tests/test_skills.py tests/test_loop_skills.py\n\npython main.py --no-stream --message \"用张雪峰视角，用三句话说说普通家庭选专业为什么要现实一点\"\n\npython main.py\n> /skills", 22),
      bulletList([
        "先展示测试通过，证明设计链路稳定",
        "再展示真实 DeepSeek 调用效果",
        "网络不稳时，用 /skills 展示目录发现能力",
        "不要打开 .env，避免暴露 API Key",
      ]),
    ],
  ),
]);

addSlide([
  title("风险与扩展", "当前方案适合课堂演示，后续可以继续工程化"),
  bulletList([
    "模型选择 Skill 可能不稳定：可改为 function calling 返回结构化选择",
    "Skill 数量增多后：可先做 embedding 检索，再让模型选择",
    "多 Skill 同时适用时：可增加优先级、标签和冲突处理",
    "角色类 Skill 涉及事实问题时：应接入 Web 搜索工具，避免凭旧信息回答",
  ]),
]);

const outputPath = "D:/资料/大三学习资料/智能体开发技术/project_class/docs/skill_detailed_design.pptx";
const pptxBlob = await PresentationFile.exportPptx(presentation);
await pptxBlob.save(outputPath);
console.log(outputPath);
