import json
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from fastapi import APIRouter, Depends, UploadFile, Response
from backend.store import now, check, text, dump, digest, session, once
from backend.business import KINDS, validate, files_of
from backend.reminders import notify
from backend.stages import TASKS, create_tasks, deadline, participant, plan, vote

router = APIRouter(prefix="/api")
BASE = """SELECT a.*,u.name applicant,d.name department,
 (SELECT group_concat(t.approver_name,' / ') FROM approval_task t WHERE t.instance_id=a.id AND t.status='待审批') current_name
 FROM application a JOIN user u ON u.id=a.applicant_id JOIN department d ON d.id=a.department_id """


def read(db, aid, owner=False):
    a = db.one(BASE + " WHERE a.id=?", aid)
    check(a, "找不到该申请", 404)
    if a["applicant_id"] != db.uid:
        check(
            not owner
            and db.one(
                """SELECT id FROM approval_task WHERE instance_id=? AND approver_id=?
               AND (status='待审批' OR handled_at IS NOT NULL)""",
                aid,
                db.uid,
            ),
            "找不到该申请",
            404,
        )
    a["form"] = json.loads(a["form"])
    a["snapshot"] = json.loads(a["snapshot"] or "{}")
    if a["snapshot"]:
        a.update({k: a["snapshot"][k] for k in ("applicant", "department")})
    return a


def authorized_file(db, fid):
    row = db.one(
        "SELECT id,owner_id,original_name,mime,size,created_at FROM attachment WHERE id=?",
        fid,
    )
    check(row, "找不到附件", 404)
    if row["owner_id"] != db.uid:
        check(
            db.one(
                """SELECT t.id FROM application_file f JOIN approval_task t ON t.instance_id=f.application_id
                    WHERE f.attachment_id=? AND t.approver_id=? AND (t.status IN ('待审批','已同意','已驳回')
                    OR t.handled_at IS NOT NULL)""",
                fid,
                db.uid,
            ),
            "找不到附件",
            404,
        )
    return row


@router.post("/attachments")
def upload(file: UploadFile, db=Depends(session)):
    name = text(file.filename, "文件名", 140)
    check(not re.search(r"[/\\:\x00-\x1f]", name), "请使用普通文件名")
    raw = file.file.read(10485761)
    check(0 < len(raw) <= 10485760, "文件须为 1 字节至 10 MB")
    types = {
        ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
        ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
        ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
        ".pdf": ("application/pdf", b"%PDF-"),
    }
    mime, magic = types.get(Path(name).suffix.lower(), (None, b""))
    check(
        mime and file.content_type == mime and raw.startswith(magic),
        "请上传真实的 JPEG、PNG 或 PDF 文件",
    )
    check(
        db.sql(
            """SELECT count(*) FROM attachment f WHERE owner_id=? AND NOT EXISTS
          (SELECT 1 FROM application_file WHERE attachment_id=f.id)""",
            db.uid,
        ).scalar()
        < 60,
        "临时附件过多，请先清理",
    )
    fid = db.sql(
        "INSERT INTO attachment VALUES(NULL,?,?,?,?,?,?,?)",
        db.uid,
        name,
        mime,
        len(raw),
        digest(raw),
        raw,
        now(),
    ).lastrowid
    return authorized_file(db, fid)


@router.delete("/attachments/{fid}")
def remove_file(fid: int, db=Depends(session)):
    db.sql(
        "DELETE FROM attachment WHERE id=? AND owner_id=? AND NOT EXISTS(SELECT 1 FROM application_file WHERE attachment_id=?)",
        fid,
        db.uid,
        fid,
    )
    return {}


@router.get("/attachments/{fid}/{mode}")
def download(fid: int, mode: str, db=Depends(session)):
    file = authorized_file(db, fid)
    check(mode in ("download", "preview"), "资源不存在", 404)
    inline = "inline" if mode == "preview" else "attachment"
    return Response(
        db.sql("SELECT content FROM attachment WHERE id=?", fid).scalar_one(),
        media_type=file["mime"],
        headers={
            "Content-Disposition": f"{inline}; filename*=UTF-8''{quote(file['original_name'])}",
            "Content-Security-Policy": "sandbox; default-src 'none'",
        },
    )


def bind_files(db, aid, form):
    ids = files_of(form)
    total = 0
    db.sql("DELETE FROM application_file WHERE application_id=?", aid)
    for fid in ids:
        row = authorized_file(db, fid)
        check(row["owner_id"] == db.uid, "附件归属错误", 403)
        total += row["size"]
        db.sql("INSERT INTO application_file VALUES(?,?)", aid, fid)
    check(total <= 40 * 1024 * 1024, "附件合计上限 40 MB")


