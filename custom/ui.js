// AI-assisted reference: template editor and generated forms for section 6.
import {ref,onMounted,api,confirmAction,ElMessage} from '/common.js'
const field=()=>({label:'',key:'',type:'单行',required:true,limit:100,options:[]})
const node=()=>({name:'',rule:'部门负责人',target:null})
export function customDraft(t){
  // 附件用列表，其他字段先留空。
  return {template_id:t.id,values:Object.fromEntries(t.fields.map(x=>[x.key,x.type==='附件'?{files:[]}:'']))}
}
