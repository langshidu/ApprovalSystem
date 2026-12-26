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
