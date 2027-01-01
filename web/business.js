import {computed,fen,yuan} from './common.js'

const quote=()=>({vendor:'',price:'',date:'',online:false,url:'',files:[]})
const goods=()=>({name:'',spec:'',unit:'件',qty:1,price:'',quotes:[quote(),quote()],selected:0,reason:'',single:''})
const expense=()=>({category:'交通',date:'',memo:'',amount:'',face:'',number:'',exception:false,reason:'',files:[]})
export function newBusiness(kind){
  const base={purpose:'',note:'',files:[]}
  if(kind==='采购')return {...base,project:'',budget:'',arrival:'',items:[goods()]}
  if(kind==='差旅')return {...base,origin:'',destination:'',start:'',end:'',transport:'',companions:[],fare:'0',hotel:'0',other:'0'}
  return {...base,related:null,independent:'',over:'',items:[expense()]}
}
const amountInput=`<input inputmode="decimal" pattern="[0-9]{1,9}([.][0-9]{1,2})?" title="填写金额，最多两位小数" required`
const amount=(label,model)=>`<label>${label}（元）${amountInput} v-model="${model}"></label>`
function diff(item,index){
  return fen(item.quotes[index]?.price)-Math.min(...item.quotes.map(q=>fen(q.price)))
}
export const BusinessForm={
  props:['a','me','files','related'],
  setup(p){
    const f=computed(()=>p.a.form)
    const total=computed(()=>{
      if(p.a.kind==='差旅')return fen(f.value.fare)+fen(f.value.hotel)+fen(f.value.other)
      if(p.a.kind==='报销')return f.value.items.reduce((s,x)=>s+fen(x.amount),0)
      return f.value.items.reduce((s,x)=>s+x.qty*fen(x.quotes[x.selected]?.price),0)
    })
    const estimated=computed(()=>f.value.items.reduce((s,x)=>s+x.qty*fen(x.price),0))
    const link=computed(()=>p.related.find(x=>x.id===f.value.related))
    const days=computed(()=>Math.round((Date.parse(f.value.end)-Date.parse(f.value.start))/86400000)+1)
    return {f,total,estimated,link,days,yuan,fen,diff,goods,quote,expense}
  },
  template:`<label>{{a.kind==='报销'?'报销说明':a.kind==='采购'?'采购原因':'出差目的'}}<textarea v-model.trim="f.purpose" maxlength="1000" required></textarea></label>
  <template v-if="a.kind==='采购'">
    <div class="grid three">
      <label>部门或项目<input v-model="f.project" :placeholder="me.department"></label>
      <label>期望到货日期<input required type="date" v-model="f.arrival"></label>
      ${amount('预算上限','f.budget')}
    </div>
    <fieldset v-for="(x,i) in f.items">
      <legend>采购明细 {{i+1}}</legend>
      <div class="grid three"><label>物品或服务<input required v-model="x.name"></label><label>规格<input required v-model="x.spec"></label>
      <label>单位<input required v-model="x.unit"></label><label>数量<input type="number" min="1" max="100000" step="1" required v-model.number="x.qty"></label>
      ${amount('预计单价','x.price')}<p>预计小计 {{yuan(fen(x.price)*x.qty)}}</p></div>
      <div class="sub" v-for="(q,j) in x.quotes">
        <div class="heading"><label><input type="radio" :name="'selected'+i" v-model="x.selected" :value="j"> 拟选报价 {{j+1}}</label>
          <button class="link" type="button" v-if="x.quotes.length>1" @click="x.quotes.splice(j,1);x.selected=0">移除报价</button></div>
        <div class="grid three"><label>供应商名称<input required v-model.trim="q.vendor"></label>
        <label>报价日期<input type="date" required v-model="q.date"></label>${amount('报价单价','q.price')}</div>
        <label><input type="checkbox" v-model="q.online" @change="q.url=''"> 线上购买</label>
        <label v-if="q.online">购买链接<input v-model="q.url" required type="url"></label>
        <file-box :item="q" :files="files" :label="q.online?'商品截图':'报价凭证'"/>
      </div>
      <el-button @click="x.quotes.push(quote())">增加报价</el-button>
      <p v-if="x.quotes.length>1">比最低单价高 {{yuan(diff(x,x.selected))}}</p>
      <label v-if="x.quotes.length===1" class="warn">单一来源说明<input required v-model="x.single"></label>
      <label>选择理由<input required v-model="x.reason" maxlength="500"></label>
      <button type="button" class="link" v-if="f.items.length>1" @click="f.items.splice(i,1)">移除明细</button>
    </fieldset>
    <el-button @click="f.items.push(goods())">增加采购明细</el-button>
    <p class="sum">预计采购总额 {{yuan(estimated)}}　拟选报价合计 {{yuan(total)}}</p>
    <p class="warn" v-if="Math.max(estimated,total)>fen(f.budget)">采购金额超过预算上限</p>
  </template>
  <template v-else-if="a.kind==='差旅'">
    <div class="grid">
      <label>出发地<input required v-model="f.origin"></label><label>目的地<input required v-model="f.destination"></label>
      <label>开始日期<input type="date" required v-model="f.start"></label><label>结束日期<input type="date" required :min="f.start" v-model="f.end"></label>
      <label>交通方式<input required v-model="f.transport"></label>
      <label>同行人员<el-select multiple v-model="f.companions" placeholder="无同行人员" filterable>
          <el-option v-for="u in me.people.filter(u=>u.id!==me.id)" :key="u.id" :label="u.name" :value="u.id"/></el-select></label>
    </div>
    <div class="grid three">${amount('交通预算','f.fare')}${amount('住宿预算','f.hotel')}${amount('其他预算','f.other')}</div>
    <p class="sum">自然日（含首尾） {{days>0?days:'—'}} 天　预算合计 {{yuan(total)}}</p>
  </template>
  <template v-else>
    <label>关联已通过申请<select v-model="f.related"><option :value="null">独立报销</option><option v-for="r in related" :value="r.id">{{r.kind}} · {{r.title}} · {{r.application_no}}</option></select></label>
    <label v-if="!f.related">独立报销说明<input required v-model="f.independent"></label>
    <p v-if="link">核准 {{yuan(link.total)}}　审批中及已通过 {{yuan(link.used)}}　余额 {{yuan(link.total-link.used)}}</p>
    <fieldset v-for="(x,i) in f.items">
      <legend>费用明细 {{i+1}}</legend>
      <div class="grid three">
        <label>费用类型<select v-model="x.category" @change="x.exception=false"><option v-for="c in ['交通','住宿','餐饮','办公','其他']">{{c}}</option></select></label>
        <label>发生日期<input required type="date" v-model="x.date"></label>${amount('申报金额','x.amount')}
      </div>
      <label>用途说明<input required v-model="x.memo"></label>
      <label v-if="me.exceptions.includes(x.category)"><input type="checkbox" v-model="x.exception" :disabled="x.files.length>0"> 无票支出</label>
      <label v-if="x.exception" class="warn">无票原因<input required v-model="x.reason"></label>
      <template v-else>
        <div class="grid"><label>票据号码（选填）<input v-model="x.number"></label>${amount('票面金额合计','x.face')}</div>
        <file-box :item="x" :files="files" label="票据文件"/>
        <receipt-reader v-for="id in x.files" :key="id" :file="files[id]" :item="x"/>
      </template>
      <button class="link" type="button" v-if="f.items.length>1" @click="f.items.splice(i,1)">移除明细</button>
    </fieldset>
    <el-button @click="f.items.push(expense())">增加费用明细</el-button>
    <p class="sum">报销合计 {{yuan(total)}}</p>
    <label v-if="link&&total+link.used>link.total" class="warn">超预算原因<input required v-model="f.over"></label>
  </template>
  <label>备注<textarea v-model="f.note" maxlength="500"></textarea></label><file-box :item="f" :files="files"/>`
}

