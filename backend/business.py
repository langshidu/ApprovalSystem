import re
from datetime import date
from urllib.parse import urlsplit
from backend.store import check, text, dump

KINDS = ["采购", "差旅", "报销", "自定义"]


def money(value, positive=False):
    # 把元转成整数分再计算。
    s = str(value)
    check(re.fullmatch(r"[0-9]{1,9}(\.[0-9]{1,2})?", s), "金额须为非负数，最多两位小数")
    a, _, b = s.partition(".")
    n = int(a) * 100 + int(b.ljust(2, "0"))
    check(not positive or n > 0, "金额必须大于零")
    return n


def day(value):
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        check(False, "请填写有效日期")


def files_of(form):
    found = []

    def visit(x):
        if isinstance(x, dict):
            for key, val in x.items():
                if key == "files":
                    check(
                        isinstance(val, list) and all(type(i) is int for i in val),
                        "附件格式错误",
                    )
                    found.extend(val)
                else:
                    visit(val)
        elif isinstance(x, list):
            for v in x:
                visit(v)

    visit(form)
    check(
        len(found) <= 20 and len(set(found)) == len(found),
        "每单最多 20 个文件，附件不能重复引用",
    )
    return found


def purchase(db, aid, f, cfg):
    day(f.get("arrival"))
    limit = money(f.get("budget"))
    total = estimate = 0
    check(1 <= len(f["items"]) <= 50, "请添加采购明细，最多 50 行")
    for item in f["items"]:
        name = text(item["name"], "品名")
        spec = text(item["spec"], "规格")
        unit = text(item["unit"], "单位", 20)
        qty = item["qty"]
        check(type(qty) is int and 1 <= qty <= 100000, "数量须为 1 至 100000 的整数")
        price = money(item["price"], True)
        estimate += qty * price
        quotes = item["quotes"]
        single = text(item.get("single", ""), "单一来源说明", 500, False)
        check(
            len(quotes) <= 10
            and (len(quotes) >= cfg["quotes"] or (len(quotes) == 1 and single)),
            f"每项至少 {cfg['quotes']} 家报价；仅一家时请填写单一来源说明",
        )
        iid = db.sql(
            """INSERT INTO purchase_item(application_id,name,spec,quantity,unit,estimated_unit_fen,single_source_reason)
            VALUES(?,?,?,?,?,?,?)""",
            aid,
            name,
            spec,
            qty,
            unit,
            price,
            single,
        ).lastrowid
        prices = []
        vendors = set()
        for i, q in enumerate(quotes):
            supplier = text(q["vendor"], "供应商", 100)
            check(supplier.casefold() not in vendors, "供应商重复")
            vendors.add(supplier.casefold())
            day(q["date"])
            amount = money(q["price"], True)
            prices.append(amount)
            check(q.get("files"), "请提供报价凭证")
            url = text(q.get("url", ""), "购买链接", 1000, False)
            if q.get("online") or url:
                addr = urlsplit(url)
                check(
                    addr.scheme in ("https", "http") and addr.hostname,
                    "线上报价须填写商品链接",
                )
                check(
                    any(
                        db.sql("SELECT mime FROM attachment WHERE id=?", i)
                        .scalar()
                        .startswith("image/")
                        for i in q["files"]
                    ),
                    "线上报价须提供截图",
                )
            qid = db.sql(
                "INSERT INTO purchase_quote VALUES(NULL,?,?,?,?,?,?)",
                iid,
                supplier,
                amount,
                url,
                q["date"],
                q["files"][0],
            ).lastrowid
            if i == item["selected"]:
                db.sql(
                    "UPDATE purchase_item SET selected_quote_id=? WHERE id=?", qid, iid
                )
        choice = item["selected"]
        check(type(choice) is int and 0 <= choice < len(prices), "请选择供应商")
        text(
            item.get("reason"),
            "非最低价选择理由" if prices[choice] > min(prices) else "选择理由",
            500,
        )
        total += qty * prices[choice]
    check(total <= limit and estimate <= limit, "采购金额超过预算上限")
    return total, dict(estimated=estimate, budget=limit)


def travel(db, aid, f):
    start, end = day(f["start"]), day(f["end"])
    days = (end - start).days + 1
    check(days >= 1, "结束日期早于开始日期")
    for k, label in [
        ("origin", "出发地"),
        ("destination", "目的地"),
        ("transport", "交通方式"),
    ]:
        text(f[k], label)
    companions = []
    for uid in f.get("companions", []):
        u = db.person(uid)
        check(u and u["enabled"] and u["dept_enabled"], "同行人已停用")
        companions.append(u["name"])
    amount = sum(money(f[k]) for k in ["fare", "hotel", "other"])
    db.sql(
        "INSERT INTO travel_request VALUES(?,?,?,?,?,?,?,?)",
        aid,
        f["origin"],
        f["destination"],
        f["start"],
        f["end"],
        days,
        amount,
        dump(companions),
    )
    return amount, dict(days=days, companions=companions)


