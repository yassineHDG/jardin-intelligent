import { describe,it,expect,vi,beforeEach,afterEach } from 'vitest'
import { mount,flushPromises } from '@vue/test-utils'
import Zones from '../src/pages/Zones.vue'
import RichText from '../src/components/RichText.vue'
import { state } from '../src/state'
let wrapper,requests,zone
beforeEach(()=>{
  state.csrf='csrf';requests=[]
  zone={id:'zone1',name:'Potager',plant:'Tomate',moisture:24.5,threshold:30,duration:10,flow:0.5,dry_rate:0.4,gain:0.8,enabled:true,revision:1,litres_total:5,valve:false,busy:false,run_count:1,history:[{at:1700000000,status:'completed',elapsed:10,litres:5}]}
  vi.stubGlobal('fetch',vi.fn(async(url,options={})=>{
    requests.push({url,options})
    let data=url==='/api/zones'?(options.method==='POST'?{id:'zone2'}:[zone]):url==='/api/files'||url==='/api/jobs'?[]:{}
    return new Response(JSON.stringify(data),{headers:{'Content-Type':'application/json'}})
  }))
})
afterEach(()=>{wrapper?.unmount();vi.unstubAllGlobals()})
it('affiche les paramètres et conserve un historique lisible',async()=>{
  wrapper=mount(Zones);await flushPromises()
  expect(wrapper.text()).toContain('Potager');expect(wrapper.text()).toContain('Terminé · 5.00 L')
  expect(wrapper.text()).toContain('Seuil configuré : 30 %')
})
it('crée une zone via le formulaire et ajoute le jeton CSRF',async()=>{
  wrapper=mount(Zones);await flushPromises();await wrapper.find('.page-title .btn.primary').trigger('click')
  await wrapper.get('#zone-name').setValue('Basilic terrasse');await wrapper.get('#zone-plant').setValue('Basilic')
  await wrapper.get('form').trigger('submit');await flushPromises()
  const req=requests.find(r=>r.url==='/api/zones'&&r.options.method==='POST')
  expect(JSON.parse(req.options.body)).toMatchObject({name:'Basilic terrasse',plant:'Basilic',initial_moisture:50,enabled:true})
  expect(req.options.headers['X-CSRF-Token']).toBe('csrf');expect(wrapper.find('[role="dialog"]').exists()).toBe(false)
})
it('modifie les paramètres avec leur révision et sans réinitialiser les mesures',async()=>{
  wrapper=mount(Zones);await flushPromises();await wrapper.find('.zone-actions .btn.outline').trigger('click')
  expect(wrapper.find('#zone-initial').exists()).toBe(false)
  await wrapper.get('#zone-duration').setValue(12);await wrapper.get('form').trigger('submit');await flushPromises()
  const req=requests.find(r=>r.url==='/api/zones/zone1');expect(JSON.parse(req.options.body)).toMatchObject({duration:12,revision:1})
  expect(JSON.parse(req.options.body)).not.toHaveProperty('moisture')
})
it('bloque les réglages pendant un arrosage',async()=>{
  zone.busy=true;wrapper=mount(Zones);await flushPromises()
  expect(wrapper.get('.zone-actions .btn.outline').element.disabled).toBe(true)
  expect(wrapper.get('.zone-actions .btn.ghost').element.disabled).toBe(true)
})
it('désactive une zone sans opération de suppression',async()=>{
  wrapper=mount(Zones);await flushPromises();await wrapper.find('.zone-actions .btn.ghost').trigger('click');await flushPromises()
  expect(JSON.parse(requests.find(r=>r.url==='/api/zones/zone1').options.body).enabled).toBe(false)
  expect(requests.some(r=>r.options.method==='DELETE')).toBe(false)
})
it('rend Markdown tout en supprimant les scripts et URL exécutables',()=>{
  wrapper=mount(RichText,{props:{text:'# Titre\n\n**Humidité**\n\n<script>window.bad=1</script>\n<img src=x onerror=alert(1)>\n[click](javascript:alert(1))'}})
  expect(wrapper.find('h1').text()).toBe('Titre');expect(wrapper.find('strong').text()).toBe('Humidité')
  expect(wrapper.find('script').exists()).toBe(false);expect(wrapper.html()).not.toContain('onerror')
  expect(wrapper.html()).not.toContain('href="javascript:')
})
