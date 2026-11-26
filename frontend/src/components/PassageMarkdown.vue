<script setup>
import { computed } from 'vue'
import RichText from './RichText.vue'
const props=defineProps({text:{type:String,default:''}})
// Mise en forme de présentation seulement : les passages et index restent intacts.
// Les puces PDF explicites deviennent des listes ; aucun tableau ni titre n'est inventé.
const markdown=computed(()=>props.text.replace(/\r\n/g,'\n').replace(/^[ \t]*[■▪●•][ \t]+/gm,'- '))
</script>
<template><RichText :text="markdown"/></template>
