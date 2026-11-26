import { it,expect,beforeEach,afterEach,vi } from 'vitest'
import { mount,flushPromises } from '@vue/test-utils'
import Security from '../src/pages/Security.vue'
import Diagnostics from '../src/pages/Diagnostics.vue'
import Zones from '../src/pages/Zones.vue'
import SearchPage from '../src/pages/Search.vue'
import { state,refresh } from '../src/state'
let wrapper,requests,zone
beforeEach(()=>{
 requests=[]
 Object.assign(state,{principal:{role:'admin'},csrf:'csrf',files:[],settings:{values:{}},toasts:[]})
 zone={id:'zone1',name:'Pot tomates',plant:'tomate',moisture:20,threshold:30,duration:10,flow:0.5,dry_rate:0.4,gain:0.8,enabled:true,revision:1,litres_total:0,valve:false,busy:false,run_count:0,history:[],image_version:'v1'}
 vi.stubGlobal('fetch',vi.fn(async(url,options={})=>{
  requests.push({url,options});let data={}
  if(url.startsWith('/api/security?'))data={clients:[],accounts:[],retention_days:30}
  if(url.startsWith('/api/security/documents?')){let page=Number(new URL(url,'http://test').searchParams.get('page'));data={items:[{id:'doc'+page,name:'guide'+page+'.pdf',collection:'general',access_roles:['admin']}],total:107,page,page_size:50}}
  if(url.startsWith('/api/security/events?'))data={items:[],total:0,page:1,page_size:50}
  if(url.startsWith('/api/diagnostics?'))data={samples:[],total:107,page:1,page_size:50}
  if(url==='/api/zones')data=options.method==='POST'?{...zone,id:'created'}:[zone]
  if(url==='/api/zones/zone1')data=zone
  if(url==='/api/search')data={results:[{id:'hit',title:'Guide',plant:'tomate',file:'guide.md',asset_id:'doc',page:1,text:'# Eau\n\n- Arrosage\n\n| Eau | Valeur |\n| --- | --- |\n| L | 5 |',vector_score:.8,rerank_score:.9,fusion_score:.016}],elapsed_ms:1,candidates:1,warnings:[]}
  if(url==='/api/files'||url==='/api/jobs')data=[]
  return new Response(JSON.stringify(data),{headers:{'Content-Type':'application/json'}})
 }))
})
afterEach(()=>{wrapper?.unmount();wrapper=null;vi.unstubAllGlobals();window.location.hash=''})
it('sépare les trois pages en conservant leurs fonctions',async()=>{
 wrapper=mount(Security);await flushPromises()
 expect(wrapper.text()).toContain('Une identité pour votre agent');expect(wrapper.findAll('form')).toHaveLength(1)
 expect(wrapper.text()).not.toContain('Créer le compte');expect(wrapper.text()).not.toContain('Permissions documentaires appliquées')
 await wrapper.setProps({section:'accounts'});await flushPromises()
 expect(wrapper.text()).toContain('Créer le compte');expect(wrapper.text()).not.toContain('Générer une clé')
 await wrapper.setProps({section:'documents'});await flushPromises()
 expect(wrapper.text()).toContain('guide1.pdf');expect(wrapper.text()).toContain('Journal des opérations')
 expect(wrapper.findAll('.security-tabs a')).toHaveLength(3)
})
it('pagine les documents sur le serveur et conserve le filtre en page 2',async()=>{
 wrapper=mount(Security,{props:{section:'documents'}});await flushPromises()
 await wrapper.get('.document-permission input').setValue('potager')
 const search=wrapper.findAll('.governance-form input').find(i=>i.attributes('maxlength')==='200')
 await search.setValue('guide');await new Promise(resolve=>setTimeout(resolve,280));await flushPromises()
 await wrapper.findAll('.pagination button').find(b=>b.text()==='Suivante').trigger('click');await flushPromises()
 expect(requests.some(r=>r.url==='/api/security/documents?page=2&q=guide')).toBe(true)
 expect(search.element.value).toBe('guide');expect(wrapper.text()).toContain('guide2.pdf')
 expect(requests.some(r=>r.url==='/api/files')).toBe(false)
})
it('filtre les diagnostics sur le serveur puis change de page',async()=>{
 wrapper=mount(Diagnostics);await flushPromises();await wrapper.get('input').setValue('ref-5')
 await new Promise(resolve=>setTimeout(resolve,280));await flushPromises()
 await wrapper.findAll('button').find(b=>b.text()==='Suivante').trigger('click');await flushPromises()
 expect(requests.some(r=>r.url==='/api/diagnostics?page=2&q=ref-5')).toBe(true)
})
it('ne recharge pas la liste complète en arrière-plan sur les pages paginées',async()=>{
 window.location.hash='#security-documents';await refresh()
 expect(requests.some(r=>r.url==='/api/files')).toBe(false)
})
it('affiche l’image sur la carte et le plan et la supprime sans changer les paramètres',async()=>{
 wrapper=mount(Zones);await flushPromises()
 expect(wrapper.find('.zone-card .zone-photo').attributes('src')).toContain('/api/zones/zone1/image')
 expect(wrapper.find('.garden-map-zone img').attributes('alt')).toBe('tomate')
 await wrapper.find('.zone-actions .btn.outline').trigger('click')
 await wrapper.findAll('button').find(b=>b.text()==='Supprimer l’image à l’enregistrement').trigger('click')
 expect(requests.some(r=>r.options.method==='DELETE')).toBe(false)
 await wrapper.get('form').trigger('submit');await flushPromises()
 expect(requests.some(r=>r.url==='/api/zones/zone1/image'&&r.options.method==='DELETE')).toBe(true)
})
it('rend le résultat de recherche dans une grille avec Markdown et les trois scores',async()=>{
 wrapper=mount(SearchPage);await wrapper.get('input[aria-label="Question de recherche"]').setValue('eau tomate')
 await wrapper.get('form').trigger('submit');await flushPromises()
 expect(wrapper.find('.results-grid .result-card h1').text()).toBe('Eau')
 expect(wrapper.find('.results-grid table').exists()).toBe(true)
 expect(wrapper.text()).toContain('Similarité 0.800');expect(wrapper.text()).toContain('Rerank 0.900');expect(wrapper.text()).toContain('RRF 0.0160')
 expect(wrapper.find('.result-source a').attributes('href')).toBe('/api/files/doc/content')
})
it('vérifie explicitement le service MCP sans réclamer de clé',async()=>{
 wrapper=mount(Security);await flushPromises()
 await wrapper.findAll('button').find(b=>b.text()==='Vérifier le service MCP').trigger('click');await flushPromises()
 expect(requests.some(r=>r.url==='/api/security/muse-status')).toBe(true)
 expect(requests.find(r=>r.url==='/api/security/muse-status').options.headers.Authorization).toBeUndefined()
})
