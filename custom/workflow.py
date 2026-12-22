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
