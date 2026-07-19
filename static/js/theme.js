/* ═══════════════════════════════════════════════
   THEME TOGGLE — persists via localStorage
   Applies instantly on every page load (before paint)
   to avoid a flash of the wrong theme.
   ═══════════════════════════════════════════════ */

(function () {
  const STORAGE_KEY = 'sgcc-theme';

  function getStoredTheme() {
    return localStorage.getItem(STORAGE_KEY) || 'dark';
  }

  function applyTheme(theme) {
    if (theme === 'light') {
      document.documentElement.setAttribute('data-theme', 'light');
    } else {
      document.documentElement.removeAttribute('data-theme');
    }
    const btn = document.getElementById('themeToggleBtn');
    if (btn) btn.textContent = theme === 'dark' ? '🌙' : '☀️';
    window.dispatchEvent(new CustomEvent('sgcc-theme-changed', { detail: { theme } }));
  }

  function toggleTheme() {
    const current = document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
    const next = current === 'dark' ? 'light' : 'dark';
    localStorage.setItem(STORAGE_KEY, next);
    applyTheme(next);
  }

  // Apply immediately to avoid flash of wrong theme
  applyTheme(getStoredTheme());

  document.addEventListener('DOMContentLoaded', () => {
    const btn = document.getElementById('themeToggleBtn');
    if (btn) btn.addEventListener('click', toggleTheme);
    applyTheme(getStoredTheme()); // re-sync icon after DOM ready
  });

  window.sgccToggleTheme = toggleTheme;
})();