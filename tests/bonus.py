"""Start a temporary site and an isolated SMTP inbox for the bonus walkthrough."""

import os
import sys
import tempfile
import time
from email import message_from_bytes, policy
from html import escape
from pathlib import Path
from threading import Thread

import uvicorn
from aiosmtpd.controller import Controller
from playwright.sync_api import expect, sync_playwright

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
out = root / ".work/bonus"
out.mkdir(parents=True, exist_ok=True)
url = "http://127.0.0.1:18748"
messages = []
record = "--record" in sys.argv


class Inbox:
    async def handle_DATA(self, server, session, envelope):
        messages.append(message_from_bytes(envelope.content, policy=policy.default))
        return "250 OK"


def pause(ms=850):
    screen.wait_for_timeout(ms if record else 130)


def title(label):
    print(label, flush=True)
    screen.locator("footer").evaluate("(el,s)=>el.textContent=s", label)
    pause()


def click(name, where=None):
    loc = (where or page).get_by_role("button", name=name, exact=True).first
    loc.scroll_into_view_if_needed()
    if record:
        loc.evaluate("el=>el.style.outline='3px solid #dc781c'")
        pause(410)
        loc.evaluate("el=>el.style.outline=''")
    loc.click()
    pause()


def fill(label, value):
    field = page.get_by_label(label).first
    field.fill(value)
    pause(550)


def login(name):
    if page.locator("header button").count():
        click("退出")
    fill("用户名", name)
    fill("密码", "Study2026!")
    click("登录")
    page.locator(".totals").wait_for()


def pending(name):
    login(name)
    click("我的待办")
    click("杭州项目回访")
    page.locator(".steps").wait_for()
    pause(1800)


def accept():
    click("同意")
    click("确定", page.locator(".el-message-box"))
    page.locator(".actions").wait_for(state="hidden")
    page.evaluate("scrollTo(0,0)")
    pause(1800)


def shot(name):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    screen.screenshot(path=out / (name + ".png"))
    pause(1800)


