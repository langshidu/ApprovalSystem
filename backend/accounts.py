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
        "people": db.all(
            "SELECT id,name,department_id FROM user WHERE enabled=1 ORDER BY id"
        ),
    }


@router.put("/me")
def profile(p: dict, db=Depends(session)):
    db.sql("UPDATE user SET email=? WHERE id=?", email(p.get("email")), db.uid)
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
