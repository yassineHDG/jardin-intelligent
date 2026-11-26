<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { Save, Eye, EyeOff, LoaderCircle, Check, RotateCcw } from 'lucide-vue-next'
import { state, api, toast } from '../state'
const props=defineProps({group:String,title:String,description:String})
const values=reactive({}),revealed=reactive({}),cleared=reactive({});const saving=ref(false),changed=ref(false)
const fields=computed(()=>state.settings?.fields.filter(f=>f.group===props.group)||[])
function reset(){for(const field of fields.value){values[field.key]=field.type==='secret'?'':state.settings.values[field.key];cleared[field.key]=false}changed.value=false}
watch(()=>[props.group,state.settings],reset,{immediate:true})
async function save(){
  saving.value=true
  try{
    const updates={}
    for(const f of fields.value){if(f.type==='secret'){if(cleared[f.key])updates[f.key]='';else if(values[f.key])updates[f.key]=values[f.key]}else updates[f.key]=values[f.key]}
    state.settings=await api('/settings',{method:'PUT',body:JSON.stringify({values:updates})});toast('Réglages enregistrés et partages avec les services.');reset()
  }catch(e){toast(e.message,'error')}finally{saving.value=false}
}
</script>
<template>
<form class="settings-panel panel" @submit.prevent="save" @input="changed=true" @change="changed=true">
  <div class="panel-heading"><div><h2>{{title}}</h2><p>{{description}}</p></div><span class="badge muted" v-if="changed">Modifications en cours</span></div>
  <div class="form-grid">
    <div v-for="field in fields" :key="field.key" class="field" :class="{wide:field.type==='textarea'||field.type==='toggle',togglefield:field.type==='toggle'}">
      <template v-if="field.type==='toggle'"><div><label :for="field.key">{{field.label}}</label><small v-if="field.key==='ALLOW_IRRIGATION'">La validation Telegram et la semaine d’observation restent obligatoires.</small></div><label class="switch"><input :id="field.key" type="checkbox" v-model="values[field.key]"><span></span></label></template>
      <template v-else>
        <label :for="field.key">{{field.label}} <span v-if="field.type==='secret'&&state.settings.secrets[field.key]" class="secret-state"><Check :size="12"/> Configuré</span></label>
        <select v-if="field.type==='select'" :id="field.key" v-model="values[field.key]"><option v-for="option in field.options" :value="option">{{option}}</option></select>
        <textarea v-else-if="field.type==='textarea'" :id="field.key" v-model="values[field.key]" rows="5" placeholder="Personnalisez le ton et les priorites de votre assistant…"></textarea>
        <div v-else-if="field.type==='secret'" class="secret-input"><input :id="field.key" :type="revealed[field.key]?'text':'password'" v-model="values[field.key]" :placeholder="cleared[field.key]?'Sera effacé à l’enregistrement':state.settings.secrets[field.key]?'Deja enregistre · saisir pour remplacer':'Renseigner ce secret'" autocomplete="new-password" @input="cleared[field.key]=false"><button type="button" class="icon-btn" :aria-label="revealed[field.key]?'Masquer la saisie':'Afficher la saisie'" @click="revealed[field.key]=!revealed[field.key]"><component :is="revealed[field.key]?EyeOff:Eye" :size="17"/></button></div>
        <input v-else-if="field.type==='number'" :id="field.key" type="number" v-model.number="values[field.key]" :min="field.min" :max="field.max" :step="field.step||1" required>
        <input v-else :id="field.key" :type="field.type==='url'?'url':'text'" v-model="values[field.key]" :required="field.key!=='AGENT_INSTRUCTIONS'" autocomplete="off">
        <button v-if="field.type==='secret'&&state.settings.secrets[field.key]" type="button" class="text-button subtle" @click="values[field.key]='';cleared[field.key]=!cleared[field.key];changed=true">{{cleared[field.key]?'Annuler l’effacement':'Effacer ce secret'}}</button>
      </template>
    </div>
  </div>
  <div class="form-footer"><span><span class="status-dot"></span>Secrets chiffrés · Réglages partages</span><div class="button-row"><button v-if="changed" type="button" class="btn ghost" @click="reset"><RotateCcw :size="15"/> Annuler</button><button class="btn primary" :disabled="saving"><LoaderCircle v-if="saving" class="spin" :size="16"/><Save v-else :size="16"/> Enregistrer</button></div></div>
</form>
</template>
