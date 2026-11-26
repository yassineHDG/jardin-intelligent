<script setup>
import { computed } from 'vue'
import { Marked } from 'marked'
import DOMPurify from 'dompurify'
const props=defineProps({text:{type:String,default:''}})
const escape=(s)=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const parser=new Marked({breaks:true,renderer:{
  html(){return ''},
  image(token){return escape(token.text||'Image')},
  link(token){
    let safe=false;try{safe=['https:','http:'].includes(new URL(token.href,location.origin).protocol)}catch{}
    const text=this.parser.parseInline(token.tokens)
    return safe?'<a href="'+escape(token.href)+'" target="_blank" rel="noopener noreferrer">'+text+'</a>':text
  }
}})
const rendered=computed(()=>DOMPurify.sanitize(parser.parse(props.text),{
  ALLOWED_TAGS:['p','br','strong','em','del','h1','h2','h3','h4','ul','ol','li','a','pre','code','blockquote','table','thead','tbody','tr','th','td','hr'],
  ALLOWED_ATTR:['href','title','target','rel'],ALLOW_DATA_ATTR:false,ALLOW_ARIA_ATTR:false
}))
</script>
<template><div class="rich-text" v-html="rendered"></div></template>
