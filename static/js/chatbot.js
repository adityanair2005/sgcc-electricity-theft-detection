(function () {
  const pageLinks = {
    dashboard: '/dashboard',
    analysis: '/analysis',
    report: '/report',
    compare: '/compare',
    about: '/about'
  };

  const starterPrompts = [
    'Summarize this project',
    'Explain model accuracy',
    'What are high-risk consumers?',
    'Show important features'
  ];

  function createAssistant() {
    const root = document.createElement('div');
    root.className = 'ai-assistant';
    root.innerHTML = `
      <button class="ai-fab" type="button" aria-label="Open AI assistant">
        <span class="ai-fab-icon">AI</span>
      </button>
      <section class="ai-panel" aria-label="AI assistant chat">
        <div class="ai-header">
          <div>
            <div class="ai-title">SGCC AI Assistant</div>
            <div class="ai-status"><span></span> Live project helper</div>
          </div>
          <button class="ai-close" type="button" aria-label="Close AI assistant">&times;</button>
        </div>
        <div class="ai-body">
          <div class="ai-message ai-bot">
            Hi, I can explain the theft-detection model, metrics, charts, and which page to use next.
          </div>
          <div class="ai-suggestions"></div>
        </div>
        <form class="ai-input-row">
          <input class="ai-input" type="text" maxlength="800" placeholder="Ask about accuracy, theft risk, features..." autocomplete="off"/>
          <button class="ai-send" type="submit">Send</button>
        </form>
      </section>
    `;
    document.body.appendChild(root);
    return root;
  }

  function addMessage(body, text, type) {
    const message = document.createElement('div');
    message.className = `ai-message ai-${type}`;
    message.textContent = text;
    body.appendChild(message);
    body.scrollTop = body.scrollHeight;
    return message;
  }

  function renderSuggestions(root, body, prompts) {
    const holder = root.querySelector('.ai-suggestions');
    holder.innerHTML = '';
    prompts.forEach((prompt) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = prompt;
      button.addEventListener('click', () => sendMessage(root, body, prompt));
      holder.appendChild(button);
    });
  }

  function addPageActions(body, reply) {
    const lower = reply.toLowerCase();
    const matches = Object.keys(pageLinks).filter((page) => lower.includes(page));
    if (!matches.length) return;

    const actions = document.createElement('div');
    actions.className = 'ai-actions';
    matches.forEach((page) => {
      const link = document.createElement('a');
      link.href = pageLinks[page];
      link.textContent = `Open ${page.charAt(0).toUpperCase()}${page.slice(1)}`;
      actions.appendChild(link);
    });
    body.appendChild(actions);
    body.scrollTop = body.scrollHeight;
  }

  async function sendMessage(root, body, text) {
    const input = root.querySelector('.ai-input');
    const value = (text || input.value).trim();
    if (!value) return;

    input.value = '';
    addMessage(body, value, 'user');
    const typing = addMessage(body, 'Thinking with the current model data...', 'typing');

    try {
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: value })
      });
      const data = await response.json();
      typing.remove();
      addMessage(body, data.reply, 'bot');
      addPageActions(body, data.reply);
      renderSuggestions(root, body, data.suggestions || starterPrompts);
    } catch (error) {
      typing.remove();
      addMessage(body, 'I could not reach the assistant endpoint. Please check that the Flask server is running.', 'bot');
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    const root = createAssistant();
    const body = root.querySelector('.ai-body');
    const panel = root.querySelector('.ai-panel');
    const fab = root.querySelector('.ai-fab');
    const close = root.querySelector('.ai-close');
    const form = root.querySelector('.ai-input-row');

    renderSuggestions(root, body, starterPrompts);

    fab.addEventListener('click', () => {
      panel.classList.add('is-open');
      root.querySelector('.ai-input').focus();
    });

    close.addEventListener('click', () => {
      panel.classList.remove('is-open');
    });

    form.addEventListener('submit', (event) => {
      event.preventDefault();
      sendMessage(root, body);
    });
  });
})();
