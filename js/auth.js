/* ===========================================
   Kalshi Dashboard - Authentication
   =========================================== */

// Check authentication on page load
(function() {
  // Skip auth check on login page
  if (window.location.pathname.endsWith('login.html')) {
    return;
  }

  // Check if authenticated
  if (localStorage.getItem('kalshi-auth') !== 'authenticated') {
    window.location.href = 'login.html';
  }
})();

// Logout function
function logout() {
  localStorage.removeItem('kalshi-auth');
  window.location.href = 'login.html';
}

// Export for use in Alpine.js
window.logout = logout;
