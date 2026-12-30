// AI-assisted reference: template editor and generated forms for section 6.
import {ref,onMounted,api,confirmAction,ElMessage} from '/common.js'
const field=()=>({label:'',key:'',type:'单行',required:true,limit:100,options:[]})
const node=()=>({name:'',rule:'部门负责人',target:null})
export function customDraft(t){
  // 附件用列表，其他字段先留空。
  return {template_id:t.id,values:Object.fromEntries(t.fields.map(x=>[x.key,x.type==='附件'?{files:[]}:'']))}
}
export const TemplateEditor={
  props:['me','departments'],
  setup(){
    const items=ref([]),edit=ref(null),root='/workflow-templates'
    async function load(){items.value=await api(root+'?manage=true')}
    function start(t){
      // 先改副本，点取消时原模板保持不变。
      edit.value=t?JSON.parse(JSON.stringify(t)):{name:'',description:'',department_id:null,fields:[field()],nodes:[node(),node()]}
    }
    function move(arr,i,j){arr.splice(j,0,arr.splice(i,1)[0])}
    async function save(){
      try{
        await api(root,edit.value)
        edit.value=null;await load();ElMessage.success('已保存新版本，启用后可供申请')
      }catch(e){ElMessage.error(e.message)}
    }
    async function change(t){
      try{
        const enable=t.status!=='启用'
        await confirmAction(enable?'启用本版本并替换正在使用的版本？':'确认停用？历史申请继续按原版本审批。')
        await api(root+'/'+t.id+'/'+(enable?'publish':'disable'),{})
        await load();ElMessage.success('状态已更新')
      }catch(e){if(e.message)ElMessage.error(e.message)}
    }
    onMounted(load)
    return {items,edit,start,save,change,field,node,move}
  },
  template:`<div class="heading"><h2>流程模板</h2><el-button v-if="!edit" type="primary" @click="start()">新建模板</el-button></div>
  <template v-if="!edit">
    <div class="choice" v-for="t in items">
      <span><b>{{t.name}}　v{{t.version}} · {{t.status}}</b><small>{{t.description}} · {{departments.find(x=>x.id===t.department_id)?.name||'全部部门'}}</small>
      <small>{{t.nodes.map(x=>x.name).join(' → ')}}</small></span>
      <el-button @click="start(t)">编辑</el-button>
      <el-button @click="change(t)">{{t.status==='启用'?'停用':'启用'}}</el-button>
    </div>
  </template>
  <form v-else @submit.prevent="save">
    <div class="grid"><label>模板名称<input required v-model="edit.name"></label>
    <label>适用部门<select v-model="edit.department_id"><option :value="null">全部部门</option><option v-for="d in departments" :value="d.id">{{d.name}}</option></select></label></div>
    <label>说明<input required v-model="edit.description"></label>
    <h3>表单字段</h3>
    <fieldset v-for="(x,i) in edit.fields">
      <legend>字段 {{i+1}}</legend>
      <div class="grid three"><label>名称<input required v-model="x.label"></label>
        <label>字段标识<input required v-model="x.key" pattern="[A-Za-z][A-Za-z0-9_]{0,31}" placeholder="如 reason"></label>
        <label>类型<select v-model="x.type"><option v-for="k in ['单行','多行','金额','日期','单选','附件']">{{k}}</option></select></label>
        <label v-if="['单行','多行'].includes(x.type)">字数上限<input required type="number" min="1" max="2000" v-model.number="x.limit"></label>
        <label v-if="x.type==='单选'">选项（逗号分隔）<input required :value="x.options.join('，')" @change="x.options=$event.target.value.split(/[,，]/).map(s=>s.trim())"></label>
      </div>
      <div class="inline"><label><input type="checkbox" v-model="x.required"> 必填</label>
        <el-button v-if="i" @click="move(edit.fields,i,i-1)">上移</el-button>
        <el-button @click="edit.fields.splice(i,1)">移除字段</el-button></div>
    </fieldset>
    <el-button @click="edit.fields.push(field())">添加字段</el-button>
    <h3>顺序审批节点</h3>
    <fieldset v-for="(x,i) in edit.nodes">
      <legend>第 {{i+1}} 步</legend>
      <div class="grid three">
        <label>节点名称<input required v-model="x.name"></label>
        <label>审批人规则<select v-model="x.rule"><option>部门负责人</option><option>指定用户</option></select></label>
        <label v-if="x.rule==='指定用户'">选择用户<select v-model="x.target" required><option v-for="u in me.people" :value="u.id">{{u.name}}</option></select></label>
      </div>
      <div class="inline"><el-button v-if="i" @click="move(edit.nodes,i,i-1)">上移</el-button>
        <el-button v-if="i<edit.nodes.length-1" @click="move(edit.nodes,i,i+1)">下移</el-button>
        <el-button @click="edit.nodes.splice(i,1)">移除节点</el-button></div>
    </fieldset>
    <el-button @click="edit.nodes.push(node())">添加节点</el-button>
    <div class="actions"><el-button type="primary" native-type="submit">保存新版本</el-button><el-button @click="edit=null">取消</el-button></div>
  </form>`
}
// 按字段类型显示输入框、选项或上传按钮。
export const CustomForm={
  props:['form','definition','files'],
  template:`<template v-if="definition"><p>{{definition.description}} · v{{definition.version}}</p>
    <div v-for="x in definition.fields">
      <file-box v-if="x.type==='附件'" :label="x.label+(x.required?' *':'')" :item="form.values[x.key]" :files="files"/>
      <label v-else>{{x.label}}{{x.required?' *':''}}
        <textarea v-if="x.type==='多行'" :required="x.required" :maxlength="x.limit" v-model="form.values[x.key]"></textarea>
        <select v-else-if="x.type==='单选'" :required="x.required" v-model="form.values[x.key]"><option value="">请选择</option><option v-for="o in x.options">{{o}}</option></select>
        <input v-else :type="x.type==='日期'?'date':'text'" :inputmode="x.type==='金额'?'decimal':'text'" :required="x.required" :maxlength="x.limit" v-model="form.values[x.key]">
      </label>
    </div><p>审批路径：{{definition.nodes.map(x=>x.name).join(' → ')}}</p></template>
    <p v-else class="warn">原模板已停用，请从发起申请中选择启用版本。</p>`
}
// 查看旧申请时，显示提交当天用的模板。
export const CustomDetail={
  props:['a'],
  template:`<h3>{{a.snapshot.template.name}} · v{{a.snapshot.template.version}}</h3>
  <p v-for="x in a.snapshot.template.fields"><strong>{{x.label}}：</strong>
    <file-links v-if="x.type==='附件'" :ids="a.form.values[x.key]?.files" :a="a"/>
    <span v-else>{{a.form.values[x.key]||'—'}}</span></p>`
}
