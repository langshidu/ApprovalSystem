PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS department(
 id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, manager_id INTEGER REFERENCES user, enabled INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS user(
 id INTEGER PRIMARY KEY, username TEXT COLLATE NOCASE NOT NULL UNIQUE, email TEXT COLLATE NOCASE NOT NULL UNIQUE,
 name TEXT NOT NULL, password_hash TEXT NOT NULL, department_id INTEGER NOT NULL REFERENCES department,
 supervisor_id INTEGER REFERENCES user, enabled INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS role(code TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS user_role(
 user_id INTEGER REFERENCES user, code TEXT REFERENCES role, PRIMARY KEY(user_id,code));
CREATE TABLE IF NOT EXISTS auth_session(
 token_hash TEXT PRIMARY KEY, user_id INTEGER REFERENCES user, csrf TEXT, expires_at INTEGER);
CREATE TABLE IF NOT EXISTS setting(id INTEGER PRIMARY KEY, config TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS application(
 id INTEGER PRIMARY KEY AUTOINCREMENT, application_no TEXT UNIQUE, applicant_id INTEGER NOT NULL REFERENCES user,
 department_id INTEGER REFERENCES department, title TEXT NOT NULL, kind TEXT NOT NULL,
 status TEXT CHECK(status IN ('草稿','审批中','已通过','已驳回','已撤回')),
 form TEXT NOT NULL, snapshot TEXT, source_id INTEGER REFERENCES application, version INTEGER NOT NULL DEFAULT 1,
 total INTEGER CHECK(total>=0), created_at TEXT, submitted_at TEXT);
CREATE INDEX IF NOT EXISTS by_owner ON application(applicant_id,created_at);
CREATE INDEX IF NOT EXISTS by_state ON application(status,kind,submitted_at);
CREATE TABLE IF NOT EXISTS approval_instance(
 id INTEGER PRIMARY KEY, application_id INTEGER UNIQUE REFERENCES application, definition TEXT, started_at TEXT,ended_at TEXT);
CREATE TABLE IF NOT EXISTS approval_task(
 id INTEGER PRIMARY KEY, instance_id INTEGER REFERENCES approval_instance, seq INTEGER, name TEXT, approver_id INTEGER REFERENCES user,
 approver_name TEXT, status TEXT CHECK(status IN ('等待','待审批','已同意','已驳回','已取消')),
 opinion TEXT, handled_at TEXT, UNIQUE(instance_id,seq));
CREATE INDEX IF NOT EXISTS inbox ON approval_task(approver_id,status);
CREATE TABLE IF NOT EXISTS attachment(
 id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER REFERENCES user, original_name TEXT, mime TEXT, size INTEGER,
 sha256 TEXT, content BLOB NOT NULL, created_at TEXT);
CREATE TABLE IF NOT EXISTS application_file(
 application_id INTEGER REFERENCES application ON DELETE CASCADE, attachment_id INTEGER REFERENCES attachment,
 PRIMARY KEY(application_id,attachment_id));
CREATE TABLE IF NOT EXISTS purchase_item(
 id INTEGER PRIMARY KEY, application_id INTEGER REFERENCES application, name TEXT, spec TEXT, quantity INTEGER CHECK(quantity>0),
 unit TEXT, estimated_unit_fen INTEGER, selected_quote_id INTEGER REFERENCES purchase_quote, single_source_reason TEXT);
CREATE TABLE IF NOT EXISTS purchase_quote(
 id INTEGER PRIMARY KEY, item_id INTEGER REFERENCES purchase_item, supplier TEXT, unit_price_fen INTEGER,
 url TEXT, quoted_at TEXT, evidence_attachment_id INTEGER REFERENCES attachment);
CREATE TABLE IF NOT EXISTS travel_request(
 application_id INTEGER PRIMARY KEY REFERENCES application, origin TEXT, destination TEXT, start_date TEXT, end_date TEXT,
 days INTEGER CHECK(days>=1), budget_fen INTEGER, companions TEXT);
CREATE TABLE IF NOT EXISTS reimbursement(
 application_id INTEGER PRIMARY KEY REFERENCES application, related_application_id INTEGER REFERENCES application,
 total_fen INTEGER, over_budget_reason TEXT);
CREATE TABLE IF NOT EXISTS reimbursement_item(
 id INTEGER PRIMARY KEY, application_id INTEGER REFERENCES reimbursement, category TEXT, expense_date TEXT,
 amount_fen INTEGER CHECK(amount_fen>0), invoice_no TEXT, invoice_amount_fen INTEGER, invoice_active INTEGER, no_invoice_reason TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS used_invoice ON reimbursement_item(invoice_no) WHERE invoice_active=1 AND invoice_no<>'';
CREATE TABLE IF NOT EXISTS receipt(
 item_id INTEGER REFERENCES reimbursement_item, attachment_id INTEGER REFERENCES attachment,
 sha256 TEXT NOT NULL, active INTEGER, PRIMARY KEY(item_id,attachment_id));
CREATE UNIQUE INDEX IF NOT EXISTS used_receipt ON receipt(sha256) WHERE active=1;
CREATE TABLE IF NOT EXISTS notification(
 id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES user, application_id INTEGER REFERENCES application, content TEXT,
 version INTEGER, read_at TEXT, created_at TEXT, UNIQUE(user_id,application_id,version,content));
CREATE TABLE IF NOT EXISTS audit_log(
 id INTEGER PRIMARY KEY, application_id INTEGER, version INTEGER, node TEXT, actor_id INTEGER REFERENCES user, action TEXT,
 opinion TEXT, result TEXT, ip TEXT, request_id TEXT, created_at TEXT);
CREATE INDEX IF NOT EXISTS history ON audit_log(application_id,id);
CREATE TABLE IF NOT EXISTS operation_request(
 user_id INTEGER REFERENCES user, request_id TEXT, payload_hash TEXT, result TEXT, PRIMARY KEY(user_id,request_id));
CREATE TABLE IF NOT EXISTS route_policy(
 kind TEXT PRIMARY KEY, minutes INTEGER NOT NULL, stages TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS task_stage(
 task_id INTEGER PRIMARY KEY REFERENCES approval_task, stage INTEGER NOT NULL, mode TEXT NOT NULL,
 minutes INTEGER NOT NULL, due_at TEXT, reminded_at TEXT);
INSERT OR IGNORE INTO task_stage(task_id,stage,mode,minutes,due_at)
 SELECT id,seq,'单人',1440,CASE WHEN status='待审批' THEN datetime('now','+1 day') END FROM approval_task;
CREATE INDEX IF NOT EXISTS due_tasks ON task_stage(due_at) WHERE reminded_at IS NULL;
CREATE TABLE IF NOT EXISTS mail_opt_in(user_id INTEGER PRIMARY KEY REFERENCES user);
CREATE TABLE IF NOT EXISTS mail_queue(
 notice_id INTEGER PRIMARY KEY REFERENCES notification, recipient TEXT NOT NULL, attempts INTEGER DEFAULT 0,
 retry_at TEXT DEFAULT CURRENT_TIMESTAMP, sent_at TEXT, error TEXT);
