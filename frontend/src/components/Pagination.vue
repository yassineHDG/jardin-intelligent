<script setup>
import { computed } from 'vue'
const props=defineProps({page:{type:Number,default:1},total:{type:Number,default:0},loading:Boolean})
defineEmits(['change'])
const pages=computed(()=>Math.max(1,Math.ceil(props.total/50)))
</script>
<template><nav class="pagination" aria-label="Pagination"><span>{{total}} élément(s) · 50 par page · Page {{page}} / {{pages}}</span><button class="btn outline" :disabled="loading||page<=1" @click="$emit('change',page-1)">Précédente</button><button class="btn outline" :disabled="loading||page>=pages" @click="$emit('change',page+1)">Suivante</button></nav></template>
