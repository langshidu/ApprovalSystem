import os
import tempfile
import uuid
import time
import statistics
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

work = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.update(DATA_DIR=work.name, DEMO_PASSWORD="Study2026!")
from main import app
from backend.store import initialize, engine, Store, now


def uid():
    return uuid.uuid4().hex


def ok(res):
    assert res.status_code == 200, res.text[:400]
    return res.json()


def login(account):
    c = TestClient(app)
    c.headers["x-csrf"] = ok(
        c.post("/api/auth/login", json={"username": account, "password": "Study2026!"})
    )["csrf"]
    return c


@pytest.fixture(scope="module", autouse=True)
def accounts():
    global staff, lead, finance, chief, buyer, market, office, admin
    initialize()
    initialize()
    staff, lead, finance, chief, buyer, market, office, admin = map(
        login, "staff lead finance chief buyer market office admin".split()
    )
    yield
    engine.dispose()


def upload(c=None, raw=None):
    c = c or staff
    return ok(
        c.post(
            "/api/attachments",
            files={
                "file": (
                    "凭证.pdf",
                    raw or b"%PDF-1.4\n" + uid().encode(),
                    "application/pdf",
                )
            },
        )
    )["id"]


def new(kind, form, c=None, source=None):
    return ok(
        (c or staff).post(
            "/api/applications",
            json=dict(
                kind=kind,
                title="测试" + kind,
                form=form,
                source_id=source,
                request_id=uid(),
            ),
        )
    )["id"]


def call(c, path, v=1, **p):
    return c.post("/api/" + path, json=dict(version=v, request_id=uid(), **p))


def submit(i, c=None, v=1):
    return call(c or staff, f"applications/{i}/submit", v)


def info(i, c=None):
    return ok((c or staff).get(f"/api/applications/{i}"))


def decision(i, c, action="同意", opinion=""):
    a = info(i, c)
    who = ok(c.get("/api/me"))["id"]
    task = next(
        t for t in a["tasks"] if t["status"] == "待审批" and t["approver_id"] == who
    )
    return call(
        c, f"tasks/{task['id']}/decision", a["version"], action=action, opinion=opinion
    )


def travel():
    return dict(
        purpose="交流",
        origin="杭州",
        destination="上海",
        start="2026-12-03",
        end="2026-12-03",
        transport="高铁",
        companions=[],
        fare="168.20",
        hotel="0",
        other="0",
        files=[],
    )


def purchase(count=2):
    return dict(
        purpose="测试采购",
        arrival="2027-02-03",
        budget="8000",
        items=[
            dict(
                name="硬盘",
                spec="2 TB",
                qty=2,
                unit="块",
                price="1500",
                single="",
                selected=0,
                reason="价格低",
                quotes=[
                    dict(
                        vendor="供应商" + str(i),
                        date="2026-12-01",
                        price=str(1500 + i),
                        files=[upload()],
                    )
                    for i in range(count)
                ],
            )
        ],
    )


def bill(num=None, raw=None):
    return dict(
        purpose="出行",
        independent="外出办事",
        items=[
            dict(
                category="交通",
                amount="1.23",
                date="2026-12-04",
                memo="出租车",
                files=[upload(raw=raw)],
                number=num or uid(),
                face="2.00",
            )
        ],
    )


def test_T01_registration_and_identity():
    c = TestClient(app)
    p = dict(
        username="sample",
        name="测试员工",
        email="sample@example.test",
        password="Study2026!",
        department_id=1,
    )
    assert (
        c.post("/api/auth/register", json={**p, "roles": ["系统管理员"]}).status_code
        == 422
    )
    assert (
        c.post("/api/auth/register", json={**p, "password": "abc"}).status_code == 422
    )
    i = ok(c.post("/api/auth/register", json=p))["id"]
    assert c.post("/api/auth/register", json=p).status_code == 409
    assert (
        c.post("/api/auth/register", json={**p, "username": "other"}).status_code == 409
    )
    for name, pw in [("sample", "Study2026!"), ("staff", "bad"), ("", "")]:
        assert c.post(
            "/api/auth/login", json=dict(username=name, password=pw)
        ).status_code in (401, 422)
    ok(
        admin.post(
            "/api/admin/user",
            json=dict(id=i, department_id=1, roles=["员工"], enabled=1),
        )
    )
    assert ok(login("sample").get("/api/me"))["roles"] == ["员工"]
    assert staff.get("/api/admin").status_code == 403
    assert (
        staff.post("/api/applications", json={}, headers={"x-csrf": "bad"}).status_code
        == 403
    )


def test_T02_single_source():
    p = purchase(1)
    i = new("采购", p)
    assert submit(i).status_code == 422
    p["items"][0]["single"] = "专用配件"
    ok(
        staff.put(
            f"/api/applications/{i}", json=dict(title="单一来源", form=p, version=1)
        )
    )
    ok(submit(i, v=2))
    assert info(i)["total"] == 300000


