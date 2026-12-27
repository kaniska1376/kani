const $=id=>document.getElementById(id);
let token=sessionStorage.getItem('token')||'', user=sessionStorage.getItem('name')||'', balls=[], last=0, nextPred=null, toastTimer;
async function api(path,data){const r=await fetch('/api/'+path,{method:data?'POST':'GET',headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},...(data?{body:JSON.stringify(data)}:{})});const j=await r.json();if(!r.ok)throw Error(j.error||'Request failed');return j}
function toast(s){$('toast').textContent=s;$('toast').style.display='block';clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').style.display='none',3500)}
function account(){ $('accountBtn').textContent=token?(user||'Account'):'Sign in' }
$('accountBtn').onclick=()=>{if(token){if(confirm('Sign out of your account?')){token='';user='';sessionStorage.removeItem('token');sessionStorage.removeItem('name');account();toast('Signed out')}}else $('authDialog').showModal()};
$('closeAuth').onclick=()=>$('authDialog').close();
$('authForm').onsubmit=async e=>{e.preventDefault();const mode=e.submitter?.value||'login';try{const j=await api('auth/'+mode,{name:$('name').value,email:$('email').value,password:$('password').value});token=j.token;user=j.name;sessionStorage.setItem('token',token);sessionStorage.setItem('name',user);$('password').value='';$('notice').textContent='';$('authDialog').close();account();toast('Signed in as '+user)}catch(e){$('notice').textContent=e.message}};
function render(){const b=balls.at(-1);if(!b)return;const a=balls.filter(x=>x.innings===b.innings),total=a.reduce((s,x)=>s+x.runs,0), count=a.length;
$('score').textContent=total+' runs';$('detail').textContent='Innings '+b.innings+' · '+Math.floor(count/6)+'.'+count%6+' overs';$('rate').textContent=count?(total*6/count).toFixed(2):'—';
$('balls').replaceChildren(...a.slice(-12).map(x=>{const s=document.createElement('span');s.textContent=x.runs;s.className=x.runs===6?'six':x.runs===4?'boundary':'';s.title='Over '+(x.over_no+1)+', ball '+x.ball;return s}));
const n=balls.length;let i=Math.floor(n/120)+1,o=Math.ceil((n%120)/6);if(o>=20){i++;o=0}const key=i+':'+o;if(nextPred?.key!==key){document.querySelectorAll('[data-bucket]').forEach(x=>x.classList.remove('selected'))}nextPred={innings:i,over:o,key};$('next').textContent='Innings '+i+' · Over '+(o+1)+' · Choose a runs bucket';}
document.querySelectorAll('[data-bucket]').forEach(btn=>btn.onclick=async()=>{if(!token){$('authDialog').showModal();return}try{const p=nextPred||{innings:1,over:0};await api('matches/demo/predictions',{innings:p.innings,over:p.over,bucket:btn.dataset.bucket});document.querySelectorAll('[data-bucket]').forEach(x=>x.classList.toggle('selected',x===btn));toast('Prediction saved');refresh()}catch(e){toast(e.message)}});
$('chatForm').onsubmit=async e=>{e.preventDefault();if(!token){$('authDialog').showModal();return}try{await api('matches/demo/chat',{text:$('message').value});$('message').value='';refresh();toast('Message sent')}catch(e){toast(e.message)}};
$('askForm').onsubmit=async e=>{e.preventDefault();$('answer').textContent='Checking match data…';try{$('answer').textContent=(await api('matches/demo/ask',{question:$('question').value})).answer}catch(e){$('answer').textContent=e.message}};
async function refresh(){try{const [l,c]=await Promise.all([api('matches/demo/leaderboard'),api('matches/demo/chat')]);const ranks=l.leaderboard.slice(0,10).map((x,i)=>{const p=document.createElement('div');p.className='rank';const m=document.createElement('span');m.className='medal';m.textContent=i+1;const name=document.createElement('span');name.textContent=x.name;const score=document.createElement('strong');score.textContent=x.score+' pts';p.append(m,name,score);return p});if(!ranks.length){const p=document.createElement('p');p.className='empty';p.textContent='No predictions yet. Be the first on the board.';ranks.push(p)}$('leader').replaceChildren(...ranks);
const messages=c.messages.map(x=>{const p=document.createElement('p');const b=document.createElement('b');b.textContent=x.name+': ';p.append(b,document.createTextNode(x.text));return p});if(!messages.length){const p=document.createElement('p');p.textContent='No messages yet. Start the conversation.';messages.push(p)}const box=$('messages');const bottom=box.scrollHeight-box.scrollTop-box.clientHeight<35;box.replaceChildren(...messages);if(bottom)box.scrollTop=box.scrollHeight;
}catch(e){}}
function connect(){const ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/ws?matchId=demo&since='+last);ws.onopen=()=>$('status').textContent='● Connected';ws.onmessage=e=>{try{const b=JSON.parse(e.data).ball;if(b&&b.seq>last){balls.push(b);last=b.seq;render()}}catch(err){}};ws.onclose=()=>{$('status').textContent='Reconnecting';setTimeout(connect,1800)};ws.onerror=()=>ws.close()}
account();connect();refresh();setInterval(refresh,4000);
let insightBusy=false;
async function updateInsights(){
 if(insightBusy)return;insightBusy=true;
 try{
  const d=await api('matches/demo/insights');
  $('boundaries').textContent=d.boundaries;$('dots').textContent=d.dots;
  const max=Math.max(12,...d.overs.map(x=>x.runs));
  const bars=d.overs.map(x=>{const el=document.createElement('div');el.className='momentum-col';el.title='Over '+x.over+': '+x.runs+' runs';const bar=document.createElement('span');bar.style.height=Math.max(3,100*x.runs/max)+'%';const label=document.createElement('small');label.textContent=x.over;el.append(bar,label);return el});
  $('momentum').replaceChildren(...bars);
 }catch(e){}finally{insightBusy=false}
}
updateInsights();setInterval(updateInsights,5000);

let historyBusy=false;
async function syncPick(){
 if(!token||!nextPred||historyBusy)return;
 const key=nextPred.key, session=token;historyBusy=true;
 try{
  const d=await api('matches/demo/my-predictions');
  if(session!==token||key!==nextPred?.key)return;
  const pick=d.predictions.find(p=>p.innings===nextPred.innings&&p.over_no===nextPred.over);
  document.querySelectorAll('[data-bucket]').forEach(b=>b.classList.toggle('selected',!!pick&&b.dataset.bucket===pick.bucket));
  $('pickHistory').textContent=pick?'Your pick: '+pick.bucket+' runs · locked in':d.predictions.length+' previous picks';
 }catch(e){}finally{historyBusy=false}
}
setInterval(syncPick,3000);syncPick();
