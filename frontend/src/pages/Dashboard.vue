<script setup>
import { computed, ref } from 'vue'
import { ArrowUpRight, ArrowRight, FileText, Layers3, Image, Sprout, Check, Circle, BookOpen, Radar, Clock3, Activity } from 'lucide-vue-next'
import { state,bytes,date,api } from '../state'
import JobsList from '../components/JobsList.vue'
import KpiCard from '../components/KpiCard.vue'
const data=computed(()=>state.overview)
const steps=computed(()=>[
 {key:'gemini',title:'Choisir votre intelligence',detail:'Connectez Gemini ou votre modèle Ollama.',href:'environment'},
 {key:'corpus',title:'Constituer vos connaissances',detail:'Importez et verifiez vos documents de référence.',href:'library'},
 {key:'index',title:'Construire votre index',detail:'Préparez la recherche pour votre assistant.',href:'vector'},
 {key:'telegram',title:'Connecter votre jardin',detail:'Retrouvez votre assistant dans Telegram.',href:'connections'}])
const complete=computed(()=>steps.value.filter(s=>data.value?.setup[s.key]).length)
const zones=computed(()=>data.value?.garden?.zones||[])
const plants=computed(()=>new Set(zones.value.map(z=>z.plant?.trim().toLowerCase()).filter(Boolean)).size)
const tank=computed(()=>Math.max(0,Math.min(100,Number(data.value?.garden?.tank_litres)||0)))
const runStatus=computed(()=>({queued:'En attente',running:'En cours',completed:'Terminé',interrupted:'Interrompu',refused:'Refusé'}[data.value?.garden?.last_run?.status]||data.value?.garden?.last_run?.status||'Aucun arrosage'))

