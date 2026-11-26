<script setup>
import { ref,watch } from 'vue'
import { AlertTriangle, X } from 'lucide-vue-next'
const props=defineProps({open:Boolean,title:String,message:String,word:String,busy:Boolean})
const emit=defineEmits(['close','confirm']);const input=ref('')
watch(()=>props.open,()=>input.value='')
</script>
<template><div v-if="open" class="modal-backdrop" @click.self="!busy&&emit('close')"><section class="modal confirm-modal" role="dialog" aria-modal="true" :aria-label="title"><button type="button" class="icon-btn modal-close" aria-label="Fermer" :disabled="busy" @click="emit('close')"><X :size="19"/></button><span class="danger-symbol"><AlertTriangle :size="25"/></span><h2>{{title}}</h2><p>{{message}}</p><div v-if="word" class="field"><label for="confirmWord">Saisissez {{word}} pour confirmer</label><input id="confirmWord" v-model="input" autocomplete="off"></div><div class="button-row end"><button class="btn outline" :disabled="busy" @click="emit('close')">Annuler</button><button class="btn danger" :disabled="busy||(word&&input!==word)" @click="emit('confirm')">{{busy?'En cours…':'Confirmer'}}</button></div></section></div></template>
