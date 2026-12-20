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