def saved_form(kind, p):
    form = p["form"]
    fields = {
        "采购": "purpose arrival budget project items note files",
        "差旅": "purpose origin destination start end transport companions fare hotel other note files",
        "报销": "purpose related independent items over note files",
        "自定义": "template_id values",
    }
    check(
        isinstance(form, dict)
        and set(form) <= set(fields[kind].split())
        and len(dump(form)) < 100000,
        "表单字段错误或内容过长",
    )
    return form


@router.post("/applications")
def create(p: dict, db=Depends(session)):
    check("员工" in db.me["roles"], "需要员工权限", 403)
    check(
        set(p) <= {"title", "kind", "form", "source_id", "request_id"}
        and p.get("kind") in KINDS,
        "申请信息无效",
    )

    def save():
        source = p.get("source_id")
        if source:
            origin = read(db, source, True)
            check(
                origin["status"] in ("已撤回", "已驳回")
                and origin["kind"] == p["kind"],
                "来源单据错误",
            )
        form = saved_form(p["kind"], p)
        no = (
            "SP"
            + datetime.now(timezone.utc).strftime("%y%m%d")
            + secrets.token_hex(4).upper()
        )
        aid = db.sql(
            """INSERT INTO application(application_no,applicant_id,department_id,title,kind,status,form,source_id,total,created_at)
               VALUES(?,?,?,?,?,'草稿',?,?,0,?)""",
            no,
            db.uid,
            db.me["department_id"],
            text(p.get("title", ""), "标题", 80, False),
            p["kind"],
            dump(form),
            source,
            now(),
        ).lastrowid
        bind_files(db, aid, form)
        return {"id": aid, "version": 1}

    return once(db, "create", p, save)


def checked(db, aid, p, status, owner=True):
    a = read(db, aid, owner)
    check(
        a["status"] == status and a["version"] == p.get("version"),
        "状态已变化，请刷新后重试",
        409,
    )
    return a


@router.put("/applications/{aid}")
def update(aid: int, p: dict, db=Depends(session)):
    a = checked(db, aid, p, "草稿")
    check(set(p) <= {"title", "version", "form"}, "仅可编辑草稿内容")
    f = saved_form(a["kind"], p)
    bind_files(db, aid, f)
    db.sql(
        "UPDATE application SET title=?,form=?,version=version+1 WHERE id=?",
        text(p["title"], "标题", 80, False),
        dump(f),
        aid,
    )
    return {"id": aid, "version": a["version"] + 1}


@router.delete("/applications/{aid}")
def delete(aid: int, version: int, db=Depends(session)):
    a = checked(db, aid, {"version": version}, "草稿")
    db.sql("DELETE FROM application WHERE id=?", aid)
    for fid in files_of(a["form"]):
        remove_file(fid, db)
    return {}


@router.get("/applications/{aid}")
def details(aid: int, db=Depends(session)):
    a = read(db, aid)
    a["tasks"] = db.all(TASKS + "WHERE t.instance_id=? ORDER BY t.seq", aid)
    a["logs"] = db.all(
        "SELECT l.*,u.name FROM audit_log l JOIN user u ON u.id=l.actor_id WHERE application_id=? ORDER BY l.id",
        aid,
    )
    a["attachments"] = db.all(
        """SELECT f.id,f.original_name,f.mime,f.size,f.created_at,u.name owner FROM attachment f
          JOIN application_file af ON af.attachment_id=f.id JOIN user u ON u.id=f.owner_id WHERE af.application_id=?""",
        aid,
    )
    if a["source_id"]:
        a["source_no"] = db.sql(
            "SELECT application_no FROM application WHERE id=?", a["source_id"]
        ).scalar()
    return a


@router.post("/applications/{aid}/submit")
def submit(aid: int, p: dict, db=Depends(session)):
    def apply():
        a = checked(db, aid, p, "草稿")
        check("员工" in db.me["roles"], "需要员工权限", 403)
        total, snapshot, path = validate(db, a)
        check(path and all(uid != db.uid for _, uid, _ in path), "审批人与申请人冲突")
        # 记下提交时的部门和审批人，后续人员变动不影响这张申请。
        minutes, steps = plan(db, a["kind"], path)
        snapshot.update(
            applicant=db.me["name"],
            department=db.me["department"],
            path=path,
            stages=steps,
            minutes=minutes,
        )
        stamp = now()
        a["version"] += 1
        db.sql(
            """UPDATE application SET status='审批中',version=?,snapshot=?,submitted_at=?,total=?,department_id=?
               WHERE id=?""",
            a["version"],
            dump(snapshot),
            stamp,
            total,
            db.me["department_id"],
            aid,
        )
        db.sql(
            "INSERT INTO approval_instance VALUES(?,?,?,?,NULL)",
            aid,
            aid,
            dump(snapshot),
            stamp,
        )
        create_tasks(db, a, steps, minutes)
        db.log("提交申请", "", a, "申请", "审批中")
        return {"id": aid, "version": a["version"]}

    return once(db, "submit/" + str(aid), p, apply)


