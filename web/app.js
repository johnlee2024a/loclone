const $=id=>document.getElementById(id);
async function api(path,body){const r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});const d=await r.json();if(!r.ok)throw new Error(d.error||r.status);return d;}
document.querySelectorAll('#tabs button').forEach(b=>b.onclick=()=>{
  document.querySelectorAll('#tabs button').forEach(x=>x.classList.remove('active'));
  document.querySelectorAll('.tab').forEach(x=>x.classList.remove('active'));
  b.classList.add('active');$('tab-'+b.dataset.tab).classList.add('active');});
$('apiHint').textContent=location.origin+'/v1';

async function loadHardware(){try{const h=await api('/api/hardware');
  const g=h.gpus.length?h.gpus.map(g=>`${g.name}（${g.vram_gb??'?'} GB 显存，${g.vendor}）`).join('<br>'):'未检测到独显，将用 CPU';
  $('hw').innerHTML=`<table><tr><td>系统</td><td>${h.os}</td></tr>
  <tr><td>显卡</td><td>${g}</td></tr><tr><td>CPU</td><td>${h.cpu.name} · ${h.cpu.cores_logical} 线程</td></tr>
  <tr><td>内存</td><td>${h.ram_gb} GB</td></tr><tr><td>硬盘可用</td><td>${h.disk_free_gb} / ${h.disk_total_gb} GB</td></tr></table>`;
  $('backend').value=h.suggested_backend;
  const cls=f=>f==='流畅'?'fit-ok':(f==='不推荐'?'fit-no':'fit-mid');
  $('recs').innerHTML='<table><tr><th>参数</th><th>Q4体积</th><th>适配</th><th>放置</th><th>估算速度</th><th>说明</th></tr>'+
    h.recommendations.tiers.map(t=>`<tr><td>${t.params_b}B</td><td>${t.size_gb} GB</td>
    <td class="${cls(t.fit)}">${t.fit}</td><td>${t.placement}</td>
    <td>${t.est_tok_s?t.est_tok_s+' tok/s':'—'}</td><td>${t.desc}</td></tr>`).join('')+
    `</table><p class="hint">${h.recommendations.note}</p>`;
}catch(e){$('hw').textContent='检测失败: '+e.message;}}

async function loadEngine(){try{const s=await api('/api/engine/status');
  $('engineInfo').innerHTML=`引擎：${s.installed?'已安装 '+s.bin:'未安装'}；模型：${s.running?s.model+' 运行中（端口 '+s.port+'）':'未启动'}`;
  const b=$('engineBadge');b.textContent=s.running?'● '+s.model:'引擎未启动';b.className='badge'+(s.running?' on':'');
}catch(e){}}
async function installEngine(){await api('/api/engine/install',{backend:$('backend').value});pollJobs();}
async function stopEngine(){await api('/api/engine/stop',{});loadEngine();}
async function pollJobs(){const {jobs}=await api('/api/jobs');
  $('jobs').innerHTML=jobs.map(j=>`<div>${j.dest.split(/[\\/]/).pop()} ${j.status}
   ${j.percent!=null?`<progress value="${j.percent}" max="100"></progress> ${j.percent}% ${j.speed}`:''}
   ${j.error||''}</div>`).join('');
  loadModels();loadEngine();
  if(jobs.some(j=>j.status==='running'))setTimeout(pollJobs,1500);}

async function loadModels(){const d=await api('/api/models/local');
  $('localModels').innerHTML=d.models.length?'<table><tr><th>模型</th><th>大小</th><th></th></tr>'+
   d.models.map(m=>`<tr><td>${m.name}</td><td>${m.size_gb} GB</td><td>
   <button onclick="startModel('${m.path.replace(/\\/g,'\\\\')}')">启动</button>
   <button onclick="delModel('${m.name}')">删除</button></td></tr>`).join('')+'</table>':'暂无模型，去下面推荐/搜索下载。';
  $('curated').innerHTML='<table><tr><th>模型</th><th>参数</th><th>说明</th><th></th></tr>'+
   d.curated.map(c=>`<tr><td>${c.name}</td><td>${c.params_b}B</td><td>${c.desc}</td>
   <td><button onclick="showFiles('${c.repo}')">查看量化版本</button></td></tr>`).join('')+'</table><div id="fileList"></div>';}
