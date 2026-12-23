import { reactive } from 'vue'
export const state=reactive({principal:{id:'legacy-admin',role:'admin',collections:['*']},authenticated:false,configured:true,csrf:'',ready:false,overview:null,files:[],jobs:[],settings:null,toasts:[],menu:false})
export function toast(message,type='success'){
  const id=Date.now()+Math.random();state.toasts.push({id,message,type});setTimeout(()=>state.toasts=state.toasts.filter(t=>t.id!==id),type==='error'?8500:4500)
}
export async function api(path,options={}){
  const headers={...(options.body instanceof FormData?{}:{'Content-Type':'application/json'}),...options.headers}
  if(state.csrf)headers['X-CSRF-Token']=state.csrf
  const response=await fetch('/api'+path,{credentials:'same-origin',...options,headers})
  let data;try{data=await response.json()}catch{data={detail:response.status===504?'Le serveur a dépassé le délai. Consultez les journaux de l’administration.':'Réponse serveur illisible (HTTP '+response.status+'). Vérifiez les journaux de l’administration.'}}
  if(!response.ok){
    if(response.status===401&&state.authenticated){state.authenticated=false;state.csrf=''}
    const detail=Array.isArray(data.detail)?data.detail.map(x=>x.msg).join(', '):data.detail
    throw new Error(detail||'Operation indisponible')
  }
  return data
}
export async function refresh(){
  const paged=['security','security-accounts','security-documents','diagnostics'].includes(location.hash.slice(1))
  const [overview,files,jobs]=await Promise.all([api('/overview'),paged?Promise.resolve(state.files):api('/files'),api('/jobs')]);Object.assign(state,{overview,files,jobs})
}
export const isAdmin=()=>state.principal?.role==='admin'
export const canManageWorkspace=()=>isAdmin()||state.principal?.role==='user'
export async function load(){state.settings=canManageWorkspace()?await api('/settings'):{fields:[],values:{},secrets:{}};await refresh()}
export async function runTask(kind,confirmation=''){
  await api('/jobs',{method:'POST',body:JSON.stringify({kind,confirmation})});await refresh();toast('Tâche ajoutee. Vous pouvez suivre sa progression ici.')
}
export const busy=()=>state.jobs.some(t=>['queued','running'].includes(t.status))
export const bytes=(n)=>n<1024?`${n} o`:n<1048576?`${(n/1024).toFixed(1)} Ko`:`${(n/1048576).toFixed(1)} Mo`
export const date=(n)=>n?new Date(n*1000).toLocaleString('fr-FR',{dateStyle:'short',timeStyle:'short'}):'—'
export const taskNames={index_vector:'Indexation vectorielle',index_lexical:'Indexation lexicale',clear_index:'Vidage des index',snapshot:'Snapshot Qdrant',purge_asset:'Nettoyage des vecteurs'}
export const statusNames={queued:'En attente',running:'En cours',done:'Terminée',failed:'Échec',interrupted:'Interrompue'}

export function applyAppearance(){
  const effect=localStorage.getItem('jardin-effect')||'topography'
  const allowed=['thermal','glass','water','halftone','landscape','blueprint','felt','dither','grain','paper','topography','grass','noise','painting','matrix','sky','mosaic','blur','stipple','lens','ascii','iridescent']
  if(!allowed.includes(effect))return
  const reduced=localStorage.getItem('jardin-reduced')==='true'
  document.documentElement.classList.toggle('effects-reduced',reduced)
  document.documentElement.dataset.effect=effect
  const sample=document.createElement('div');sample.className='fx-'+effect;sample.style.display='none';document.body.append(sample)
  const computed=getComputedStyle(sample);const background=computed.backgroundImage;const size=computed.backgroundSize;sample.remove()
  document.documentElement.style.setProperty('--hero-texture-size','auto, '+size)
  document.documentElement.style.setProperty('--hero-texture',reduced?'none':'linear-gradient(var(--dark-glass),var(--dark-glass)),'+(background==='none'?'linear-gradient(var(--forest-deep),var(--forest-deep))':background))
}
