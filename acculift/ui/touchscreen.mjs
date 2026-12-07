// Interpolate acknowledged samples; never predict a position or pass a limit.
export function samplePosition(samples, at) {
  if (!samples.length) return {a:0,b:0};
  if (at <= samples[0].at) return samples[0];
  for (let i=1;i<samples.length;i++) {
    const right=samples[i],left=samples[i-1];
    if (at<=right.at) {
      const t=Math.max(0,Math.min(1,(at-left.at)/Math.max(.001,right.at-left.at)));
      return {a:left.a+(right.a-left.a)*t,b:left.b+(right.b-left.b)*t};
    }
  }
  return samples[samples.length-1];
}
export function addSample(samples,next,snap=false) {
  if(snap||!samples.length||next.at-samples[samples.length-1].at>1000) return [next];
  return [...samples.slice(-20),next];
}
function gcd(a,b){return b?gcd(b,a%b):a;}
export function heightText(mm,metric,fractional) {
  if(metric)return mm.toFixed(3);
  const inches=mm/25.4;
  if(!fractional)return inches.toFixed(4);
  const ticks=Math.round(Math.abs(inches)*64),whole=Math.floor(ticks/64),rest=ticks%64;
  const divisor=gcd(rest,64),fraction=rest?`${rest/divisor}/${64/divisor}`:'';
  return `${inches<0&&ticks?'−':''}${whole?whole+(fraction?' ':''):''}${fraction||(!whole?'0':'')}`;
}
const settingLabels={travel_mm:'Travel · mm',max_speed_mm_s:'Maximum speed · mm/s',home_speed_mm_s:'Home speed · mm/s',probe_speed_mm_s:'Probe speed · mm/s',skew_tolerance_mm:'Skew limit · mm',probe_contact_mm:'Probe contact · mm',plate_thickness_mm:'Plate thickness · mm'};

