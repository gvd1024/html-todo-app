/* R2-6: sign-in bridge. A popup or background sign-in comes back to this page in its own small window or hidden
   frame, carrying Microsoft's answer in the address. MSAL 5 needs that window to hand the answer to the app window
   (msal-redirect-bridge) and close — it must not start a second copy of the app. A normal redirect sign-in is left
   to the app (MsalAuth.init). Everything after this script is swallowed (<plaintext>), so nothing else loads. */
(function(){ try {
  var h = location.hash.replace(/^#/, ''), q = location.search.replace(/^\?/, '');
  var p = new URLSearchParams(/(^|&)state=/.test(h) ? h : q), st = p.get('state');
  if (!st || !(p.has('code') || p.has('error'))) return;
  var b = st.split('|')[0].replace(/-/g, '+').replace(/_/g, '/'); while (b.length % 4) b += '=';
  var kind = (JSON.parse(atob(b)).meta || {}).interactionType;
  if (kind !== 'popup' && kind !== 'silent') return;
  window.__AUTH_BRIDGE__ = kind;
  document.write('<title>Signing in…</title><script src="vendor/onedrive/msal-redirect-bridge.min.js"><\/script>' +
    '<script>msalRedirectBridge.broadcastResponseToMainFrame().catch(function(e){ document.body.textContent = "Sign-in window: " + (e && (e.errorCode || e.message)); });<\/script>' +
    '<body style="background:#161b22;color:#c9d1d9;font:16px system-ui;padding:24px">Signing in… this window closes by itself.</body><plaintext style="display:none">');
} catch (e) {} })();
