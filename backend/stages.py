import json

from fastapi import APIRouter, Depends
from backend.business import KINDS
from backend.reminders import notify
from backend.store import check, dump, session, text

router = APIRouter(prefix="/api/admin/routes")
TASKS = """SELECT t.*,s.stage,s.mode,s.minutes,
    strftime('%Y-%m-%dT%H:%M:%SZ',s.due_at) due_at,s.reminded_at
    FROM approval_task t JOIN task_stage s ON s.task_id=t.id """


def policy(db, kind):
    row = db.one("SELECT * FROM route_policy WHERE kind=?", kind)
    if not row:
        return {"minutes": 1440, "stages": []}
    return {"minutes": row["minutes"], "stages": json.loads(row["stages"])}


def participant(db, uid):
    user = db.person(uid)
    check(
        user
        and user["enabled"]
        and user["dept_enabled"]
        and set(user["roles"]) - {"系统管理员"},
        "请选择已启用且有业务权限的人员",
    )
    return user


@router.get("")
def routes(db=Depends(session)):
    db.admin()
    return {kind: policy(db, kind) for kind in KINDS}


@router.put("/{kind}")
def save(kind: str, p: dict, db=Depends(session)):
    db.admin()
    check(kind in KINDS, "申请类型错误")
    minutes = p["minutes"]
    check(type(minutes) is int and 1 <= minutes <= 43200, "催办时间为 1 到 43200 分钟")
    check(isinstance(p["stages"], list) and len(p["stages"]) <= 12, "最多添加 12 步")
    stages = []
    for step in p["stages"]:
        mode, ids = step["mode"], step["users"]
        check(mode in ("单人", "会签", "或签"), "请选择审批方式")
        check(
            isinstance(ids, list)
            and all(type(i) is int for i in ids)
            and len(set(ids)) == len(ids),
            "请选择不同的审批人",
        )
        check(
            len(ids) == 1 if mode == "单人" else 2 <= len(ids) <= 12,
            "单人节点选 1 人，会签和或签选 2 到 12 人",
        )
        for uid in ids:
            participant(db, uid)
        stages.append(
            dict(name=text(step["name"], "节点名称", 36), mode=mode, users=ids)
        )
    db.sql(
        "INSERT OR REPLACE INTO route_policy VALUES(?,?,?)", kind, minutes, dump(stages)
    )
    db.log("调整流程编排", dump([kind, minutes, stages]))
    return policy(db, kind)


def plan(db, kind, path):
    rule = policy(db, kind)
    steps = [
        dict(name=name, mode="单人", users=[[uid, person]])
        for name, uid, person in path
    ]
    extra = []
    for group in rule["stages"]:
        users = []
        for uid in group["users"]:
            person = participant(db, uid)
            check(uid != db.uid, "加签人员包含申请人，请联系管理员调整流程")
            users.append([uid, person["name"]])
        extra.append({**group, "users": users})
    # 保留原流程的必经节点，编排的节点接在第一步之后。
    return rule["minutes"], steps[:1] + extra + steps[1:]


def create_tasks(db, a, steps, minutes):
    seq = 0
    for stage, step in enumerate(steps, 1):
        for uid, name in step["users"]:
            seq += 1
            tid = db.sql(
                """INSERT INTO approval_task VALUES(NULL,?,?,?,?,?,'等待',NULL,NULL)""",
                a["id"],
                seq,
                step["name"],
                uid,
                name,
            ).lastrowid
            db.sql(
                "INSERT INTO task_stage VALUES(?,?,?,?,NULL,NULL)",
                tid,
                stage,
                step["mode"],
                minutes,
            )
    activate(db, a, 1)


def deadline(db, tid):
    db.sql(
        """UPDATE task_stage SET due_at=datetime('now','+'||minutes||' minutes'),
        reminded_at=NULL WHERE task_id=?""",
        tid,
    )


def activate(db, a, stage):
    tasks = db.all(
        TASKS + "WHERE t.instance_id=? AND s.stage=? AND t.status='等待'",
        a["id"],
        stage,
    )
    for task in tasks:
        db.sql("UPDATE approval_task SET status='待审批' WHERE id=?", task["id"])
        deadline(db, task["id"])
        notify(db, a, task["approver_id"], "新待办")
    return bool(tasks)


def vote(db, a, task, action, opinion, stamp):
    db.sql(
        "UPDATE approval_task SET status=?,opinion=?,handled_at=? WHERE id=?",
        "已" + action,
        opinion,
        stamp,
        task["id"],
    )
    others = db.all(
        TASKS + "WHERE t.instance_id=? AND s.stage=? AND t.status='待审批'",
        a["id"],
        task["stage"],
    )
    # 会签需要全部同意；或签只需一人同意，全部驳回才结束。
    passed = action == "同意"
    if others and (
        (task["mode"] == "会签" and passed) or (task["mode"] == "或签" and not passed)
    ):
        change = f"{task['name']}：{task['approver_name']}已{action}"
        for other in others:
            notify(db, a, other["approver_id"], change + "，待你审批")
        return "审批中", change + "，等待其他人"
    for other in others:
        db.sql(
            "UPDATE approval_task SET status='已取消',handled_at=? WHERE id=?",
            stamp,
            other["id"],
        )
        notify(db, a, other["approver_id"], task["name"] + "已结束")
    if not passed:
        return "已驳回", "已驳回"
    if activate(db, a, task["stage"] + 1):
        return "审批中", task["name"] + "已通过"
    return "已通过", "已通过"
