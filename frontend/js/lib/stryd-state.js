/* Shared Stryd state helper (#2083): one definition of "needs a password"
 * for Settings, the Training sync panel and the Home/sync chips. */
(function (global) {
  'use strict';

  // Accepts a /api/sync/status provider ({needs_reauth, ui_action, connected})
  // or a /api/stryd/status payload ({connected, status}).
  function isReauth(p) {
    if (!p || p.connected === false) return false;
    return p.sync_state === 'needs_signin' || p.needs_reauth === true || p.ui_action === 'reauth' || p.status === 'reauth_required';
  }

  function reauthLabel() { return 'Sign in again'; }

  global.StrydState = { isReauth: isReauth, reauthLabel: reauthLabel };
})(typeof window !== 'undefined' ? window : globalThis);
