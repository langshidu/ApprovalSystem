# 企业审批系统

员工可以提交采购、差旅、报销和自定义申请。管理员可以设置部门、审批人和表单。审批人可查看待办，处理后系统会通知申请人。

前 56 次提交是提交日期模拟实验，按 [source-by-module](https://github.com/langshidu/ApprovalSystem/commits/source-by-module/) 中的源码顺序重放。代码来自 AI 辅助参考版本 `f4218e9`，包括自定义审批流程。本次增强功能也有 AI 辅助，保留原 `custom` 三个文件。

`langshidu` 是本分支使用的 Git 署名。前 56 次提交的模拟日期为 2026 年 12 月 17 日至 30 日，对照记录见 [samples.csv](samples.csv)。后续 8 次增强功能提交沿用模拟时间，排在 2026 年 12 月 31 日和 2027 年 1 月 1 日。作者时间和提交时间均不代表实际开发日期。

## 从提交包启动

在 `Approval` 目录运行：

```sh
docker load -i offline/bs-approval.tar
docker compose up -d --no-build --wait
```

访问 http://127.0.0.1:18730/ 。端口已占用时，在 PowerShell 设置 `$env:APP_PORT="18750"` 后再启动。容器数据保存在 `approval_data` 卷。

## 本机运行

在源码目录使用 Python 3.13 和 Node.js 20，依次执行。提交包已有 `web/vendor`，可跳过 npm 和 vendor.py 两步。

```sh
python -m pip install -r requirements.txt
npm ci
python vendor.py
python -m uvicorn main:app --host 127.0.0.1 --port 18730
```

打开 <http://127.0.0.1:18730/>。本机演示账号为 `staff`（员工）、`lead`（部门负责人）和 `admin`（管理员）。首次启动前可通过 `DEMO_PASSWORD` 设置演示密码，默认值为 `Study2026!`，仅供本地测试。

## 接口测试

```sh
python -m pip install pytest httpx
python -m pytest -q tests/test_flow.py
```

## 手机运行

Android 10 及以上安装 `android/approval.apk`，使用更新过的系统 WebView。首次打开时填写服务器地址。手机和电脑连同一局域网，在电脑上运行以下 PowerShell 命令，将示例地址替换为电脑的局域网 IPv4 地址：

```powershell
$env:APP_BIND="192.168.1.10"
$env:APP_PORT="18750"
$env:PUBLIC_URL="http://192.168.1.10:18750"
docker compose up -d --no-build --wait
```

手机填写 `http://192.168.1.10:18750`。右上角“服务器”可重新设置。手机选择附件时可拍照或选择图片、PDF，拍摄的照片保存在相册。模拟器可通过 `http://10.0.2.2:18730` 访问电脑本机端口。局域网 HTTP 仅用于测试，使用演示账号，在可信网络按需允许该端口。

重新打包 APK：安装 JDK 17 及以上版本、Android SDK Platform 35 和 Build Tools 35.0.0，设置 `ANDROID_HOME` 后运行 `python android/build.py`。本地生成调试签名文件，新签名安装前需卸载旧版。

## 审批与票据

1. `admin` 进入“流程编排”，选择申请类型。点击加号插入节点，拖动或用上下箭头调整顺序。新节点在原流程第一步后执行。选择审批人时避开申请人。保存后只影响新提交的申请。
2. 差旅示例：添加会签“联合审核”（陈洁、林青），再添加或签“项目复核”（徐宁、邵文）。会签全部同意才通过，一人驳回即结束；或签一人同意即通过，全部驳回才结束。
3. 每步超时默认 1440 分钟，可调至 1 分钟。超过期限后系统自动提醒一次。当前审批人点“委托”，选择受托人并填写原因，受托人接手后重新计时。详情保留委托和审批记录。
4. 报销上传 `examples/receipt-0.png`，点击“识别票据”，核对或修改号码、日期和金额，再点击“确认填入”。浏览器本地使用 Tesseract.js 识别，PDF 用 PDF.js 读取第一页。同票号或相同文件跨单使用时提交会被拦截。

## 邮件提醒

在 `compose.yaml` 同级的 `.env` 中设置邮件服务。以下为示例，实际值使用自己的邮件服务配置，授权码只在本机填写：

```dotenv
SMTP_HOST=smtp.example.org
SMTP_MODE=ssl
SMTP_PORT=465
SMTP_USER=sender@example.org
SMTP_PASSWORD=replace-locally
SMTP_FROM=sender@example.org
PUBLIC_URL=https://approval.example.org
```

支持 `ssl` 和 `starttls`，本地测试收件箱使用 `plain` 且留空账号密码。修改后执行 `docker compose up -d --no-build --wait`。个人信息里填收件邮箱，勾选“接收审批邮件”并保存。发信由服务器处理，关闭页面也可收取。失败后间隔 1 分钟重试，最多发 3 次；站内通知始终保留。点邮件中的链接后，使用收件账号登录。

## 演示复测

电脑安装 Chrome，在 Python 环境执行 `python -m pip install playwright aiosmtpd` 和 `python -m playwright install ffmpeg`。运行 `python tests/bonus.py --record`，脚本在本机 18748、18749 端口临时启动网站和测试收件箱，使用独立数据库。演示流程包括图形编排、邮件、超时、委托、会签、或签及票据识别。演示视频和检查截图写入 `.work/bonus`。

原业务演示在空数据库上运行 `python tests/demo.py --mobile`，默认网站端口 18730，也可用 `TEST_URL` 指定其他本地测试实例。

## Docker 部署

在 Linux x86-64 下使用 Python 3.13，先执行 `npm ci` 和 `python vendor.py`，再运行：

```sh
python -m pip download -r requirements.txt -d wheels --only-binary=:all:
docker compose up -d --build --wait
```
