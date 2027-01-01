import {ref,computed,api,csrf,ElMessage,ElNotification,confirmAction,date,yuan,requestId,FileBox,FileLinks,uploading,fileUrl} from './common.js'
import {BusinessForm,BusinessDetail,newBusiness} from './business.js'
import {TemplateEditor,CustomForm,CustomDetail,customDraft} from '/custom.js'
import {AdminPanel} from './admin.js'
import {RouteEditor} from './routes.js'
import {ReceiptReader} from './receipt.js'

const app=Vue.createApp({
  setup(){
    const ready=ref(false),me=ref(null),view=ref('工作台'),busy=ref(false),error=ref('')
    const employee=computed(()=>me.value?.roles.includes('员工'))
    const nav=computed(()=>['工作台',...(employee.value?['发起申请']:[]),'我的申请','我的待办','已办事项','通知中心',
      ...(me.value?.roles.includes('系统管理员')?['系统管理','流程模板','流程编排']:[])])
    const kinds=['采购','差旅','报销','自定义'],statuses=['草稿','审批中','已通过','已驳回','已撤回']
    const register=ref(false),login=ref({username:'',password:''}),profile=ref({}),departments=ref([])
    const list=ref({}),filter=ref({}),stats=ref({}),notices=ref({}),noticePage=ref(1),opinion=ref('')
    const a=ref(null),template=ref(null),files=ref({}),related=ref([]),choices=ref([])
    const counters=computed(()=>[['待我审批',stats.value.pending||0],...statuses.map(s=>[s,stats.value.mine?.find(x=>x.status===s)?.n||0])])
    const currentTask=computed(()=>a.value?.tasks?.find(x=>x.status==='待审批'&&x.approver_id===me.value.id))
    const delegates=computed(()=>me.value.people.filter(person=>person.can_approve&&
      person.id!==a.value.applicant_id&&!a.value.tasks.some(t=>t.stage===currentTask.value?.stage&&t.approver_id===person.id)))
    const transfer=ref(null)
    let previous='我的申请',timer,latest=null
    async function run(fn){
      if(busy.value)return
      error.value='';busy.value=true
      try{await fn()}
      catch(e){
        if(e.message){error.value=e.message;ElMessage.error(e.message)}
      }finally{busy.value=false}
    }
    async function loadList(page=1){
      const scope=({'我的待办':'pending','已办事项':'done'})[view.value]||'mine'
      list.value=await api('/applications?'+new URLSearchParams({...filter.value,page,scope}))
    }
    async function poll(){
      if(!me.value)return
      const n=await api('/notifications?page='+noticePage.value)
      notices.value=n
      const newest=noticePage.value===1?n.rows[0]:(await api('/notifications')).rows[0]
      if(latest!==null&&newest?.id>latest&&!newest.read_at){
        const toast=ElNotification({title:'审批通知',message:newest.content,duration:7000,
          onClick(){toast.close();mark(newest.id,newest.can_open&&newest.application_id)}})
        if(view.value==='工作台')stats.value=await api('/stats')
        if(['我的待办','我的申请','工作台'].includes(view.value))await loadList(list.value.page||1)
        if(view.value==='详情'&&a.value.id===newest.application_id)await show(a.value.id,true)
      }
      latest=newest?.id||0
    }
    async function navigate(name,state=''){
      view.value=name;error.value='';window.scrollTo(0,0)
      filter.value={kind:'',state,start:'',end:'',keyword:''}
      if(name!=='通知中心')noticePage.value=1
      if(name==='工作台')stats.value=await api('/stats')
      if(['工作台','我的申请','我的待办','已办事项'].includes(name))await loadList()
      if(name==='通知中心'){noticePage.value=1;await poll()}
      if(name==='个人信息'){
        me.value=await api('/me')
        profile.value={email:me.value.email,mail_enabled:me.value.mail_enabled}
      }
      if(name==='发起申请'){
        choices.value=[{name:'采购申请',kind:'采购',description:'采购明细与供应商比价'},
          {name:'差旅申请',kind:'差旅',description:'行程安排与费用预算'},
          {name:'费用报销',kind:'报销',description:'关联采购、差旅或独立报销'},
          ...await api('/workflow-templates')]
      }
    }
    async function enter(){
      me.value=await api('/me')
      csrf.value=me.value.csrf
      await navigate('工作台')
      await poll()
      clearInterval(timer)
      timer=setInterval(()=>poll().catch(()=>{}),5000)
      const id=new URLSearchParams(location.search).get('application')
      if(id&&/^\d+$/.test(id)){
        history.replaceState(null,'','/')
        previous='通知中心'
        await show(id)
      }
    }
    async function boot(){
      try{
        departments.value=await api('/departments')
        await enter()
      }catch(e){if(e.message!=='请重新登录')error.value=e.message}
      finally{ready.value=true}
    }
    boot()
    const authenticate=()=>run(async()=>{
      if(register.value){
        await api('/auth/register',login.value)
        ElMessage.success('注册成功，请等待管理员确认部门并启用账号')
        register.value=false;login.value.password=''
      }else{
        await api('/auth/login',{username:login.value.username,password:login.value.password})
        login.value={username:'',password:''}
        await enter()
      }
    })
    const logout=()=>run(async()=>{await api('/auth/logout',{});location.reload()})
    const profileSave=()=>run(async()=>{
      await api('/me',profile.value,'PUT');await navigate('个人信息')
      ElMessage.success('个人信息已保存')
    })
    async function edit(row,def){
      template.value=def||null
      if(row.kind==='自定义'&&!def){
        template.value=(await api('/workflow-templates')).find(x=>x.id===row.form.template_id)
      }
      if(row.kind==='报销')related.value=await api('/related')
      files.value=Object.fromEntries((row.attachments||[]).map(x=>[x.id,x]))
      a.value=row;view.value='编辑';window.scrollTo(0,0)
    }
    const start=item=>run(async()=>{
      previous='发起申请'
      await edit({title:'',kind:item.kind||'自定义',form:item.kind?newBusiness(item.kind):customDraft(item),key:requestId()},item.kind?null:item)
    })
    async function show(id,refresh=false){
      const row=await api('/applications/'+id)
      if(row.status==='草稿')return edit(row)
      a.value=row;view.value='详情'
      if(!refresh){opinion.value='';window.scrollTo(0,0)}
      if(!currentTask.value)transfer.value=null
    }
    const open=id=>run(async()=>{previous=view.value;await show(id)})
    const go=(name,state)=>run(()=>navigate(name,state))
    const back=()=>run(async()=>{
      if(view.value==='编辑')await confirmAction('离开编辑页？未保存的内容将丢失。')
      await navigate(previous)
    })
    const save=submit=>run(async()=>{
      const x=a.value
      const payload={title:x.title,form:x.form}
      const record=x.id?await api('/applications/'+x.id,{...payload,version:x.version},'PUT'):
        await api('/applications',{...payload,kind:x.kind,source_id:x.source_id,request_id:x.key})
      Object.assign(x,record)
      if(submit){
        await api(`/applications/${x.id}/submit`,{version:x.version,request_id:requestId()})
        ElMessage.success('申请已提交');previous='我的申请';await show(x.id)
      }else{ElMessage.success('草稿已保存');await navigate('我的申请')}
    })
    const remove=()=>run(async()=>{
      await confirmAction('确认删除此草稿？')
      await api(`/applications/${a.value.id}?version=${a.value.version}`,null,'DELETE')
      ElMessage.success('草稿已删除');await navigate('我的申请')
    })
    const withdraw=()=>run(async()=>{
      await confirmAction('确认撤回申请？当前待办将失效。')
      await api(`/applications/${a.value.id}/withdraw`,{version:a.value.version,request_id:requestId()})
      await show(a.value.id);ElMessage.success('申请已撤回')
    })
    const decision=action=>run(async()=>{
      if(action==='驳回'&&!opinion.value.trim())throw Error('请填写驳回理由')
      await confirmAction('确认'+action+'此申请？')
      await api(`/tasks/${currentTask.value.id}/decision`,{version:a.value.version,action,opinion:opinion.value,request_id:requestId()})
      await show(a.value.id);ElMessage.success('审批已记录')
    })
    const delegate=()=>run(async()=>{
      const t=currentTask.value
      if(!transfer.value?.user_id||!transfer.value.reason.trim())throw Error('请选择受托人并填写原因')
      await api(`/tasks/${t.id}/delegate`,{...transfer.value,version:a.value.version,request_id:requestId()})
      transfer.value=null
      await navigate('我的待办')
      ElMessage.success('已委托，待办已移交')
    })
    const copy=()=>run(async()=>{
      const {title,form,id,kind}=a.value
      const result=await api('/applications',{title,form,kind,source_id:id,request_id:requestId()})
      await show(result.id);ElMessage.success('新草稿已生成')
    })
    const mark=(id,aid)=>run(async()=>{
      await api(`/notifications/${id}/read`,{});await poll()
      if(aid){previous='通知中心';await show(aid)}
    })
    return {ready,me,view,busy,error,nav,register,login,departments,authenticate,logout,profile,profileSave,employee,
      go,back,open,list,filter,stats,counters,notices,noticePage,poll,mark,kinds,statuses,search:n=>run(()=>loadList(n)),
      opinion,a,template,files,related,choices,currentTask,start,save,remove,withdraw,decision,copy,date,yuan,fileUrl,uploading,
      delegates,delegate,transfer}
  }
})
app.use(ElementPlus)
for(const [name,component] of Object.entries({DocumentChecked:ElementPlusIconsVue.DocumentChecked,FileBox,FileLinks,
    BusinessForm,BusinessDetail,TemplateEditor,CustomForm,CustomDetail,AdminPanel,RouteEditor,ReceiptReader}))app.component(name,component)
app.config.errorHandler=e=>{if(e?.message){ElMessage.error(e.message);console.error(e)}}
app.mount('#app')
