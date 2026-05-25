# Enterprise QA Skill

这是“企业智能问答助手 Skill 开发”笔试题的提交仓库。

本项目实现了一个 Claude Code Skill，用于回答企业内部问答。它可以根据自然语言问题自动查询 SQLite 结构化数据和 Markdown 知识库，并在回答中标注来源。

## 交付内容

```text
.
├── .claude/skills/enterprise-qa/      # Claude Code Skill 实现
│   ├── SKILL.md                       # Skill 说明与触发描述
│   ├── enterprise_qa/                 # Python 问答实现
│   ├── tests/                         # 自测用例
│   └── requirements.txt               # 依赖说明
├── enterprise-qa-data/                # 题目数据包
│   ├── enterprise.db                  # 已初始化 SQLite 数据库
│   ├── schema.sql
│   ├── seed_data.sql
│   ├── init_db.sh
│   └── knowledge/                     # Markdown 知识库
└── enterprise-qa-exam.md              # 题目原文
```

## 功能覆盖

已覆盖题目公开测试要求：

| 类型 | 覆盖能力 |
|---|---|
| 纯数据库查询 | 员工部门、上级、邮箱、项目、部门人数 |
| 纯知识库查询 | 年假、迟到扣款、报销制度 |
| 混合查询 | 晋升条件判断，例如“王五符合 P5 晋升 P6 条件吗？” |
| 跨表查询 | 员工参与项目、项目角色、项目状态 |
| 时间范围查询 | 按题目当前日期 `2026-03-27` 处理“上个月”等相对时间 |
| 边界处理 | 不存在员工、SQL 注入输入、无匹配内容不编造 |
| 来源标注 | 回答末尾标注表名/字段或文档/章节 |

## 快速开始

### 1. 初始化数据库

仓库已包含初始化后的 `enterprise.db`。如需重新生成：

```bash
cd enterprise-qa-data
./init_db.sh
cd ..
```

### 2. 运行问答 CLI

本实现无第三方依赖，直接使用 Python 标准库即可。

```bash
PYTHONPATH=".claude/skills/enterprise-qa" python3 -m enterprise_qa.cli \
  --db enterprise-qa-data/enterprise.db \
  --kb enterprise-qa-data/knowledge \
  "张三的部门是什么？"
```

示例：

```bash
PYTHONPATH=".claude/skills/enterprise-qa" python3 -m enterprise_qa.cli \
  --db enterprise-qa-data/enterprise.db \
  --kb enterprise-qa-data/knowledge \
  "王五符合 P5 晋升 P6 条件吗？"
```

### 3. 使用环境变量

也可以通过环境变量配置数据源：

```bash
export ENTERPRISE_QA_DB_PATH="./enterprise-qa-data/enterprise.db"
export ENTERPRISE_QA_KB_PATH="./enterprise-qa-data/knowledge"

PYTHONPATH=".claude/skills/enterprise-qa" python3 -m enterprise_qa.cli "年假怎么计算？"
```

## 运行测试

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=".claude/skills/enterprise-qa" \
  python3 -B -m unittest discover -s .claude/skills/enterprise-qa/tests
```

当前自测结果：

```text
Ran 14 tests
OK
```

测试覆盖题目公开用例 T01-T12，并补充了题目中同模式的追加问题示例。

## Claude Code Skill 使用方式

Skill 位于：

```text
.claude/skills/enterprise-qa/
```

在 Claude Code 中加载该仓库后，可以使用类似问题触发：

```text
使用 enterprise-qa 回答：张三的部门是什么？
使用 enterprise-qa 回答：张三负责哪些项目？
使用 enterprise-qa 回答：王五符合 P5 晋升 P6 条件吗？
```

如果需要显式执行，可让 Claude Code 运行上面的 CLI 命令。

## 实现说明

- 数据库访问使用 SQLite 参数化查询，避免拼接用户输入。
- 知识库按 Markdown 标题切分为 chunk 后进行轻量关键词检索。
- 混合问题会同时查询数据库与知识库，例如晋升判断会结合员工信息、绩效、项目参与和晋升规则。
- 遇到无数据或低相关内容时明确说明，不编造答案。
- 题目规定当前日期为 `2026-03-27`，实现中按该日期处理相对时间。

## 典型输出

```text
王五目前不符合 P5 → P6 晋升条件。

| 条件 | 要求 | 当前情况 | 结果 |
|---|---|---|---|
| 入职年限 | 满 1 年 | 2.2 年 | ✓ |
| 绩效要求 | 连续 2 季度 KPI≥85 或年度平均≥85 | 平均 80.00 | ✗ |
| 项目经验 | 主导或核心参与≥3 个 | 1 个（总参与 1 个） | ✗ |

> 来源：promotion_rules.md §P5→P6 + employees 表 + performance_reviews 表 + project_members 表
```
