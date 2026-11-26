import { it,expect } from 'vitest'
import { mount } from '@vue/test-utils'
import PassageMarkdown from '../src/components/PassageMarkdown.vue'
it('conserve titres, listes, tableaux et élimine le HTML actif',()=>{
 const w=mount(PassageMarkdown,{props:{text:'# Irrigation\n\n■ Premier apport\n■ Second apport\n\n| Plante | Eau |\n| --- | --- |\n| Tomate | 5 L |\n\n<script>alert(1)</script>\n[piège](javascript:alert(1))'}})
 expect(w.find('h1').text()).toBe('Irrigation');expect(w.findAll('li')).toHaveLength(2)
 expect(w.find('table').exists()).toBe(true);expect(w.find('script').exists()).toBe(false)
 expect(w.find('a[href^="javascript:"]').exists()).toBe(false);w.unmount()
})
