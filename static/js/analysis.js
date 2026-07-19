let allPredictions = [];

fetch('/api/predictions').then(r => r.json()).then(data => {
  allPredictions = data;
  renderTable(data);

  const correct = data.filter(d => d.correct).length;
  document.getElementById('correctCount').textContent = correct;
  document.getElementById('wrongCount').textContent   = data.length - correct;
  document.getElementById('sampleAcc').textContent    = ((correct / data.length) * 100).toFixed(1) + '%';
  document.getElementById('accuracySummary').style.display = 'flex';
});

function renderTable(data) {
  const tbody = document.getElementById('predTableBody');
  tbody.innerHTML = data.map(d => `
    <tr>
      <td>${d.id}</td>
      <td>CONS-${String(d.id).padStart(5,'0')}</td>
      <td><span class="${d.predicted === 1 ? 'badge-theft' : 'badge-normal'}">${d.predicted === 1 ? '⚡ Theft' : '✅ Normal'}</span></td>
      <td>
        <div style="display:flex;align-items:center;gap:8px">
          <div style="width:80px;height:6px;background:#1a2d45;border-radius:3px;overflow:hidden">
            <div style="width:${d.probability}%;height:100%;background:${d.predicted===1?'#ff4d6d':'#4ade80'}"></div>
          </div>
          <small class="text-muted">${d.probability}%</small>
        </div>
      </td>
      <td><span class="${d.actual === 1 ? 'badge-theft' : 'badge-normal'}">${d.actual === 1 ? 'Theft' : 'Normal'}</span></td>
      <td><span class="${d.correct ? 'badge-correct' : 'badge-wrong'}">${d.correct ? '✓ Correct' : '✗ Wrong'}</span></td>
    </tr>
  `).join('');
}

function filterTable(type) {
  let filtered = allPredictions;
  if (type === 'theft')  filtered = allPredictions.filter(d => d.predicted === 1);
  if (type === 'normal') filtered = allPredictions.filter(d => d.predicted === 0);
  if (type === 'wrong')  filtered = allPredictions.filter(d => !d.correct);
  renderTable(filtered);
}