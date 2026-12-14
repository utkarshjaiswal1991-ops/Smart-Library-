const loginAlert = document.getElementById('loginAlert');
const forgotAlert = document.getElementById('forgotAlert');
const forgotModal = document.getElementById('forgotModal');

function showAlert(el, msg, ok = false) {
  el.textContent = msg;
  el.className = `alert show ${ok ? 'alert-success' : 'alert-error'}`;
}

document.getElementById('togglePwBtn').addEventListener('click', () => {
  const pw = document.getElementById('password');
  pw.type = pw.type === 'password' ? 'text' : 'password';
});

document.getElementById('loginForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  loginAlert.className = 'alert';
  const user_id = document.getElementById('userId').value.trim();
  const password = document.getElementById('password').value;

  const res = await fetch('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ user_id, password }),
  });
  const data = await res.json();
  if (res.ok && data.success) {
    window.location.href = data.user.role === 'admin' ? '/admin' : '/dashboard';
  } else {
    showAlert(loginAlert, data.error || 'Login failed.');
  }
});

document.getElementById('openForgotBtn').addEventListener('click', () => forgotModal.classList.add('open'));
document.getElementById('closeForgotBtn').addEventListener('click', () => forgotModal.classList.remove('open'));

document.getElementById('forgotRequestForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const user_id = document.getElementById('fpUserId').value.trim();
  const contact = document.getElementById('fpContact').value.trim();
  const res = await fetch('/api/auth/forgot-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ user_id, contact }),
  });
  const data = await res.json();
  if (res.ok && data.success) {
    showAlert(forgotAlert, `${data.message} Token: ${data.reset_token}`, true);
    document.getElementById('rpToken').value = data.reset_token;
    document.getElementById('resetConfirmForm').style.display = 'block';
  } else {
    showAlert(forgotAlert, data.error || 'Verification failed.');
  }
});

document.getElementById('resetConfirmForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const token = document.getElementById('rpToken').value.trim();
  const new_password = document.getElementById('rpNewPw').value;
  const res = await fetch('/api/auth/reset-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token, new_password }),
  });
  const data = await res.json();
  if (res.ok && data.success) {
    showAlert(forgotAlert, data.message, true);
    setTimeout(() => forgotModal.classList.remove('open'), 1500);
  } else {
    showAlert(forgotAlert, data.error || 'Reset failed.');
  }
});
