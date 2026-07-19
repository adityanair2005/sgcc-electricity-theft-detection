fetch('/api/stats').then(r => r.json()).then(data => {
  document.getElementById('d-total').textContent  = data.total_consumers.toLocaleString();
  document.getElementById('d-theft').textContent  = data.theft_cases.toLocaleString();
  document.getElementById('d-normal').textContent = data.normal_cases.toLocaleString();
  document.getElementById('d-acc').textContent    = data.model_accuracy + '%';

  new Chart(document.getElementById('pieChart'), {
    type: 'doughnut',
    data: {
      labels: ['Normal', 'Theft'],
      datasets: [{
        data: [data.normal_cases, data.theft_cases],
        backgroundColor: ['#34d399', '#fb7185'],
        borderWidth: 0
      }]
    },
    options: {
      plugins: { legend: { labels: { color: '#c6d0dd', font: { size: 13 } } } },
      cutout: '65%'
    }
  });
});

fetch('/api/monthly_trend').then(r => r.json()).then(data => {
  new Chart(document.getElementById('trendChart'), {
    type: 'line',
    data: {
      labels: data.months,
      datasets: [
        { label: 'Theft',  data: data.theft,  borderColor: '#fb7185', backgroundColor: 'rgba(251,113,133,0.1)', tension: 0.4, fill: true },
        { label: 'Normal', data: data.normal, borderColor: '#34d399', backgroundColor: 'rgba(52,211,153,0.08)', tension: 0.4, fill: true }
      ]
    },
    options: {
      plugins: { legend: { labels: { color: '#c6d0dd' } } },
      scales: {
        x: { ticks: { color: '#9ca8b8' }, grid: { color: 'rgba(226,232,240,0.09)' } },
        y: { ticks: { color: '#9ca8b8' }, grid: { color: 'rgba(226,232,240,0.09)' } }
      }
    }
  });
});

fetch('/api/feature_importance').then(r => r.json()).then(data => {
  new Chart(document.getElementById('featureChart'), {
    type: 'bar',
    data: {
      labels: data.features,
      datasets: [{ label: 'Importance (%)', data: data.values, backgroundColor: '#2dd4bf', borderRadius: 6 }]
    },
    options: {
      indexAxis: 'y',
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: '#9ca8b8' }, grid: { color: 'rgba(226,232,240,0.09)' } },
        y: { ticks: { color: '#c6d0dd', font: { size: 10 } }, grid: { color: 'rgba(226,232,240,0.09)' } }
      }
    }
  });
});

fetch('/api/consumption_dist').then(r => r.json()).then(data => {
  new Chart(document.getElementById('distChart'), {
    type: 'bar',
    data: {
      labels: data.labels,
      datasets: [
        { label: 'Theft',  data: data.theft,  backgroundColor: 'rgba(251,113,133,0.72)', borderRadius: 5 },
        { label: 'Normal', data: data.normal, backgroundColor: 'rgba(52,211,153,0.55)', borderRadius: 5 }
      ]
    },
    options: {
      plugins: { legend: { labels: { color: '#c6d0dd' } } },
      scales: {
        x: { ticks: { color: '#9ca8b8', font: { size: 10 } }, grid: { color: 'rgba(226,232,240,0.09)' } },
        y: { ticks: { color: '#9ca8b8' }, grid: { color: 'rgba(226,232,240,0.09)' } }
      }
    }
  });
});
