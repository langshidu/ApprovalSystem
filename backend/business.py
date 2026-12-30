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
