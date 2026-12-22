CREATE TABLE IF NOT EXISTS workflow_template(
    id INTEGER PRIMARY KEY,
    template_key TEXT,
    version INTEGER,
    name TEXT NOT NULL,
    description TEXT, 
    department_id INTEGER REFERENCES department, -- 所属部门，可为空
    status TEXT CHECK(status IN ('草稿','启用','停用')), 
    UNIQUE(template_key,version) -- 同一模板标识下版本号唯一
);

-- 每个 template_key 最多只能有一个启用版本，草稿和停用版本不受限制
CREATE UNIQUE INDEX IF NOT EXISTS current_definition
    ON workflow_template(template_key)
    WHERE status='启用';

CREATE TABLE IF NOT EXISTS workflow_field(
    template_id INTEGER REFERENCES workflow_template, 
    seq INTEGER,
    field_key TEXT,
    config TEXT,
    PRIMARY KEY(template_id,seq),
    UNIQUE(template_id,field_key)
);

CREATE TABLE IF NOT EXISTS workflow_node(
    template_id INTEGER REFERENCES workflow_template, 
    seq INTEGER, -- 审批节点执行顺序
    name TEXT, 
    rule TEXT,
    target INTEGER REFERENCES user,
    PRIMARY KEY(template_id,seq) -- 同一模板内节点顺序唯一
);
