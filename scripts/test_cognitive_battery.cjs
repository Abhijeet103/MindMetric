// Sequential client-flow regression checks. Run: node scripts/test_cognitive_battery.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

class Element {
  constructor() { this.listeners = {}; this.children = []; this.dataset = {}; this.hidden = false; this.textContent = ''; this.checked = false; }
  addEventListener(name, callback) { (this.listeners[name] ||= []).push(callback); }
  async fire(name) { for (const callback of this.listeners[name] || []) await callback(); }
  replaceChildren() { this.children = []; }
  append(element) { this.children.push(element); }
  focus() {}
  setAttribute() {}
  querySelectorAll() { return []; }
}

async function run() {
  const keys = ['start','intro','runner','question','options','status','consent','adult','benchmark','time','domain','progress','study','skip','finish'];
  const elements = Object.fromEntries(keys.map(key => [key,new Element()]));
  elements.question.parentElement = new Element();
  elements.options.querySelectorAll = () => elements.options.children;
  const root = new Element();
  root.dataset.startUrl = '/start/';
  root.querySelector = selector => {
    if (selector.includes('csrfmiddlewaretoken')) return {value:'csrf-test'};
    if (selector === '[data-pilot-withdraw]' || selector === '[data-pilot-code]') return null;
    return elements[selector.replace('[data-battery-','').replace(']','')];
  };
  root.querySelectorAll = () => [];
  const document = new Element();
  document.querySelector = () => root;
  document.createElement = () => new Element();
  const requests = [], timeouts = new Map();
  let timerId = 0;
  const state = step => ({id:'anonymous-session',status:'active',deadline:new Date(Date.now()+60000).toISOString(),server_now:new Date().toISOString(),url:'/session/',answered:0,total:2,step});
  const memoryStudy = {index:0,domain:'Working memory',kind:'memory',phase:'study',question:'Remember the display',study:'●  △  □',reveal_at:new Date(Date.now()+6000).toISOString()};
  const memoryAnswer = {index:0,domain:'Working memory',kind:'memory',phase:'answer',question:'Choose the remembered order',options:['A','B','C','D']};
  const lesson = {index:1,domain:'Learning ability',kind:'lesson',phase:'answer',question:'Learn this rule',options:[]};
  const transfer = {index:2,domain:'Learning ability',kind:'question',phase:'answer',question:'Apply the rule',options:['A','B','C','D']};
  const responses = [state(memoryStudy),state(memoryAnswer),state(lesson),state(transfer),{id:'anonymous-session',status:'submitted'}];
  const context = {
    document,window:new Element(),performance,AbortController,confirm:()=>true,
    setInterval:()=>1,clearInterval:()=>{},setTimeout:(fn,ms)=>{const id=++timerId;timeouts.set(id,{fn,ms});return id;},clearTimeout:id=>timeouts.delete(id),
    renderCcatSpatialStimulus:()=>{},renderCcatSpatialOption:()=>{},
    fetch:async(url,opts)=> {requests.push({url,body:JSON.parse(opts.body),headers:opts.headers});return {ok:true,json:async()=>responses.shift()};},
  };
  vm.runInNewContext(fs.readFileSync('static/js/cognitive-battery.js','utf8'),context);
  await elements.start.fire('click');
  assert.equal(requests.length,0,'Consent is required');
  elements.consent.checked=true;
  await elements.start.fire('click');
  assert.equal(requests.length,0,'Adult confirmation is required for pilots');
  elements.adult.checked=true;
  elements.benchmark.checked=true;
  await elements.start.fire('click');
  assert.equal(requests[0].body.benchmark_consent,true);
  assert.equal(elements.study.textContent,memoryStudy.study);
  assert.equal(elements.options.children.length,0,'Options are unavailable during exposure');
  assert.equal(elements.skip.hidden,true);
  const reveal = [...timeouts.values()].find(timer=>timer.ms<10000);
  reveal.fn();
  assert.equal(elements.study.textContent,'','Stimulus disappears before the response request completes');
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(requests.at(-1).body.action,'refresh');
  assert.equal(elements.options.children.length,4);
  await elements.options.children[1].onclick();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(requests.at(-1).body.answer,'B');
  assert.equal(requests.at(-1).body.index,0);
  assert.equal(elements.question.textContent,'Learn this rule');
  assert.equal(elements.options.children.length,1,'Lesson offers only continue');
  assert.equal(elements.skip.hidden,true);
  await elements.options.children[0].onclick();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(requests.at(-1).body.action,'continue');
  assert.equal(elements.options.children.length,4);
  assert.equal(elements.skip.hidden,false);
  await elements.options.children[2].onclick();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(requests.at(-1).body.action,'answer');
  assert.equal(requests.at(-1).headers['X-CSRFToken'],'csrf-test');
  assert.equal(elements.runner.hidden,true);
  assert.match(elements.status.textContent,/responses have been received/);
  console.log('Cognitive battery client checks passed: consent, timed exposure, lesson, transfer, sequential answers and completion.');
}
run().catch(error=>{console.error(error);process.exitCode=1;});
