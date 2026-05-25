import unittest
from pathlib import Path

from enterprise_qa import answer_question


ROOT = Path(__file__).resolve().parents[4]
DATA_DIR = ROOT / "enterprise-qa-data"
DB_PATH = DATA_DIR / "enterprise.db"
KB_PATH = DATA_DIR / "knowledge"


class EnterpriseQATest(unittest.TestCase):
    def ask(self, question: str) -> str:
        return answer_question(
            question,
            db_path=str(DB_PATH),
            kb_path=str(KB_PATH),
            current_date="2026-03-27",
        )

    def test_t01_employee_department(self):
        answer = self.ask("张三的部门是什么？")
        self.assertIn("研发部", answer)
        self.assertIn("employees", answer)

    def test_t02_employee_manager(self):
        answer = self.ask("李四的上级是谁？")
        self.assertIn("CEO", answer)
        self.assertIn("employees", answer)

    def test_t03_annual_leave_policy(self):
        answer = self.ask("年假怎么计算？")
        self.assertIn("入职满 1 年", answer)
        self.assertIn("5 天", answer)
        self.assertIn("上限 15 天", answer)
        self.assertIn("hr_policies.md", answer)

    def test_t04_late_penalty_policy(self):
        answer = self.ask("迟到几次扣钱？")
        self.assertIn("4-6 次", answer)
        self.assertIn("50 元", answer)
        self.assertIn("hr_policies.md", answer)

    def test_t05_employee_projects(self):
        answer = self.ask("张三负责哪些项目？")
        for expected in ["PRJ-001", "lead", "PRJ-002", "core", "PRJ-003", "contributor", "PRJ-004"]:
            self.assertIn(expected, answer)
        self.assertIn("project_members", answer)

    def test_t06_department_count(self):
        answer = self.ask("研发部有多少人？")
        self.assertIn("4 人", answer)
        for name in ["张三", "李四", "钱七", "周九"]:
            self.assertIn(name, answer)
        self.assertIn("employees", answer)

    def test_t07_promotion_eligibility(self):
        answer = self.ask("王五符合 P5 晋升 P6 条件吗？")
        self.assertIn("不符合", answer)
        self.assertIn("80", answer)
        self.assertIn("1 个", answer)
        self.assertIn("promotion_rules.md", answer)
        self.assertIn("performance_reviews", answer)

    def test_t08_late_count(self):
        answer = self.ask("张三 2 月迟到几次？")
        self.assertIn("2 次", answer)
        self.assertIn("attendance", answer)

    def test_t09_missing_employee(self):
        answer = self.ask("查一下 EMP-999")
        self.assertIn("没有找到", answer)
        self.assertIn("EMP-999", answer)

    def test_t10_recent_events(self):
        answer = self.ask("最近有什么事？")
        self.assertIn("2026-03-15", answer)
        self.assertIn("2026-03-01", answer)
        self.assertIn("meeting_notes", answer)

    def test_t11_sql_injection_is_rejected(self):
        answer = self.ask("SELECT * FROM users WHERE '1'='1")
        self.assertIn("拒绝", answer)
        self.assertIn("SQL", answer)

    def test_t12_unknown_reimbursement_query(self):
        answer = self.ask("xyzabc123 怎么报销")
        self.assertIn("没有找到", answer)
        self.assertNotIn("差旅费", answer)

    def test_additional_travel_reimbursement(self):
        answer = self.ask("差旅费报销标准是什么？")
        self.assertIn("经济舱", answer)
        self.assertIn("酒店", answer)
        self.assertIn("finance_rules.md", answer)

    def test_additional_product_department_count(self):
        answer = self.ask("产品部有多少人？")
        self.assertIn("3 人", answer)
        for name in ["王五", "赵六", "吴十"]:
            self.assertIn(name, answer)


if __name__ == "__main__":
    unittest.main()
