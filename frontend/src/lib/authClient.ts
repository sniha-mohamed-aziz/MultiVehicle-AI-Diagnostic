/** Auth abstraction: the UI depends on this interface, never on the Firebase SDK directly (keeps tests SDK-free). */
export interface AuthIdentity { uid: string; email: string | null; displayName: string }

export interface AuthClient {
  /** Fires immediately with the restored session (or null) and on every change. Returns an unsubscribe function. */
  onChange(cb: (user: AuthIdentity | null) => void): () => void
  signIn(email: string, password: string, remember: boolean): Promise<void>
  register(email: string, password: string, displayName: string): Promise<void>
  signOut(): Promise<void>
  resetPassword(email: string): Promise<void>
  getToken(forceRefresh?: boolean): Promise<string | null>
}

export type AuthContext = 'login' | 'register' | 'reset' | 'generic'

/**
 * Turns SDK errors into user-safe messages. Login failures are deliberately generic so the UI never reveals
 * whether an e-mail address has an account.
 */
export function friendlyAuthError(e: unknown, context: AuthContext = 'generic'): string {
  const code = typeof e === 'object' && e && 'code' in e ? String((e as { code: unknown }).code) : ''
  switch (code) {
    case 'auth/invalid-credential':
    case 'auth/wrong-password':
    case 'auth/user-not-found':
    case 'auth/invalid-email':
      return context === 'login' ? 'Incorrect e-mail or password.' : 'Please enter a valid e-mail address.'
    case 'auth/user-disabled':
      return 'This account has been disabled. Contact an administrator.'
    case 'auth/too-many-requests':
      return 'Too many attempts. Please wait a few minutes and try again.'
    case 'auth/network-request-failed':
      return 'Network error. Check your connection and try again.'
    case 'auth/email-already-in-use':
      return 'This e-mail address cannot be used. Try signing in or resetting your password.'
    case 'auth/weak-password':
      return 'Password is too weak. Use at least 8 characters with letters and digits.'
    case 'auth/operation-not-allowed':
      return 'E-mail/password sign-in is not enabled for this Firebase project.'
    case 'auth/requires-recent-login':
      return 'For security, please sign in again and retry.'
    default:
      return context === 'login' ? 'Sign-in failed. Please try again.' : 'Something went wrong. Please try again.'
  }
}

/** Only same-origin absolute paths are accepted as a post-login destination (prevents open redirects). */
export function safeRedirect(from: unknown): string {
  return typeof from === 'string' && from.startsWith('/') && !from.startsWith('//') && !from.startsWith('/login') && !from.startsWith('/signup') ? from : '/'
}

export interface PasswordCheck { ok: boolean; rules: { label: string; ok: boolean }[] }
export function checkPassword(pw: string): PasswordCheck {
  const rules = [
    { label: 'At least 8 characters', ok: pw.length >= 8 },
    { label: 'A letter', ok: /[A-Za-z]/.test(pw) },
    { label: 'A digit', ok: /\d/.test(pw) },
  ]
  return { ok: rules.every((r) => r.ok), rules }
}
