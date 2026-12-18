import hashlib
import json
import os
import re
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path

from argon2 import PasswordHasher
from fastapi import Depends, HTTPException, Request
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv("DATA_DIR", ROOT / "data")).resolve()
DATA.mkdir(parents=True, exist_ok=True)
engine = create_engine(
    "sqlite:///" + (DATA / "approval.db").as_posix(),
    connect_args={"check_same_thread": False, "timeout": 15},
)
hasher = PasswordHasher()
roles = [
    "员工",
    "部门负责人",
    "采购审批人",
    "财务审批人",
    "行政审批人",
    "企业负责人",
    "系统管理员",
]


@event.listens_for(engine, "connect")
def connect(conn, _):
    conn.execute("PRAGMA foreign_keys=ON")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(
        value.encode() if isinstance(value, str) else value
    ).hexdigest()


def check(ok, msg="请检查填写内容", code=422):
    if not ok:
        raise HTTPException(code, msg)


def text(value, label, limit=200, required=True):
    check(
        isinstance(value, str)
        and len(value.strip()) <= limit
        and (not required or value.strip()),
        f"请填写{label}，最多 {limit} 字",
    )
    return value.strip()


class Store:
    def __init__(self, conn):
        self.conn = conn
        self.uid = None
        self.ip = ""
        self.key = ""

    def sql(self, q, *args):
        return self.conn.exec_driver_sql(q, args)

    def one(self, q, *args):
        row = self.sql(q, *args).mappings().first()
        return dict(row) if row else None

    def all(self, q, *args):
        return [dict(x) for x in self.sql(q, *args).mappings()]

    def person(self, uid):
        u = self.one(
            """SELECT u.id,username,email,u.name,department_id,d.name department,supervisor_id,
                    u.enabled,d.enabled dept_enabled,d.manager_id FROM user u JOIN department d ON d.id=u.department_id
                    WHERE u.id=?""",
            uid,
        )
        if u:
            u["roles"] = [
                x[0]
                for x in self.sql("SELECT code FROM user_role WHERE user_id=?", uid)
            ]
        return u

    def log(self, action, opinion="", app=None, node="", result="成功"):
        self.sql(
            "INSERT INTO audit_log VALUES(NULL,?,?,?,?,?,?,?,?,?,?)",
            app and app["id"],
            app and app["version"],
            node,
            self.uid,
            action,
            opinion,
            result,
            self.ip,
            self.key,
            now(),
        )

    def admin(self):
        check("系统管理员" in self.me["roles"], "需要管理权限", 403)

    def config(self):
        return json.loads(
            self.sql("SELECT config FROM setting WHERE id=1").scalar_one()
        )
