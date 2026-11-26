/**
 * Firebase Web SDK wiring (Authentication only; Firestore is written by the backend).
 *
 * The values below are the *public* web-app configuration shown in the Firebase console. They identify
 * the project and are safe in the browser - security comes from Firebase Auth + backend token checks +
 * Firestore rules. NEVER put a service-account key or any Admin credential in the frontend.
 */
import type { AuthClient } from '@/lib/authClient'

export const AUTH_MODE: 'firebase' | 'apikey' = import.meta.env.VITE_AUTH_MODE === 'firebase' ? 'firebase' : 'apikey'

const env = import.meta.env as Record<string, string | undefined>
const REQUIRED = ['VITE_FIREBASE_API_KEY', 'VITE_FIREBASE_AUTH_DOMAIN', 'VITE_FIREBASE_PROJECT_ID', 'VITE_FIREBASE_APP_ID'] as const

const isPlaceholder = (v: string | undefined) => !v || /^(your|xxx|changeme|<)/i.test(v.trim()) || v.includes('your-')

/** Names of required settings that are missing or still placeholders (empty array => configured). */
export function missingFirebaseConfig(source: Record<string, string | undefined> = env): string[] {
  return REQUIRED.filter((k) => isPlaceholder(source[k]))
}

export async function createFirebaseAuthClient(): Promise<AuthClient> {
  const [{ initializeApp, getApps }, fa] = await Promise.all([import('firebase/app'), import('firebase/auth')])
  const app = getApps()[0] ?? initializeApp({
    apiKey: env.VITE_FIREBASE_API_KEY, authDomain: env.VITE_FIREBASE_AUTH_DOMAIN, projectId: env.VITE_FIREBASE_PROJECT_ID,
    appId: env.VITE_FIREBASE_APP_ID, messagingSenderId: env.VITE_FIREBASE_MESSAGING_SENDER_ID,
  })
  const auth = fa.getAuth(app)
  const identity = (u: import('firebase/auth').User | null) => (u ? { uid: u.uid, email: u.email, displayName: u.displayName ?? '' } : null)

  return {
    onChange: (cb) => fa.onAuthStateChanged(auth, (u) => cb(identity(u))),
    async signIn(email, password, remember) {
      // "Keep me signed in" => persists across browser restarts (default); otherwise the session ends with the tab.
      await fa.setPersistence(auth, remember ? fa.browserLocalPersistence : fa.browserSessionPersistence)
      await fa.signInWithEmailAndPassword(auth, email, password)
    },
    async register(email, password, displayName) {
      const cred = await fa.createUserWithEmailAndPassword(auth, email, password)
      await fa.updateProfile(cred.user, { displayName })
      fa.sendEmailVerification(cred.user).catch(() => undefined) // best effort; not required for access (admin approval is)
    },
    signOut: () => fa.signOut(auth),
    async resetPassword(email) {
      await fa.sendPasswordResetEmail(auth, email)
    },
    getToken: async (force = false) => (auth.currentUser ? auth.currentUser.getIdToken(force) : null),
  }
}
