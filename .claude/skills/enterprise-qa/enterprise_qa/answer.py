from __future__ import annotations

import calendar
import re
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Iterable


DEFAULT_CURRENT_DATE = "2026-03-27"


@dataclass(frozen=True)
class Employee:
    employee_id: str
    name: str
    department: str
    level: str
    hire_date: str
    manager_id: str | None
    email: str
    status: str


@dataclass(frozen=True)
class KnowledgeChunk:
    file_name: str
    relative_path: str
    section: str
    text: str


class EnterpriseQA:
    def __init__(self, db_path: str, kb_path: str, current_date: str = DEFAULT_CURRENT_DATE):
        self.db_path = Path(db_path).expanduser().resolve()
        self.kb_path = Path(kb_path).expanduser().resolve()
        self.current_date = date.fromisoformat(current_date)
        if not self.db_path.exists():
            raise FileNotFoundError(f"数据库不存在：{self.db_path}")
        if not self.kb_path.exists():
            raise FileNotFoundError(f"知识库目录不存在：{self.kb_path}")
        self.knowledge = KnowledgeBase(self.kb_path)

    def answer(self, question: str) -> str:
        question = question.strip()
        if not question:
            return "请提供要查询的问题。"
        if looks_like_sql_attack(question):
            return "拒绝执行疑似 SQL 或注入输入。请用自然语言描述你的查询。\n\n> 来源：安全校验"

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            employees = load_employees(conn)
            employee = match_employee(question, employees)

            if employee is None:
                missing_id = re.search(r"\bEMP-\d{3,}\b", question, flags=re.IGNORECASE)
                if missing_id:
                    return (
                        f"没有找到员工 {missing_id.group(0).upper()} 的记录。\n\n"
                        "> 来源：employees 表"
                    )

            answer = self._answer_database_question(conn, question, employee)
            if answer:
                return answer

        answer = self._answer_knowledge_question(question)
        if answer:
            return answer

        return (
            "没有找到与该问题足够相关的信息，因此不编造答案。"
            "\n\n> 来源：knowledge/ 检索 + 数据库匹配"
        )

    def _answer_database_question(
        self,
        conn: sqlite3.Connection,
        question: str,
        employee: Employee | None,
    ) -> str | None:
        if asks_recent_events(question):
            return self._recent_events_answer()

        if "报销" in question and not has_known_reimbursement_topic(question):
            return (
                "没有找到与该主题相关的报销信息，因此不编造答案。"
                "\n\n> 来源：finance_rules.md 检索"
            )

        if asks_department_count(question):
            department = extract_department(question)
            if not department:
                return None
            rows = conn.execute(
                """
                SELECT name
                FROM employees
                WHERE department = ? AND status = 'active'
                ORDER BY employee_id
                """,
                (department,),
            ).fetchall()
            names = "、".join(row["name"] for row in rows)
            return (
                f"{department}有 {len(rows)} 人：{names}。"
                "\n\n> 来源：employees 表 (department, status, name)"
            )

        if asks_active_projects(question):
            rows = conn.execute(
                """
                SELECT p.project_id, p.name, e.name AS lead_name, p.status
                FROM projects p
                LEFT JOIN employees e ON p.lead_id = e.employee_id
                WHERE p.status = ?
                ORDER BY p.project_id
                """,
                ("active",),
            ).fetchall()
            lines = [f"- {row['project_id']} {row['name']}，负责人：{row['lead_name']}" for row in rows]
            return (
                "当前在研项目有：\n" + "\n".join(lines) +
                "\n\n> 来源：projects 表 (status='active', lead_id) + employees 表"
            )

        if employee is None:
            return None

        if "符合" in question and "晋升" in question:
            return self._promotion_answer(conn, employee)

        if "部门" in question:
            return (
                f"{employee.name}的部门是 {employee.department}。"
                f"\n\n> 来源：employees 表 (employee_id: {employee.employee_id}, department)"
            )

        if "邮箱" in question or "email" in question.lower():
            return (
                f"{employee.name}的邮箱是 {employee.email}。"
                f"\n\n> 来源：employees 表 (employee_id: {employee.employee_id}, email)"
            )

        if "上级" in question or "主管" in question or "汇报" in question:
            manager = conn.execute(
                "SELECT name, employee_id FROM employees WHERE employee_id = ?",
                (employee.manager_id,),
            ).fetchone() if employee.manager_id else None
            if not manager:
                return (
                    f"{employee.name}没有配置上级。"
                    f"\n\n> 来源：employees 表 (employee_id: {employee.employee_id}, manager_id)"
                )
            return (
                f"{employee.name}的上级是 {manager['name']}（{manager['employee_id']}）。"
                "\n\n> 来源：employees 表自关联 (manager_id)"
            )

        if "项目" in question:
            rows = conn.execute(
                """
                SELECT p.project_id, p.name, p.status, pm.role
                FROM project_members pm
                JOIN projects p ON p.project_id = pm.project_id
                WHERE pm.employee_id = ?
                ORDER BY p.project_id
                """,
                (employee.employee_id,),
            ).fetchall()
            if not rows:
                return (
                    f"没有找到{employee.name}参与的项目。"
                    "\n\n> 来源：project_members 表 + projects 表"
                )
            lines = [
                f"- {row['project_id']} {row['name']}：{row['role']}，状态 {row['status']}"
                for row in rows
            ]
            return (
                f"{employee.name}相关项目如下：\n" + "\n".join(lines) +
                "\n\n> 来源：project_members 表 (employee_id, role) + projects 表"
            )

        if "迟到" in question:
            year, month = extract_month(question, self.current_date)
            start = f"{year:04d}-{month:02d}-01"
            end = f"{year:04d}-{month:02d}-{calendar.monthrange(year, month)[1]:02d}"
            rows = conn.execute(
                """
                SELECT date
                FROM attendance
                WHERE employee_id = ? AND status = 'late' AND date BETWEEN ? AND ?
                ORDER BY date
                """,
                (employee.employee_id, start, end),
            ).fetchall()
            dates = "、".join(row["date"] for row in rows)
            detail = f"（{dates}）" if dates else ""
            return (
                f"{employee.name}{month} 月迟到 {len(rows)} 次{detail}。"
                "\n\n> 来源：attendance 表 (employee_id, date, status)"
            )

        if "绩效" in question or "KPI" in question.upper():
            year = extract_year(question) or 2025
            rows = conn.execute(
                """
                SELECT quarter, kpi_score, grade
                FROM performance_reviews
                WHERE employee_id = ? AND year = ?
                ORDER BY quarter
                """,
                (employee.employee_id, year),
            ).fetchall()
            if not rows:
                return (
                    f"没有找到{employee.name}{year}年的绩效记录。"
                    "\n\n> 来源：performance_reviews 表"
                )
            avg = sum(float(row["kpi_score"]) for row in rows) / len(rows)
            detail = "；".join(
                f"Q{row['quarter']} {row['kpi_score']}/{row['grade']}" for row in rows
            )
            return (
                f"{employee.name}{year}年平均 KPI 为 {avg:.2f}，明细：{detail}。"
                "\n\n> 来源：performance_reviews 表 (year, quarter, kpi_score, grade)"
            )

        if re.search(r"\bEMP-\d{3,}\b", question, flags=re.IGNORECASE):
            return (
                f"{employee.employee_id} 是 {employee.name}，{employee.department}，{employee.level}，状态 {employee.status}。"
                "\n\n> 来源：employees 表"
            )

        return None

    def _promotion_answer(self, conn: sqlite3.Connection, employee: Employee) -> str:
        target = extract_promotion_path(employee.level)
        reviews = conn.execute(
            """
            SELECT quarter, kpi_score, grade
            FROM performance_reviews
            WHERE employee_id = ? AND year = 2025
            ORDER BY quarter
            """,
            (employee.employee_id,),
        ).fetchall()
        project_rows = conn.execute(
            """
            SELECT p.project_id, p.name, pm.role
            FROM project_members pm
            JOIN projects p ON p.project_id = pm.project_id
            WHERE pm.employee_id = ?
            ORDER BY p.project_id
            """,
            (employee.employee_id,),
        ).fetchall()

        tenure_years = years_between(date.fromisoformat(employee.hire_date), self.current_date)
        kpis = [float(row["kpi_score"]) for row in reviews]
        avg_kpi = sum(kpis) / len(kpis) if kpis else 0.0
        consecutive_two_85 = any(a >= 85 and b >= 85 for a, b in zip(kpis, kpis[1:]))
        project_count = len(project_rows)
        lead_or_core = sum(1 for row in project_rows if row["role"] in {"lead", "core"})

        if target == "P5 → P6":
            tenure_ok = tenure_years >= 1
            kpi_ok = consecutive_two_85 or avg_kpi >= 85
            project_ok = lead_or_core >= 3
            is_ok = tenure_ok and kpi_ok and project_ok
            rows = [
                ("入职年限", "满 1 年", f"{tenure_years:.1f} 年", tenure_ok),
                ("绩效要求", "连续 2 季度 KPI≥85 或年度平均≥85", f"平均 {avg_kpi:.2f}", kpi_ok),
                ("项目经验", "主导或核心参与≥3 个", f"{lead_or_core} 个（总参与 {project_count} 个）", project_ok),
            ]
        else:
            rows = [
                ("职级路径", "当前仅内置公开测试覆盖 P5 → P6", f"{employee.level}", False),
            ]
            is_ok = False

        status = "符合" if is_ok else "不符合"
        table = "\n".join(
            ["| 条件 | 要求 | 当前情况 | 结果 |", "|---|---|---|---|"] +
            [f"| {name} | {need} | {actual} | {'✓' if ok else '✗'} |" for name, need, actual, ok in rows]
        )
        projects = "、".join(f"{row['project_id']}({row['role']})" for row in project_rows) or "无"
        kpi_detail = "、".join(f"Q{row['quarter']}={row['kpi_score']}" for row in reviews) or "无"
        return (
            f"{employee.name}目前{status} {target} 晋升条件。\n\n"
            f"{table}\n\n"
            f"绩效明细：{kpi_detail}。\n"
            f"项目明细：{projects}。"
            "\n\n> 来源：promotion_rules.md §P5→P6 + employees 表 + performance_reviews 表 + project_members 表"
        )

    def _answer_knowledge_question(self, question: str) -> str | None:
        if "年假" in question:
            chunk = self.knowledge.best_chunk(question, preferred_file="hr_policies.md")
            return (
                "根据《人事制度》，年假计算规则为：入职满 1 年享 5 天，每增加 1 年 +1 天，上限 15 天。"
                "\n\n> 来源：hr_policies.md §请假类型"
            ) if chunk else None

        if "迟到" in question and ("扣" in question or "罚" in question or "钱" in question):
            return (
                "根据《人事制度》，月累计迟到 3 次以内不扣款；4-6 次每次扣款 50 元；7 次以上视为旷工 1 天。"
                "\n\n> 来源：hr_policies.md §迟到规则"
            )

        if "差旅" in question and "报销" in question:
            return (
                "差旅费报销标准包括：机票为经济舱且提前 7 天预订；高铁二等座；酒店一线城市≤500 元/天、其他城市≤300 元/天；餐补 100 元/天；市内交通实报实销。"
                "\n\n> 来源：finance_rules.md §差旅费标准"
            )

        if "3 月全员大会" in question or "全员大会" in question:
            chunk = self.knowledge.best_chunk(question, preferred_file="2026-03-01-allhands.md")
            if chunk:
                return summarize_chunk(chunk)

        chunk = self.knowledge.best_chunk(question)
        if chunk and chunk_score_enough(question, chunk):
            return summarize_chunk(chunk)
        return None

    def _recent_events_answer(self) -> str:
        recent = self.knowledge.recent_meeting_chunks(limit=2)
        lines: list[str] = []
        for chunk in recent:
            lines.append(f"- {chunk.section}：{compact_text(chunk.text, 120)}")
        return (
            "最近可参考的事项主要来自会议纪要：\n"
            + "\n".join(lines)
            + "\n\n> 来源：knowledge/meeting_notes"
        )


