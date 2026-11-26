import { describe,it,expect,vi,beforeEach,afterEach } from 'vitest'
import { mount,flushPromises } from '@vue/test-utils'
import App from '../src/App.vue'
import Library from '../src/pages/Library.vue'
import SearchPage from '../src/pages/Search.vue'
import Configuration from '../src/pages/Configuration.vue'
import SettingsForm from '../src/components/SettingsForm.vue'
import ConfirmDialog from '../src/components/ConfirmDialog.vue'
import { state } from '../src/state'
import schema from './fixtures/settings.json'

const files=[{id:'pdf1',name:'guide.pdf',path:'docs/guide.pdf',kind:'document',size:3200,verified:true,indexed:true,meta:{title:'Guide tomates',source:'Source vérifiée',plant:'tomate',date:'2026-11-11',description:''}},{id:'template1',name:'menthe.md',path:'plantes/menthe.md',kind:'document',size:600,verified:false,indexed:false,meta:{title:'Fiche menthe a completer',source:'A RENSEIGNER',plant:'menthe',date:'2026-11-11',description:''}}]
const overview={files:2,verified_files:1,bytes:3800,chunks:4,images:0,manifest:{vector:false},garden:{sim_days:0,tank_litres:100,simulator_alive:false,zones:[]},tasks:[],events:[],setup:{gemini:false,corpus:true,index:true,telegram:false}}
let wrapper,authenticated,settings,sent
beforeEach(()=>{
  authenticated=false;settings=structuredClone(schema);sent=[]
  Object.assign(state,{authenticated:false,configured:true,csrf:'',ready:false,overview:structuredClone(overview),files:structuredClone(files),jobs:[],settings:structuredClone(settings),toasts:[],menu:false})
  window.location.hash=''
  vi.stubGlobal('fetch',vi.fn(async(url,options={})=>{
    sent.push({url,options});let data={};let status=200
    if(url==='/api/auth/status')data={configured:false}
    else if(url==='/api/auth/session'){data=authenticated?{authenticated:true,csrf:'test-csrf'}:{detail:'Connectez-vous'};status=authenticated?200:401}
    else if(url==='/api/auth/setup'||url==='/api/auth/login'){authenticated=true;data={authenticated:true,csrf:'test-csrf'}}
    else if(url==='/api/auth/logout'){authenticated=false;data={ok:true}}
    else if(url==='/api/settings'){
      if(options.method==='PUT'){const updates=JSON.parse(options.body).values;for(const [k,v] of Object.entries(updates)){if(k in settings.secrets)settings.secrets[k]=!!v;else settings.values[k]=v}}
      data=structuredClone(settings)
    }
    else if(url==='/api/overview')data=structuredClone(overview)
    else if(url==='/api/files')data=structuredClone(files)
    else if(url==='/api/jobs')data=[]
    else if(url.startsWith('/api/files/'))data={...files[0],meta:JSON.parse(options.body||'{}')}
    else if(url==='/api/search')data={results:[{id:'chunk1',asset_id:'pdf1',title:'Guide tomates',file:'guide.pdf',plant:'tomate',page:2,text:'La simulation conservé un reservoir de 100 litres.',lexical_score:1.2,fusion_score:0.016}],warnings:[],mode:'lexical',elapsed_ms:8,candidates:1}
    else if(url==='/api/agent/test')data={answer:'Réponse sourcée [1]',trace:[{node:'chercher',elapsed_ms:1},{node:'repondre_ou_clarifier',elapsed_ms:2},{node:'memoriser',elapsed_ms:3}]}
    else if(url==='/api/google/status')data={credentials:false,authorized:false,enabled:false}
    else if(url.includes('/api/connections/test/'))data={ok:false,message:'Renseignez le token Telegram puis enregistrez'}
    return new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}})
  }))
})
afterEach(()=>{wrapper?.unmount();wrapper=null;vi.unstubAllGlobals()})

