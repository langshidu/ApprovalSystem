-- 同一个模板可以有多个版本。
CREATE TABLE IF NOT EXISTS workflow_template(
 id INTEGER PRIMARY KEY, template_key TEXT, version INTEGER, name TEXT NOT NULL, description TEXT,
 department_id INTEGER REFERENCES department, status TEXT CHECK(status IN ('草稿','启用','停用')),
 UNIQUE(template_key,version));
-- 每个模板同时只能启用一个版本。
CREATE UNIQUE INDEX IF NOT EXISTS current_definition ON workflow_template(template_key) WHERE status='启用';
