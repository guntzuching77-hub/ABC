const $=i=>document.getElementById(i);
async function api(url,method="GET",body){
  const r=await fetch(url,{method,headers:{"Content-Type":"application/json"},body:body&&JSON.stringify(body)});
  return r.json();}
function esc(s){const d=document.createElement("div");d.textContent=s;return d.innerHTML;}
async function load(){
  const notes=await api("/api/notes");
  $("list").innerHTML=notes.map(n=>`<div class="note"><h3 class="note-title">${esc(n.title)}</h3><p class="note-content">${esc(n.content)}</p>
  <button onclick='edit(${JSON.stringify(n).replace(/'/g,"&#39;")})'>Edit</button>
  <button onclick="del(${n.id})">Hapus</button></div>`).join("")||"<p>Belum ada catatan.</p>";}
function edit(n){$("id").value=n.id;$("title").value=n.title;$("content").value=n.content;$("cancel").hidden=false;$("title").focus();}
function reset(){$("f").reset();$("id").value="";$("cancel").hidden=true;}
async function del(id){if(confirm("Hapus catatan ini?")){await api("/api/notes/"+id,"DELETE");load();}}
$("cancel").onclick=reset;
$("f").onsubmit=async e=>{e.preventDefault();
  const b={title:$("title").value,content:$("content").value},id=$("id").value;
  await (id?api("/api/notes/"+id,"PUT",b):api("/api/notes","POST",b));reset();load();};
load();