def walk():
    title("09    管理员设置会签、或签和 1 分钟超时催办")
    login("admin")
    click("流程编排")
    fill("每步超时", "1")
    click("添加加签节点")
    for name in ("陈洁", "林青"):
        page.get_by_label(name).check()
        pause()
    click("添加审批节点")
    fill("节点名称", "项目复核")
    page.get_by_label("审批方式").select_option(label="或签")
    for name in ("徐宁", "邵文"):
        page.get_by_label(name).check()
        pause()
    click("下移")
    expect(page.locator(".route-step").first).to_contain_text("会签")
    click("保存流程")
    expect(page.locator(".el-message")).to_contain_text("已保存")
    page.evaluate("scrollTo(0,0)")
    shot("diagram")
    title("10    赵琳开启邮件提醒，退出审批系统")
    login("lead")
    page.locator("header button").first.click()
    page.get_by_label("接收审批邮件").check()
    click("保存")
    expect(page.locator(".el-message")).to_contain_text("已保存")
    click("退出")
    title("11    李明提交差旅申请，部门负责人收到待办")
    login("staff")
    click("发起申请")
    click("填写申请", page.locator(".choice").filter(has_text="差旅申请"))
    for name, value in [
        ("申请标题", "杭州项目回访"),
        ("出差目的", "现场验收"),
        ("出发地", "上海"),
        ("目的地", "杭州"),
        ("开始日期", "2027-01-06"),
        ("结束日期", "2027-01-07"),
        ("交通方式", "高铁"),
        ("交通预算", "300"),
    ]:
        fill(name, value)
    click("提交申请")
    page.locator(".steps").wait_for()
    shot("submitted")
    title("12    上传票据，识别票号、日期和金额，核对后填入")
    click("发起申请")
    click("填写申请", page.locator(".choice").filter(has_text="费用报销"))
    fill("申请标题", "项目交通费")
    fill("报销说明", "往返交通")
    fill("独立报销说明", "市内交通")
    fill("用途说明", "现场验收")
    fill("票据号码", "待确认")
    page.locator("fieldset input[type=file]").first.set_input_files(
        root / "examples/receipt-0.png"
    )
    click("识别票据")
    dialog = page.locator(".el-dialog")
    expect(page.get_by_label("识别票号")).to_have_value("TEST-1225-0", timeout=45000)
    expect(page.get_by_label("识别日期")).to_have_value("2026-12-25")
    expect(page.get_by_label("识别票面金额")).to_have_value("150.50")
    shot("ocr")
    click("取消", dialog)
    expect(page.get_by_label("票据号码")).to_have_value("待确认")
    click("识别票据")
    dialog.wait_for(timeout=45000)
    click("确认填入", dialog)
    expect(page.get_by_label("申报金额")).to_have_value("150.50")
    click("提交申请")
    page.locator(".steps").wait_for()
    shot("expense")
    title("13    赵琳仍处于退出状态，查看本地 SMTP 收件箱")
    click("退出")
    until = time.monotonic() + 90
    screen.locator("iframe").evaluate("el=>el.hidden=true")
    screen.locator("iframe").evaluate("el=>el.style.display='none'")
    while True:
        assert time.monotonic() < until, "催办邮件未收到"
        rows = [m for m in messages if "杭州项目回访" in m.get_content()]
        html = "<h2>本地测试邮箱 · lead@example.test</h2>"
        for m in reversed(rows):
            html += (
                "<hr><h3>"
                + escape(str(m["Subject"]))
                + "</h3><pre>"
                + escape(m.get_content())
                + "</pre>"
            )
        screen.locator("article").evaluate(
            "(el,s)=>{el.style.display='block';el.innerHTML=s}", html
        )
        if any("超时" in m.get_content() for m in rows):
            break
        screen.wait_for_timeout(1000)
    assert len(rows) == 2 and all(str(m["To"]) == "lead@example.test" for m in rows)
    title("13    部门审核超时，邮件提醒送达")
    screen.screenshot(path=out / "mail.png")
    pause(2600)
    screen.locator("article").evaluate("el=>el.style.display='none'")
    screen.locator("iframe").evaluate("el=>el.style.display='block'")
    title("14    赵琳查看催办，将本次审批委托给周远")
    pending("lead")
    expect(page.locator(".steps")).to_contain_text("已催办")
    click("委托")
    page.get_by_label("受托人").select_option(value="6")
    fill("委托原因", "外出参会，委托周远核对材料")
    shot("transfer")
    click("确认委托")
    expect(page.get_by_role("heading", name="我的待办")).to_be_visible()
    title("14    周远接收委托并完成部门审核")
    pending("buyer")
    accept()
    title("15    陈洁同意，会签仍需林青处理")
    pending("finance")
    accept()
    expect(page.locator(".steps")).to_contain_text("林青 · 待审批")
    shot("joint")
    title("15    林青同意，会签完成")
    pending("office")
    accept()
    title("16    徐宁同意，或签完成，邵文的待办自动取消")
    pending("marketlead")
    accept()
    expect(page.locator(".steps")).to_contain_text("邵文 · 已取消")
    shot("any")
    title("17    企业负责人完成审批，查看各节点的操作记录")
    pending("chief")
    accept()
    expect(page.locator(".meta").first).to_contain_text("已通过")
    page.evaluate("scrollTo(0,document.body.scrollHeight)")
    shot("logs")


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
    os.environ.update(
        DATA_DIR=data,
        SMTP_HOST="127.0.0.1",
        SMTP_MODE="plain",
        SMTP_PORT="18749",
        SMTP_USER="",
        SMTP_FROM="approval@example.test",
        PUBLIC_URL=url,
        DEMO_PASSWORD="Study2026!",
        HTTPS="0",
    )
    smtp = Controller(Inbox(), hostname="127.0.0.1", port=18749)
    smtp.start()
    server = uvicorn.Server(
        uvicorn.Config("main:app", host="127.0.0.1", port=18748, log_level="warning")
    )
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(150):
            if server.started:
                break
            time.sleep(0.2)
        assert server.started
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome")
            size = dict(width=1280, height=920)
            ctx = browser.new_context(
                viewport=size,
                locale="zh-CN",
                **(
                    dict(record_video_dir=out, record_video_size=size) if record else {}
                ),
            )
            screen = ctx.new_page()
            screen.set_default_timeout(9000)
            screen.on("pageerror", lambda e: print(e))
            screen.route(
                "**/walkthrough",
                lambda route: route.fulfill(
                    content_type="text/html; charset=utf-8",
                    body="""
                <!doctype html><style>
                body{margin:0;font-family:'Microsoft YaHei',sans-serif;color:#172e43}
                iframe,article{display:block;width:1280px;height:850px;border:0;box-sizing:border-box}
                article{display:none;padding:60px 140px}pre{font:20px/1.6 'Microsoft YaHei'}
                footer{color:white;background:#172e43;font-size:24px;line-height:70px;padding-left:30px}
                </style><iframe name="site" src="/"></iframe><article></article><footer></footer>""",
                ),
            )
            screen.goto(url + "/walkthrough")
            page = screen.frame(name="site")
            try:
                walk()
                print("BONUS PASS")
            except Exception:
                screen.screenshot(path=out / "failure.png")
                raise
            finally:
                ctx.close()
                if record:
                    print(screen.video.path())
                browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        smtp.stop()
