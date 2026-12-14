function showAdminAlert(msg, ok = true) {
  const el = document.getElementById('adminAlert');
  el.textContent = msg;
  el.className = `alert show ${ok ? 'alert-success' : 'alert-error'}`;
}

async function initAdmin() {
  const meRes = await fetch('/api/auth/me', { credentials: 'include' });
  if (!meRes.ok) { window.location.href = '/login'; return; }
  const { user } = await meRes.json();
  if (user.role !== 'admin') { window.location.href = '/dashboard'; return; }
  await loadOverview();
}

async function loadOverview() {
  const res = await fetch('/api/admin/overview', { credentials: 'include' });
  const data = await res.json();

  document.getElementById('studentsBody').innerHTML = (data.students || []).map(s => `
    <tr>
      <td>${s.user_id}</td>
      <td>${s.full_name}</td>
      <td>${s.is_active ? 'Active' : 'Disabled'}</td>
      <td style="display:flex; gap:6px; flex-wrap:wrap;">
        <button class="btn btn-outline btn-sm" onclick="issueReset(${s.id})">Reset Token</button>
        <button class="btn btn-outline btn-sm" onclick="toggleStudent(${s.id})">${s.is_active ? 'Disable' : 'Enable'}</button>
      </td>
    </tr>
  `).join('');

  document.getElementById('resBody').innerHTML = (data.reservations || []).map(r => `
    <tr>
      <td>${r.user_id} (${r.full_name})</td>
      <td>${r.seat_number}</td>
      <td>${r.status}</td>
      <td>${r.status === 'active' ? `<button class="btn btn-success btn-sm" onclick="manualCheckIn(${r.id})">Manual Check-In</button>` : '-'}</td>
    </tr>
  `).join('') || '<tr><td colspan="4">No reservations yet.</td></tr>';

  document.getElementById('logsBody').innerHTML = (data.logs || []).map(l => `
    <tr><td>${l.actor}</td><td>${l.action}</td><td>${l.details}</td><td>${new Date(l.created_at).toLocaleString()}</td></tr>
  `).join('');
}

document.getElementById('addStudentForm').onsubmit = async (e) => {
  e.preventDefault();
  const res = await fetch('/api/admin/students', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
    body: JSON.stringify({
      user_id: document.getElementById('newUid').value,
      full_name: document.getElementById('newName').value,
      contact: document.getElementById('newContact').value,
      password: document.getElementById('newTempPw').value,
    }),
  });
  const data = await res.json();
  if (res.ok) { e.target.reset(); showAdminAlert('Student created!'); await loadOverview(); }
  else showAdminAlert(data.error, false);
};

async function issueReset(id) {
  const res = await fetch(`/api/admin/students/${id}/reset-token`, { method: 'POST', credentials: 'include' });
  const data = await res.json();
  if (res.ok) showAdminAlert(`One-time 15-min reset token for ${data.user_id}: ${data.reset_token}`);
  else showAdminAlert(data.error, false);
}

async function toggleStudent(id) {
  const res = await fetch(`/api/admin/students/${id}/toggle-active`, { method: 'PATCH', credentials: 'include' });
  if (res.ok) await loadOverview();
}

async function manualCheckIn(resId) {
  const res = await fetch(`/api/admin/reservations/${resId}/manual-check-in`, { method: 'POST', credentials: 'include' });
  const data = await res.json();
  if (res.ok) { showAdminAlert('Manual check-in completed!'); await loadOverview(); }
  else showAdminAlert(data.error, false);
}

document.getElementById('adminLogoutBtn').onclick = async () => {
  await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' });
  window.location.href = '/login';
};

initAdmin();
