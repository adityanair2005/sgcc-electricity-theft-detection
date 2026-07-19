(function () {
  let deferredInstallPrompt = null;

  function createInstallPrompt() {
    const prompt = document.createElement('div');
    prompt.className = 'pwa-install';
    prompt.innerHTML = `
      <div>
        <strong>Install SGCC AI</strong>
        <span>Use the dashboard like an app.</span>
      </div>
      <button type="button" class="pwa-install-btn">Install</button>
      <button type="button" class="pwa-dismiss" aria-label="Dismiss install prompt">&times;</button>
    `;
    document.body.appendChild(prompt);
    return prompt;
  }

  function showInstallPrompt() {
    if (!deferredInstallPrompt || localStorage.getItem('sgcc-pwa-dismissed') === 'true') {
      return;
    }

    const prompt = createInstallPrompt();
    requestAnimationFrame(() => prompt.classList.add('is-visible'));

    prompt.querySelector('.pwa-install-btn').addEventListener('click', async () => {
      prompt.classList.remove('is-visible');
      deferredInstallPrompt.prompt();
      await deferredInstallPrompt.userChoice;
      deferredInstallPrompt = null;
      prompt.remove();
    });

    prompt.querySelector('.pwa-dismiss').addEventListener('click', () => {
      localStorage.setItem('sgcc-pwa-dismissed', 'true');
      prompt.classList.remove('is-visible');
      setTimeout(() => prompt.remove(), 220);
    });
  }

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('/service-worker.js')
        .then((registration) => {
          if (registration.waiting) {
            registration.waiting.postMessage({ type: 'SKIP_WAITING' });
          }
        })
        .catch(() => {});
    });
  }

  window.addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault();
    deferredInstallPrompt = event;
    setTimeout(showInstallPrompt, 1200);
  });

  window.addEventListener('appinstalled', () => {
    deferredInstallPrompt = null;
    localStorage.removeItem('sgcc-pwa-dismissed');
  });
})();

(function () {
  const replacements = new Map([
    ['âš¡ SGCC Theft Detector', 'SGCC AI'],
    ['ðŸ“Š Dashboard', 'Dashboard'],
    ['ðŸ” Prediction Analysis', 'Prediction Analysis'],
    ['ðŸ“‹ Model Performance Report', 'Model Performance Report'],
    ['ðŸš¨ Top 50 Consumer Risk Assessment', 'Top 50 Consumer Risk Assessment'],
    ['âš–ï¸ Theft vs Normal Comparison', 'Theft vs Normal Comparison'],
    ['Average Daily Consumption Pattern â€” Theft vs Normal', 'Average Daily Consumption Pattern - Theft vs Normal'],
    ['âš¡ Theft Consumers', 'Theft Consumers'],
    ['âœ… Normal Consumers', 'Normal Consumers'],
    ['â„¹ï¸ About This Project', 'About This Project'],
    ['ðŸ Python', 'Python'],
    ['ðŸŒ¶ï¸ Flask', 'Flask'],
    ['ðŸ¼ Pandas', 'Pandas'],
    ['ðŸ”¢ NumPy', 'NumPy'],
    ['ðŸ¤– Sklearn', 'Sklearn'],
    ['ðŸ“Š Chart.js', 'Chart.js'],
    ['ðŸ…±ï¸ Bootstrap', 'Bootstrap'],
    ['ðŸŒ HTML/CSS', 'HTML/CSS'],
    ['âš¡ JavaScript', 'JavaScript'],
    ['âš¡ Electricity theft includes:', 'Electricity theft includes:'],
    ['ðŸ­', '01'],
    ['ðŸš¨', '02'],
    ['âœ…', '03'],
    ['ðŸ¤–', '04']
  ]);

  function normalizeText(node) {
    const text = node.textContent.trim();
    if (replacements.has(text)) {
      node.textContent = replacements.get(text);
    }
  }

  function ensureFullNavigation() {
    const nav = document.querySelector('.navbar-nav');
    if (!nav) return;

    const links = [
      ['Home', '/'],
      ['Dashboard', '/dashboard'],
      ['Analysis', '/analysis'],
      ['Report', '/report'],
      ['Compare', '/compare'],
      ['About', '/about']
    ];
    const existing = new Set(Array.from(nav.querySelectorAll('a')).map((link) => link.getAttribute('href')));
    links.forEach(([label, href]) => {
      if (existing.has(href)) return;
      const item = document.createElement('li');
      item.className = 'nav-item';
      item.innerHTML = `<a class="nav-link" href="${href}">${label}</a>`;
      nav.appendChild(item);
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.navbar-brand, .page-title, .chart-title, .compare-title, .tech-pill, .stat-icon, p')
      .forEach(normalizeText);
    ensureFullNavigation();
  });
})();
