// SPDX-FileCopyrightText: 2026 Maarten Borms
// SPDX-License-Identifier: GPL-3.0-only

async function request(path,method,body,revision) {
  const headers=revision ? {'If-Match':revision} : {};
  const response=await fetch(path,{method,headers,body});
  if(!response.ok)throw Error(await response.text());
  return response.json();
}

const {slots,deleted}=data, result=$('result');
let current='';
function choices(){
  const select=$('slot'), replace=$('replace'), recover=$('deleted');
  select.replaceChildren(new Option('Open league maze…',''));
  replace.replaceChildren(new Option('Replace league maze…',''));
  recover.replaceChildren(new Option('Restore deleted maze…',''));
  for(const [id,s] of Object.entries(slots)){
    const label=id.padStart(4,'0')+' · '+s.title+' · '+s.owner+' · '+s.power;
    select.add(new Option(label,id));
    replace.add(new Option(label,id));
  }
  for(const s of deleted)recover.add(new Option(s.title+' · '+s.owner+' · '+s.power,s.id));
  recover.hidden=!deleted.length;
  select.disabled=!Object.keys(slots).length;
  replace.hidden=!!current || select.disabled;
  select.value=current;
}
function context(id){
  current=id;
  patrolStatus();
  const slot=slots[id];
  choices();
  $('name').readOnly=!!slot;
  $('mode').textContent=slot?'LEAGUE '+id.padStart(4,'0'):'DRAFT';
  $('description').textContent=slot?
    slot.owner+' · '+slot.power+' power · '+(slot.stationary?'Stationary':'Moving')+' face':
    'Private draft. Add it to the league, replace a maze or download a copy.';
  $('settings').hidden=$('publish').hidden=$('reload').hidden=$('delete').hidden=!slot;
  $('restore').hidden=!slot?.custom;
  $('add-maze').textContent=slot?'Add as new maze…':'Add to league…';
  result.textContent='';
}
function openDraft(project){if(load(project))context('');}
function active(id,discard=false){
  const slot=slots[id];
  if(load({format:'ramraid-1',name:slot.title,...(slot.level ?? data.levels[slot.template])},discard))context(id);
  $('slot').value=current;
}
$('slot').onchange=e=>{
  if(e.target.value)active(e.target.value);
  else e.target.value=current;
};
$('reload').onclick=()=>active(current);
async function commit(action){
  const main=document.querySelector('main');
  main.inert=true;
  result.textContent='Saving…';
  try{await action();}
  catch(err){result.textContent=err.message;}
  finally{main.inert=false;}
}
function publish(id,reset=false){
  const s=slots[id];
  const action=reset?'Reset '+s.title+' to its first design and discard edits?':
    current?'Save changes to '+s.title+' for the next download?':'Replace '+s.title+' with “'+map.name+'”?';
  if(!confirm(action+' Title, owner, power and face movement stay the same.'))return;
  return commit(async()=>{
    const bytes=reset?undefined:exportMap(map).bytes;
    slots[id]=await request('/slots/'+id,reset?'DELETE':'PUT',bytes,s.revision);
    active(id,true);
    result.textContent=s.title+' saved for the next raid.';
  });
}
$('publish').onclick=()=>publish(current);
$('restore').onclick=()=>publish(current,true);
$('replace').onchange=e=>{
  const id=e.target.value;
  e.target.value='';
  if(id)return publish(id);
};
$('delete').onclick=()=>{
  const s=slots[current];
  if(!confirm('Delete '+s.title+' from the league? '+s.owner+' loses '+s.power+
    ' power. Pending raids expire. You can restore the saved maze later.'))return;
  return commit(async()=>{
    deleted.push(await request('/mazes/'+current,'DELETE',undefined,s.revision));
    delete slots[current];
    context('');
    result.textContent=s.title+' deleted. The design is still open as a draft.';
  });
};
$('deleted').onchange=e=>{
  const s=deleted.find(item=>String(item.id)===e.target.value);
  e.target.value='';
  if(!s || !confirm('Restore '+s.title+' to '+s.owner+' with '+s.power+' power?'))return;
  return commit(async()=>{
    const {key,slot}=await request('/deleted/'+s.id+'/restore','POST');
    deleted.splice(deleted.indexOf(s),1);
    slots[key]=slot;
    choices();
    result.textContent=s.title+' restored. Open it from the league list.';
  });
};

const dialog=$('create-maze'), owner=$('create-owner'), title=$('create-title');
let editing=false;
function playerOptions(select,placeholder,exclude){
  select.replaceChildren(new Option(placeholder,''));
  for(const p of data.players)if(p.id!==exclude)select.add(new Option(p.name+' ('+p.id+')',p.id));
}
function mazeDialog(edit){
  editing=edit;
  const s=edit?slots[current]:null;
  $('maze-heading').textContent=edit?'Edit maze settings':'Add a league maze';
  $('maze-note').textContent=edit?
    'Changes update league power immediately and expire pending raids. Layout edits remain separate.':
    'Save the current design in a new slot. The selected owner gains the maze’s power immediately.';
  $('confirm-add').textContent=edit?'Save settings':'Add maze';
  playerOptions(owner,'Choose a raider…');
  title.value=edit?s.title:current?'':map.name.slice(0,32);
  owner.value=s?.owner_id||'';
  $('create-power').value=s?.power||110;
  $('create-stationary').checked=!!s?.stationary;
  $('create-error').textContent='';
  dialog.showModal();
  title.select();
}
$('add-maze').onclick=()=>mazeDialog(false);
$('settings').onclick=()=>mazeDialog(true);