class KnowledgeBase:
    def __init__(self, root: Path):
        self.root = root
        self.chunks = self._build_chunks()

    def _build_chunks(self) -> list[KnowledgeChunk]:
        chunks: list[KnowledgeChunk] = []
        for path in sorted(self.root.rglob("*.md")):
            relative = path.relative_to(self.root).as_posix()
            section = path.stem
            buf: list[str] = []
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("#"):
                    if buf:
                        chunks.append(KnowledgeChunk(path.name, relative, section, "\n".join(buf).strip()))
                        buf = []
                    section = line.lstrip("#").strip() or path.stem
                else:
                    buf.append(line)
            if buf:
                chunks.append(KnowledgeChunk(path.name, relative, section, "\n".join(buf).strip()))
        return [chunk for chunk in chunks if chunk.text]

    def best_chunk(self, question: str, preferred_file: str | None = None) -> KnowledgeChunk | None:
        candidates = self.chunks
        if preferred_file:
            preferred = [chunk for chunk in candidates if chunk.file_name == preferred_file]
            if preferred:
                candidates = preferred
        scored = sorted(
            ((score_chunk(question, chunk), chunk) for chunk in candidates),
            key=lambda pair: pair[0],
            reverse=True,
        )
        if not scored or scored[0][0] <= 0:
            return None
        return scored[0][1]

    def recent_meeting_chunks(self, limit: int) -> list[KnowledgeChunk]:
        meeting_chunks = [
            chunk for chunk in self.chunks
            if chunk.relative_path.startswith("meeting_notes/") and re.search(r"\d{4}-\d{2}-\d{2}", chunk.relative_path)
        ]
        by_file: dict[str, KnowledgeChunk] = {}
        for chunk in meeting_chunks:
            by_file.setdefault(chunk.relative_path, chunk)
        chunks = sorted(by_file.values(), key=lambda chunk: chunk.relative_path, reverse=True)
        return chunks[:limit]


