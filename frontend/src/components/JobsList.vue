<script setup>
import { state,date,taskNames,statusNames,api,refresh,toast,busy } from '../state'
import { CheckCircle2, LoaderCircle, CircleDashed, AlertCircle, RotateCcw } from 'lucide-vue-next'
defineProps({compact:Boolean})
async function retry(job){try{await api('/jobs/'+job.id+'/retry',{method:'POST'});await refresh();toast('Tâche relancee.')}catch(e){toast(e.message,'error')}}
</script>
<template>
<div class="jobs-list">
  <div v-if="!state.jobs.length" class="empty small"><CircleDashed :size="26"/><h3>Aucune tâche pour le moment</h3><p>Lancez votre premiere indexation pour suivre son avancement.</p></div>
  <div v-for="job in state.jobs.slice(0,compact?4:15)" :key="job.id" class="job-row">
    <div class="job-icon" :class="job.status"><LoaderCircle v-if="job.status==='running'" class="spin" :size="19"/><CheckCircle2 v-else-if="job.status==='done'" :size="19"/><AlertCircle v-else-if="['failed','interrupted'].includes(job.status)" :size="19"/><CircleDashed v-else :size="19"/></div>
    <div class="job-body"><div class="job-title"><strong>{{taskNames[job.kind]}}</strong><span class="badge" :class="job.status==='done'?'green':['failed','interrupted'].includes(job.status)?'red':'muted'">{{statusNames[job.status]}}</span></div><p>{{job.error||job.message}}</p><div v-if="job.status==='running'||job.status==='queued'" class="progress-track"><span :style="{width:job.progress+'%'}"></span></div><small>{{date(job.created)}} <span v-if="job.result?.reused_vectors">· {{job.result.reused_vectors}} vecteurs réutilisés</span></small></div>
    <button v-if="['failed','interrupted'].includes(job.status)&&job.kind!=='clear_index'" class="icon-btn" title="Relancer" aria-label="Relancer la tâche" :disabled="busy()" @click="retry(job)"><RotateCcw :size="17"/></button>
  </div>
</div>
</template>