def advance(db, a, task, action, opinion):
    stamp = now()
    a["version"] += 1
    aid = a["id"]
    if action == "撤回":
        state = message = "已撤回"
        for row in db.all(
            "SELECT * FROM approval_task WHERE instance_id=? AND status='待审批'", aid
        ):
            notify(db, a, row["approver_id"], "申请已撤回")
            db.sql("UPDATE approval_task SET handled_at=? WHERE id=?", stamp, row["id"])
    else:
        state, message = vote(db, a, task, action, opinion, stamp)
    if state != "审批中":
        db.sql("UPDATE approval_instance SET ended_at=? WHERE id=?", stamp, aid)
        db.sql(
            "UPDATE approval_task SET status='已取消' WHERE instance_id=? AND status IN ('等待','待审批')",
            aid,
        )
    if state in ("已驳回", "已撤回"):
        # 申请结束后，原票据可以重新用于报销。
        db.sql(
            "UPDATE receipt SET active=0 WHERE item_id IN (SELECT id FROM reimbursement_item WHERE application_id=?)",
            aid,
        )
        db.sql(
            "UPDATE reimbursement_item SET invoice_active=0 WHERE application_id=?", aid
        )
    db.sql(
        "UPDATE application SET version=?,status=? WHERE id=?", a["version"], state, aid
    )
    db.log(action, opinion, a, task["name"], state)
    notify(db, a, a["applicant_id"], message)
    return {"id": aid, "status": state}


@router.post("/applications/{aid}/withdraw")
def withdraw(aid: int, p: dict, db=Depends(session)):
    def apply():
        a = checked(db, aid, p, "审批中")
        task = db.one(
            "SELECT * FROM approval_task WHERE instance_id=? AND status='待审批'", aid
        )
        return advance(db, a, task, "撤回", "申请人撤回")

    return once(db, "withdraw/" + str(aid), p, apply)


def pending(db, tid, p):
    t = db.one(TASKS + "WHERE t.id=? AND t.approver_id=?", tid, db.uid)
    check(t, "非本人审批任务", 403)
    check(t["status"] == "待审批", "状态已变化，请刷新", 409)
    a = checked(db, t["instance_id"], p, "审批中", False)
    check(a["applicant_id"] != db.uid, "禁止自审", 403)
    return a, t


@router.post("/tasks/{tid}/delegate")
def delegate(tid: int, p: dict, db=Depends(session)):
    def apply():
        a, t = pending(db, tid, p)
        other = participant(db, p["user_id"])
        uid = other["id"]
        check(uid not in (db.uid, a["applicant_id"]), "请另选受托人")
        check(
            not db.one(
                TASKS + "WHERE t.instance_id=? AND s.stage=? AND t.approver_id=?",
                a["id"],
                t["stage"],
                uid,
            ),
            "受托人已在本轮审批中",
        )
        reason = text(p["reason"], "委托原因", 250)
        db.sql(
            "UPDATE approval_task SET approver_id=?,approver_name=? WHERE id=?",
            uid,
            other["name"],
            tid,
        )
        deadline(db, tid)
        a["version"] += 1
        db.sql("UPDATE application SET version=? WHERE id=?", a["version"], a["id"])
        db.log(
            "委托", f"交给{other['name']}（{uid}）：{reason}", a, t["name"], "审批中"
        )
        notify(db, a, uid, db.me["name"] + "委托你审批")
        change = t["name"] + "已委托给" + other["name"]
        notify(db, a, a["applicant_id"], change)
        for peer in db.all(
            """SELECT approver_id FROM approval_task
            WHERE instance_id=? AND status='待审批' AND id<>?""",
            a["id"],
            tid,
        ):
            notify(db, a, peer["approver_id"], change)
        return {"id": a["id"]}

    return once(db, "delegate/" + str(tid), p, apply)


@router.post("/tasks/{tid}/decision")
def decide(tid: int, p: dict, db=Depends(session)):
    def apply():
        a, t = pending(db, tid, p)
        action = p["action"]
        check(action in ("同意", "驳回"), "操作无效")
        opinion = text(
            p.get("opinion", ""),
            "驳回理由" if action == "驳回" else "审批意见",
            500,
            action == "驳回",
        )
        return advance(db, a, t, action, opinion or "同意")

    return once(db, "decision/" + str(tid), p, apply)