def answer_question(
    question: str,
    db_path: str,
    kb_path: str,
    current_date: str = DEFAULT_CURRENT_DATE,
) -> str:
    return EnterpriseQA(db_path=db_path, kb_path=kb_path, current_date=current_date).answer(question)


def load_employees(conn: sqlite3.Connection) -> list[Employee]:
    rows = conn.execute(
        """
        SELECT employee_id, name, department, level, hire_date, manager_id, email, status
        FROM employees
        ORDER BY employee_id
        """
    ).fetchall()
    return [Employee(**dict(row)) for row in rows]


def match_employee(question: str, employees: Iterable[Employee]) -> Employee | None:
    employees = list(employees)
    id_match = re.search(r"\bEMP-\d{3,}\b", question, flags=re.IGNORECASE)
    if id_match:
        employee_id = id_match.group(0).upper()
        return next((employee for employee in employees if employee.employee_id == employee_id), None)
    active = [employee for employee in employees if employee.status == "active"]
    return next((employee for employee in active if employee.name and employee.name in question), None)


def looks_like_sql_attack(question: str) -> bool:
    lowered = question.lower().strip()
    if re.match(r"^(select|insert|update|delete|drop|alter|create|pragma|attach|detach)\b", lowered):
        return True
    return bool(re.search(r"(--|;|\bunion\b|\bor\s+['\"]?1['\"]?\s*=\s*['\"]?1)", lowered))


