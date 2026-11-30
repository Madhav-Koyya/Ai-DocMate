export const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');

export function getToken() {
  return localStorage.getItem('docmate_token');
}

export function setToken(token) {
  if (token) {
    localStorage.setItem('docmate_token', token);
  } else {
    localStorage.removeItem('docmate_token');
  }
}

function extractErrorMessage(data, status) {
  if (typeof data?.detail === 'string' && data.detail) return data.detail;
  if (Array.isArray(data?.detail) && data.detail.length > 0) {
    return data.detail
      .map((item) => {
        const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : '';
        return field && field !== 'body' ? `${field}: ${item.msg}` : item.msg;
      })
      .join(' | ');
  }
  if (typeof data?.message === 'string' && data.message) return data.message;
  return `Request failed (${status})`;
}

export async function apiRequest(path, options = {}) {
  if (typeof window !== 'undefined' && window.location.hostname.endsWith('github.io') && !API_BASE) {
    throw new Error(
      'Backend API URL (VITE_API_BASE_URL) is not configured for this GitHub Pages deployment. Deploy the FastAPI backend and set VITE_API_BASE_URL in GitHub repository variables.'
    );
  }

  const token = getToken();
  const headers = { ...(options.headers || {}) };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new Error('Unable to reach AI DocMate server. Please check your internet or backend connection.');
  }

  if (res.status === 401) {
    setToken(null);
    if (typeof window !== 'undefined' && path !== '/api/auth/login') {
      window.dispatchEvent(new Event('docmate:unauthorized'));
    }
  }

  const contentType = res.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    const data = await res.json();
    if (!res.ok) {
      throw new Error(extractErrorMessage(data, res.status));
    }
    return data;
  }

  if (!res.ok) {
    if (res.status === 405) {
      throw new Error(
        'HTTP 405 Method Not Allowed: Request hit a static host instead of the FastAPI backend. Verify VITE_API_BASE_URL.'
      );
    }
    throw new Error(`Request failed (${res.status})`);
  }
  return res;
}

export function buildWsUrl(path) {
  const token = getToken();
  const base = API_BASE
    ? API_BASE.replace(/^http/, 'ws')
    : `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}`;
  return `${base}${path}?token=${encodeURIComponent(token || '')}`;
}
