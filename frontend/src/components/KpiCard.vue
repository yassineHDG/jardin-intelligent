<script setup>
import { ArrowUpRight } from 'lucide-vue-next'
defineProps({label:String,value:[Number,String],unit:String,detail:String,href:String,accent:Boolean})
</script>
<template><article class="kpi-card" :class="{accent}"><div class="kpi-heading"><span>{{label}}</span><a v-if="href" :href="href" class="kpi-link" :aria-label="'Consulter '+label"><ArrowUpRight :size="18"/></a></div><strong>{{value}} <small v-if="unit">{{unit}}</small></strong><p>{{detail}}</p></article></template>
