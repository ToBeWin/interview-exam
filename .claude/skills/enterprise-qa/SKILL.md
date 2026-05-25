---
name: enterprise-qa
description: Use when answering enterprise internal questions that may require querying the provided SQLite employee/project/attendance/performance database and the Markdown knowledge base for HR, promotion, finance, tech, FAQ, or meeting notes. Supports questions like "张三的部门是什么？", "年假怎么算？", "王五符合 P5 晋升 P6 条件吗？".
---

# Enterprise QA

Answer enterprise internal questions with traceable sources from:

- SQLite database: `employees`, `projects`, `project_members`, `attendance`, `performance_reviews`
- Markdown knowledge base: HR policies, promotion rules, finance rules, tech docs, FAQ, meeting notes

## Required Behavior

1. Classify the question as DB, knowledge base, mixed, or unclear.
2. Use parameterized SQL for all database access.
3. Retrieve knowledge chunks from the indexed Markdown knowledge base; do not dump whole files into the response.
4. Reject raw SQL or injection-like inputs.
5. Do not invent answers when data is missing.
6. End every substantive answer with a source line naming the table/fields or document/section.

## How To Run

From the repository root:

```bash
export ENTERPRISE_QA_DB_PATH="./enterprise-qa-data/enterprise.db"
export ENTERPRISE_QA_KB_PATH="./enterprise-qa-data/knowledge"
PYTHONPATH=".claude/skills/enterprise-qa" python3 -m enterprise_qa.cli "张三的部门是什么？"
```

The exam's current date is `2026-03-27`; use it for relative date questions such as "上个月".

## How To Test

```bash
cd /path/to/interview-exam
cd enterprise-qa-data && ./init_db.sh && cd ..
PYTHONPATH=".claude/skills/enterprise-qa" python3 -m unittest discover -s .claude/skills/enterprise-qa/tests
```

## Implementation Notes

The bundled Python package has no third-party dependencies:

- `enterprise_qa.answer.answer_question(question, db_path, kb_path, current_date)`
- `enterprise_qa.cli` for command-line usage

Prefer returning a concise natural-language answer plus source citation, not raw rows.
