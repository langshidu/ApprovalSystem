import re
import os
import time
import secrets
from collections import defaultdict, deque

from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, Response
from backend.store import check, text, dump, digest, hasher, roles, session, transaction

router = APIRouter(prefix="/api")
attempts = defaultdict(deque)


def email(value):
    addr = text(value, "邮箱", 150)
    check(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", addr), "邮箱格式错误")
    return addr


@router.get("/departments")
def departments(db=Depends(transaction)):
    return db.all("SELECT id,name FROM department WHERE enabled=1 ORDER BY id")


@router.post("/auth/register")
def register(p: dict, db=Depends(transaction)):
    check(
        set(p) == {"username", "name", "email", "password", "department_id"},
        "请按注册表单填写，角色由管理员分配",
    )
    username = text(p["username"], "账号", 32)
    check(
        re.fullmatch("[A-Za-z0-9_]{3,32}", username),
        "账号限 3 至 32 位字母、数字或下划线",
    )
    check(
        isinstance(p["password"], str) and 8 <= len(p["password"]) <= 128,
        "密码须为 8 至 128 位",
    )
    check(
        db.one(
            "SELECT id FROM department WHERE enabled=1 AND id=?", p["department_id"]
        ),
        "请选择有效部门",
    )
    addr = email(p["email"])
    check(
        not db.one("SELECT id FROM user WHERE username=? OR email=?", username, addr),
        "账号或邮箱已注册",
        409,
    )
    db.uid = db.sql(
        "INSERT INTO user(username,name,email,password_hash,department_id) VALUES(?,?,?,?,?)",
        username,
        text(p["name"], "姓名", 32),
        addr,
        hasher.hash(p["password"]),
        p["department_id"],
    ).lastrowid
    db.sql("INSERT INTO user_role VALUES(?,'员工')", db.uid)
    db.log("申请注册", username)
    return {"id": db.uid}


@router.post("/auth/login")
def login(p: dict, response: Response, db=Depends(transaction)):
    name = text(p.get("username", ""), "账号", 32)
    q = attempts[(db.ip, name.lower())]
    while q and q[0] < time.time() - 60:
        q.popleft()
    check(len(q) < 8, "尝试过于频繁，请一分钟后再试", 429)
    user = db.one(
        "SELECT id,password_hash FROM user WHERE username=? AND enabled=1", name
    )
    try:
        good = (
            user
            and isinstance(p.get("password"), str)
            and len(p["password"]) <= 128
            and hasher.verify(user["password_hash"], p["password"])
        )
    except VerificationError:
        good = False
    if not good or not db.person(user["id"])["dept_enabled"]:
        q.append(time.time())
        check(False, "账号或密码错误，或账号尚未启用", 401)
    q.clear()
    token, csrf = secrets.token_urlsafe(32), secrets.token_hex(24)
    db.sql("DELETE FROM auth_session WHERE expires_at<=?", int(time.time()))
    db.sql(
        "INSERT INTO auth_session VALUES(?,?,?,?)",
        digest(token),
        user["id"],
        csrf,
        int(time.time()) + 43200,
    )
    response.set_cookie(
        "sid",
        token,
        httponly=True,
        samesite="strict",
        secure=os.getenv("HTTPS") == "1",
        max_age=43200,
    )
    return {"csrf": csrf}


@router.post("/auth/logout")
def logout(response: Response, db=Depends(session)):
    db.sql("DELETE FROM auth_session WHERE token_hash=?", db.token)
    response.delete_cookie("sid")
    return {}


@router.get("/me")
def me(db=Depends(session)):
    cfg = db.config()
    return {
        **db.me,
        "csrf": db.csrf,
        "quotes": cfg["quotes"],
        "exceptions": cfg["exceptions"],
        "mail_enabled": bool(
            db.one("SELECT user_id FROM mail_opt_in WHERE user_id=?", db.uid)
        ),
        "mail_ready": bool(os.getenv("SMTP_HOST")),
        "mail_status": db.one(
            """SELECT q.sent_at,q.attempts,q.error FROM mail_queue q
            JOIN notification n ON n.id=q.notice_id WHERE n.user_id=? ORDER BY q.notice_id DESC LIMIT 1""",
            db.uid,
        ),
        "people": db.all(
            """SELECT id,name,department_id,EXISTS(SELECT 1 FROM user_role r
               WHERE r.user_id=user.id AND r.code<>'系统管理员') can_approve
               FROM user WHERE enabled=1 ORDER BY id"""
        ),
    }


@router.put("/me")
def profile(p: dict, db=Depends(session)):
    db.sql("UPDATE user SET email=? WHERE id=?", email(p.get("email")), db.uid)
    if p.get("mail_enabled") is True:
        check(os.getenv("SMTP_HOST"), "请先配置邮件服务器")
        db.sql("INSERT OR IGNORE INTO mail_opt_in VALUES(?)", db.uid)
    elif p.get("mail_enabled") is False:
        db.sql("DELETE FROM mail_opt_in WHERE user_id=?", db.uid)
    if p.get("mail_enabled") is False or db.me["email"] != p["email"].strip():
        db.sql(
            """DELETE FROM mail_queue WHERE sent_at IS NULL AND notice_id IN
            (SELECT id FROM notification WHERE user_id=?)""",
            db.uid,
        )
    if p.get("password"):
        check(8 <= len(p["password"]) <= 128, "密码须为 8 至 128 位")
        try:
            hasher.verify(
                db.sql("SELECT password_hash FROM user WHERE id=?", db.uid).scalar(),
                p.get("old", ""),
            )
        except VerificationError:
            check(False, "原密码错误")
        db.sql(
            "UPDATE user SET password_hash=? WHERE id=?",
            hasher.hash(p["password"]),
            db.uid,
        )
        db.sql(
            "DELETE FROM auth_session WHERE user_id=? AND token_hash<>?",
            db.uid,
            db.token,
        )
    db.log("更新个人信息")
    return {}


@router.get("/admin")
def admin(db=Depends(session)):
    db.admin()
    return dict(
        roles=roles,
        config=db.config(),
        departments=db.all("SELECT * FROM department ORDER BY id"),
        users=[
            db.person(i) for (i,) in db.sql("SELECT id FROM user ORDER BY enabled,id")
        ],
        logs=db.all("""SELECT l.*,u.name FROM audit_log l JOIN user u ON u.id=l.actor_id
                    WHERE application_id IS NULL ORDER BY l.id DESC LIMIT 100"""),
    )


@router.post("/admin/department")
def department(p: dict, db=Depends(session)):
    db.admin()
    name = text(p.get("name"), "部门名", 40)
    mid = p.get("manager_id") or None
    enabled = int(bool(p.get("enabled", True)))
    did = p.get("id")
    if did:
        if mid:
            u = db.person(mid)
            check(
                u
                and u["department_id"] == did
                and u["enabled"]
                and "部门负责人" in u["roles"],
                "请选择本部门已启用的负责人",
            )
        if not enabled:
            check(
                not db.one(
                    "SELECT id FROM user WHERE enabled AND department_id=?", did
                ),
                "请先移走或停用部门内的账号",
            )
        db.sql(
            "UPDATE department SET name=?,manager_id=?,enabled=? WHERE id=?",
            name,
            mid,
            enabled,
            did,
        )
    else:
        did = db.sql("INSERT INTO department(name) VALUES(?)", name).lastrowid
    db.log("维护部门", dump([did, name, mid, enabled]))
    return {"id": did}


@router.post("/admin/user")
def user(p: dict, db=Depends(session)):
    db.admin()
    uid, dep, sup, rights = (
        p["id"],
        p["department_id"],
        p.get("supervisor_id") or None,
        p["roles"],
    )
    enabled = int(bool(p["enabled"]))
    check(db.person(uid) and uid != db.uid, "请由其他管理员调整本人权限")
    check(
        isinstance(rights, list) and rights and set(rights) <= set(roles),
        "请选择有效角色",
    )
    check(db.one("SELECT id FROM department WHERE id=? AND enabled", dep), "部门未启用")
    if db.one("SELECT id FROM department WHERE manager_id=?", uid):
        check(
            enabled
            and dep == db.person(uid)["department_id"]
            and "部门负责人" in rights,
            "请先更换原部门负责人",
        )
    if not enabled:
        check(
            not db.one(
                "SELECT id FROM approval_task WHERE approver_id=? AND status IN ('待审批','等待')",
                uid,
            ),
            "该用户仍有审批任务",
        )
    seen = {uid}
    current = sup
    while current:
        u = db.person(current)
        check(current not in seen and u and u["enabled"], "上级关系循环或账号无效")
        seen.add(current)
        current = u["supervisor_id"]
    db.sql(
        "UPDATE user SET enabled=?,department_id=?,supervisor_id=? WHERE id=?",
        enabled,
        dep,
        sup,
        uid,
    )
    db.sql("DELETE FROM user_role WHERE user_id=?", uid)
    for r in rights:
        db.sql("INSERT INTO user_role VALUES(?,?)", uid, r)
    db.sql("DELETE FROM auth_session WHERE user_id=?", uid)
    db.log(
        "用户授权",
        dump(
            dict(id=uid, department=dep, supervisor=sup, roles=rights, enabled=enabled)
        ),
    )
    return {}


@router.post("/admin/config")
def config(p: dict, db=Depends(session)):
    from backend.business import money

    db.admin()
    money(p["threshold"])
    check(2 <= p["quotes"] <= 5 and isinstance(p["quotes"], int), "报价数量应为 2 至 5")
    check(
        set(p["exceptions"]) <= {"交通", "餐饮", "住宿", "办公", "其他"}, "费用类型错误"
    )
    for key, role in [
        ("finance", "财务审批人"),
        ("buyer", "采购审批人"),
        ("chief", "企业负责人"),
    ]:
        u = db.person(p[key])
        check(u and u["enabled"] and role in u["roles"], "请指定有效的" + role)
    cfg = {k: p[k] for k in db.config()}
    db.sql("UPDATE setting SET config=? WHERE id=1", dump(cfg))
    db.log("系统配置", dump(cfg))
    return {}