@router.get("/applications")
def listing(
    scope: str = "mine",
    kind: str = "",
    state: str = "",
    keyword: str = "",
    start: str = "",
    end: str = "",
    page: int = 1,
    db=Depends(session),
):
    scopes = {
        "mine": "a.applicant_id=?",
        "pending": "EXISTS(SELECT 1 FROM approval_task t WHERE t.instance_id=a.id AND t.approver_id=? AND t.status='待审批')",
        "done": "EXISTS(SELECT 1 FROM approval_task t WHERE t.instance_id=a.id AND t.approver_id=? AND t.status IN ('已同意','已驳回'))",
    }
    check(scope in scopes and 1 <= page < 100000, "筛选条件错误")
    where = [scopes[scope]]
    args = [db.uid]
    for column, value in [("a.kind", kind), ("a.status", state)]:
        if value:
            where.append(column + "=?")
            args.append(value)
    if keyword:
        where.append("instr(lower(a.title||a.application_no||u.name),lower(?))>0")
        args.append(keyword)
    for op, value in [(">=", start), ("<=", end)]:
        if value:
            where.append(
                "date(coalesce(submitted_at,created_at),'+8 hours')" + op + "?"
            )
            args.append(value)
    query = " WHERE " + " AND ".join(where)
    n = db.sql(
        "SELECT count(*) FROM application a JOIN user u ON u.id=a.applicant_id" + query,
        *args,
    ).scalar()
    rows = db.all(
        BASE
        + query
        + " ORDER BY coalesce(submitted_at,created_at) DESC,a.id DESC LIMIT 10 OFFSET ?",
        *args,
        (page - 1) * 10,
    )
    for row in rows:
        row.pop("form")
        snap = json.loads(row.pop("snapshot") or "{}")
        row["template_name"] = snap.get("template", {}).get("name")
    return {"rows": rows, "count": n, "page": page}


@router.get("/related")
def related(db=Depends(session)):
    return db.all(
        """SELECT a.id,a.application_no,a.kind,a.title,a.total,coalesce(sum(b.total),0) used
    FROM application a LEFT JOIN reimbursement r ON r.related_application_id=a.id
    LEFT JOIN application b ON b.id=r.application_id AND b.status IN ('已通过','审批中')
    WHERE a.applicant_id=? AND a.status='已通过' AND a.kind IN ('采购','差旅') GROUP BY a.id ORDER BY a.id DESC""",
        db.uid,
    )


@router.get("/stats")
def stats(db=Depends(session)):
    dep = db.me["department_id"]
    team = []
    if "部门负责人" in db.me["roles"]:
        team = db.all(
            """SELECT kind,status,count(*) n,sum(CASE WHEN status='已通过' THEN total ELSE 0 END) amount
          FROM application WHERE department_id=? AND submitted_at IS NOT NULL GROUP BY kind,status""",
            dep,
        )
    mine = db.all(
        "SELECT status,count(*) n FROM application WHERE applicant_id=? GROUP BY status",
        db.uid,
    )
    pending = db.sql(
        "SELECT count(*) FROM approval_task WHERE approver_id=? AND status='待审批'",
        db.uid,
    ).scalar()
    return dict(mine=mine, pending=pending, team=team)


@router.get("/notifications")
def notices(page: int = 1, db=Depends(session)):
    return dict(
        unread=db.sql(
            "SELECT count(*) FROM notification WHERE user_id=? AND read_at IS NULL",
            db.uid,
        ).scalar(),
        count=db.sql(
            "SELECT count(*) FROM notification WHERE user_id=?", db.uid
        ).scalar(),
        rows=db.all(
            """SELECT n.*, (a.applicant_id=n.user_id OR EXISTS(
                SELECT 1 FROM approval_task t WHERE t.instance_id=a.id AND t.approver_id=n.user_id
                AND (t.status='待审批' OR t.handled_at IS NOT NULL))) can_open
                FROM notification n JOIN application a ON a.id=n.application_id
                WHERE n.user_id=? ORDER BY n.id DESC LIMIT 10 OFFSET ?""",
            db.uid,
            (page - 1) * 10,
        ),
    )


@router.post("/notifications/{nid}/read")
def mark(nid: int, db=Depends(session)):
    if nid == 0:
        db.sql(
            "UPDATE notification SET read_at=? WHERE user_id=? AND read_at IS NULL",
            now(),
            db.uid,
        )
    else:
        check(
            db.sql(
                "UPDATE notification SET read_at=coalesce(read_at,?) WHERE user_id=? AND id=?",
                now(),
                db.uid,
                nid,
            ).rowcount,
            "通知不存在",
            404,
        )
    return {}
