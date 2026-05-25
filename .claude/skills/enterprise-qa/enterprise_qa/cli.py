from __future__ import annotations

import argparse
import os
from pathlib import Path

from .answer import DEFAULT_CURRENT_DATE, answer_question


def main() -> int:
    parser = argparse.ArgumentParser(description="企业智能问答助手 Skill CLI")
    parser.add_argument("question", help="自然语言问题")
    parser.add_argument("--db", default=os.getenv("ENTERPRISE_QA_DB_PATH"), help="SQLite 数据库路径")
    parser.add_argument("--kb", default=os.getenv("ENTERPRISE_QA_KB_PATH"), help="知识库目录路径")
    parser.add_argument("--date", default=os.getenv("ENTERPRISE_QA_CURRENT_DATE", DEFAULT_CURRENT_DATE), help="当前日期，默认 2026-03-27")
    args = parser.parse_args()

    if not args.db:
        default_db = Path.cwd() / "enterprise-qa-data" / "enterprise.db"
        args.db = str(default_db)
    if not args.kb:
        default_kb = Path.cwd() / "enterprise-qa-data" / "knowledge"
        args.kb = str(default_kb)

    print(answer_question(args.question, db_path=args.db, kb_path=args.kb, current_date=args.date))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
