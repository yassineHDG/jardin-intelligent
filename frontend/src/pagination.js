import { ref,watch,onUnmounted } from 'vue'
import { api,toast } from './state'
export function usePaged(path,key='items'){
 const items=ref([]),total=ref(0),page=ref(1),query=ref(''),loading=ref(false),error=ref('')
 let serial=0,timer,disposed=false
 async function reload(){
  const ticket=++serial;loading.value=true;error.value=''
  const params=new URLSearchParams({page:String(page.value),q:query.value})
  try{const result=await api(path+'?'+params);if(ticket!==serial||disposed)return
   items.value=result[key]||[];total.value=result.total||0
   const last=Math.max(1,Math.ceil(total.value/50));if(page.value>last){page.value=last;return reload()}
  }catch(e){if(ticket===serial&&!disposed){error.value=e.message;items.value=[];toast(e.message,'error')}}
  finally{if(ticket===serial&&!disposed)loading.value=false}
 }
 function go(value){if(loading.value)return;page.value=value;reload()}
 watch(query,()=>{++serial;clearTimeout(timer);loading.value=true;items.value=[];page.value=1;timer=setTimeout(reload,250)})
 onUnmounted(()=>{disposed=true;++serial;clearTimeout(timer)})
 return {items,total,page,query,loading,error,reload,go}
}
