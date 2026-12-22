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
