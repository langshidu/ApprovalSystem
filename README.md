# 企业审批系统

员工可以提交采购、差旅、报销和自定义申请。管理员可以设置部门、审批人和表单。审批人可查看待办，处理后系统会通知申请人。

本分支按模块整理自已有的 AI 辅助参考版本 `f4218e9`。提交时间记录的是本次整理过程，原始开发历史保留在本地原仓库。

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