const mlZone=ref(''),mlTemperature=ref(22),mlBusy=ref(false),mlResult=ref(null),mlError=ref('')
async function forecast(){
  mlBusy.value=true;mlResult.value=null;mlError.value=''
  try{
    mlResult.value=await api('/ml/forecast',{method:'POST',body:JSON.stringify({zone_id:mlZone.value||zones.value[0]?.id,temperature_c:Number(mlTemperature.value)})})
  }catch(e){mlError.value=e.message}
  finally{mlBusy.value=false}
}
</script>
<template>
<div v-if="data" class="page dashboard">
  <div class="page-title"><div><span class="eyebrow">VOTRE JARDIN INTELLIGENT</span><h1>Tableau de bord</h1><p>Une vue claire, chaque jour. Suivez les mesures et les connaissances de WALL-E.</p></div><div class="button-row"><a href="#zones" class="btn primary"><Sprout :size="17"/> Mes zones</a><a class="btn outline" href="#library"><FileText :size="16"/> Documents</a></div></div>
  <div class="kpi-grid">
    <KpiCard label="Zones actives" :value="zones.length" :detail="data.garden.simulator_alive?'Simulation active':'Simulateur en attente'" href="#zones" accent/>
    <KpiCard label="Plantations suivies" :value="plants" detail="Types de plantes déclarés" href="#zones"/>
    <KpiCard label="Documents vérifiés" :value="data.verified_files" :detail="data.files+' ressources · '+bytes(data.bytes)" href="#library"/>
    <KpiCard label="Passages indexés" :value="data.chunks" :detail="data.manifest.vector?'Index vectoriel publié':'Recherche lexicale'" href="#vector"/>
  </div>
  <div class="dashboard-measures">
    <section class="panel moisture-panel"><div class="panel-heading"><div><h2>Humidité des zones</h2><p>Dernières mesures simulées · %</p></div><a href="#zones" class="text-button">Voir les zones <ArrowUpRight :size="15"/></a></div>
      <div v-if="zones.length" class="moisture-chart"><div class="chart-axis"><span>100</span><span>50</span><span>0</span></div><div class="chart-columns"><div v-for="zone in zones" :key="zone.id" class="chart-column"><strong>{{Math.round(zone.moisture)}}%</strong><div class="chart-track" :title="zone.name+' : '+zone.moisture+' %'"><span :class="{dry:zone.moisture<zone.threshold}" :style="{height:Math.max(0,Math.min(100,zone.moisture))+'%'}"></span></div><span class="chart-label" :title="zone.name">{{zone.name}}</span></div></div></div>
      <div v-else class="empty small">Aucune zone active.</div><div class="chart-legend"><span><i></i> Humidité mesurée</span><span><i class="hatched"></i> Capacité restante</span></div>
    </section>
    <section class="panel reservoir-panel"><div class="panel-heading"><div><h2>Niveau du réservoir</h2><p>Capacité de 100 litres</p></div><span class="round-icon"><Activity :size="18"/></span></div><div class="tank-gauge" :style="{'--tank-progress':tank/2+'%'}" role="img" :aria-label="'Réservoir à '+tank+' pour cent'"><div class="gauge-center"><strong>{{Math.round(tank)}}<small>%</small></strong><span>{{data.garden.tank_litres}} L disponibles</span></div></div><p class="gauge-caption"><span class="status-dot"></span> Niveau de la simulation</p></section>
    <section class="panel irrigation-card"><span class="eyebrow">DERNIER ARROSAGE</span><h2>{{runStatus}}</h2><p v-if="data.garden.last_run">Zone : {{zones.find(z=>z.id===data.garden.last_run.zone)?.name||data.garden.last_run.zone}}</p><p v-else>En attente d'une action validée.</p><div class="irrigation-time"><Clock3 :size="22"/><strong>{{data.garden.sim_days}} <small>j simulés</small></strong></div><a class="btn light" href="#zones">Consulter mes zones <ArrowRight :size="17"/></a></section>
  </div>
  <section v-if="data.ml_enabled" class="panel mlops-panel">
    <div class="panel-heading"><div><h2>Prévision d'humidité à 24 h simulées</h2><p>Estimation ML sans arrosage, avec température supposée constante. Aucun ordre d'arrosage n'est envoyé.</p></div><span class="round-icon"><Radar :size="18"/></span></div>
    <div class="button-row" style="flex-wrap:wrap;align-items:end">
      <label>Zone <select v-model="mlZone"><option value="">Première zone active</option><option v-for="zone in zones" :key="zone.id" :value="zone.id">{{zone.name}}</option></select></label>
      <label>Température estimée (°C) <input v-model.number="mlTemperature" type="number" min="-20" max="60" step="0.5"/></label>
      <button class="btn primary" :disabled="mlBusy||!zones.length||mlTemperature===null||mlTemperature&lt;-20||mlTemperature&gt;60" @click="forecast">{{mlBusy?'Calcul…':'Prédire'}}</button>
    </div>
    <p v-if="mlError" role="alert">{{mlError}}</p>
    <div v-if="mlResult" class="dashboard-zone" aria-live="polite">
      <strong>{{mlResult.moisture_24h_pct}} %</strong>
      <span class="badge" :class="mlResult.risk_below_threshold?'amber':'green'">{{mlResult.risk_below_threshold?'Risque sous le seuil':'Au-dessus du seuil'}}</span>
      <small>Modèle v{{mlResult.model_version}} · simulation</small>
    </div>
  </section>
  <div class="dashboard-details">
    <section class="panel garden-panel"><div class="panel-heading"><div><h2>Mes zones</h2><p>Mesures et état actuel</p></div><a href="#zones" class="btn outline">Gérer <ArrowUpRight :size="15"/></a></div><div v-for="zone in zones" :key="zone.id" class="dashboard-zone"><img v-if="zone.image_version" class="zone-thumbnail" :src="'/api/zones/'+zone.id+'/image?v='+zone.image_version" :alt="zone.plant||zone.name" loading="lazy"><span v-else class="round-icon"><Sprout :size="20"/></span><div class="dashboard-zone-name"><strong>{{zone.name}}</strong><small>{{zone.plant}}</small></div><div class="dashboard-zone-value"><strong>{{Math.round(zone.moisture)}}%</strong><span class="moisture-track"><span :style="{width:zone.moisture+'%'}" :class="{dry:zone.moisture<zone.threshold}"></span></span></div><span class="badge" :class="zone.moisture<zone.threshold?'amber':'green'">{{zone.moisture<zone.threshold?'Sous le seuil':'Stable'}}</span></div><div class="garden-foot">Chaque arrosage attend votre validation Telegram.</div></section>
    <section class="panel setup-card"><div class="panel-heading"><div><h2>Configuration de WALL-E</h2><p>Les étapes de votre assistant</p></div><span class="setup-counter">{{complete}}<small>/4</small></span></div><div class="progress-track setup-progress"><span :style="{width:(complete/4*100)+'%'}"></span></div><a v-for="(step,i) in steps" :key="step.key" :href="'#'+step.href" class="setup-step"><span class="step-number" :class="{done:data.setup[step.key]}"><Check v-if="data.setup[step.key]" :size="15"/><span v-else>{{i+1}}</span></span><span><strong>{{step.title}}</strong><small>{{step.detail}}</small></span><ArrowRight :size="16"/></a></section>
  </div>
  <section class="panel dashboard-jobs"><div class="panel-heading"><div><h2>Activité de l’index</h2><p>Dernières opérations d’indexation</p></div><a href="#vector" class="btn outline">Tout voir <ArrowUpRight :size="15"/></a></div><JobsList compact/></section>
</div>
</template>
