const $ = s => document.querySelector(s), view = $('#view')
const esc = s => String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const tr = (en,ml) => localStorage.lang==='ml' && ml ? ml : en
function theme(){
  document.documentElement.classList.toggle('dark',localStorage.theme==='dark')
  $('#theme').textContent=localStorage.theme==='dark'?tr('Light mode','ലൈറ്റ് മോഡ്'):tr('Dark mode','ഡാർക്ക് മോഡ്')
}
$('#theme').onclick=()=>{localStorage.theme=localStorage.theme==='dark'?'light':'dark';theme()}
theme()
function message(s='',error=false){
  $('#msg').className=error?'error':''
  $('#msg').textContent=s
}
window.onunhandledrejection=e=>message(e.reason.message||'Please try again',true)
async function api(op,params={}){
  const r=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,...params})})
  const result=await r.json()
  if(!r.ok) throw Error(result.error)
  return result
}
function saveFile(name,content){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([content]))
  a.download=name
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),10000)
}
const stats=items=>'<div class="stats">'+items.map(([title,n])=>`<article><small>${title}</small><strong>${n}</strong></article>`).join('')+'</div>'
const table=(head,rows)=>`<div class="scroll"><table><thead><tr>${head.map(h=>'<th>'+h+'</th>').join('')}</tr></thead><tbody>${rows.map(row=>'<tr>'+row.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`
let page=0
function nav(names){
  $('nav').innerHTML=names.map((n,i)=>`<button data-page="${i}" class="${i===page?'active':''}">${n}</button>`).join('')
  $('nav').onclick=e=>{if(e.target.dataset.page!==undefined){page=+e.target.dataset.page;message();render()}}
}
let state, album='', query='', status='', order='Newest', timer
const bytes=n=>n<1024?n+' B':n<1048576?(n/1024).toFixed(1)+' KB':(n/1048576).toFixed(1)+' MB'
const options=(list,value)=>list.map(x=>`<option ${value===x?'selected':''}>${esc(x)}</option>`).join('')
async function refresh(op='list',params={}){
  clearTimeout(timer)
  state=await api(op,params)
  if(page===0&&op==='list'&&$('#rows'))draw()
  else render()
  if(state.items.some(i=>i.status==='Working'))timer=setTimeout(()=>refresh(),1000)
}
function draw(){
  const items=state.items
  const ready=items.filter(i=>i.status==='Ready')
  const unique=new Map(ready.map(i=>[i.sha,i.size]))
  $('#stats').innerHTML=stats([['Saved links',items.length],['Collections',new Set(items.map(i=>i.album)).size],['Local files',unique.size],['File storage',bytes([...unique.values()].reduce((a,b)=>a+b,0))]])
  const filtered=items.filter(i=>(!album||i.album===album)&&(!status||i.status===status)&&(i.url+' '+i.album+' '+i.file).toLowerCase().includes(query.toLowerCase()))
  if(order==='Largest')filtered.sort((a,b)=>b.size-a.size)
  if(order==='Domain')filtered.sort((a,b)=>new URL(a.url).hostname.localeCompare(new URL(b.url).hostname))
  $('#rows').innerHTML=filtered.length?table(['Source','Collection','Status','Actions'],filtered.map(i=>{
    const url=new URL(i.url),button=(action,name)=>`<button data-action="${action}" data-id="${i.id}">${name}</button>`
    const progress=i.status==='Working'?`<progress aria-label="Download" ${i.size?'max="'+i.size+'" value="'+i.done+'"':''}></progress> ${bytes(i.done)}`:''
    return [`<strong>${esc(url.hostname)}</strong><br><small>${esc(url.pathname.slice(0,60))}</small>${i.file?'<br><small>'+esc(i.file.slice(0,12))+'… · '+bytes(i.size)+'</small>':''}`,esc(i.album),
    `<span class="tag">${esc(i.status)}</span> ${i.expired?'Expired':''}<br><small>${esc(i.note)}</small>${progress}`,
    i.status==='Working'?'Downloading…':(i.status==='Ready'?button('verify','Verify')+button('inspect','Codecs'):button('download',i.status==='Failed'?'Retry':'Download'))+button('move','Move')+button('remove','Remove')]
  })):'<p>No matching links. Import a file or paste a URL to start your library.</p>'
}
function render(){
  nav(['Library','Import','Activity'])
  if(page===1){
    view.innerHTML=`<h1>Import links</h1><section><p>Choose a UTF-8 TXT, CSV or JSON export, or paste links separated by spaces. For Instagram saved posts, extract the archive and choose the saved posts JSON file.</p>
    <form><label>Collection<input required id="album" maxlength="60" value="${esc(album||'Inbox')}"></label><label>File up to 5 MB<input type="file" id="file" accept=".txt,.csv,.json"></label>
    <textarea aria-label="Paste links" placeholder="https://example.org/photo.jpg" rows="6"></textarea>
    <button class="primary">Import locally</button></form></section><p>Only import links you trust. URLs may contain private access parameters. Downloads are separate and require permission.</p>`
    $('form').onsubmit=async e=>{
      e.preventDefault()
      const file=$('#file').files[0]
      if(file?.size>5000000)throw Error('Choose a smaller file')
      message('Importing…')
      const params={album:$('#album').value,kind:file?file.name.split('.').pop().toLowerCase():'txt',text:file?await file.text():$('textarea').value}
      state=await api('import',params)
      page=0;query=status=album='';render();message(state.events[0][1])
      if(state.items.some(i=>i.status==='Working'))refresh()
    }
  }else if(page===2){
    view.innerHTML='<h1>Activity</h1><section>'+table(['Time (UTC)','Event'],state.events.map(([date,n])=>[esc(date),esc(n)]))+'</section>'
  }else{
    const albums=[...new Set(state.items.map(i=>i.album))].sort()
    if(!albums.includes(album))album=''
    view.innerHTML=`<div class="row"><h1>Media library</h1><div><button id="folder">Open folder</button> <button id="add" class="primary">＋ Import links</button></div></div><div id="stats"></div>
    <section><div class="row"><input aria-label="Search" placeholder="Search links or files" value="${esc(query)}" id="search">
    <select aria-label="Collection" id="album"><option value="">All collections</option>${options(albums,album)}</select>
    <select aria-label="Status" id="status"><option value="">All statuses</option>${options(['Saved','Working','Ready','Failed'],status)}</select>
    <select aria-label="Sort" id="order">${options(['Newest','Largest','Domain'],order)}</select>
    <button id="export">Export manifest</button></div><br><div id="rows"></div></section>
    <p>Downloads support direct HTTPS media links. Social post pages are bookmarks only.</p>`
    draw()
    $('#add').onclick=()=>{page=1;render()}
    $('#folder').onclick=()=>refresh('folder')
    $('#album').onchange=e=>{album=e.target.value;draw()}
    $('#status').onchange=e=>{status=e.target.value;draw()}
    $('#order').onchange=e=>{order=e.target.value;draw()}
    $('#search').oninput=e=>{query=e.target.value;draw()}
    $('#export').onclick=()=>{
      const rows=state.items.filter(i=>!album||i.album===album).map(({album,url,sha,file,status})=>({album,url:url.split('?')[0],sha,file,status}))
      saveFile('MediaVault.json',JSON.stringify(rows,null,2))
      message('Exported the selected collection without URL queries. Paths may still be private.')
    }
    $('#rows').onclick=async e=>{
      const {action,id}=e.target.dataset
      if(!action)return
      const params={id:+id}
      if(action==='download'){
        if(!confirm('Do you own this media or have permission to download it? This contacts the source directly.'))return
        params.authorized=true
      }
      if(action==='move'){
        params.album=prompt('Collection name')
        if(!params.album)return
      }
      if(action==='remove'&&!confirm('Remove bookmark and partial download? Completed files remain on disk.'))return
      message('Working…')
      await refresh(action,params)
      message()
    }
  }
}
message()
refresh()
