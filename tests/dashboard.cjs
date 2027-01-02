const fs=require('fs'),assert=require('assert');
const html=fs.readFileSync('index.html','utf8'),script=html.split('<script>')[1].split('</script>')[0];
class Element{
 constructor(){this.options={};this.rows=[]}
 set innerHTML(str){this.rows=[];this.html=str}
 get innerHTML(){return this.html}
 setAttribute(k,v){this.options[k]=String(v)}
 append(e){this.rows.push(e)}
 querySelector(k){return this.rows.find(e=>e.options['aria-pressed']==='true')}
 scrollIntoView(){}focus(){}
}
const els=new Map();
for(const match of html.matchAll(/ id="([^"]+)"/g))els.set(match[1],new Element());
const document={getElementById:id=>els.get(id),createElement:()=>new Element()},innerWidth=480;
els.get('proof').hidden=true;
els.get('mismatch').hidden=true;
eval(script+`
assert($('detail').innerHTML.includes('2,624'));
assert($('summary').textContent.includes('Fremont'));
assert.equal(Object.keys(atlas.paths).length,64);
assert.equal(rankOf(topCount,'gap_pct'),9);
assert.equal(rankOf(topRate,'gap_est'),11);
assert.equal(Object.keys(callouts).length,16);
for(const mode of ['est','pct']){
 $(mode).onclick();assert.equal($('bars').rows.length,16);
 assert($('bars').rows[0].innerHTML.includes(mode==='est'?'Denver':'Fremont'));
 for(let j=0;j<16;j++){
  $('bars').rows[j].onclick();
  const r=ordered(field)[j];
  assert($('detail').innerHTML.includes(r.fips));
  assert($('detail').innerHTML.includes(num(r.gap_est)));
  $('select').value=data.rows[j].fips;$('select').onchange();
  assert($('detail').innerHTML.includes(data.rows[j].fips));
  const id=r.fips;
  assert(atlas.paths[id] && callouts[id]);
  $('map').onclick({target:{closest:()=>({getAttribute:()=>id})}});
  assert.equal($('select').value,id);
  assert.equal($('bars').rows[j].options['aria-pressed'],'true');
  assert.equal($('source').options.href,data.meta.counties[id].url);
  assert(!/undefined|NaN/.test($('symbols').innerHTML));
  assert(!/undefined|NaN/.test($('sample').innerHTML));
 }
}
$('est').onclick();
$('variation').value='5';$('variation').onchange();
assert($('envelope').textContent.includes('23,648–23,983'));
assert($('envelope').textContent.includes('stays at 1'));
$('variation').value='200';$('variation').onchange();
assert($('envelope').textContent.includes('ranges from 1 to 3'));
$('pct').onclick();
assert($('envelope').textContent.includes('Fremont'));
assert($('envelope').textContent.includes('by share'));
$('swap').onclick();
assert(!$('mismatch').hidden);
assert($('swap').options['aria-expanded']==='true');
for(const total of ['115,036','138,845','23,809'])assert($('mismatch').innerHTML.includes(total));
$('swap').onclick();assert($('mismatch').hidden);
assert($('swap').options['aria-expanded']==='false');
$('replay').onclick();assert(!$('proof').hidden);assert($('proof').innerHTML.includes('2,182,895'));
$('replay').onclick();assert($('proof').hidden);console.log('Passed 2 rankings, 32 map and ranking selections, dropdown and replay');
`)