async function startModel(path){try{const d=await api('/api/models/use',{model:path});
  alert('模型启动中（'+(d.auto?d.auto.fit+'，ngl='+d.auto.gpu_layers+'，上下文 '+d.auto.ctx:'')+'），稍等几秒去聊天页');loadEngine();}catch(e){alert(e.message);}}
async function scanExisting(){$('scanInfo').textContent='扫描中…';try{
  const d=await api('/api/models/scan');
  $('scanInfo').textContent='已扫目录：'+(d.scanned_dirs.map(x=>x.dir+'（'+x.source+'）').join('；')||'无')
    +'｜显存 '+(d.vram_gb||'?')+' GB，内存 '+(d.ram_gb||'?')+' GB';
  const cls=f=>f==='全显存'?'fit-ok':(f==='太慢'?'fit-no':'fit-mid');
  $('scanModels').innerHTML=d.models.length?'<table><tr><th>模型</th><th>大小</th><th>参数</th><th>量化</th><th>适配</th><th>来源</th><th></th></tr>'+
   d.models.map(m=>`<tr><td>${m.name}<br><span class="hint">${m.path}</span></td><td>${m.size_gb} GB</td>
   <td>${m.params_b?m.params_b+'B':'?'}</td><td>${m.quant||'?'}</td>
   <td class="${cls(m.fit)}" title="${m.placement}">${m.fit}</td><td>${m.source}</td>
   <td><button onclick="startModel('${m.path.replace(/\\/g,'\\\\').replace(/'/g,"\\'")}')">使用</button></td></tr>`).join('')+'</table>'
   :'没扫到已有 GGUF。模型放在别处的话，到「设置」里把目录加进自定义扫描目录再扫。';
}catch(e){$('scanInfo').textContent='扫描失败: '+e.message;}}
async function delModel(name){if(confirm('删除 '+name+'？')){await api('/api/models/delete',{name});loadModels();}}
async function importModel(){try{await api('/api/models/import',{path:$('importPath').value});loadModels();}catch(e){alert(e.message);}}
async function showFiles(repo){$('fileList').textContent='加载中…';try{const {files}=await api('/api/hf/files?repo='+encodeURIComponent(repo));
  $('fileList').innerHTML='<table><tr><th>文件</th><th>大小</th><th></th></tr>'+
   files.map(f=>`<tr><td>${f.file}</td><td>${f.size_gb} GB</td>
   <td><button onclick="dlModel('${repo}','${f.file}')">下载</button></td></tr>`).join('')+'</table>';
}catch(e){$('fileList').textContent=e.message;}}
async function dlModel(repo,file){await api('/api/models/download',{repo,file});pollJobs();}
async function hfSearch(){const {results}=await api('/api/hf/search?q='+encodeURIComponent($('hfQ').value));
  $('hfResults').innerHTML=results.map(r=>`<div>${r.repo} · 下载 ${r.downloads??'-'}
   <button onclick="showFiles('${r.repo}')">文件</button></div>`).join('');}

let history=[];
async function sendChat(){const text=$('chatInput').value.trim();if(!text)return;$('chatInput').value='';
  history.push({role:'user',content:text});renderChat();
  try{const d=await api('/api/chat',{messages:history});
    history.push({role:'assistant',content:d.choices[0].message.content});
  }catch(e){history.push({role:'assistant',content:'⚠ '+e.message});}renderChat();}
function renderChat(){$('chatLog').innerHTML=history.map(m=>`<div class="msg ${m.role==='user'?'user':'ai'}">${m.content}</div>`).join('');
  $('chatLog').scrollTop=1e9;}
$('chatInput').addEventListener('keydown',e=>{if(e.key==='Enter')sendChat();});