def test_T03_quotes_high_value_and_order():
    p = purchase()
    p["items"] += purchase()["items"]
    i = new("采购", p)
    ok(submit(i))
    a = info(i)
    assert a["total"] == 600000 and len(a["tasks"]) == 3
    assert (
        call(
            buyer, f"tasks/{a['tasks'][1]['id']}/decision", 2, action="同意"
        ).status_code
        == 409
    )
    for c in [lead, buyer, chief]:
        ok(decision(i, c))
    assert info(i)["status"] == "已通过"
    assert ok(lead.get("/api/stats"))["team"]


def test_T04_dates():
    for key, v in [("end", "2026-11-30"), ("fare", "-1"), ("hotel", "1.111")]:
        assert submit(new("差旅", {**travel(), key: v})).status_code == 422
    i = new("差旅", travel())
    ok(submit(i))
    assert info(i)["snapshot"]["days"] == 1 and info(i)["total"] == 16820


def test_T05_link_and_budget():
    i = new("差旅", travel())
    ok(submit(i))
    b = bill()
    b["related"] = i
    assert submit(new("报销", b)).status_code == 422
    ok(decision(i, lead))
    ok(decision(i, chief))
    assert submit(new("报销", {**b, "items": []}, market), market).status_code == 422
    j = new("报销", b)
    ok(submit(j))
    assert info(j)["snapshot"]["related"]["origin"] == "杭州"
    b["items"][0].update(amount="168", face="168")
    assert submit(new("报销", b)).status_code == 422


def test_T06_rows():
    b = bill()
    b["items"] += bill()["items"] + bill()["items"]
    b["items"].pop(1)
    i = new("报销", b)
    ok(submit(i))
    assert info(i)["total"] == 246
    ok(decision(i, lead))
    ok(decision(i, finance))
    assert info(i)["status"] == "已通过"


def test_T07_invoice_collision_and_release():
    raw = b"%PDF-1.4\nsame"
    b = bill("A-12", raw)
    i = new("报销", b)
    ok(submit(i))
    assert submit(new("报销", bill("A12"))).status_code == 409
    j = new("报销", bill(raw=raw))
    assert submit(j).status_code == 409
    ok(call(staff, f"applications/{i}/withdraw", 2))
    ok(submit(j))
    b["items"][0]["amount"] = "10"
    assert submit(new("报销", b)).status_code == 422
    x, y = [new("报销", bill("RACE")) for _ in range(2)]
    with ThreadPoolExecutor(2) as pool:
        assert sorted(r.status_code for r in pool.map(submit, [x, y])) == [200, 409]


def test_T08_privacy_and_attachments():
    fid = upload()
    i = new("差旅", {**travel(), "files": [fid]})
    ok(submit(i))
    a = info(i)
    assert (
        call(
            staff, f"tasks/{a['tasks'][0]['id']}/decision", 2, action="同意"
        ).status_code
        == 403
    )
    for c in (market, finance, admin, chief):
        assert c.get(f"/api/applications/{i}").status_code == 404
        for method in ("preview", "download"):
            assert c.get(f"/api/attachments/{fid}/{method}").status_code == 404
    assert lead.get(f"/api/attachments/{fid}/download").status_code == 200
    assert (
        staff.post(
            "/api/applications",
            json={"kind": "差旅", "form": travel(), "applicant_id": 7},
        ).status_code
        == 422
    )
    msgs = ok(lead.get("/api/notifications"))
    assert msgs["unread"] > 0
    path = f"/api/notifications/{msgs['rows'][0]['id']}/read"
    assert market.post(path, json={}).status_code == 404
    ok(lead.post(path, json={}))


def test_T09_reject_copy():
    i = new("差旅", travel())
    ok(submit(i))
    assert decision(i, lead, "驳回").status_code == 422
    ok(decision(i, lead, "驳回", "补充日期"))
    j = new("差旅", travel(), source=i)
    assert info(j)["source_no"] == info(i)["application_no"]
    ok(staff.delete(f"/api/applications/{j}?version=1"))


def test_T10_withdraw_after_first_step():
    i = new("差旅", travel())
    ok(submit(i))
    ok(decision(i, lead))
    ok(call(staff, f"applications/{i}/withdraw", 3))
    assert info(i)["status"] == "已撤回" and info(i)["tasks"][1]["status"] == "已取消"


