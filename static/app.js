let selectedFriendId = null;
let selectedFriendName = "";

function showSection(id) {
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.getElementById(id).classList.add('active');
  if (id === 'friends' || id === 'chat') loadFriends();
  if (id === 'music') loadMusic();
  if (id === 'videos') loadVideos();
}

async function api(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) {
    const text = await res.text();
    try { throw new Error(JSON.parse(text).detail || text); }
    catch { throw new Error(text); }
  }
  return res.json();
}

async function loadFriends() {
  const friends = await api('/api/friends');
  const list = document.getElementById('friendsList');
  const chatFriends = document.getElementById('chatFriends');
  list.innerHTML = friends.map(f => `<div class="list-item"><b>${f.name}</b><br>${f.email}</div>`).join('') || '<div class="card">Пока друзей нет.</div>';
  chatFriends.innerHTML = friends.map(f => `<button class="friend-button" onclick="selectFriend(${f.id}, '${f.name.replaceAll("'", "")}' )">${f.name}<br><small>${f.email}</small></button>`).join('') || 'Добавь друзей в разделе «Друзья».';
}

function selectFriend(id, name) {
  selectedFriendId = id;
  selectedFriendName = name;
  document.getElementById('receiverId').value = id;
  document.getElementById('chatTitle').innerText = 'Чат с ' + name;
  loadMessages();
}

async function loadMessages() {
  if (!selectedFriendId) return;
  const messages = await api('/api/messages/' + selectedFriendId);
  const box = document.getElementById('messages');
  box.innerHTML = messages.map(m => {
    let media = '';
    if (m.media_url) {
      if (m.media_url.match(/\.(mp4|webm|mov)$/i)) media = `<video src="${m.media_url}" controls width="220"></video>`;
      else media = `<img src="${m.media_url}" width="180">`;
    }
    return `<div class="msg"><b>${m.sender_name}</b><br>${m.text || ''}<br>${media}<br><small>${m.created_at}</small></div>`;
  }).join('');
  box.scrollTop = box.scrollHeight;
}

setInterval(loadMessages, 2000);

document.getElementById('addFriendForm').addEventListener('submit', async e => {
  e.preventDefault();
  try { await api('/api/friends/add', { method: 'POST', body: new FormData(e.target) }); e.target.reset(); loadFriends(); alert('Друг добавлен'); }
  catch (err) { alert(err.message); }
});

document.getElementById('messageForm').addEventListener('submit', async e => {
  e.preventDefault();
  if (!selectedFriendId) return alert('Сначала выбери друга');
  try { await api('/api/messages/send', { method: 'POST', body: new FormData(e.target) }); e.target.reset(); document.getElementById('receiverId').value = selectedFriendId; loadMessages(); }
  catch (err) { alert(err.message); }
});

async function loadMusic() {
  const items = await api('/api/music');
  document.getElementById('musicList').innerHTML = items.map(x => `<div class="list-item"><b>${x.title}</b> — ${x.name}<p>${x.comment || ''}</p>${x.file_url ? `<audio src="${x.file_url}" controls></audio>` : ''}</div>`).join('') || '<div class="card">Музыки пока нет.</div>';
}

document.getElementById('musicForm').addEventListener('submit', async e => {
  e.preventDefault();
  try { await api('/api/music/add', { method: 'POST', body: new FormData(e.target) }); e.target.reset(); loadMusic(); }
  catch (err) { alert(err.message); }
});

async function loadVideos() {
  const items = await api('/api/videos');
  document.getElementById('videoList').innerHTML = items.map(x => `<div class="list-item"><b>${x.title}</b> — ${x.name}<p>${x.comment || ''}</p>${x.file_url ? `<video src="${x.file_url}" controls width="320"></video>` : ''}</div>`).join('') || '<div class="card">Видео пока нет.</div>';
}

document.getElementById('videoForm').addEventListener('submit', async e => {
  e.preventDefault();
  try { await api('/api/videos/add', { method: 'POST', body: new FormData(e.target) }); e.target.reset(); loadVideos(); }
  catch (err) { alert(err.message); }
});

loadFriends();
