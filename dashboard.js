let selectedSeat = null;
let activeRes = null;

function notify(msg, ok = true) {
  const el = document.getElementById('dashAlert');
  el.textContent = msg;
  el.className = `alert show ${ok ? 'alert-success' : 'alert-error'}`;
}

async function init() {
  const meRes = await fetch('/api/auth/me', { credentials: 'include' });
  if (!meRes.ok) { window.location.href = '/login'; return; }
  const { user } = await meRes.json();
  document.getElementById('userBadge').textContent = `${user.full_name} (${user.user_id})`;
  if (user.role === 'admin') document.getElementById('adminLink').style.display = 'inline-flex';
  if (user.must_change_password) {
    notify('You are using a temporary password. Please update it via "Change Password".', false);
  }
  await refreshAll();
}

async function refreshAll() {
  const [seatsRes, myRes, notifRes] = await Promise.all([
    fetch('/api/seats', { credentials: 'include' }),
    fetch('/api/reservations/my', { credentials: 'include' }),
    fetch('/api/notifications', { credentials: 'include' }),
  ]);
  const seatsData = await seatsRes.json();
  const myData = await myRes.json();
  const notifData = await notifRes.json();

  document.getElementById('statTotal').textContent = seatsData.stats.total;
  document.getElementById('statAvail').textContent = seatsData.stats.available;
  document.getElementById('statRes').textContent = seatsData.stats.reserved;
  document.getElementById('statOcc').textContent = seatsData.stats.occupied;

  const list = myData.reservations || [];
  activeRes = list.find(r => r.status === 'active' || r.status === 'checked_in') || null;
  renderSeats(seatsData.seats || []);
  renderBookingPanel();
  renderHistory(list);
  renderNotifs(notifData.notifications || []);
}

function renderSeats(seats) {
  const grid = document.getElementById('seatGrid');
  grid.innerHTML = '';
  seats.forEach(s => {
    const btn = document.createElement('button');
    btn.className = `seat-btn ${s.status} ${selectedSeat === s.seat_number ? 'selected' : ''}`;
    btn.innerHTML = `${s.seat_number}<span class="seat-sub">${s.status}</span>`;
    btn.onclick = () => {
      if (s.status !== 'available') return notify(`Seat ${s.seat_number} is ${s.status}.`, false);
      selectedSeat = s.seat_number;
      renderSeats(seats);
      renderBookingPanel();
    };
    grid.appendChild(btn);
  });
}

function renderBookingPanel() {
  const panel = document.getElementById('bookingPanel');
  if (activeRes) {
    if (activeRes.status === 'active') {
      panel.innerHTML = `
        <p><strong>Seat ${activeRes.seat_number}</strong> — Awaiting Check-In</p>
        <p class="subtext">Check in within 15 minutes using Check-In or QR Pass.</p>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <button class="btn btn-success btn-sm" onclick="checkIn(${activeRes.id})">Check In</button>
          <button class="btn btn-outline btn-sm" onclick="openQr()">Show QR</button>
          <button class="btn btn-danger btn-sm" onclick="cancelRes(${activeRes.id})">Cancel</button>
        </div>`;
    } else {
      panel.innerHTML = `
        <p><strong>Seat ${activeRes.seat_number}</strong> — Checked In (Occupied)</p>
        <p class="subtext">Remember to check out when leaving the library.</p>
        <button class="btn btn-primary btn-sm" onclick="checkOut(${activeRes.id})">Check Out</button>`;
    }
  } else {
    panel.innerHTML = `
      <p>${selectedSeat ? `Selected: <strong>Seat ${selectedSeat}</strong>` : 'Select a green available seat on the map.'}</p>
      <div class="form-group" style="margin-top:12px;">
        <label for="durSel">Duration</label>
        <select id="durSel"><option value="60">1 Hour</option><option value="120" selected>2 Hours</option><option value="180">3 Hours</option></select>
      </div>
      <button class="btn btn-primary" ${selectedSeat ? '' : 'disabled'} onclick="reserveSeat()">Reserve Seat</button>`;
  }
}