def test_T11_race_and_retry():
    i = new("差旅", travel())
    d = dict(version=1, request_id=uid())
    for _ in range(2):
        ok(staff.post(f"/api/applications/{i}/submit", json=d))
    t = info(i)["tasks"][0]["id"]

    def act(withdraw):
        if withdraw:
            return call(staff, f"applications/{i}/withdraw", 2)
        return call(lead, f"tasks/{t}/decision", 2, action="同意")

    with ThreadPoolExecutor(3) as pool:
        assert sorted(r.status_code for r in pool.map(act, [True, False, False])) == [
            200,
            409,
            409,
        ]
    assert len(info(i)["logs"]) == 2


def test_T12_T13_template_version():
    root = "/api/workflow-templates"
    t = ok(staff.get(root))[0]
    i = new(
        "自定义",
        dict(
            template_id=t["id"],
            values=dict(
                document="介绍信",
                purpose="会议",
                date="2026-12-03",
                seal="公章",
                proof=dict(files=[upload()]),
            ),
        ),
    )
    ok(submit(i))
    assert admin.post(root, json={**t, "nodes": t["nodes"][:1]}).status_code == 422
    assert admin.post(root, json={**t, "fields": t["fields"] * 2}).status_code == 422
    t["name"] = "用章申请新版"
    # 新版调换了审批顺序，之前提交的申请仍应按原顺序审批。
    t["nodes"].reverse()
    n = ok(admin.post(root, json=t))["id"]
    ok(admin.post(f"{root}/{n}/publish", json={}))
    assert (
        ok(staff.get(root))[0]["version"] == 2
        and info(i)["snapshot"]["template"]["version"] == 1
    )
    ok(decision(i, lead))
    ok(decision(i, office))
    assert info(i)["status"] == "已通过"
    ok(admin.post(f"{root}/{n}/disable", json={}))
    assert ok(staff.get(root)) == []


def test_T14_file_validation():
    for filename, raw in [
        ("fake.pdf", b"bad"),
        ("../a.pdf", b"%PDF-1.4"),
        ("big.pdf", b"%PDF-" + b"x" * 10485760),
    ]:
        assert (
            staff.post(
                "/api/attachments", files={"file": (filename, raw, "application/pdf")}
            ).status_code
            == 422
        )


def test_T15_restart_and_paging():
    first = ok(staff.get("/api/applications"))
    engine.dispose()
    initialize()
    assert ok(staff.get("/api/applications")) == first
    assert ok(staff.get("/api/applications?kind=差旅&state=已撤回"))["count"] >= 1


def test_rule_snapshot_and_authorization():
    config = ok(admin.get("/api/admin"))["config"]
    i = new("采购", purchase())
    ok(submit(i))
    new_rule = {**config, "threshold": "3000.00", "chief": 10}
    assert staff.post("/api/admin/config", json=new_rule).status_code == 403
    ok(admin.post("/api/admin/config", json=new_rule))
    try:
        j = new("采购", purchase())
        ok(submit(j))
        assert len(info(i)["tasks"]) == 2
        assert info(i)["snapshot"]["rules"] == config
        assert info(j)["tasks"][-1]["approver_id"] == 10
        assert ok(admin.get("/api/admin"))["logs"][0]["action"] == "系统配置"
    finally:
        ok(admin.post("/api/admin/config", json=config))


def test_expense_exceptions_and_same_form_duplicates():
    b = bill()
    item = b["items"][0]
    item.update(exception=True, files=[], reason="")
    assert submit(new("报销", b)).status_code == 422
    item.update(category="住宿", reason="仅提供电子支付记录")
    assert submit(new("报销", b)).status_code == 422
    item.update(category="其他")
    ok(submit(new("报销", b)))
    b = bill("same-invoice")
    b["items"] += bill("Same Invoice")["items"]
    assert submit(new("报销", b)).status_code == 409


def test_retry_does_not_duplicate_notifications():
    i = new("差旅", travel())
    ok(submit(i))
    tid = info(i)["tasks"][0]["id"]
    p = dict(version=2, request_id=uid(), action="同意")
    path = f"/api/tasks/{tid}/decision"
    result = ok(lead.post(path, json=p))
    assert ok(lead.post(path, json=p)) == result
    assert lead.post(path, json={**p, "action": "驳回"}).status_code == 409
    assert len(info(i)["logs"]) == 2
    for client in (chief, staff):
        rows = ok(client.get("/api/notifications"))["rows"]
        assert sum(n["application_id"] == i for n in rows) == 1


@pytest.fixture
def route():
    path = "/api/admin/routes/差旅"
    original = ok(admin.get("/api/admin/routes"))["差旅"]

    def configure(mode):
        rule = dict(minutes=1, stages=[dict(mode=mode, name="联合审核", users=[5, 8])])
        ok(admin.put(path, json=rule))
        i = new("差旅", travel())
        ok(submit(i))
        ok(decision(i, lead))
        return i

    yield configure
    ok(admin.put(path, json=original))


