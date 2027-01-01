"""Browser walkthrough. Use a local demo instance with initialized example accounts."""

from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import os
import sys
import time
import json

root = Path(__file__).resolve().parents[1]
os.chdir(root)
record = "--record" in sys.argv
folder = root / (".work/video" if record else ".work/trial")
folder.mkdir(exist_ok=True, parents=True)
base = os.getenv("TEST_URL", "http://127.0.0.1:18730")
password = os.getenv("DEMO_PASSWORD", "Study2026!")
report = root / "docs/screens"
report.mkdir(exist_ok=True, parents=True)
trace = []
errors = []
tick = time.monotonic()


def wait(n=800):
    page.wait_for_timeout(n if record else 100)


def step(label):
    print(label, flush=True)
    trace.append([round(time.monotonic() - tick, 2), label])


def shot(name):
    wait(350)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), name
    page.screenshot(
        path=report / (name + ".png"),
        full_page=True,
        style=".actions{position:static!important}.el-message{display:none!important}",
    )
    wait(950)


def click(label, container=None):
    (container or page).get_by_role("button", name=label, exact=True).first.click()


def fill(label, value, container=None):
    (container or page).get_by_label(label, exact=False).first.fill(value)


def login(name):
    if page.locator("header button").count():
        click("退出")
        page.locator(".auth").wait_for()
    fill("用户名", name)
    fill("密码", password)
    click("登录")
    page.locator(".totals").wait_for()
    wait(550)


def create(name, title):
    click("发起申请")
    click("填写申请", page.locator(".choice").filter(has_text=name).first)
    fill("申请标题", title)


def upload(container, filename):
    container.locator("input[type=file]").first.set_input_files(
        root / "examples" / filename
    )
    container.get_by_text(filename, exact=True).first.wait_for()
    wait(350)


def submit():
    click("提交申请")
    page.locator(".steps").wait_for()
    wait()


def approve(user, title, reject=False):
    login(user)
    click("我的待办")
    click(title)
    page.locator(".steps").wait_for()
    wait(1100)
    fill("审批意见", "请补充交通明细" if reject else "材料齐全，同意")
    click("驳回" if reject else "同意")
    wait(550)
    click("确定", page.locator(".el-message-box"))
    page.locator(".actions").wait_for(state="hidden")
    wait(1100)


