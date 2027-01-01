import {ref,computed,api,onMounted,ElMessage,confirmAction} from './common.js'

export const RouteEditor={
  props:['me','kinds','departments'],
  components:{PlusIcon:ElementPlusIconsVue.Plus,UpIcon:ElementPlusIconsVue.Top,
    DownIcon:ElementPlusIconsVue.Bottom,DeleteIcon:ElementPlusIconsVue.Delete},
  setup(p){
    const policies=ref(null),kind=ref('差旅'),selected=ref(0),drag=ref(null),busy=ref(false)
    const rule=computed(()=>policies.value?.[kind.value])
    const stages=computed(()=>rule.value.stages)
    const step=computed(()=>stages.value[selected.value])
    const people=p.me.people.filter(u=>u.can_approve)
    const names=ids=>ids.map(id=>people.find(u=>u.id===id)?.name||'已停用').join(' / ')
    const end=computed(()=>({'差旅':'企业负责人','采购':'采购复核 · 按金额追加负责人',
      '报销':'财务审核 · 按金额追加负责人','自定义':'模板后续节点'})[kind.value])
    onMounted(async()=>{policies.value=await api('/admin/routes')})
    function add(index){
      stages.value.splice(index,0,{mode:'会签',name:'联合审核',users:[]})
      selected.value=index
    }
    function move(from,to){
      if(from===null||to<0||to>=stages.value.length)return
      stages.value.splice(to,0,stages.value.splice(from,1)[0])
      selected.value=to
    }
    async function remove(){
      await confirmAction('移除“'+step.value.name+'”？')
      stages.value.splice(selected.value,1)
      selected.value=Math.max(0,selected.value-1)
    }
    async function save(){
      if(busy.value)return
      try{
        busy.value=true
        const key=kind.value
        policies.value[key]=await api('/admin/routes/'+key,rule.value,'PUT')
        ElMessage.success('已保存，新提交的申请按此流程处理')
      }catch(e){ElMessage.error(e.message)}finally{busy.value=false}
    }
    return {kind,rule,stages,step,end,selected,people,names,drag,busy,add,move,remove,save}
  },
  template:`<section v-if="rule">
    <div class="heading"><h2>流程编排</h2><el-button type="primary" :loading="busy" @click="save">保存流程</el-button></div>
    <div class="grid">
      <label>申请类型<select v-model="kind" @change="selected=0"><option v-for="k in kinds">{{k}}</option></select></label>
      <label>每步超时催办（分钟）<input type="number" min="1" max="43200" v-model.number="rule.minutes"></label>
    </div>
    <div class="designer">
      <div class="diagram">
        <div class="terminal">提交申请</div>
        <div class="fixed-step">{{kind==='自定义'?'模板首个节点':'部门审核'}}</div>
        <button class="add-step" title="添加审批节点" aria-label="添加审批节点" @click="add(0)"><el-icon><plus-icon/></el-icon></button>
        <template v-for="(s,i) in stages">
          <button class="route-step" :class="{chosen:i===selected}" draggable="true" @click="selected=i"
            @dragstart="drag=i" @dragover.prevent @drop.prevent="move(drag,i)" @dragend="drag=null">
            <strong>{{s.name||'未命名节点'}}</strong> · {{s.mode}}
            <small>{{names(s.users)||'待选择审批人'}}</small>
          </button>
          <button class="add-step" title="添加审批节点" aria-label="添加审批节点" @click="add(i+1)"><el-icon><plus-icon/></el-icon></button>
        </template>
        <div class="fixed-step">{{end}}</div><div class="terminal">完成</div>
      </div>
      <section v-if="step">
        <div class="heading"><b>加签节点 {{selected+1}}</b><div class="inline">
          <el-button title="上移" aria-label="上移" :disabled="!selected" @click="move(selected,selected-1)"><el-icon><up-icon/></el-icon></el-button>
          <el-button title="下移" aria-label="下移" :disabled="selected===stages.length-1" @click="move(selected,selected+1)"><el-icon><down-icon/></el-icon></el-button>
          <el-button title="移除节点" aria-label="移除节点" @click="remove"><el-icon><delete-icon/></el-icon></el-button>
        </div></div>
        <label>节点名称<input v-model="step.name" maxlength="36"></label>
        <label>审批方式<select v-model="step.mode" @change="step.users=[]"><option>单人</option><option>会签</option><option>或签</option></select></label>
        <small>{{step.mode==='单人'?'由一人审批':step.mode==='会签'?'全部同意后通过':'任一人同意即通过'}}</small>
        <h3>审批人</h3>
        <div class="grid"><label v-for="u in people" :key="u.id">
          <input type="checkbox" v-model="step.users" :value="u.id" :disabled="step.mode==='单人'&&step.users.length===1&&!step.users.includes(u.id)">
          {{u.name}} <small>{{departments.find(d=>d.id===u.department_id)?.name}}</small></label></div>
      </section>
      <div v-else><h3>标准流程</h3><el-button @click="add(0)">添加加签节点</el-button></div>
    </div>
  </section>`
}
