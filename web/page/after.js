/* Runs after app.js: signing out, and Telegram conversations that go on by themselves while you read them. */
$('#statusPop').insertAdjacentHTML('beforeend', '<button class="btn sm" id="signOut">Sign out</button>');
$('#signOut').onclick = async () => { await new Promise(done => { const r = new XMLHttpRequest(); r.open('DELETE', '/api/login'); r.onloadend = done; r.send(); }); location.replace('login.html'); };
ClipperLive.onchange = async () => {
  if(!Chat.el || !Chat.el.isConnected || Chat.live) return;
  const id = Chat.id; await Chat.load();
  if(!fromTg(id)) return;
  const r = await fetch('/api/chat/thread?id=' + encodeURIComponent(id)); if(r.ok && Chat.id === id && !Chat.live){ Chat.t = await r.json(); Chat.draw(); }
};
