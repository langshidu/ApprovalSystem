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