def expense(db, aid, f, cfg):
    related = f.get("related") or None
    info = {}
    if related:
        origin = db.one(
            """SELECT id,title,application_no,kind,total,form FROM application WHERE id=? AND applicant_id=?
                    AND status='已通过' AND kind IN ('采购','差旅')""",
            related,
            db.uid,
        )
        check(origin, "请选择本人已通过的采购或差旅")
        import json

        original = json.loads(origin.pop("form"))
        origin.update(
            {
                k: original[k]
                for k in ["origin", "destination", "start", "end", "purpose"]
                if k in original
            }
        )
        info["related"] = origin
        info["used"] = db.sql(
            """SELECT coalesce(sum(total_fen),0) FROM reimbursement r JOIN application a ON a.id=r.application_id
                   WHERE related_application_id=? AND a.status IN ('审批中','已通过')""",
            related,
        ).scalar()
    else:
        text(f.get("independent"), "独立报销说明", 500)
    items = f["items"]
    check(1 <= len(items) <= 50, "请至少添加一项费用，最多 50 行")
    total = sum(money(item["amount"], True) for item in items)
    if related and info["used"] + total > info["related"]["total"]:
        text(f.get("over"), "超预算原因", 500)
        info["over"] = True
    db.sql(
        "INSERT INTO reimbursement VALUES(?,?,?,?)",
        aid,
        related,
        total,
        f.get("over", ""),
    )
    for item in items:
        cat = item["category"]
        check(cat in ["交通", "住宿", "餐饮", "办公", "其他"], "费用类型错误")
        day(item["date"])
        text(item["memo"], "费用用途", 500)
        amount = money(item["amount"], True)
        reason = number = ""
        face = None
        if item.get("exception"):
            check(
                cat in cfg["exceptions"] and not item.get("files"),
                "当前类别不允许无票，或已上传票据",
            )
            reason = text(item.get("reason"), "无票原因", 500)
        else:
            check(item.get("files"), "每条费用须上传票据或明确选择无票")
            number = re.sub(
                r"[\s-]+", "", text(item.get("number", ""), "票号", 64, False)
            ).upper()
            face = money(item["face"], True)
            check(amount <= face, "申报金额超过票面金额")
            if number:
                check(
                    not db.one(
                        "SELECT id FROM reimbursement_item WHERE invoice_no=? AND invoice_active",
                        number,
                    ),
                    "票号已在本单或其他有效报销单使用",
                    409,
                )
        rid = db.sql(
            "INSERT INTO reimbursement_item VALUES(NULL,?,?,?,?,?,?,1,?)",
            aid,
            cat,
            item["date"],
            amount,
            number,
            face,
            reason,
        ).lastrowid
        for fid in item.get("files", []):
            sha = db.sql("SELECT sha256 FROM attachment WHERE id=?", fid).scalar_one()
            check(
                not db.one(
                    "SELECT item_id FROM receipt WHERE active AND sha256=?", sha
                ),
                "票据文件重复，已在本单或其他有效报销单使用",
                409,
            )
            db.sql("INSERT INTO receipt VALUES(?,?,?,1)", rid, fid, sha)
    return total, info


def resolve(db, uid, role=None):
    u = db.person(uid)
    check(
        u and u["enabled"] and u["dept_enabled"] and (not role or role in u["roles"]),
        "审批人缺失、停用或角色不匹配",
    )
    if uid == db.uid:
        # 轮到申请人自己审批时，改由符合条件的上级处理。
        u = db.person(u["supervisor_id"])
        check(
            u
            and u["enabled"]
            and u["dept_enabled"]
            and u["id"] != db.uid
            and ("企业负责人" in u["roles"] or "部门负责人" in u["roles"]),
            "本人不能自审，请配置有效上级",
        )
    check(set(u["roles"]) - {"系统管理员"}, "请另行授予业务权限")
    return u["id"], u["name"]


def validate(db, a):
    from custom.workflow import validate_custom

    kind, aid, f = a["kind"], a["id"], a["form"]
    text(a["title"], "申请标题", 80)
    cfg = db.config()
    if kind == "自定义":
        return validate_custom(db, f)
    text(f.get("purpose"), "事由", 1000)
    if kind == "采购":
        total, info = purchase(db, aid, f, cfg)
    elif kind == "差旅":
        total, info = travel(db, aid, f)
    else:
        total, info = expense(db, aid, f, cfg)
    path = [("部门审核", *resolve(db, db.me["manager_id"], "部门负责人"))]
    if kind == "采购":
        path.append(("采购复核", *resolve(db, cfg["buyer"], "采购审批人")))
    if kind == "报销":
        path.append(("财务审核", *resolve(db, cfg["finance"], "财务审批人")))
    if kind == "差旅" or total >= money(cfg["threshold"]):
        path.append(("负责人审批", *resolve(db, cfg["chief"], "企业负责人")))
    return total, {**info, "rules": cfg}, path