async function submitDialog(box,error,action){
  const controls=[...box.querySelectorAll('button,input,select')].filter(el=>!el.disabled);
  try{
    controls.forEach(el=>el.disabled=true);
    box.oncancel=e=>e.preventDefault();
    error.textContent='Saving…';
    await action();
    box.close();
  }catch(err){error.textContent=err.message;}
  finally{controls.forEach(el=>el.disabled=false);box.oncancel=null;}
}
$('cancel-add').onclick=()=>dialog.close();
$('create-form').onsubmit=e=>{
  e.preventDefault();
  const params=new URLSearchParams({title:title.value, owner:owner.value, power:$('create-power').value,
    stationary:$('create-stationary').checked?'1':'0'});
  return submitDialog(dialog,$('create-error'),async()=>{
    const {key,slot}=editing?
      await request('/mazes/'+current+'/settings','POST',params,slots[current].revision):
      await request('/slots?'+params,'POST',exportMap(map).bytes);
    slots[key]=slot;
    if(editing){
      // A settings change must not publish, discard or undo a layout edit.
      for(const design of [map,...past,...future])design.name=slot.title;
      saved=JSON.stringify({...JSON.parse(saved),name:slot.title});
      context(key);
      refresh();
      result.textContent='Settings saved.'+(dirty()?' Layout edits are still unsaved.':'');
    }else{
      active(key,true);
      result.textContent=slot.title+' added to the league. '+slot.owner+' gains '+slot.power+' power.';
    }
  });
};

const playersDialog=$('players'), list=$('player-list'), kind=$('player-kind');
function subscriberField(){
  const human=kind.value==='human';
  $('subscriber-label').hidden=!human;
  $('subscriber').required=human&&!list.value;
  $('subscriber').disabled=!human;
  $('subscriber-note').textContent=list.value?'Leave blank to keep the current ID. Changing it moves login access and expires pending raids.':
    'Enter the ID from the CD-i settings, e.g. 12345. The Pi adds the cdo prefix.';
}
function playerForm(){
  const p=data.players.find(item=>item.id===list.value);
  $('player-summary').textContent=p?p.owned+' mazes · '+p.power+' power · '+p.archived+' deleted mazes':
    'New players start with no mazes and zero power.';
  kind.value=p&&!p.computer?'human':'computer';
  kind.disabled=!!p;
  $('player-name').value=p?.name||'';
  $('player-face').value=p?.face||'Chris';
  $('subscriber').value='';
  subscriberField();
  $('save-player').textContent=p?'Save player':'Add player';
  $('remove-player').hidden=!p;
  $('successor-label').hidden=!p||!(p.owned||p.archived);
  playerOptions($('successor'),'Choose a new owner…',p?.id);
  $('player-error').textContent='';
}
$('manage').onclick=()=>commit(async()=>{
  Object.assign(data,await request('/players','GET'));
  playerOptions(list,'+ Add player');
  playerForm();
  playersDialog.showModal();
  result.textContent='';
});
list.onchange=playerForm;
kind.onchange=subscriberField;
$('close-players').onclick=()=>playersDialog.close();
function savePlayer(remove){
  const id=list.value;
  const p=data.players.find(item=>item.id===id);
  const next=data.players.find(item=>item.id===$('successor').value);
  if(remove){
    if((p.owned||p.archived)&&!next){
      $('player-error').textContent='Choose who receives the mazes first.';
      return;
    }
    if(!confirm('Delete '+p.name+' permanently? '+(next?'Transfer their mazes to '+next.name+'. ':'')+
      'Pending raids expire. Past results stay in the league history.'))return;
  }
  const fields=remove?{successor:next?.id||''}:{name:$('player-name').value,face:$('player-face').value,
    kind:kind.value,subscriber:kind.value==='human'?$('subscriber').value:''};
  return submitDialog(playersDialog,$('player-error'),async()=>{
    const response=await request('/players'+(id?'/'+id:''),'POST',new URLSearchParams(fields),data.revision);
    data.players=response.players;
    data.revision=response.revision;
    deleted.splice(0,deleted.length,...response.deleted);
    let stale=false;
    for(const [key,change] of Object.entries(response.changed)){
      if(slots[key]?.revision===change.previous)slots[key]=change.slot;
      else stale=true;
    }
    context(current);
    result.textContent=(remove?'Player deleted.':id?'Player updated.':'Player added.')+
      (stale?' Save any draft and reload to see other league changes.':'');
  });
}
$('player-form').onsubmit=e=>{e.preventDefault();return savePlayer(false);};
$('remove-player').onclick=()=>savePlayer(true);
if(slots['101'])active('101');
else openDraft(blank());
