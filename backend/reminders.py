import asyncio
import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

from backend.store import Store, engine, now


def notify(db, a, uid, content):
    nid = db.sql(
        "INSERT INTO notification VALUES(NULL,?,?,?,?,NULL,?)",
        uid,
        a["id"],
        a["title"] + " · " + content,
        a["version"],
        now(),
    ).lastrowid
    db.sql(
        """INSERT INTO mail_queue(notice_id,recipient)
        SELECT ?,email FROM user JOIN mail_opt_in ON user_id=user.id WHERE user.id=?""",
        nid,
        uid,
    )


def remind():
    with engine.connect() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        db = Store(conn)
        for row in db.all("""SELECT a.id,a.title,a.version,t.id tid,t.name,t.approver_id
            FROM task_stage s JOIN approval_task t ON t.id=s.task_id
            JOIN application a ON a.id=t.instance_id
            WHERE t.status='待审批' AND s.reminded_at IS NULL AND s.due_at<=CURRENT_TIMESTAMP"""):
            notify(db, row, row["approver_id"], row["name"] + "已超时，请尽快审批")
            db.sql(
                "UPDATE task_stage SET reminded_at=? WHERE task_id=?", now(), row["tid"]
            )
        conn.commit()


def send_mail(row):
    host = os.environ["SMTP_HOST"]
    mode = os.getenv("SMTP_MODE", "ssl")
    port = int(os.getenv("SMTP_PORT") or (465 if mode == "ssl" else 587))
    message = EmailMessage()
    message["From"] = os.getenv("SMTP_FROM") or os.environ["SMTP_USER"]
    message["To"] = row["recipient"]
    message["Subject"] = "企业审批系统 · 审批提醒"
    base = os.getenv("PUBLIC_URL", "").rstrip("/")
    link = (
        f"{base}/?application={row['application_id']}"
        if base
        else "请打开企业审批系统查看通知。"
    )
    message.set_content(row["content"] + "\n\n" + link)
    context = ssl.create_default_context()
    if mode == "ssl":
        client = smtplib.SMTP_SSL(host, port, timeout=8, context=context)
    elif mode in ("starttls", "plain"):
        client = smtplib.SMTP(host, port, timeout=8)
    else:
        raise ValueError("SMTP_MODE")
    with client:
        if mode == "starttls":
            client.starttls(context=context)
        if os.getenv("SMTP_USER"):
            if mode == "plain":
                raise ValueError("登录邮箱需要加密连接")
            client.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        client.send_message(message)


def deliver():
    if not os.getenv("SMTP_HOST"):
        return
    # 发信在提交业务数据之后进行，邮件服务故障时仍保留站内通知。
    with engine.begin() as conn:
        db = Store(conn)
        row = db.one("""SELECT q.*,n.content,n.application_id FROM mail_queue q
            JOIN notification n ON n.id=q.notice_id JOIN user u ON u.id=n.user_id
            JOIN mail_opt_in o ON o.user_id=u.id
            WHERE u.enabled AND u.email=q.recipient AND q.sent_at IS NULL AND q.attempts<3
              AND q.retry_at<=CURRENT_TIMESTAMP ORDER BY q.notice_id LIMIT 1""")
        if (
            not row
            or not db.sql(
                """UPDATE mail_queue SET attempts=attempts+1,
              retry_at=datetime('now','+1 minute') WHERE notice_id=? AND attempts=? AND sent_at IS NULL""",
                row["notice_id"],
                row["attempts"],
            ).rowcount
        ):
            return
    try:
        send_mail(row)
        sent, error = now(), None
    except (OSError, smtplib.SMTPException, KeyError, ValueError) as e:
        sent, error = None, type(e).__name__
        logging.warning("邮件 %s 发送失败: %s", row["notice_id"], error)
    with engine.begin() as conn:
        Store(conn).sql(
            "UPDATE mail_queue SET sent_at=?,error=? WHERE notice_id=?",
            sent,
            error,
            row["notice_id"],
        )


async def worker():
    while True:
        try:
            await asyncio.to_thread(remind)
            await asyncio.to_thread(deliver)
        except Exception:
            logging.exception("审批提醒处理失败")
        await asyncio.sleep(3)