async function reserveSeat() {
  const duration_minutes = parseInt(document.getElementById('durSel').value, 10);
  const res = await fetch('/api/reservations', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
    body: JSON.stringify({ seat_number: selectedSeat, duration_minutes }),
  });
  const data = await res.json();
  if (res.ok) { selectedSeat = null; notify('Seat reserved!'); await refreshAll(); }
  else notify(data.error || 'Reservation failed.', false);
}

async function checkIn(id) {
  const res = await fetch(`/api/reservations/${id}/check-in`, { method: 'POST', credentials: 'include' });
  const data = await res.json();
  if (res.ok) { notify('Checked in successfully!'); await refreshAll(); }
  else notify(data.error, false);
}

async function checkOut(id) {
  const res = await fetch(`/api/reservations/${id}/check-out`, { method: 'POST', credentials: 'include' });
  const data = await res.json();
  if (res.ok) { notify('Checked out. Seat released!'); await refreshAll(); }
  else notify(data.error, false);
}

async function cancelRes(id) {
  if (!confirm('Cancel this reservation?')) return;
  const res = await fetch(`/api/reservations/${id}`, { method: 'DELETE', credentials: 'include' });
  if (res.ok) { notify('Reservation cancelled.'); await refreshAll(); }
}

function openQr() {
  if (!activeRes) return;
  const box = document.getElementById('qrBox');
  box.innerHTML = '';
  if (typeof QRCode !== 'undefined') {
    new QRCode(box, { text: activeRes.qr_token, width: 160, height: 160 });
  }
  document.getElementById('qrTokenText').textContent = `Token: ${activeRes.qr_token}`;
  document.getElementById('qrModal').classList.add('open');
}

document.getElementById('closeQrBtn').onclick = () => document.getElementById('qrModal').classList.remove('open');
document.getElementById('qrScanBtn').onclick = async () => {
  const res = await fetch('/api/reservations/qr-check-in', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
    body: JSON.stringify({ qr_token: activeRes.qr_token }),
  });
  const data = await res.json();
  document.getElementById('qrModal').classList.remove('open');
  if (res.ok) { notify('QR Check-in successful!'); await refreshAll(); }
  else notify(data.error, false);
};

function renderHistory(items) {
  document.getElementById('historyBody').innerHTML = items.map(r => `
    <tr><td>${r.seat_number}</td><td>${r.status}</td><td>${new Date(r.start_time).toLocaleTimeString()}</td><td>${r.checked_in_at ? new Date(r.checked_in_at).toLocaleTimeString() : '-'}</td></tr>
  `).join('') || '<tr><td colspan="4">No bookings yet.</td></tr>';
}

function renderNotifs(items) {
  document.getElementById('notifList').innerHTML = items.map(n => `
    <div style="padding:8px 0; border-bottom:1px solid #e2e8f0;"><strong>${n.title}</strong><div class="subtext" style="margin:0;">${n.message}</div></div>
  `).join('') || '<p class="subtext">No notifications.</p>';
}

document.getElementById('changePwOpenBtn').onclick = () => document.getElementById('pwModal').classList.add('open');
document.getElementById('closePwBtn').onclick = () => document.getElementById('pwModal').classList.remove('open');
document.getElementById('changePwForm').onsubmit = async (e) => {
  e.preventDefault();
  const res = await fetch('/api/auth/change-password', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
    body: JSON.stringify({ current_password: document.getElementById('curPw').value, new_password: document.getElementById('newPw').value }),
  });
  const data = await res.json();
  const pwAlert = document.getElementById('pwAlert');
  pwAlert.textContent = res.ok ? data.message : data.error;
  pwAlert.className = `alert show ${res.ok ? 'alert-success' : 'alert-error'}`;
  if (res.ok) setTimeout(() => document.getElementById('pwModal').classList.remove('open'), 1200);
};

document.getElementById('logoutBtn').onclick = async () => {
  await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' });
  window.location.href = '/login';
};

init();
