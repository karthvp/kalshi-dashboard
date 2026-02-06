/* ===========================================
   Kalshi Dashboard - Authentication
   Google Sign-In with JWT token validation
   =========================================== */

// Check authentication on page load
(function() {
  // Skip auth check on login page
  if (window.location.pathname.endsWith('login.html')) {
    return;
  }

  const token = localStorage.getItem('kalshi-auth');

  // No token at all
  if (!token) {
    window.location.href = 'login.html';
    return;
  }

  // If it's the old 'authenticated' flag, redirect to re-login
  if (token === 'authenticated') {
    localStorage.removeItem('kalshi-auth');
    window.location.href = 'login.html';
    return;
  }

  // Check if JWT token is expired
  try {
    const parts = token.split('.');
    if (parts.length === 3) {
      const payload = JSON.parse(atob(parts[1].replace(/-/g, '+').replace(/_/g, '/')));
      if (payload.exp && payload.exp < Date.now() / 1000) {
        // Token expired
        localStorage.removeItem('kalshi-auth');
        localStorage.removeItem('kalshi-user-id');
        localStorage.removeItem('kalshi-user-name');
        localStorage.removeItem('kalshi-user-picture');
        window.location.href = 'login.html';
        return;
      }
    }
  } catch (e) {
    // If token can't be parsed as JWT, it might be the fallback password mode
    // Allow it through - server will treat as 'default' user
  }

  // Ensure user ID exists
  if (!localStorage.getItem('kalshi-user-id')) {
    localStorage.setItem('kalshi-user-id', 'default');
  }
})();

// Get current user ID (email from Google, or 'default')
function getUserId() {
  return localStorage.getItem('kalshi-user-id') || 'default';
}

// Get current user display name
function getUserName() {
  return localStorage.getItem('kalshi-user-name') || '';
}

// Get current user profile picture URL
function getUserPicture() {
  return localStorage.getItem('kalshi-user-picture') || '';
}

// Get auth token for API requests
function getAuthToken() {
  return localStorage.getItem('kalshi-auth') || '';
}

// Logout function
function logout() {
  localStorage.removeItem('kalshi-auth');
  localStorage.removeItem('kalshi-user-id');
  localStorage.removeItem('kalshi-user-name');
  localStorage.removeItem('kalshi-user-picture');
  window.location.href = 'login.html';
}

// Export for use in Alpine.js
window.logout = logout;
window.getUserId = getUserId;
window.getUserName = getUserName;
window.getUserPicture = getUserPicture;
window.getAuthToken = getAuthToken;
