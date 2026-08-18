// chat.js — handles chat UI and calls to backend
(function(){
  const API_BASE = 'http://localhost:8000/api';
  const messagesEl = document.getElementById('messages');
  const form = document.getElementById('chat-form');
  const input = document.getElementById('input');
  const newChatBtn = document.getElementById('new-chat');

  function getSessionId(){
    let id = localStorage.getItem('lending_session_id');
    if(!id){
      id = null; // will be created by server if missing
      localStorage.setItem('lending_session_id', '');
    }
    return id;
  }

  function setSessionId(id){
    localStorage.setItem('lending_session_id', id);
  }

  function addMessage(text, cls){
    const div = document.createElement('div');
    div.className = 'message ' + cls;
    div.innerText = text;
    messagesEl.appendChild(div);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  async function sendMessage(msg){
    addMessage(msg, 'user');
    const payload = { message: msg, session_id: getSessionId() };
    try{
      const res = await fetch(API_BASE + '/chat', {
        method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)
      });
      if(!res.ok){
        const text = await res.text();
        addMessage('Error: ' + text, 'bot');
        return;
      }
      const data = await res.json();
      if(data.session_id) setSessionId(data.session_id);
      if(data.response) addMessage(data.response, 'bot');
      if(data.url){
        const linkText = '\n📝 Start Loan Application: ' + data.url;
        const linkDiv = document.createElement('div');
        linkDiv.className = 'message bot';
        const a = document.createElement('a');
        a.href = data.url;
        a.innerText = 'Start Loan Application';
        a.target = '_blank';
        a.style.color = '#c8fff9';
        linkDiv.appendChild(a);
        messagesEl.appendChild(linkDiv);
      }
    }catch(err){
      addMessage('Network error: ' + err.message, 'bot');
    }
  }

  form.addEventListener('submit', function(e){
    e.preventDefault();
    const val = input.value.trim();
    if(!val) return;
    input.value = '';
    sendMessage(val);
  });

  newChatBtn.addEventListener('click', async function(){
    try{
      const res = await fetch(API_BASE + '/chat/reset', { method:'POST' });
      const data = await res.json();
      if(data.new_session_id){
        setSessionId(data.new_session_id);
      } else {
        setSessionId('');
      }
      messagesEl.innerHTML = '';
      addMessage('New chat started. Say something to begin.', 'bot');
    }catch(err){
      addMessage('Could not reset chat: ' + err.message, 'bot');
    }
  });

  // initial welcome message
  addMessage('Welcome — ask for a loan (e.g., "I need $20,000 for home improvement").', 'bot');
})();
