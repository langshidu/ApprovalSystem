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


def validate_definition(db, t):
    text(t["name"], "模板名称", 50)
    text(t["description"], "模板说明", 300)
    if t.get("department_id"):
        check(
            db.one(
                "SELECT id FROM department WHERE id=? AND enabled", t["department_id"]
            ),
            "适用部门无效",
        )
    check(1 <= len(t["fields"]) <= 30, "请设置 1 至 30 个字段")
    # 同一张表单里，每个字段都要有自己的编号。
    keys = set()
    for field in t["fields"]:
        key = field["key"]
        check(
            re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,31}", key)
            and key not in keys
            and key not in ("files", "constructor", "prototype", "toString", "valueOf"),
            "字段标识须以字母开头且唯一",
        )
        keys.add(key)
        text(field["label"], "字段名", 40)
        kind = field["type"]
        check(kind in ["单行", "多行", "金额", "日期", "单选", "附件"], "字段类型错误")
        check(
            type(field["required"]) is bool
            and set(field) <= {"key", "label", "type", "required", "options", "limit"},
            "只支持顺序表单，请检查字段配置",
        )
        if kind == "单选":
            values = field["options"]
            check(
                isinstance(values, list)
                and 2 <= len(values) <= 20
                and len(set(values)) == len(values)
                and all(text(v, "选项", 40) for v in values),
                "请提供至少两个不同选项",
            )
        if kind in ("单行", "多行"):
            check(
                type(field["limit"]) is int and 1 <= field["limit"] <= 2000,
                "字数范围为 1 至 2000",
            )
    check(2 <= len(t["nodes"]) <= 12, "请配置 2 至 12 个顺序节点")
    # 逐步检查审批人，避免提交后找不到人处理。
    names = set()
    for node in t["nodes"]:
        name = text(node["name"], "节点名称", 40)
        check(
            name not in names and set(node) <= {"name", "rule", "target"},
            "节点名称须唯一，仅支持顺序审批",
        )
        names.add(name)
        check(node["rule"] in ["部门负责人", "指定用户"], "请选择审批人规则")
        if node["rule"] == "指定用户":
            u = db.person(node.get("target"))
            check(
                u
                and u["enabled"]
                and u["dept_enabled"]
                and set(u["roles"]) - {"系统管理员"},
                "指定审批人无效",
            )
        else:
            target = t.get("department_id")
            for d in db.all(
                "SELECT * FROM department WHERE enabled AND (? IS NULL OR id=?)",
                target,
                target,
            ):
                u = db.person(d["manager_id"])
                check(
                    u and u["enabled"] and "部门负责人" in u["roles"],
                    d["name"] + "缺少负责人",
                )


def create(db, p):
    validate_definition(db, p)
    # 编辑时另存一个版本，旧申请仍用原来的版本。
    base = definition(db, p["id"]) if p.get("id") else None
    key = base["template_key"] if base else secrets.token_hex(10)
    version = db.sql(
        "SELECT coalesce(max(version),0)+1 FROM workflow_template WHERE template_key=?",
        key,
    ).scalar()
    tid = db.sql(
        "INSERT INTO workflow_template VALUES(NULL,?,?,?,?,?,'草稿')",
        key,
        version,
        p["name"],
        p["description"],
        p.get("department_id") or None,
    ).lastrowid
    for i, field in enumerate(p["fields"], 1):
        db.sql(
            "INSERT INTO workflow_field VALUES(?,?,?,?)",
            tid,
            i,
            field["key"],
            dump(field),
        )
    for i, node in enumerate(p["nodes"], 1):
        db.sql(
            "INSERT INTO workflow_node VALUES(?,?,?,?,?)",
            tid,
            i,
            node["name"],
            node["rule"],
            node.get("target") if node["rule"] == "指定用户" else None,
        )
    return tid


def initialize_templates(db):
    # 首次建库时提供一份用章申请。
    fields = [
        dict(key=k, label=l, type=t, required=r, options=opts, limit=200)
        for k, l, t, r, opts in [
            ("document", "文件名称", "单行", True, []),
            ("purpose", "用章事由", "多行", True, []),
            ("seal", "印章类型", "单选", True, ["公章", "合同章"]),
            ("date", "用章日期", "日期", True, []),
            ("cost", "合同金额", "金额", False, []),
            ("proof", "文件附件", "附件", True, []),
        ]
    ]
    tid = create(
        db,
        dict(
            name="用章申请",
            description="文件用印，依次交部门和行政审核",
            fields=fields,
            nodes=[
                dict(name="部门审核", rule="部门负责人"),
                dict(name="行政复核", rule="指定用户", target=8),
            ],
        ),
    )
    db.sql("UPDATE workflow_template SET status='启用' WHERE id=?", tid)


@router.get("")
def listing(manage: bool = False, db=Depends(session)):
    # 管理员能查看全部版本，员工只能选本部门可用的模板。
    if manage:
        db.admin()
    ids = db.all(
        """SELECT id FROM workflow_template WHERE ? OR (status='启用' AND
          (department_id IS NULL OR department_id=?)) ORDER BY id DESC""",
        manage,
        db.me["department_id"],
    )
    return [definition(db, x["id"]) for x in ids]


@router.post("")
def save(p: dict, db=Depends(session)):
    db.admin()
    tid = create(db, p)
    db.log("保存模板版本", f"{tid} · {p['name']}")
    return {"id": tid}


@router.post("/{tid}/{action}")
def change(tid: int, action: str, db=Depends(session)):
    db.admin()
    t = definition(db, tid)
    check(action in ("publish", "disable"), "无效操作")
    if action == "publish":
        # 新版本通过检查后，再停用旧版本。
        validate_definition(db, t)
        db.sql(
            "UPDATE workflow_template SET status='停用' WHERE template_key=? AND status='启用'",
            t["template_key"],
        )
    db.sql(
        "UPDATE workflow_template SET status=? WHERE id=?",
        "启用" if action == "publish" else "停用",
        tid,
    )
    db.log(
        "启用模板" if action == "publish" else "停用模板",
        f"{tid} · {t['name']} v{t['version']}",
    )
    return {}


def validate_custom(db, f):
    # 草稿保存后，管理员可能改过模板，提交时要再查一次。
    t = definition(db, f["template_id"])
    check(
        t["status"] == "启用" and t["department_id"] in (None, db.me["department_id"]),
        "模板已更新、停用或超出适用部门，请重新选择",
    )
    values = f["values"]
    check(set(values) <= {x["key"] for x in t["fields"]}, "存在未定义字段")
    total = 0
    for field in t["fields"]:
        v = values.get(field["key"])
        kind = field["type"]
        if kind == "附件":
            check(
                v is None or (isinstance(v, dict) and set(v) == {"files"}),
                "附件格式错误",
            )
            v = v and v["files"]
        if v in (None, "", []):
            check(not field["required"], "请填写" + field["label"])
            continue
        if kind == "单选":
            check(v in field["options"], "选项无效")
        if kind == "日期":
            day(v)
        if kind == "金额":
            total += money(v)
        if kind in ("单行", "多行"):
            text(v, field["label"], field["limit"])
            check(kind == "多行" or "\n" not in v, "请填写单行文本")
    # 提交时确定每一步由谁审批。
    path = []
    for node in t["nodes"]:
        is_manager = node["rule"] == "部门负责人"
        uid = db.me["manager_id"] if is_manager else node["target"]
        if not is_manager:
            check(uid != db.uid, "指定审批人不能审批本人申请")
        path.append(
            (node["name"], *resolve(db, uid, "部门负责人" if is_manager else None))
        )
    return total, {"template": t}, path
