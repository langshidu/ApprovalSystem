# 企业审批系统

员工可以提交采购、差旅、报销和自定义申请。管理员可以设置部门、审批人和表单。审批人可查看待办，处理后系统会通知申请人。

本分支是提交日期模拟实验。56 次提交按 [source-by-module](https://github.com/langshidu/ApprovalSystem/commits/source-by-module/) 中的源码顺序重放，每一步都使用对应版本的项目文件。代码来自 AI 辅助参考版本 `f4218e9`，包括自定义审批流程。

`langshidu` 是本次重放使用的 Git 署名。2026 年 12 月 17 日至 30 日的作者时间和提交时间均为模拟值，不代表实际开发日期。原提交编号、原时间和模拟时间见 [samples.csv](samples.csv)。

## 本机运行

在项目目录使用 Python 3.13 和 Node.js 20，依次执行：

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

## Docker 部署

在 Linux x86-64 下使用 Python 3.13，先执行 `npm ci` 和 `python vendor.py`，再运行：

```sh
python -m pip download -r requirements.txt -d wheels --only-binary=:all:
docker compose up -d --build --wait
```