export const BusinessDetail={
  props:['a'],
  setup:p=>({f:computed(()=>p.a.form),s:computed(()=>p.a.snapshot),yuan,fen,diff}),
  template:`<h3>{{a.kind}}详情</h3><p>{{f.purpose}}</p>
  <template v-if="a.kind==='采购'">
    <p>{{f.project||a.department}}　期望到货 {{f.arrival}}　预算上限 {{yuan(s.budget)}}　预计总额 {{yuan(s.estimated)}}</p>
    <fieldset v-for="x in f.items"><legend>{{x.name}} · {{x.spec}} · {{x.qty}}{{x.unit}}</legend>
      <p>预计单价 {{x.price}} 元　预计小计 {{yuan(fen(x.price)*x.qty)}}</p>
      <div class="notice" v-for="(q,i) in x.quotes">
        <strong>{{x.selected===i?'拟选 · ':''}}{{q.vendor}}</strong>
        <span>{{q.date}}　单价 {{q.price}} 元　差价 {{yuan(diff(x,i))}}</span>
        <a v-if="q.url" :href="q.url" target="_blank" rel="noreferrer">商品链接</a>
        <file-links :ids="q.files" :a="a"/>
      </div>
      <p v-if="x.quotes.length===1" class="warn">单一来源：{{x.single}}</p>
      <p>选择理由：{{x.reason}}</p>
    </fieldset>
  </template>
  <template v-else-if="a.kind==='差旅'">
    <p>{{f.origin}} → {{f.destination}}　{{f.transport}}　{{f.start}} 至 {{f.end}}　共 {{s.days}} 个自然日</p>
    <p>同行：{{s.companions.join('、')||'无'}}　交通 {{f.fare}} 元　住宿 {{f.hotel}} 元　其他 {{f.other}} 元</p>
  </template>
  <template v-else>
    <div v-if="s.related" class="meta">关联{{s.related.kind}}：{{s.related.title}} · {{s.related.application_no}}<br>
      <template v-if="s.related.kind==='差旅'">{{s.related.origin}} → {{s.related.destination}}　{{s.related.start}} 至 {{s.related.end}}<br></template>
      {{s.related.purpose}}　核准 {{yuan(s.related.total)}}　此前已报 {{yuan(s.used)}}</div>
    <p v-else>独立报销：{{f.independent}}</p>
    <p v-if="s.over" class="warn">超预算：{{f.over}}</p>
    <div v-for="x in f.items" class="sub">
      <strong>{{x.category}}　{{x.amount}} 元</strong>　{{x.date}}　{{x.memo}}
      <p v-if="x.exception" class="warn">无票支出：{{x.reason}}</p>
      <p v-else>票号：{{x.number||'未填写'}}　票面金额 {{x.face}} 元 <file-links :ids="x.files" :a="a"/></p>
    </div>
  </template>
  <p v-if="f.note">备注：{{f.note}}</p>`
}