def walkthrough():
    global page
    step("01  员工登录，提交采购比价单")
    login("staff")
    shot("home")
    title = "测试工位设备采购"
    create("采购申请", title)
    fill("采购原因", "为新测试工位补充键盘和显示器")
    fill("期望到货日期", "2027-01-15")
    fill("预算上限", "4000")
    for i, (item, spec, qty, price) in enumerate(
        [("显示器", "27 英寸", 2, 1200), ("键盘", "USB", 2, 150)]
    ):
        if i:
            click("增加采购明细")
        area = page.locator("fieldset").nth(i)
        for label, value in [
            ("物品或服务", item),
            ("规格", spec),
            ("数量", str(qty)),
            ("预计单价", str(price)),
        ]:
            fill(label, value, area)
        for j in range(2):
            q = area.locator(".sub").nth(j)
            fill("供应商名称", ["甲供应商", "乙供应商"][j], q)
            fill("报价日期", "2026-12-23", q)
            fill("报价单价", str(price + 50 * j), q)
            upload(q, f"quote-{i}-{j}.png")
        fill("选择理由", "同规格报价低，满足交期", area)
    click("保存草稿")
    click(title, page.locator("tr").filter(has_text="草稿").first)
    page.locator("fieldset").first.wait_for()
    wait(950)
    submit()
    shot("purchase")
    step("02  部门负责人和采购审批人依次审核")
    approve("lead", title)
    approve("buyer", title)
    expect(page.locator(".meta").first).to_contain_text("已通过")
    shot("purchase-approved")
    step("03  差旅申请，按自然日计算行程")
    login("staff")
    title = "上海项目交流"
    create("差旅申请", title)
    for label, value in [
        ("出差目的", "参加项目交流会"),
        ("出发地", "杭州"),
        ("目的地", "上海"),
        ("开始日期", "2026-12-25"),
        ("结束日期", "2026-12-26"),
        ("交通方式", "高铁"),
        ("交通预算", "300"),
        ("住宿预算", "400"),
        ("其他预算", "100"),
    ]:
        fill(label, value)
    shot("travel")
    submit()
    approve("lead", title)
    approve("chief", title)
    step("04  关联获批差旅，逐行填写报销和票据")
    login("staff")
    title = "上海交流费用报销"
    create("费用报销", title)
    fill("报销说明", "项目会议往返交通及住宿")
    page.get_by_label("关联已通过申请").select_option(index=1)
    for i, (cat, amount, memo) in enumerate(
        [
            ("交通", "150.50", "往返车费"),
            ("住宿", "360", "住宿一晚"),
            ("其他", "15", "寄存行李"),
        ]
    ):
        if i:
            click("增加费用明细")
        area = page.locator("fieldset").nth(i)
        area.get_by_label("费用类型").select_option(label=cat)
        fill("发生日期", "2026-12-25", area)
        fill("申报金额", amount, area)
        fill("用途说明", memo, area)
        if i == 2:
            area.get_by_label("无票支出").check()
            fill("无票原因", "储物柜仅提供支付记录", area)
        else:
            fill("票据号码", "TEST-1225-" + str(i), area)
            fill("票面金额", amount, area)
            upload(area, f"receipt-{i}.png")
    submit()
    shot("expense")
    step("04b  另一张报销单使用相同票据，系统拦截")
    create("费用报销", "交通票据重复测试")
    for label, value in [
        ("报销说明", "交通费"),
        ("独立报销说明", "同一份车票重复上传"),
        ("发生日期", "2026-12-25"),
        ("申报金额", "150.50"),
        ("用途说明", "往返车费"),
        ("票面金额", "150.50"),
    ]:
        fill(label, value)
    upload(page.locator("fieldset").first, "receipt-0.png")
    click("提交申请")
    expect(page.locator("main p[role=alert]")).to_contain_text("票据文件重复")
    page.evaluate("window.scrollTo(0,0)")
    shot("duplicate")
    click("删除草稿")
    click("确定", page.locator(".el-message-box"))
    page.locator("table.listing").wait_for()
    step("05  财务填写驳回理由，申请人查看通知")
    approve("lead", title)
    approve("finance", title, True)
    shot("rejected")
    login("staff")
    page.locator("nav button").filter(has_text="通知中心").click()
    page.locator(".notice").first.wait_for()
    shot("notices")
    page.locator(".notice button").first.click()
    click("复制为新草稿")
    page.locator("fieldset").first.wait_for()
    click("保存草稿")
    wait()
    step("06  管理员新建并启用两级审批模板")
    login("admin")
    click("系统管理")
    page.locator("table").first.wait_for()
    shot("admin")
    click("流程模板")
    click("新建模板")
    fill("模板名称", "设备借用")
    fill("说明", "研发测试设备短期借用")
    fill("名称", "设备编号", page.locator("fieldset").first)
    fill("字段标识", "asset")
    click("添加字段")
    area = page.locator("fieldset").nth(1)
    fill("名称", "归还日期", area)
    fill("字段标识", "until", area)
    area.get_by_label("类型").select_option(label="日期")
    fill("节点名称", "部门审核", page.locator("fieldset").nth(2))
    area = page.locator("fieldset").nth(3)
    fill("节点名称", "行政登记", area)
    area.get_by_label("审批人规则").select_option(label="指定用户")
    area.get_by_label("选择用户").select_option(label="林青")
    shot("template")
    click("保存新版本")
    click("启用", page.locator(".choice").filter(has_text="设备借用").first)
    click("确定", page.locator(".el-message-box"))
    expect(page.locator(".choice").filter(has_text="设备借用").first).to_contain_text(
        "停用"
    )
    wait()
    step("07  手机尺寸填写动态表单，验证跨部门审批")
    login("staff")
    page.set_viewport_size({"width": 390, "height": 844})
    title = "借用测试平板"
    create("设备借用", title)
    fill("设备编号", "PAD-026")
    fill("归还日期", "2027-01-03")
    shot("mobile")
    submit()
    shot("mobile-detail")
    step("07b  主管在另一会话审批，手机页面自动收到通知")
    click("工作台")
    mobile = page
    other = browser.new_context(viewport={"width": 375, "height": 812}, locale="zh-CN")
    page = other.new_page()
    page.set_default_timeout(6500)
    page.goto(base)
    approve("lead", title)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    other.close()
    page = mobile
    toast = page.locator(".el-notification")
    expect(toast).to_contain_text(title, timeout=9000)
    shot("mobile-notice")
    toast.locator(".el-notification__content").click()
    expect(page.locator(".steps")).to_contain_text("林青 · 待审批")
    wait(1200)
    page.set_viewport_size(size)
    approve("office", title)
    expect(page.locator(".meta").first).to_contain_text("已通过")
    shot("custom-approved")
    step("08  员工查看结果，部门负责人查看统计")
    login("staff")
    shot("summary")
    login("lead")
    expect(page.locator(".bar").filter(has_text="采购").first).to_contain_text(
        "2700.00"
    )
    expect(page.locator(".bar").filter(has_text="已驳回").first).to_contain_text(
        "¥ 0.00"
    )
    shot("team")
    wait(1600)


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="chrome", headless=True)
    size = dict(width=390, height=844) if "--mobile" in sys.argv else dict(width=1280, height=850)
    ctx = browser.new_context(
        viewport=size,
        locale="zh-CN",
        **(dict(record_video_dir=folder, record_video_size=size) if record else {}),
    )
    tick = time.monotonic()
    page = ctx.new_page()
    page.set_default_timeout(5500)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "console",
        lambda m: print(m.text[:150])
        if m.type == "error" and "401" not in m.text
        else None,
    )
    page.on(
        "response",
        lambda r: print(r.status, r.url)
        if r.status >= 400 and r.status != 401
        else None,
    )
    page.goto(base)
    try:
        walkthrough()
        assert not errors, errors
        print("BROWSER PASS")
    except Exception:
        print(errors, page.locator("body").inner_text()[:800])
        page.screenshot(path=folder / "failure.png", full_page=True)
        raise
    finally:
        ctx.close()
        if record:
            (folder / "trace.json").write_text(
                json.dumps(
                    {"path": str(page.video.path()), "steps": trace}, ensure_ascii=False
                ),
                encoding="utf8",
            )
        browser.close()
