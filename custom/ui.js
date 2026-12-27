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