async function genImage(){$('imgOut').textContent='生成中…';try{
  const d=await api('/api/image',{prompt:$('imgPrompt').value,width:+$('imgW').value,height:+$('imgH').value,steps:+$('imgSteps').value});
  $('imgOut').innerHTML=(d.images_b64||[]).map(b=>`<img class="out" src="data:image/png;base64,${b}">`).join('')+
   (d.files||[]).map(f=>`<img class="out" src="${f.url}">`).join('');
}catch(e){$('imgOut').textContent='⚠ '+e.message;}}
async function genVideo(){$('vidOut').textContent='生成中，视频较慢请耐心等…';try{
  const d=await api('/api/video',{prompt:$('vidPrompt').value,width:+$('vidW').value,height:+$('vidH').value,frames:+$('vidFrames').value});
  $('vidOut').innerHTML=(d.files||[]).map(f=>`<div><a href="${f.url}" target="_blank">${f.filename}</a></div>`).join('');
}catch(e){$('vidOut').textContent='⚠ '+e.message;}}
async function transcribe(){$('asrOut').textContent='转写中…';try{
  $('asrOut').textContent=(await api('/api/audio/transcribe',{path:$('audioPath').value})).text;
}catch(e){$('asrOut').textContent='⚠ '+e.message;}}
async function tts(){try{const d=await api('/api/audio/tts',{text:$('ttsText').value});
  $('ttsOut').textContent='已生成: '+d.path;}catch(e){$('ttsOut').textContent='⚠ '+e.message;}}

let agentActions=[];
async function agentPlan(){$('agentPlanOut').textContent='规划中…';try{
  const d=await api('/api/agent/plan',{task:$('agentTask').value,workdir:$('agentDir').value});
  agentActions=d.actions;
  $('agentPlanOut').innerHTML='<ol>'+agentActions.map(a=>`<li>[${a.action}] ${a.desc||''} ${a.path||a.command||''}</li>`).join('')+'</ol>';
  $('agentExecBtn').disabled=!agentActions.length;
}catch(e){$('agentPlanOut').textContent='⚠ '+e.message;}}
async function agentExecute(){if(!confirm('确认执行以上步骤？含命令执行。'))return;
  const d=await api('/api/agent/execute',{workdir:$('agentDir').value,actions:agentActions,confirm:true});
  $('agentOut').textContent=d.results.map(r=>(r.ok?'✅ ':'❌ ')+r.desc+'\n'+r.output).join('\n\n');}

const SETTINGS=[['hf_endpoint','HF 镜像地址'],['models_dir','模型目录'],['llama_port','llama-server 端口'],
 ['image_backend','画图后端 comfyui/sd_cpp'],['comfyui_url','ComfyUI 地址'],['sd_cpp_url','sd.cpp 地址'],
 ['whisper_bin','whisper.cpp 程序'],['whisper_model','whisper 模型'],['tts_url','TTS 接口地址'],
 ['tts_cmd','TTS 本地命令'],['agent_workdir','Agent 默认工作夹'],
 ['scan_dirs','自定义扫描目录（多个用 ; 分隔）'],['auto_restore_model','启动时自动恢复上次模型 true/false'],
 ['obscura_path','obscura 路径（空=自动找 tools/）']];
async function loadSettings(){const c=await api('/api/config');
  $('settingsForm').innerHTML=SETTINGS.map(([k,label])=>
   `<div class="setrow"><label>${label}</label><input id="set_${k}" value="${Array.isArray(c[k])?c[k].join('; '):(c[k]??'')}"></div>`).join('');
  $('agentDir').value=c.agent_workdir||'';}
async function saveSettings(){const body={};SETTINGS.forEach(([k])=>body[k]=$('set_'+k).value);
  body.llama_port=+body.llama_port||8080;await api('/api/config',body);
  $('settingsMsg').textContent=' 已保存';}

async function loadObscura(){try{const d=await api('/api/obscura/status');
  $('obscuraStatus').textContent=d.installed?('已安装: '+d.path):d.hint;}catch(e){}}
async function downloadObscura(){$('obscuraStatus').textContent='下载中（约70MB）…';
  try{const d=await api('/api/obscura/download',{});$('obscuraStatus').textContent='已安装 '+d.version+': '+d.path;}
  catch(e){$('obscuraStatus').textContent='⚠ '+e.message;}}
loadObscura();loadHardware();loadEngine();loadModels();loadSettings();pollJobs();scanExisting();