export default function({parentElement,data,setTriggerValue}) {
  const root=parentElement.querySelector('#workspace');
  if(!root||!data)return;
  const q=s=>root.querySelector(s),all=s=>root.querySelectorAll(s);
  const text=(s,value)=>{q(s).textContent=value;};
  // Retain the same scene, input fields, page and sample history across updates.
  const view=root._acculiftView||={history:[],data:null,selected:null,page:'control',increment:'0.10'};
  const previous=view.data;
  view.data=data;
  view.send=payload=>setTriggerValue('command',payload);
  const reduced=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const snap=!data.live||data.estop||data.mode==='ESTOP'||data.fault||reduced||
    (previous&&(previous.epoch!==data.epoch||previous.live!==data.live));
  view.history=addSample(view.history,{at:performance.now(),a:data.a,b:data.b},snap);
  const fmt=mm=>heightText(mm,data.metric,data.fractional),unit=data.metric?'mm':'in';
  const blocked=data.moving||data.router||!!data.fault||data.mode==='ESTOP';
  const positioningBlocked=blocked||!data.homed;
  const disabled=(s,value)=>{q(s).disabled=!!value;};
  function showPage(page){
    view.page=page;
    all('.page').forEach(el=>{el.hidden=el.id!==`page-${page}`;});
    all('[data-page]').forEach(el=>{el.classList.toggle('active',el.dataset.page===page);el.setAttribute('aria-current',el.dataset.page===page?'page':'false');});
  }
  function updateIncrements(){
    const options=data.metric?['0.01','0.10','1.00','5.00']:['1/64','1/32','1/16','1/8'];
    const signature=data.metric?'metric':'imperial';
    if(view.incrementUnits!==signature){
      q('#increments').replaceChildren();view.increment=data.metric?'0.10':'1/64';
      for(const value of options){const b=document.createElement('button');b.dataset.increment=value;b.textContent=value;q('#increments').append(b);}
      view.incrementUnits=signature;
    }
    all('[data-increment]').forEach(el=>{const active=el.dataset.increment===view.increment;el.classList.toggle('active',active);el.setAttribute('aria-pressed',String(active));});
  }
  updateIncrements();
  ['#lower','#raise','#set-zero','#go-zero','#move','#cal-go-zero','#probe'].forEach(s=>disabled(s,positioningBlocked));
  disabled('#home',blocked);disabled('#stop-motion',!data.moving);disabled('#abort',!data.moving);
  disabled('#router-start',positioningBlocked);disabled('#router-stop',!data.router);
  disabled('#settings-apply',blocked);disabled('#speed-apply',data.moving);
  disabled('#dust-hold',data.mode==='ESTOP'||data.mode==='FAULT');
  disabled('#release',!data.estop);disabled('#reset',data.estop||data.moving||data.router);
  disabled('#preset-delete',!view.selected);
  const message=data.error?data.notice:data.fault?data.fault:data.mode==='ESTOP'?'E-stop latched · Release, reset and home':data.mode==='HOMING'?'Homing to lower limit…':!data.homed?'Home the lift before positioning · Calibrate → Home lift':'Ready · All positions are simulated';
  text('#message',message);q('#message').className=data.error||data.fault||data.mode==='ESTOP'?'error':!data.homed?'warning':'';
  text('#height-unit',unit);text('#nav-unit',unit);text('#increment-unit',unit);all('.unit-label').forEach(el=>{el.textContent=unit;});
  text('#mode',data.homed?data.mode:data.moving?data.mode:'NOT HOMED');
  text('#target-label',data.target===null?'Work position':`Target ${fmt(data.target-data.zero)} ${unit}`);
  text('#router-state',data.router?'⏻ ON':'⏻ OFF');
  text('#dust-state',data.dust?data.dust_remaining>0?`◌ ON · ${data.dust_remaining.toFixed(1)} s purge`:'◌ ON':'◌ OFF');
  text('#environment',`${data.temperature.toFixed(1)} °C | ${data.humidity.toFixed(0)}% RH`);text('#mechanism-mode',data.mode);
  text('#lower-switch',`Lower · ${data.lower?'ACTIVE':'clear'}`);text('#upper-switch',`Upper · ${data.upper?'ACTIVE':'clear'}`);text('#home-state',data.homed?'✓ Homed':'Not homed');
  text('#probe-help',`Rise to ${data.settings.probe_contact_mm} mm at ${data.settings.probe_speed_mm_s} mm/s. Plate thickness ${data.settings.plate_thickness_mm} mm.`);
  text('#dust-hold',data.dust_hold?'Release dust hold':'Hold dust on');
  text('#sync-label',data.skew>data.settings.skew_tolerance_mm?`Motor difference · ${data.skew.toFixed(3)} mm`:'Motors synchronized');
  q('.sync-state').style.color=data.skew>data.settings.skew_tolerance_mm?'#ff929a':'#74bda6';
  q('#lower-light').setAttribute('fill',data.lower?'#75d9b0':'#415362');q('#upper-light').setAttribute('fill',data.upper?'#75d9b0':'#415362');
  const signature=JSON.stringify(data.settings);
  if(view.settingsSignature!==signature){
    q('#settings-grid').replaceChildren();
    for(const [key,label]of Object.entries(settingLabels)){
      const field=document.createElement('label');field.textContent=label;
      const input=document.createElement('input');input.type='number';input.step='0.1';input.value=data.settings[key];input.dataset.setting=key;input.setAttribute('aria-label',label);
      field.append(input);q('#settings-grid').append(field);
    }
    view.settingsSignature=signature;
  }
  if(!previous||previous.speed!==data.speed)q('#speed').value=data.speed;
  q('#speed').max=data.settings.max_speed_mm_s;
  const presetSignature=JSON.stringify([data.presets,data.unit]);
  if(view.presetSignature!==presetSignature){
    if(!(view.selected in data.presets))view.selected=null;
    q('#preset-list').replaceChildren();
    for(const [name,value]of Object.entries(data.presets)){
      const row=document.createElement('div');row.className='preset-item';row.dataset.preset=name;
      const select=document.createElement('button');select.dataset.selectPreset=name;
      const nameEl=document.createElement('span');nameEl.textContent=name;
      const valueEl=document.createElement('small');valueEl.textContent=`${fmt(value)} ${unit}`;select.append(nameEl,valueEl);
      const recall=document.createElement('button');recall.dataset.recallPreset=name;recall.textContent='↗';recall.setAttribute('aria-label',`Recall ${name}`);
      row.append(select,recall);q('#preset-list').append(row);
    }
    view.presetSignature=presetSignature;
  }
  all('[data-recall-preset]').forEach(el=>{el.disabled=positioningBlocked;});
  all('[data-preset]').forEach(el=>el.classList.toggle('selected',el.dataset.preset===view.selected));
  const status=[['Machine height',`${fmt((data.a+data.b)/2)} ${unit}`],['Work zero',`${fmt(data.zero)} ${unit}`],['Motor difference',`${data.skew.toFixed(3)} mm`],['Reference',data.homed?'HOMED':'NOT HOMED'],['Lower switch',data.lower?'ACTIVE':'clear'],['Upper switch',data.upper?'ACTIVE':'clear'],['Motion speed',`${data.speed} mm/s`],['Simulation time',`${data.time.toFixed(1)} s`]];
  q('#status-grid').replaceChildren(...status.map(([label,value])=>{const cell=document.createElement('div');cell.className='status-cell';const title=document.createElement('span');title.textContent=label;const strong=document.createElement('strong');strong.textContent=value;cell.append(title,strong);return cell;}));
  text('#status-fault',data.fault||(data.mode==='ESTOP'?'E-stop latched · All outputs off':'All positions and readings are simulated.'));
  if(previous&&previous.unit!==data.unit){q('#target').value=data.metric?'10':'1/4';q('#preset-value').value=data.metric?'6':'1/4';}
  root.onclick=event=>{
    const b=event.target.closest('button');if(!b||b.disabled)return;
    if(b.dataset.page){showPage(b.dataset.page);return;}
    if(b.dataset.increment){view.increment=b.dataset.increment;updateIncrements();return;}
    if(b.dataset.selectPreset!==undefined){
      view.selected=b.dataset.selectPreset;q('#preset-name').value=view.selected;
      const mm=view.data.presets[view.selected];q('#preset-value').value=view.data.metric?String(mm):String(mm/25.4);
      all('[data-preset]').forEach(el=>el.classList.toggle('selected',el.dataset.preset===view.selected));q('#preset-delete').disabled=false;return;
    }
    if(b.dataset.recallPreset!==undefined){view.send({action:'preset_recall',value:b.dataset.recallPreset});return;}
    const action=b.dataset.action,payload={action};
    if(action==='raise'||action==='lower'){payload.action='jog';payload.value=`${action==='lower'?'-':''}${view.increment}`;}
    else if(action==='move')payload.value=q('#target').value;
    else if(action==='speed')payload.value=q('#speed').value;
    else if(action==='preset_save'){payload.name=q('#preset-name').value;payload.value=q('#preset-value').value;}
    else if(action==='capture')payload.name=q('#preset-name').value;
    else if(action==='preset_delete')payload.value=view.selected;
    else if(action==='settings')payload.value=Object.fromEntries([...all('[data-setting]')].map(el=>[el.dataset.setting,Number(el.value)]));
    if(action)view.send(payload);
  };
  showPage(view.page);
  function resize(){q('#screen').style.zoom=String(q('.screen-wrap').clientWidth/800);}
  const observer=new ResizeObserver(resize);observer.observe(q('.screen-wrap'));resize();
  const onVisibility=()=>{view.history=[{at:performance.now(),a:view.data.a,b:view.data.b}];};
  document.addEventListener('visibilitychange',onVisibility);
  let frame;
  function animate(now){
    const d=view.data,pose=samplePosition(view.history,now-(d.live&&!reduced?160:0));
    text('#height',heightText((pose.a+pose.b)/2-d.zero,d.metric,d.fractional));
    text('#motor-a-value',`${heightText(pose.a,d.metric,d.fractional)} ${d.metric?'mm':'in'}`);text('#motor-b-value',`${heightText(pose.b,d.metric,d.fractional)} ${d.metric?'mm':'in'}`);
    const yA=254-pose.a/d.settings.travel_mm*140,yB=254-pose.b/d.settings.travel_mm*140;
    q('#motor-a').setAttribute('transform',`translate(0 ${yA})`);q('#motor-b').setAttribute('transform',`translate(0 ${yB})`);
    q('#bridge').setAttribute('d',`M58 ${yA}L242 ${yB}`);q('#router-body').setAttribute('transform',`translate(0 ${(yA+yB)/2})`);
    const stale=now-view.history[view.history.length-1].at>1200;
    text('#connection',!d.live?'PAUSED':stale?'WAITING':'LIVE');q('.connection-dot').style.background=!d.live||stale?'#c39c63':'#73c6ac';
    frame=requestAnimationFrame(animate);
  }
  frame=requestAnimationFrame(animate);
  return ()=>{cancelAnimationFrame(frame);observer.disconnect();document.removeEventListener('visibilitychange',onVisibility);root.onclick=null;};
}
