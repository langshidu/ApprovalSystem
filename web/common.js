export const {ref,computed,reactive,onMounted,onUnmounted,watch}=Vue
export const {ElMessage,ElMessageBox,ElNotification}=ElementPlus
export const csrf=ref('')
export const uploading=ref(0)
export const requestId=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join('')
export const date=s=>s?new Date(s).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'—'
export const yuan=n=>'¥ '+(n/100).toFixed(2)
export const fen=s=>{
  if(!/^\d{1,9}(\.\d{1,2})?$/.test(s))return 0
  const [a,b='']=String(s).split('.')
  return Number(a)*100+Number(b.padEnd(2,'0'))
}
export const fileUrl=(id,action='preview')=>`/api/attachments/${id}/${action}`
export async function api(path,body,method=body?'POST':'GET'){
  const file=body instanceof FormData
  const response=await fetch('/api'+path,{method,headers:{'X-CSRF':csrf.value,...(file?{}:{'Content-Type':'application/json'})},
    body:file?body:body?JSON.stringify(body):undefined})
  const data=await response.json().catch(()=>({}))
  if(!response.ok){
    if(response.status===401&&csrf.value)location.reload()
    throw Error(typeof data.detail==='string'?data.detail:'请求失败，请检查输入后重试')
  }
  return data
}
export const confirmAction=async text=>ElMessageBox.confirm(text,'确认操作',{confirmButtonText:'确定',cancelButtonText:'取消'})
export const FileBox={
  props:['item','files','label'],
  setup(p){
    async function upload(event){
      const control=event.target
      const list=[...control.files]
      control.value=''
      uploading.value++
      try{
        for(const file of list){
          if(file.size>10485760)throw Error('单文件上限 10 MB')
          const body=new FormData()
          body.append('file',file)
          const entry=await api('/attachments',body)
          p.files[entry.id]=entry
          p.item.files.push(entry.id)
        }
      }catch(e){ElMessage.error(e.message)}
      finally{uploading.value--}
    }
    async function remove(id){
      try{
        await confirmAction('从当前表单移除此附件？')
        await api('/attachments/'+id,null,'DELETE')
        p.item.files.splice(p.item.files.indexOf(id),1)
      }catch(e){if(e.message)ElMessage.error(e.message)}
    }
    return {upload,remove,fileUrl}
  },
  template:`<div class="file"><label>{{label||'补充附件'}} <small>JPEG、PNG、PDF，单个限 10 MB</small>
  <input type="file" multiple accept="image/jpeg,image/png,application/pdf" @change="upload"></label>
  <div v-for="id in item.files"><a :href="fileUrl(id)" target="_blank">{{files[id]?.original_name||id}}</a>
  <button type="button" @click="remove(id)">移除</button></div></div>`
}
export const FileLinks={
  props:['ids','a'],setup:()=>({fileUrl}),
  template:`<span v-for="id in ids">　<a target="_blank" :href="fileUrl(id)">{{a.attachments.find(x=>x.id===id)?.original_name}}</a></span>`
}