it('ouvre le dashboard après creation puis propose une connexion après déconnexion',async()=>{
  wrapper=mount(App);await flushPromises()
  expect(wrapper.text()).toContain('Bienvenue dans votre jardin.')
  await wrapper.get('#password').setValue('mot-de-passe-de-test')
  await wrapper.get('form').trigger('submit');await flushPromises()
  expect(wrapper.text()).toContain('Une vue claire, chaque jour.')
  expect(state.configured).toBe(true)
  await wrapper.get('[aria-label="Se déconnecter"]').trigger('click');await flushPromises()
  expect(wrapper.text()).toContain('Ouvrir mon espace')
})

it('filtre les documents et enregistre leur vérification',async()=>{
  wrapper=mount(Library)
  await wrapper.get('[aria-label="Rechercher un document"]').setValue('tomates')
  expect(wrapper.findAll('tbody tr')).toHaveLength(1)
  await wrapper.find('.file-name').trigger('click')
  expect(wrapper.find('[role="dialog"]').exists()).toBe(true)
  await wrapper.get('#assetTitle').setValue('Guide tomates confirme')
  await wrapper.get('.asset-modal form').trigger('submit');await flushPromises()
  expect(sent.some(r=>r.url==='/api/files/pdf1'&&JSON.parse(r.options.body).title==='Guide tomates confirme')).toBe(true)
})

it('exige le mot VIDER avant une suppression globale',async()=>{
  wrapper=mount(ConfirmDialog,{props:{open:true,title:'Vider les index',message:'Fichiers conservés',word:'VIDER'}})
  expect(wrapper.find('button.danger').element.disabled).toBe(true)
  await wrapper.get('#confirmWord').setValue('VIDER')
  expect(wrapper.find('button.danger').element.disabled).toBe(false)
  await wrapper.find('button.danger').trigger('click')
  expect(wrapper.emitted('confirm')).toHaveLength(1)
})

it('ne revele pas les secrets existants et enregistre seulement leur remplacement',async()=>{
  state.settings.secrets.GEMINI_API_KEY=true
  wrapper=mount(SettingsForm,{props:{group:'environment',title:'Environnement'}})
  expect(wrapper.get('#GEMINI_API_KEY').element.value).toBe('')
  expect(wrapper.get('#GEMINI_API_KEY').attributes('type')).toBe('password')
  await wrapper.get('#GEMINI_API_KEY').setValue('nouvelle-cle-test')
  await wrapper.get('form').trigger('submit');await flushPromises()
  const body=JSON.parse(sent.find(r=>r.url==='/api/settings'&&r.options.method==='PUT').options.body)
  expect(body.values.GEMINI_API_KEY).toBe('nouvelle-cle-test')
  expect(wrapper.get('#GEMINI_API_KEY').element.value).toBe('')
})

it('affiche les passages, les scores et la page source d’une recherche',async()=>{
  wrapper=mount(SearchPage)
  await wrapper.get('[aria-label="Question de recherche"]').setValue('reservoir simulation')
  await wrapper.get('form').trigger('submit');await flushPromises()
  expect(wrapper.findAll('.result-card')).toHaveLength(1)
  expect(wrapper.text()).toContain('guide.pdf · page 2')
  expect(wrapper.text()).toContain('BM25 1.200')
  expect(wrapper.get('.result-source a').attributes('href')).toBe('/api/files/pdf1/content')
})

it('affiche la trace réelle retournee par le test d’agent',async()=>{
  wrapper=mount(Configuration,{props:{page:'agent'}})
  await wrapper.get('[aria-label="Question de test de l’agent"]').setValue('reservoir simulation')
  await wrapper.get('.agent-playground form').trigger('submit');await flushPromises()
  expect(wrapper.findAll('.trace-tags .badge')).toHaveLength(3)
  expect(wrapper.text()).toContain('Réponse sourcée [1]')
})
