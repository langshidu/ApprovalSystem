-- 同一个模板可以有多个版本。
CREATE TABLE IF NOT EXISTS workflow_template(
 id INTEGER PRIMARY KEY, template_key TEXT, version INTEGER, name TEXT NOT NULL, description TEXT,
 department_id INTEGER REFERENCES department, status TEXT CHECK(status IN ('草稿','启用','停用')),
 UNIQUE(template_key,version));
-- 每个模板同时只能启用一个版本。
CREATE UNIQUE INDEX IF NOT EXISTS current_definition ON workflow_template(template_key) WHERE status='启用';
-- 按 seq 的顺序显示表单字段。
CREATE TABLE IF NOT EXISTS workflow_field(
 template_id INTEGER REFERENCES workflow_template, seq INTEGER, field_key TEXT, config TEXT,
 PRIMARY KEY(template_id,seq), UNIQUE(template_id,field_key));
-- 每行对应一步审批。
CREATE TABLE IF NOT EXISTS workflow_node(
 template_id INTEGER REFERENCES workflow_template, seq INTEGER, name TEXT, rule TEXT, target INTEGER REFERENCES user,
 PRIMARY KEY(template_id,seq));
