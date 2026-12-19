// ZenCode loader template — shared by the app.asar injector (zencode_asar.py) and
// the Electron shim (zencode_shim/main.js). Os placeholders ZENCODE_BASE/ZENCODE_TOKEN
// (com prefixo de dois underscores em cada lado) são substituídos por valores
// JSON.stringify() antes da execução — não os cite literalmente nos
// comentários: o injector troca apenas a 1ª ocorrência de cada um.
(function(){
if(window.__zencodeLoaderStarted)return;window.__zencodeLoaderStarted=true;
var base=__ZENCODE_BASE__,tok=__ZENCODE_TOKEN__;
window.__ZENCODE_TOKEN__=tok;
var origFetch=window.fetch;
if(typeof origFetch==='function'&&!origFetch.__zencodeWrapped){
var wf=function(input,init){
try{
var reqUrl=typeof input==='string'?input:(input&&typeof input.url==='string'?input.url:String(input||''));
if(reqUrl.indexOf(base)===0){
var nextInit=Object.assign({},init||{});
var hdrs=new Headers(nextInit.headers||(input&&input.headers)||undefined);
hdrs.set('X-ZenCode-Token',tok);
nextInit.headers=hdrs;
return origFetch.call(this,input,nextInit);}
}catch(e){}
return origFetch.apply(this,arguments);
};
wf.__zencodeWrapped=true;window.fetch=wf;
}
function load(n){
if(window.__zencodeMounted)return;
var s=document.createElement('script');
s.id='zencode-runtime-script';s.async=true;
s.src=base+'/zencode.js?t='+encodeURIComponent(tok)+'&v=zencode1';
s.onload=function(){window.__zencodeMounted=true;};
s.onerror=function(){s.remove();if(n<15)setTimeout(function(){load(n+1);},2000);};
document.head.appendChild(s);
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',function(){load(0);});
else load(0);
})();