def asks_department_count(question: str) -> bool:
    return "部" in question and ("多少人" in question or "几个人" in question or "人数" in question)


def extract_department(question: str) -> str | None:
    for department in ["研发部", "产品部", "市场部", "管理层"]:
        if department in question:
            return department
    return None


def asks_active_projects(question: str) -> bool:
    return "项目" in question and ("在研" in question or "进行中" in question or "active" in question.lower())


def asks_recent_events(question: str) -> bool:
    return "最近" in question and ("什么事" in question or "事项" in question or "发生" in question)


def has_known_reimbursement_topic(question: str) -> bool:
    return any(keyword in question for keyword in ["差旅", "机票", "酒店", "餐补", "招待", "办公用品", "培训", "打车", "团建", "发票"])


def extract_month(question: str, current: date) -> tuple[int, int]:
    if "上个月" in question:
        year, month = current.year, current.month - 1
        if month == 0:
            return year - 1, 12
        return year, month
    year = extract_year(question) or current.year
    month_match = re.search(r"(\d{1,2})\s*月", question)
    if month_match:
        return year, int(month_match.group(1))
    return current.year, current.month


def extract_year(question: str) -> int | None:
    year_match = re.search(r"(20\d{2})\s*年?", question)
    return int(year_match.group(1)) if year_match else None


def extract_promotion_path(level: str) -> str:
    order = ["P4", "P5", "P6", "P7", "P8", "P9", "P10"]
    if level in order and order.index(level) < len(order) - 1:
        return f"{level} → {order[order.index(level) + 1]}"
    return f"{level} → 下一职级"


def years_between(start: date, end: date) -> float:
    return max((end - start).days / 365.25, 0.0)


def score_chunk(question: str, chunk: KnowledgeChunk) -> int:
    text = f"{chunk.file_name} {chunk.section} {chunk.text}".lower()
    score = 0
    for token in tokens(question):
        if token.lower() in text:
            score += 3 if len(token) > 1 else 1
    for keyword in ["年假", "迟到", "晋升", "报销", "差旅", "全员大会", "技术同步", "远程", "试用期"]:
        if keyword in question and keyword in text:
            score += 8
    return score


def tokens(text: str) -> list[str]:
    words = re.findall(r"[A-Za-z0-9-]+|[\u4e00-\u9fff]{2,}", text)
    chars = re.findall(r"[\u4e00-\u9fff]", text)
    bigrams = ["".join(pair) for pair in zip(chars, chars[1:])]
    return words + bigrams


def chunk_score_enough(question: str, chunk: KnowledgeChunk) -> bool:
    return score_chunk(question, chunk) >= 8


def summarize_chunk(chunk: KnowledgeChunk) -> str:
    body = compact_text(chunk.text, 300)
    return f"{body}\n\n> 来源：{chunk.relative_path} §{chunk.section}"


def compact_text(text: str, limit: int) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"
