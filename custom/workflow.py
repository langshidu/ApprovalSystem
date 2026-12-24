# 主要采用FastAPI开发

import json
import re
import secrets  
from typing import Literal  

from fastapi import (
    APIRouter,
    Depends,
)

# 工具函数
from backend.business import (
    day,
    money,
    resolve,  # 返回用户 ID 和姓名
)

# 项目里共用的函数
from backend.store import (
    check,  # 条件不满足时返回错误提示和 HTTP 状态码
    dump,  # 把字段配置转成 JSON 字符串
    session,  # 检查登录状态
    text,  # 检查文本的工具函数
)

# 工作流模板接口的统一路由前缀
router = APIRouter(prefix="/api/workflow-templates")
# 禁止作为字段标识的保留名称
RESERVED_KEYS = {"files", "constructor", "prototype", "toString", "valueOf"}


# 根据模板 ID 查询模板主记录，不存在时返回 404
def get_template(db, template_id):
    template = db.one("SELECT * FROM workflow_template WHERE id=?", template_id)
    check(template, "模板不存在", 404)
    return template


# 读取指定模板的主信息、字段配置和审批节点
def definition(db, template_id):
    template = get_template(db, template_id)
    # scalars() 取每一行的第一列，这里就是每个字段的 JSON 配置
    # SQLAlchemy 文档：https://docs.sqlalchemy.org/en/20/core/connections.html#sqlalchemy.engine.Result.scalars
    configs = db.sql(
        "SELECT config FROM workflow_field WHERE template_id=? ORDER BY seq",
        template_id,
    ).scalars()
    template["fields"] = [json.loads(config) for config in configs]
    # 按节点顺序读取审批步骤
    template["nodes"] = db.all(
        "SELECT name,rule,target FROM workflow_node WHERE template_id=? ORDER BY seq",
        template_id,
    )
    return template

# 保存前检查模板名称、表单字段和审批步骤
def validate_definition(template):
    text(template["name"], "模板名称", 50)
    text(template["description"], "模板说明", 300)

    fields = template["fields"]
    check(1 <= len(fields) <= 30, "请设置 1 至 30 个字段")
    check(2 <= len(template["nodes"]) <= 12, "请配置 2 至 12 个顺序节点")

    # set 会去掉重复项，数量变少就说明有字段标识重复
    keys = [field["key"] for field in fields]
    check(len(keys) == len(set(keys)), "字段标识不能重复")
    for field in fields:
        key = field["key"]
        check(
            re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,31}", key) and key not in RESERVED_KEYS,
            f"字段标识无效：{key}",
        )
        if field["type"] == "单选":
            check(len(set(field["options"])) >= 2, "请填写至少两个不同的选项")

# 把模板和对应的字段、审批步骤一起保存为草稿
def create(db, template):
    validate_definition(template)
    # 编辑时另存一个版本，旧申请仍用原来的版本
    if template.get("id"):
        previous = get_template(db, template["id"])
        # 同一模板的各个版本共用 template_key，每个版本有自己的 id
        key = previous["template_key"]
        version = db.sql(
            "SELECT max(version)+1 FROM workflow_template WHERE template_key=?", key
        ).scalar()
    else:
        # 用secret工具生成随机标识
        key = secrets.token_hex(10)
        version = 1

    template_id = db.sql(
        "INSERT INTO workflow_template VALUES(NULL,?,?,?,?,?,'草稿')",
        key,
        version,
        template["name"],
        template["description"],
        template.get("department_id"),
    ).lastrowid
    # enumerate 的第二个参数设为 1，字段和审批步骤都从 1 开始编号
    for position, field in enumerate(template["fields"], 1):
        db.sql(
            "INSERT INTO workflow_field VALUES(?,?,?,?)",
            template_id,
            position,
            field["key"],
            dump(field),
        )
    for position, node in enumerate(template["nodes"], 1):
        db.sql(
            "INSERT INTO workflow_node VALUES(?,?,?,?,?)",
            template_id,
            position,
            node["name"],
            node["rule"],
            node.get("target") if node["rule"] == "指定用户" else None,
        )
    return template_id

# 首次建库时提供一份用章申请
def initialize_templates(db):
  
    fields = [
        dict(
            key=key,
            label=label,
            type=kind,
            required=required,
            options=options,
            limit=200,
        )
        for key, label, kind, required, options in [
            ("document", "文件名称", "单行", True, []),
            ("purpose", "用章事由", "多行", True, []),
            ("seal", "印章类型", "单选", True, ["公章", "合同章"]),
            ("date", "用章日期", "日期", True, []),
            ("cost", "合同金额", "金额", False, []),
            ("proof", "文件附件", "附件", True, []),
        ]
    ]
    template_id = create(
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
    db.sql("UPDATE workflow_template SET status='启用' WHERE id=?", template_id)


# Depends(session) 让 FastAPI 先调用 session 检查登录状态，再把返回值传给 db
# https://fastapi.tiangolo.com/zh/tutorial/dependencies/ 使用依赖注入方法
@router.get("")
def listing(manage: bool = False, db=Depends(session)):

    # 管理页查询全部版本，员工发起申请时只显示本部门可用的模板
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
def save(template: dict, db=Depends(session)):
    db.admin()
    template_id = create(db, template)
    db.log("保存模板版本", f"{template_id} · {template['name']}")
    return {"id": template_id}


# tid 是模板版本的 ID，action 只接受 publish（启用）和 disable（停用）
@router.post("/{tid}/{action}")
def change(tid: int, action: Literal["publish", "disable"], db=Depends(session)): # Literal限定操作名称只能是 publish 或 disable
    db.admin()
    template = get_template(db, tid)
    if action == "publish":
        # 每个版本单独保存，启用新版时只切换状态
        db.sql(
            "UPDATE workflow_template SET status='停用' WHERE template_key=? AND status='启用'",
            template["template_key"],
        )
        status = "启用"
    else:
        status = "停用"
    db.sql("UPDATE workflow_template SET status=? WHERE id=?", status, tid)
    db.log(status + "模板", f"{tid} · {template['name']} v{template['version']}")
    return {}

#校验申请提交的表单值，并累计金额字段
def validate_values(fields, values):
    total = 0
    for field in fields:
        value = values.get(field["key"])
        kind = field["type"]
        if kind == "附件" and value is not None:
            value = value["files"]
        if value in (None, "", []):
            check(not field["required"], "请填写" + field["label"])
            continue
        if kind == "日期":
            day(value)
        elif kind == "金额":
            # money 是把元转成分的工具函数
            total += money(value)
        elif kind in ("单行", "多行"):
            text(value, field["label"], field["limit"])
    return total


def validate_custom(db, form):
    #草稿可能有变化，以提交时的设置为准
    template = definition(db, form["template_id"])
    check(template["status"] == "启用", "模板已停用，请重新选择")
    check(
        template["department_id"] in (None, db.me["department_id"]),
        "请选择本部门可用的模板",
    )
    total = validate_values(template["fields"], form["values"])

    path = []
    for node in template["nodes"]:
        if node["rule"] == "部门负责人":
            approver = resolve(db, db.me["manager_id"], "部门负责人")
        else:
            check(node["target"] != db.uid, "指定审批人不能审批本人申请")
            approver = resolve(db, node["target"], None)
        # 使用解包运算符（Unpacking Operator）*,展开approver
        path.append((node["name"], *approver))
    
    # 保存提交时的模板
    return total, {"template": template}, path
