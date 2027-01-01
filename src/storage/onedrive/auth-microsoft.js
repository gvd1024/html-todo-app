/* ---------------- sign-in (storage-spec S-5) ---------------- */
const SCOPES = ['Files.ReadWrite', 'User.Read'];
const REDIRECT = location.origin + location.pathname.replace(/index\.html$/, '');
class MsalAuth {
  constructor(clientId, lastUser = () => ''){ this.clientId = clientId; this.lastUser = lastUser; this.pca = null; this.account = null; }
  async init(){
    if (!window.msal) throw new Error('Sign-in library failed to load');
    this.pca = new msal.PublicClientApplication({ auth:{ clientId:this.clientId, authority:'https://login.microsoftonline.com/common',
      redirectUri:REDIRECT, postLogoutRedirectUri:REDIRECT }, cache:{ cacheLocation:'localStorage' } });
    await this.pca.initialize();
    const res = await this.pca.handleRedirectPromise();
    if (res?.account) this.account = res.account;
    if (!this.account){ const all = this.pca.getAllAccounts(); if (all.length) this.account = all[0]; }
    if (this.account) this.pca.setActiveAccount(this.account);
    return { account:this.account, redirectReturn:!!res };
  }
  async token(){                         // cached token → refresh token → hidden-frame renewal (needs the sign-in bridge)
    if (!this.account) throw new AuthError('Not signed in');
    try { return (await this.pca.acquireTokenSilent({ scopes:SCOPES, account:this.account })).accessToken; }
    catch (e){ throw new AuthError(e.errorCode || e.message); }
  }
  hint(){ const h = this.lastUser(); return h ? { loginHint:h } : {}; }   // pre-fill the account so Microsoft can skip the picker
  /* R2-6 C: renew without leaving the app window — first in the background, then in a popup on a tap. The redirect
     (the whole window goes to Microsoft and back) is only the last resort: it's what drops the phone into desktop mode. */
  async silent(){ const h = this.hint(); if (!h.loginHint) return null;
    const r = await this.pca.ssoSilent({ scopes:SCOPES, ...h }); this.account = r.account; this.pca.setActiveAccount(this.account); return this.account; }
  async signInPopup(){ const r = await this.pca.loginPopup({ scopes:SCOPES, ...this.hint() });
    this.account = r.account; this.pca.setActiveAccount(this.account); return this.account; }
  signIn(){ return this.pca.loginRedirect({ scopes:SCOPES, ...this.hint() }); }
  signOut(){ return this.pca.logoutRedirect({ account:this.account }); }
  user(){ return this.account?.username || ''; }
}