def test_joint_and_snapshot(route):
    i = route("会签")
    ok(admin.put("/api/admin/routes/差旅", json=dict(minutes=60, stages=[])))
    assert info(i)["snapshot"]["minutes"] == 1
    ok(decision(i, office))
    assert info(i)["current_name"] == "陈洁"
    assert chief.get(f"/api/applications/{i}").status_code == 404
    ok(decision(i, finance))
    ok(decision(i, chief))
    assert info(i)["status"] == "已通过"
    j = route("会签")
    ok(decision(j, finance, "驳回", "预算不足"))
    assert info(j)["status"] == "已驳回"
    assert info(j)["tasks"][2]["status"] == "已取消"


def test_any_vote(route):
    i = route("或签")
    ok(decision(i, office))
    assert info(i)["tasks"][1]["status"] == "已取消"
    ok(decision(i, chief))
    j = route("或签")
    ok(decision(j, office, "驳回", "日期未定"))
    assert info(j)["current_name"] == "陈洁"
    ok(decision(j, finance, "驳回", "手续待补"))
    assert info(j)["status"] == "已驳回"


def test_delegate_and_withdraw(route):
    i = route("会签")
    task = info(i)["tasks"][1]
    path = f"tasks/{task['id']}/delegate"
    for user in (1, 5, 8, 9):
        assert call(finance, path, 3, user_id=user, reason="出差").status_code == 422
    ok(call(finance, path, 3, user_id=6, reason="出差"))
    assert finance.get(f"/api/applications/{i}").status_code == 404
    assert not ok(finance.get("/api/notifications"))["rows"][0]["can_open"]
    assert ok(buyer.get("/api/notifications"))["rows"][0]["can_open"]
    assert "出差" in info(i, buyer)["logs"][-1]["opinion"]
    ok(decision(i, buyer))
    ok(call(staff, f"applications/{i}/withdraw", 5))
    assert all(t["status"] != "待审批" for t in info(i)["tasks"])


def test_remind_once(route):
    from backend.reminders import remind

    i = route("或签")
    with engine.begin() as conn:
        Store(conn).sql(
            """UPDATE task_stage SET due_at=datetime('now','-1 minute')
            WHERE task_id IN (SELECT id FROM approval_task WHERE instance_id=?)""",
            i,
        )
    remind()
    remind()
    assert len([t for t in info(i)["tasks"] if t["reminded_at"]]) == 2
    for client in (office, finance):
        messages = ok(client.get("/api/notifications"))["rows"]
        assert (
            sum(n["application_id"] == i and "超时" in n["content"] for n in messages)
            == 1
        )


def test_mail_error_does_not_lose_notice(monkeypatch):
    from backend import reminders

    monkeypatch.setenv("SMTP_HOST", "localhost")
    data = dict(email="lead@example.test", mail_enabled=True)
    ok(lead.put("/api/me", json=data))
    i = new("差旅", travel())
    ok(submit(i))

    def fail(row):
        raise OSError("邮件服务离线")

    monkeypatch.setattr(reminders, "send_mail", fail)
    reminders.deliver()
    assert ok(lead.get("/api/me"))["mail_status"]["error"] == "OSError"
    assert ok(lead.get("/api/notifications"))["rows"][0]["application_id"] == i
    ok(lead.put("/api/me", json={**data, "mail_enabled": False}))


def test_T16_paging_benchmark():
    with engine.begin() as c:
        db = Store(c)
        p = db.sql("SELECT password_hash FROM user WHERE id=1").scalar_one()
        for i in range(100 - db.sql("SELECT count(*) FROM user").scalar()):
            db.sql(
                "INSERT INTO user(username,name,email,password_hash,department_id,enabled) VALUES(?,?,?,?,1,1)",
                f"user{i}",
                "测试",
                f"u{i}@example.test",
                p,
            )
        count = db.sql("SELECT count(*) FROM application").scalar()
        for i in range(1000 - count):
            db.sql(
                """INSERT INTO application(application_no,applicant_id,department_id,title,kind,status,form,created_at)
            VALUES(?,?,1,'分页测试','差旅','草稿','{}',?)""",
                f"PERF{i}",
                1 if i % 3 == 0 else i % 100 + 1,
                now(),
            )
        assert db.sql("SELECT count(*) FROM user").scalar() == 100
        assert db.sql("SELECT count(*) FROM application").scalar() == 1000
    elapsed = []
    for i in range(100):
        start = time.perf_counter()
        data = ok(staff.get(f"/api/applications?page={i%20+1}&kind=差旅"))
        assert len(data["rows"]) == 10
        elapsed.append(round((time.perf_counter() - start) * 1000, 3))
    print("100 users, 1000 applications, ms", elapsed)
    print(
        "Median, P95, max",
        statistics.median(elapsed),
        sorted(elapsed)[94],
        max(elapsed),
    )
    assert sorted(elapsed)[94] < 2000
