import axios from 'axios';

const api = axios.create({
  baseURL: 'http://localhost:8000',
  timeout: 30000,
});

// Kept per tab: a reload stays logged in, closing the tab does not. The password is never kept.
const saved = (key) => window.sessionStorage.getItem(`sentinelmind-${key}`);
const save = (key, value) => window.sessionStorage.setItem(`sentinelmind-${key}`, value);

export const loggedInName = () => (saved('token') ? saved('name') : null);
export const savedNotice = () => saved('notice');

// The reload also stops the microphone and clears the student data from the page.
function endSession(notice) {
  window.sessionStorage.clear();
  if (notice) save('notice', notice);
  window.location.reload();
}

api.interceptors.request.use((config) => {
  if (saved('token')) config.headers.Authorization = `Bearer ${saved('token')}`;
  return config;
});

api.interceptors.response.use(undefined, (err) => {
  if (err.response?.status === 401 && saved('token')) endSession('Your session has ended. Log in again.');
  return Promise.reject(err);
});

export async function login(name, password) {
  const res = await api.post('/login', { name, password });
  window.sessionStorage.clear();
  save('token', res.data.token);
  save('name', res.data.name);
}

export async function logout() {
  try {
    await api.post('/logout', null, { timeout: 3000 });
  } catch {
    // The server cannot be reached. Log out here anyway.
  }
  endSession();
}

export async function getStudents() {
  const res = await api.get('/students');
  if (res.status !== 200) throw new Error('Failed to fetch students');
  return res.data;
}

export async function getHistory(studentId) {
  const res = await api.get(`/history/${studentId}`);
  if (res.status !== 200) throw new Error('Failed to fetch history');
  return res.data;
}

export async function analyzeStudent(studentId, audioBlob) {
  const form = new FormData();
  form.append('audio', audioBlob, 'audio.webm');
  const res = await api.post(`/analyze/${studentId}`, form);
  if (res.status !== 200) throw new Error('Analysis failed');
  return res.data;
}
