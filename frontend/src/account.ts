import { escape } from "./ui";

export interface User {
  id: string;
  email: string;
  is_admin: boolean;
}

export interface Account {
  user: User | null;
  csrf_token: string | null;
  legacy_count: number;
}

export function accountScreen(
  mode: "login" | "signup", busy: string, error: string, ready: boolean,
): string {
  const signup = mode === "signup";
  return `<main class="account-shell"><div class="account-brand">parlons<span>.</span></div>
    <section class="account-card" aria-labelledby="account-title">
    <div class="eyebrow">YOUR OWN LEARNING SPACE</div>
    <h1 id="account-title">${signup ? "A new beginning." : "Welcome back."}</h1>
    <p>Your conversations, corrections, and progress belong to your account.</p>
    ${!ready ? '<p role="status">Connecting to your learning space…</p>' : `<form id="account-form" data-mode="${mode}">
      <label class="field-label" for="account-email">Email address</label>
      <input class="outlined-input" id="account-email" name="email" type="email" autocomplete="username" maxlength="254" required ${busy ? "disabled" : ""}>
      <label class="field-label" for="account-password">Password</label>
      <input class="outlined-input" id="account-password" name="password" type="password" autocomplete="${signup ? "new-password" : "current-password"}" minlength="${signup ? 12 : 1}" maxlength="128" required ${busy ? "disabled" : ""}>
      ${signup ? '<p class="account-hint">Use a unique password of at least 12 characters. Email verification and password-reset emails are not available yet; keep your password safe.</p><details class="admin-setup"><summary>Setting up the designated administrator?</summary><label class="field-label" for="admin-token">Administrator setup secret</label><input class="outlined-input" id="admin-token" name="admin_setup_token" type="password" maxlength="256" autocomplete="off"><p class="account-hint">Only needed for the administrator email configured by the server owner. Ordinary accounts leave this blank.</p></details>' : ""}
      <button class="primary modal-start" type="submit" ${busy ? "disabled" : ""}>${busy ? escape(busy) : signup ? "Create account" : "Sign in"}</button>
    </form>
    <button class="text-button account-switch" data-action="account-mode" ${busy ? "disabled" : ""}>${signup ? "Already have an account? Sign in" : "New here? Create an account"}</button>`}
    ${error ? `<p class="modal-error" role="alert">${escape(error)}</p>` : ""}
    <p class="account-footer">Local email/password sign-in. No Google account required. Use only on localhost until HTTPS deployment safeguards are configured.</p>
    </section></main>`;
}
