// SPDX-FileCopyrightText: 2026 Maarten Borms
// SPDX-License-Identifier: GPL-3.0-only

// One browser audio context per playtest. No audio passes over the modem link.
function playAudio(available){
  if(!available||(!available.effects&&!available.tracks.length))return;
  const track=$('play-track'),volume=$('music-volume'),effects=$('effects-volume');
  const status=$('audio-status');
  $('play-audio').hidden=false;
  $('effects-label').hidden=!available.effects;
  $('track-label').hidden=volume.hidden=!available.tracks.length;
  if(!track.options.length){
    for(const id of available.tracks){
      track.add(new Option(id>=1&&id<=4?'Game '+id:'Extra '+({0:1,5:2,6:3})[id],String(id)));
    }
    track.add(new Option('Off',''));
  }
  status.textContent='';
  let context;
  try{
    context=new AudioContext();
  }catch{
    status.textContent='Audio unavailable in this browser.';
    return;
  }
  const music=context.createGain(),fx=context.createGain();
  music.connect(context.destination);fx.connect(context.destination);
  let closed=false,paused=false,ended=false,source,loading;
  const sounds=[],active=new Set(),session=new AbortController();
  function report(message){
    if(!closed)status.textContent=message;
  }
  function resume(){
    context.resume().catch(()=>report('Click a volume control to enable audio.'));
  }
  function levels(){
    music.gain.value=Number(volume.value)/100;
    fx.gain.value=Number(effects.value)/100;
    if(!paused)resume();
  }
  volume.oninput=effects.oninput=levels;
  levels();

  async function loadEffects(){
    const response=await fetch('/audio/effects.json',{signal:session.signal});
    if(!response.ok)throw Error();
    const bank=await response.json();
    await Promise.all(bank.map(async(encoded,id)=>{
      const bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0));
      sounds[id]=await context.decodeAudioData(bytes.buffer);
    }));
  }
  if(available.effects)loadEffects().catch(()=>report('Effects unavailable.'));

  function stopMusic(){
    loading?.abort();
    source?.stop();source=null;
  }
  async function select(){
    stopMusic();
    if(!track.value||closed||ended)return;
    const controller=loading=new AbortController();
    try{
      const response=await fetch('/audio/track'+track.value+'.mp3',{signal:controller.signal});
      if(!response.ok)throw Error();
      const buffer=await context.decodeAudioData(await response.arrayBuffer());
      if(controller.signal.aborted)return;
      source=context.createBufferSource();
      source.buffer=buffer;source.loop=true;source.connect(music);source.start();
    }catch{
      if(!controller.signal.aborted)report('Music unavailable.');
    }
  }
  track.onchange=()=>{if(!paused)resume();select();$('screen').focus();};
  volume.onchange=effects.onchange=()=>$('screen').focus();
  return {
    start:select,
    sound(id){
      if(!sounds[id]||closed||paused||!fx.gain.value)return;
      const node=context.createBufferSource();
      node.buffer=sounds[id];node.connect(fx);
      active.add(node);node.onended=()=>active.delete(node);node.start();
    },
    sync(freeze,finished){
      if(finished!==ended){
        ended=finished;
        if(ended)stopMusic();else select();
      }
      if(paused===freeze)return;
      paused=freeze;
      if(paused)context.suspend();else resume();
    },
    restart(){for(const node of active)node.stop();},
    close(){
      closed=true;session.abort();stopMusic();
      track.onchange=volume.onchange=effects.onchange=volume.oninput=effects.oninput=null;
      context.close();
    }
  };
}
