import json
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from fastapi import APIRouter, Depends, UploadFile, Response
from backend.store import now, check, text, dump, digest, session, once
from backend.business import KINDS, validate, files_of

router = APIRouter(prefix="/api")
BASE = """SELECT a.*,u.name applicant,d.name department,
 (SELECT t.approver_name FROM approval_task t WHERE t.instance_id=a.id AND t.status='待审批') current_name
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
