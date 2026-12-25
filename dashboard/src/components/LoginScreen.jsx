import React, { useState } from 'react';
import { login, savedNotice } from '../api/client';
import './LoginScreen.css';

export default function LoginScreen({ onLogin }) {
  const [message, setMessage] = useState(savedNotice);
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    const form = new FormData(e.target);
    setBusy(true);
    setMessage(null);
    try {
      await login(form.get('name').trim(), form.get('password'));
      onLogin();
    } catch (err) {
      const reason = err.response?.data?.detail;
      setMessage(typeof reason === 'string' ? reason : 'Logging in did not work. Check that the server is running.');
      setBusy(false);
    }
  };

  return (
    <main className="login">
      <form className="login-card" onSubmit={submit}>
        <h1>SentinelMind</h1>
        <p>Log in to see student data.</p>
        <label htmlFor="login-name">Name</label>
        <input id="login-name" name="name" autoComplete="username" autoCapitalize="none" autoFocus required />
        <label htmlFor="login-password">Password</label>
        <input id="login-password" name="password" type="password" autoComplete="current-password" required />
        <div className="login-message" role="alert">{message}</div>
        <button type="submit" disabled={busy}>{busy ? 'Logging in...' : 'Log in'}</button>
      </form>
    </main>
  );
}
