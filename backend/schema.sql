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
