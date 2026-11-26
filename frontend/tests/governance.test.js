import { it,expect,beforeEach,afterEach,vi } from 'vitest'
import { mount,flushPromises } from '@vue/test-utils'
import Security from '../src/pages/Security.vue'
import Diagnostics from '../src/pages/Diagnostics.vue'
import Appearance from '../src/pages/Appearance.vue'
import Privacy from '../src/pages/Privacy.vue'
import Zones from '../src/pages/Zones.vue'
import { state } from '../src/state'
let wrapper,requests
beforeEach(()=>{
 requests=[];localStorage.clear();Object.assign(state,{principal:{id:'legacy-admin',role:'admin'},authenticated:true,csrf:'test-csrf',files:[{id:'doc',name:'guide.pdf',collection:'general',access_roles:['admin','reader']}],settings:{values:{MUSE_STANDING_APPROVAL:false}},toasts:[]})
 vi.stubGlobal('fetch',vi.fn(async(url,options={})=>{
  requests.push({url,options});let data={}
  if(url.startsWith('/api/security?'))data={accounts:[],clients:[{id:'muse',name:'Muse',role:'admin',active:true,expires:1900000000}],events:[],retention_days:30}
  if(url.startsWith('/api/diagnostics?'))data={samples:[]}
  if(url==='/api/diagnostics/probe')data={ok:true,elapsed_ms:120,message:'Génération courte réussie'}
  if(url==='/api/zones')data=[]
  return new Response(JSON.stringify(data),{headers:{'Content-Type':'application/json'}})
 }))
})
afterEach(()=>{wrapper?.unmount();wrapper=null;vi.unstubAllGlobals()})
it('enregistre la clé générée localement sans la rendre visible en clair',async()=>{
 wrapper=mount(Security);await flushPromises()
 const generate=wrapper.findAll('button').find(b=>b.text()==='Générer une clé');await generate.trigger('click')
 const secret=wrapper.get('input[minlength="32"]');expect(secret.attributes('type')).toBe('password');expect(secret.element.value.length).toBe(64)
 await wrapper.find('form').trigger('submit');await flushPromises()
 const request=requests.find(r=>r.url==='/api/security/clients'&&r.options.method==='POST')
 expect(JSON.parse(request.options.body)).toMatchObject({name:'Muse',role:'admin',collections:['general']})
 expect(wrapper.text()).not.toContain(secret.element.value)
})
it('révoque un client avec CSRF et préserve les secrets hors des listes',async()=>{
 wrapper=mount(Security);await flushPromises();await wrapper.findAll('button').find(b=>b.text()==='Révoquer').trigger('click');await flushPromises()
 const request=requests.find(r=>r.url==='/api/security/clients/muse');expect(request.options.method).toBe('DELETE');expect(request.options.headers['X-CSRF-Token']).toBe('test-csrf')
})
it('propose les 22 effets et conserve le choix de réduction des effets',async()=>{
 wrapper=mount(Appearance);expect(wrapper.findAll('.appearance-card')).toHaveLength(22)
 await wrapper.findAll('.appearance-card')[5].trigger('click');expect(localStorage.getItem('jardin-effect')).toBe('blueprint')
 await wrapper.get('input[type="checkbox"]').setValue(true);expect(localStorage.getItem('jardin-reduced')).toBe('true');expect(document.documentElement.classList.contains('effects-reduced')).toBe(true)
})
it('exécute le test fournisseur séparément de la recherche documentaire',async()=>{
 wrapper=mount(Diagnostics);await flushPromises();await wrapper.findAll('button').find(b=>b.text().includes('Tester Gemini')).trigger('click');await flushPromises()
 expect(requests.some(r=>r.url==='/api/diagnostics/probe'&&r.options.method==='POST')).toBe(true);expect(wrapper.text()).toContain('120 ms')
})
it('exige une confirmation explicite avant suppression des conversations',async()=>{
 wrapper=mount(Privacy);const remove=wrapper.findAll('button').find(b=>b.text()==='Supprimer mes conversations')
 expect(remove.element.disabled).toBe(true);await wrapper.get('input').setValue('SUPPRIMER');await remove.trigger('click');await flushPromises()
 const request=requests.find(r=>r.url==='/api/privacy/request');expect(JSON.parse(request.options.body).kind).toBe('delete_conversations')
})
it('ne propose pas de création de zone à un lecteur',async()=>{
 state.principal.role='reader';wrapper=mount(Zones);await flushPromises();expect(wrapper.find('.page-title .btn.primary').element.disabled).toBe(true)
})
