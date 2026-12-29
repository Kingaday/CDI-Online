// The generated offline editor has no league or network controls.
async function request(path,method,body,revision) {
  const headers=revision ? {'If-Match':revision} : {};
  const response=await fetch(path,{method,headers,body});
  if(!response.ok)throw Error(await response.text());
  return response.json();
}
if(data.slots){
  const slots=data.slots, select=$('slot'), result=$('result');
  $('league').hidden=false;
  $('open').textContent='Open JSON / .map';
  $('file').accept+=',.map';
  function caption(id){
    return '0'+id+' · '+slots[id].title+(slots[id].custom?' (custom)':'');
  }
  for(const id of Object.keys(slots))select.add(new Option(caption(id),id));
  let current='101';
  function active(id,discard=false){
    const slot=slots[id];
    if(!discard && map && dirty() && !confirm('Discard unsaved edits and load '+slot.title+'?')){
      select.value=current;return;
    }
    current=select.value=id;
    load({format:'ramraid-1',name:slot.title,...slot.level},true);
    $('restore').disabled=!slot.custom;
    result.textContent='';
  }
  select.onchange=()=>active(select.value);
  $('reload').onclick=()=>active(current);
  async function publish(restore){
    const id=current, slot=slots[id], snapshot=JSON.stringify(map);
    try {
      const bytes=restore ? undefined : exportMap(map).bytes;
      const action=restore?'Restore the original '+slot.title+' and discard local edits?':
        'Replace '+slot.title+' with “'+map.name+'” for all owners?';
      if(!confirm(action+' League titles, ownership and power stay unchanged.'))return;
      $('league').inert=true;
      result.textContent='Saving…';
      slots[id]=await request('/slots/'+id,restore?'DELETE':'PUT',bytes,slot.revision);
      select.selectedOptions[0].textContent=caption(id);
      $('restore').disabled=!slots[id].custom;
      if(JSON.stringify(map)===snapshot){
        if(restore)active(id,true);
        else {saved=snapshot;refresh();}
      }
      result.textContent=slot.title+(restore?' restored.':' published.')+' Ready for the next ranked download.';
    }catch(err){result.textContent='Cannot save. '+err.message;}
    finally{$('league').inert=false;}
  }
  $('publish').onclick=()=>publish(false);
  $('restore').onclick=()=>publish(true);
  active(current);
}
