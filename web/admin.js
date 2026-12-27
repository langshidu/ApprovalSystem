import {ref,api,onMounted,date,confirmAction,ElMessage} from './common.js'
export const AdminPanel={
  props:['me'],
  setup(){
    const data=ref(null),tab=ref('人员授权'),edit=ref(null),section=ref(''),saving=ref(false)
    async function load(){data.value=await api('/admin')}
    function show(kind,row){
      section.value=kind;edit.value=JSON.parse(JSON.stringify(row))
    }
    function names(role,dep){
      return data.value.users.filter(u=>u.enabled&&(!role||u.roles.includes(role))&&(!dep||u.department_id===dep))
    }
    async function save(){
      if(saving.value)return
      try{
        await confirmAction('保存本次管理变更？')
        saving.value=true
        await api('/admin/'+(edit.value?section.value:'config'),edit.value||data.value.config)
        edit.value=null;await load();ElMessage.success('已保存')
      }catch(e){if(e.message)ElMessage.error(e.message)}
      finally{saving.value=false}
    }
    onMounted(load)
    return {tab,data,edit,section,show,names,save,date,saving}
  },
  template:`<h2>系统管理</h2>
  <el-tabs v-model="tab" v-if="data">
    <el-tab-pane name="人员授权" label="人员授权">
      <table><thead><tr><th>账号</th><th>姓名</th><th>部门</th><th>角色</th><th>状态</th><th>操作</th></tr></thead>
      <tbody><tr v-for="u in data.users"><td>{{u.username}}<small>{{u.email}}</small></td>
      <td>{{u.name}}</td><td>{{u.department}}</td><td>{{u.roles.join(' / ')}}</td><td>{{u.enabled?'已启用':'待确认或已停用'}}</td>
      <td><button v-if="u.id!==me.id" class="link" @click="show('user',u)">编辑权限</button></td></tr></tbody></table>
    </el-tab-pane>
    <el-tab-pane name="部门" label="部门">
      <el-button @click="show('department',{name:'',enabled:1})">新建部门</el-button>
      <div class="choice" v-for="d in data.departments"><b>{{d.name}}</b>
      <span>{{d.enabled?'已启用':'停用'}}　负责人：{{data.users.find(u=>u.id===d.manager_id)?.name||'未指定'}}</span>
      <el-button @click="show('department',d)">编辑</el-button></div>
    </el-tab-pane>
    <el-tab-pane name="规则" label="审批规则">
      <div class="grid">
        <label>采购及报销加签门槛（元，含）<input v-model="data.config.threshold" inputmode="decimal"></label>
        <label>每项采购最低报价家数<input v-model.number="data.config.quotes" type="number" min="2" max="5"></label>
        <label v-for="(role,k) in {buyer:'采购审批人',finance:'财务审批人',chief:'企业负责人'}">{{role}}
        <select v-model="data.config[k]"><option v-for="u in names(role)" :value="u.id">{{u.name}}</option></select></label>
      </div>
      <h3>允许无票的费用类型</h3>
      <div class="inline"><label v-for="c in ['交通','住宿','餐饮','办公','其他']"><input type="checkbox" v-model="data.config.exceptions" :value="c"> {{c}}</label></div>
      <el-button type="primary" @click="save">保存规则</el-button>
    </el-tab-pane>
    <el-tab-pane name="日志" label="管理日志">
      <div v-for="l in data.logs" class="log"><small>{{date(l.created_at)}}</small><b>{{l.name}} · {{l.action}}</b>{{l.opinion}}</div>
    </el-tab-pane>
  </el-tabs>
  <el-dialog :model-value="!!edit" :title="section==='user'?'人员授权':'部门信息'" @close="edit=null" v-if="data">
    <template v-if="edit">
      <template v-if="section==='user'">
        <p>{{edit.name}}　{{edit.username}}　{{edit.email}}</p>
        <label>确认部门<select v-model="edit.department_id"><option v-for="d in data.departments.filter(d=>d.enabled)" :value="d.id">{{d.name}}</option></select></label>
        <label>直属上级<select v-model="edit.supervisor_id"><option :value="null">无</option><option v-for="u in names().filter(u=>u.id!==edit.id)" :value="u.id">{{u.name}}</option></select></label>
        <div class="inline"><label v-for="r in data.roles"><input type="checkbox" v-model="edit.roles" :value="r"> {{r}}</label></div>
      </template>
      <template v-else>
        <label>部门名称<input v-model="edit.name"></label>
        <label v-if="edit.id">部门负责人<select v-model="edit.manager_id"><option :value="null">暂未指定</option><option v-for="u in names('部门负责人',edit.id)" :value="u.id">{{u.name}}</option></select></label>
      </template>
      <label><input type="checkbox" v-model="edit.enabled" :true-value="1" :false-value="0"> 启用</label>
      <el-button type="primary" @click="save" :loading="saving">保存</el-button>
    </template>
  </el-dialog>`
}
