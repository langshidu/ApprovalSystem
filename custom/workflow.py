"""AI-assisted reference implementation of assignment section 6."""

import json
import re
import secrets
from fastapi import APIRouter, Depends
from backend.store import check, dump, text, session
from backend.business import day, money, resolve

router = APIRouter(prefix="/api/workflow-templates")


def definition(db, tid):
    # 按管理员设置的顺序读取字段和审批步骤。
    t = db.one("SELECT * FROM workflow_template WHERE id=?", tid)
    check(t, "模板不存在", 404)
    t["fields"] = [
        json.loads(x[0])
        for x in db.sql(
            "SELECT config FROM workflow_field WHERE template_id=? ORDER BY seq", tid
        )
    ]
    t["nodes"] = db.all(
        "SELECT name,rule,target FROM workflow_node WHERE template_id=? ORDER BY seq",
        tid,
    )
    return t
