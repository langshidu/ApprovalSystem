import {ref,ElMessage,fileUrl} from './common.js'

const assets='/vendor/ocr'

function fields(text){
  const compact=text.replace(/[ \t]/g,'').replace(/：/g,':')
  const number=compact.match(/(?:发票号码|票据号码|发票号|票号|号码|NO\.?)[:#]?([A-Z0-9-]{4,64})/i)
    ||compact.match(/^(?!\d{4}-\d\d-\d\d$)([A-Z]{1,10}-?\d[\d-]{3,}\w*|\d{8,24})$/im)
  const date=compact.match(/(20\d\d)[年./-](\d{1,2})[月./-](\d{1,2})/)
  const amounts=compact.match(/\d[\d,]*[.]\d{2}(?!\d)/g)
  const total=compact.match(/(?:价税合计|小写|合计|总额|实付|金额)[:￥¥（）()]*([\d,]+\.\d{2})/)
  const amount=(total?.[1]||amounts?.at(-1)||'').replaceAll(',','')
  return {number:number?.[1]||'',date:date?date.slice(1).map(x=>x.padStart(2,'0')).join('-'):'',amount,text}
}

async function firstPage(blob){
  const pdf=await import('/vendor/ocr/pdf.min.mjs')
  pdf.GlobalWorkerOptions.workerSrc=assets+'/pdf.worker.min.mjs'
  const doc=await pdf.getDocument({data:await blob.arrayBuffer(),isEvalSupported:false}).promise
  try{
    const page=await doc.getPage(1)
    const raw=page.getViewport({scale:1})
    const viewport=page.getViewport({scale:1900/Math.max(raw.width,raw.height)})
    const canvas=document.createElement('canvas')
    canvas.width=viewport.width;canvas.height=viewport.height
    await page.render({canvasContext:canvas.getContext('2d'),viewport}).promise
    return canvas
  }finally{await doc.destroy()}
}

export async function recognize(file){
  const response=await fetch(fileUrl(file.id))
  if(!response.ok)throw Error('票据读取失败')
  const blob=await response.blob()
  let image
  if(file.mime==='application/pdf')image=await firstPage(blob)
  else{
    const source=await createImageBitmap(blob)
    const ratio=Math.min(1,2100/Math.max(source.width,source.height))
    image=document.createElement('canvas')
    image.width=source.width*ratio;image.height=source.height*ratio
    const ctx=image.getContext('2d')
    ctx.fillStyle='white';ctx.fillRect(0,0,image.width,image.height)
    ctx.drawImage(source,0,0,image.width,image.height);source.close()
  }
  const {default:Tesseract}=await import('/vendor/ocr/tesseract.esm.min.js')
  const worker=await Tesseract.createWorker(['eng','chi_sim'],1,{
    workerPath:assets+'/worker.min.js',corePath:assets,langPath:assets,workerBlobURL:false
  })
  try{
    const {data}=await worker.recognize(image)
    return fields(data.text)
  }finally{await worker.terminate()}
}

export const ReceiptReader={
  props:['file','item'],
  setup(p){
    const busy=ref(false),result=ref(null)
    async function read(){
      busy.value=true
      try{
        const data=await recognize(p.file)
        if(!data.text.trim())throw Error()
        result.value=data
      }catch{ElMessage.error('识别失败，请选择清晰的票据或手动填写')}
      finally{busy.value=false}
    }
    function apply(){
      const {number,date,amount}=result.value
      if(amount&&!/^\d{1,9}(\.\d{1,2})?$/.test(amount))return ElMessage.error('请核对金额')
      if(number)p.item.number=number
      if(date)p.item.date=date
      if(amount){
        p.item.face=amount
        if(!p.item.amount)p.item.amount=amount
      }
      result.value=null
    }
    return {busy,result,read,apply}
  },
  template:`<div class="inline" v-if="file">
    <el-button :loading="busy" @click="read">识别票据</el-button><small>{{file.original_name}}{{file.mime==='application/pdf'?' · 第 1 页':''}}</small>
    <el-dialog v-if="result" title="核对票据信息" :model-value="true" @close="result=null" append-to-body>
      <label>识别票号<input v-model.trim="result.number" maxlength="64"></label>
      <label>识别日期<input type="date" v-model="result.date"></label>
      <label>识别票面金额（元）<input inputmode="decimal" v-model.trim="result.amount"></label>
      <details><summary>识别原文</summary><p>{{result.text}}</p></details>
      <template #footer><el-button @click="result=null">取消</el-button>
        <el-button type="primary" @click="apply" :disabled="!result.amount&&!result.date&&!result.number">确认填入</el-button></template>
    </el-dialog>
  </div>`
}
