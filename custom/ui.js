//前端使用 Vue 3, UI 组件库用了Element Plus, 前后端通信用原生 fetch
// common.js 统一导出框架提供的功能和项目里共用的函数
import {
  ref,           // 实现响应式更新
  onMounted,     // 用于组件挂载后加载模板列表
  api,           // 用 fetch 向后端发送请求，返回处理后的数据
  confirmAction, // 启用或停用模板前弹出确认框
  ElMessage,
} from '/common.js'

// common.js 里的 api() 会在地址前面加上 /api
const templateUrl = '/workflow-templates'

// 新增字段
function newField() {
  return { label: '', key: '', type: '单行', required: true, limit: 100, options: [] }
}

// 新增审批步骤
function newNode() {
  return { name: '', rule: '部门负责人', target: null }
}

// 按模板生成空白申请
export function customDraft(template) {
  const values = {}
  for (const field of template.fields) {
    values[field.key] = field.type === '附件' ? { files: [] } : ''
  }
  return { template_id: template.id, values }
}


export const TemplateEditor = {
  // me 是当前登录用户，departments 是部门列表，都由父组件传入
  props: ['me', 'departments'],
  setup() {
    // ref 定义的变量在这里用 .value 读写，在下面的模板里直接用变量名
    // Vue 文档：https://cn.vuejs.org/guide/essentials/reactivity-fundamentals.html#ref
    const items = ref([])
    // 当前正在编辑的模板副本；为 null 时显示列表
    const edit = ref(null)

    async function load() {
      items.value = await api(templateUrl + '?manage=true')
    }

    function start(template) {
      // 编辑时把字段和审批步骤一起复制，点取消后列表中仍是原来的内容
      if (template) {
        edit.value = JSON.parse(JSON.stringify(template))
        return
      }
      edit.value = {
        name: '',
        description: '',
        department_id: null,
        fields: [newField()],
        nodes: [newNode(), newNode()],
      }
    }
    //给显示的字段排序
    function move(list, from, to) {
      const [item] = list.splice(from, 1)
      list.splice(to, 0, item)
    }

    async function save() {
      try {
        await api(templateUrl, edit.value)
        edit.value = null
        await load()
        ElMessage.success('已保存新版本，启用后可供申请')
      } catch (error) {
        ElMessage.error(error.message)
      }
    }

    async function change(template) {
      const publish = template.status !== '启用'
      const question = publish
        ? '启用本版本并替换正在使用的版本？'
        : '确认停用？历史申请继续按原版本审批。'
      try {
        await confirmAction(question)
        const action = publish ? 'publish' : 'disable'
        await api(`${templateUrl}/${template.id}/${action}`, {}) //通知后端切换模板版本状态
        await load()
        ElMessage.success('状态已更新')
      } catch (error) {
        if (error.message) ElMessage.error(error.message)
      }
    }

    // 进入流程模板页面时加载一次模板列表
    onMounted(load)
    return { items, edit, start, save, change, newField, newNode, move }
  },
  template: `
  <div class="heading">
    <h2>流程模板</h2>
    <el-button v-if="!edit" type="primary" @click="start()">新建模板</el-button>
  </div>
  <template v-if="!edit">
    <div class="choice" v-for="item in items" :key="item.id">
      <span>
        <b>{{ item.name }}　v{{ item.version }} · {{ item.status }}</b>
        <small>{{ item.description }} · {{ departments.find(dept => dept.id === item.department_id)?.name || '全部部门' }}</small>
        <!-- 展示审批路径 -->
        <small>{{ item.nodes.map(node => node.name).join(' → ') }}</small>
      </span>
      <el-button @click="start(item)">编辑</el-button>
      <el-button @click="change(item)">{{ item.status === '启用' ? '停用' : '启用' }}</el-button>
    </div>
  </template>
  <form v-else @submit.prevent="save">
    <div class="grid">
      <label>模板名称<input required v-model="edit.name"></label>
      <label>适用部门
        <select v-model="edit.department_id">
          <option :value="null">全部部门</option>
          <option v-for="dept in departments" :value="dept.id">{{ dept.name }}</option>
        </select>
      </label>
    </div>
    <label>说明<input required v-model="edit.description"></label>
    <h3>表单字段</h3>
    <fieldset v-for="(field, index) in edit.fields">
      <legend>字段 {{ index + 1 }}</legend>
      <div class="grid three">
        <label>名称<input required v-model="field.label"></label>
        <label>字段标识<input required v-model="field.key" pattern="[A-Za-z][A-Za-z0-9_]{0,31}" placeholder="如 reason"></label>
        <label>类型
          <select v-model="field.type">
            <option v-for="type in ['单行', '多行', '金额', '日期', '单选', '附件']">{{ type }}</option>
          </select>
        </label>
        <label v-if="['单行', '多行'].includes(field.type)">字数上限
          <input required type="number" min="1" max="2000" v-model.number="field.limit">
        </label>
        <label v-if="field.type === '单选'">选项（逗号分隔）
          <input required :value="field.options.join('，')"
                 @change="field.options = $event.target.value.split(/[,，]/).map(option => option.trim())">
        </label>
      </div>
      <div class="inline">
        <label><input type="checkbox" v-model="field.required"> 必填</label>
        <el-button v-if="index" @click="move(edit.fields, index, index - 1)">上移</el-button>
        <el-button @click="edit.fields.splice(index, 1)">移除字段</el-button>
      </div>
    </fieldset>
    <el-button @click="edit.fields.push(newField())">添加字段</el-button>
    <h3>顺序审批节点</h3>
    <fieldset v-for="(node, index) in edit.nodes">
      <legend>第 {{ index + 1 }} 步</legend>
      <div class="grid three">
        <label>节点名称<input required v-model="node.name"></label>
        <label>审批人规则
          <select v-model="node.rule"><option>部门负责人</option><option>指定用户</option></select>
        </label>
        <label v-if="node.rule === '指定用户'">选择用户
          <select v-model="node.target" required>
            <option v-for="person in me.people" :value="person.id">{{ person.name }}</option>
          </select>
        </label>
      </div>
      <div class="inline">
        <el-button v-if="index" @click="move(edit.nodes, index, index - 1)">上移</el-button>
        <el-button v-if="index < edit.nodes.length - 1" @click="move(edit.nodes, index, index + 1)">下移</el-button>
        <el-button @click="edit.nodes.splice(index, 1)">移除节点</el-button>
      </div>
    </fieldset>
    <el-button @click="edit.nodes.push(newNode())">添加节点</el-button>
    <div class="actions">
      <el-button type="primary" native-type="submit">保存新版本</el-button>
      <el-button @click="edit = null">取消</el-button>
    </div>
  </form>`
}
// 员工发起申请时使用的表单
export const CustomForm = {
  // definition 存模板配置，form.values 按字段标识保存员工填写的内容
  // 例如字段标识是 purpose，填写的用章事由就保存在 form.values.purpose
  props: ['form', 'definition', 'files'],
  template: `
  <template v-if="definition">
    <p>{{ definition.description }} · v{{ definition.version }}</p>
    <div v-for="field in definition.fields" :key="field.key">
      <file-box v-if="field.type === '附件'" :label="field.label + (field.required ? ' *' : '')"
                :item="form.values[field.key]" :files="files"/>
      <label v-else>{{ field.label }}{{ field.required ? ' *' : '' }}
        <textarea v-if="field.type === '多行'" v-model="form.values[field.key]"
                  :required="field.required" :maxlength="field.limit"></textarea>
        <select v-else-if="field.type === '单选'" v-model="form.values[field.key]" :required="field.required">
          <option value="">请选择</option>
          <option v-for="option in field.options">{{ option }}</option>
        </select>
        <input v-else v-model="form.values[field.key]" :type="field.type === '日期' ? 'date' : 'text'"
               :inputmode="field.type === '金额' ? 'decimal' : 'text'" :required="field.required" :maxlength="field.limit">
      </label>
    </div>
    <p>审批路径：{{ definition.nodes.map(node => node.name).join(' → ') }}</p>
  </template>
  <p v-else class="warn">原模板已停用，请从发起申请中选择启用版本。</p>`
}

// 查看旧申请时，显示提交当天用的模板
export const CustomDetail = {
  props: ['a'], // 当前申请单由 index.html 中的父组件传入
  template: `
  <h3>{{ a.snapshot.template.name }} · v{{ a.snapshot.template.version }}</h3>
  <p v-for="field in a.snapshot.template.fields" :key="field.key">
    <strong>{{ field.label }}：</strong>
    <file-links v-if="field.type === '附件'" :ids="a.form.values[field.key]?.files" :a="a"/>
    <span v-else>{{ a.form.values[field.key] || '—' }}</span>
  </p>`
}
