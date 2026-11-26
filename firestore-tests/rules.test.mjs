// Run: cd firestore-tests && npm install && npm test   (needs Java 11+ for the Firestore emulator)
import { initializeTestEnvironment, assertFails, assertSucceeds } from '@firebase/rules-unit-testing'
import { doc, getDoc, setDoc, updateDoc, deleteDoc, collection, getDocs, query, where } from 'firebase/firestore'
import { readFileSync } from 'node:fs'
import { test, before, after } from 'node:test'

let env
const claims = (role, status = 'active') => ({ role, status })

before(async () => {
  env = await initializeTestEnvironment({ projectId: 'demo-autodiag', firestore: { rules: readFileSync('../firestore.rules', 'utf8'), host: '127.0.0.1', port: 8080 } })
  await env.withSecurityRulesDisabled(async (ctx) => {
    const db = ctx.firestore()
    await setDoc(doc(db, 'customers/1'), { owner_uid: 'tech1', full_name: 'A B', cin_masked: '****1234' })
    await setDoc(doc(db, 'vehicles/1'), { owner_uid: 'tech1' })
    await setDoc(doc(db, 'diagnostics/1'), { owner_uid: 'tech1' })
    await setDoc(doc(db, 'diagnostics/2'), { owner_uid: 'tech2' })
    await setDoc(doc(db, 'reports/1'), { owner_uid: 'tech1', verification_code: 'ABCD' })
    await setDoc(doc(db, 'users/tech1'), { role: 'technician' })
    await setDoc(doc(db, 'users/tech2'), { role: 'technician' })
    await setDoc(doc(db, 'activity_logs/1'), { uid: 'tech1', action: 'x' })
  })
})
after(() => env?.cleanup())

const as = (uid, c) => env.authenticatedContext(uid, c).firestore()
const anon = () => env.unauthenticatedContext().firestore()

test('anonymous users can read nothing and write nothing', async () => {
  for (const p of ['customers/1', 'vehicles/1', 'diagnostics/1', 'reports/1', 'users/tech1', 'activity_logs/1']) await assertFails(getDoc(doc(anon(), p)))
  await assertFails(setDoc(doc(anon(), 'diagnostics/9'), { owner_uid: 'x' }))
})

test('owner (active technician) reads own documents only', async () => {
  const db = as('tech1', claims('technician'))
  for (const p of ['customers/1', 'vehicles/1', 'diagnostics/1', 'reports/1', 'users/tech1']) await assertSucceeds(getDoc(doc(db, p)))
  await assertFails(getDoc(doc(db, 'diagnostics/2')))
  await assertFails(getDoc(doc(db, 'users/tech2')))
  await assertFails(getDoc(doc(db, 'activity_logs/1')))
})

test('listing is allowed only when the query is restricted to the owner', async () => {
  const db = as('tech1', claims('technician'))
  await assertSucceeds(getDocs(query(collection(db, 'diagnostics'), where('owner_uid', '==', 'tech1'))))
  await assertFails(getDocs(collection(db, 'diagnostics')))
  await assertFails(getDocs(query(collection(db, 'diagnostics'), where('owner_uid', '==', 'tech2'))))
})

test('another technician cannot read someone elses documents', async () => {
  const db = as('tech2', claims('technician'))
  for (const p of ['customers/1', 'vehicles/1', 'diagnostics/1', 'reports/1', 'users/tech1']) await assertFails(getDoc(doc(db, p)))
})

test('pending and disabled accounts read nothing business-related', async () => {
  for (const status of ['pending', 'disabled']) {
    const db = as('tech1', claims('technician', status))
    await assertFails(getDoc(doc(db, 'customers/1')))
    await assertFails(getDoc(doc(db, 'diagnostics/1')))
  }
  await assertFails(getDoc(doc(as('tech1', {}), 'diagnostics/1'))) // no claims at all
})

test('a client cannot grant itself admin by writing or by claiming a role in a document', async () => {
  const db = as('tech1', claims('technician'))
  await assertFails(setDoc(doc(db, 'users/tech1'), { role: 'admin', status: 'active' }))
  await assertFails(updateDoc(doc(db, 'users/tech1'), { role: 'admin' }))
})

test('admins read everything but still cannot write from a client', async () => {
  const db = as('admin1', claims('admin'))
  for (const p of ['customers/1', 'vehicles/1', 'diagnostics/1', 'diagnostics/2', 'reports/1', 'users/tech2', 'activity_logs/1']) await assertSucceeds(getDoc(doc(db, p)))
  await assertFails(setDoc(doc(db, 'diagnostics/1'), { owner_uid: 'admin1' }))
  await assertFails(deleteDoc(doc(db, 'activity_logs/1')))
  await assertFails(setDoc(doc(db, 'customers/77'), { owner_uid: 'admin1' }))
})

test('suspended admin loses admin read access', async () => {
  await assertFails(getDoc(doc(as('admin1', claims('admin', 'disabled')), 'diagnostics/2')))
})

test('technicians cannot write or delete their own documents', async () => {
  const db = as('tech1', claims('technician'))
  await assertFails(setDoc(doc(db, 'diagnostics/1'), { owner_uid: 'tech1', severity: 'none' }))
  await assertFails(updateDoc(doc(db, 'customers/1'), { full_name: 'Hacked' }))
  await assertFails(deleteDoc(doc(db, 'reports/1')))
  await assertFails(setDoc(doc(db, 'diagnostics/new'), { owner_uid: 'tech1' }))
})

test('unknown collections are closed', async () => {
  await assertFails(getDoc(doc(as('admin1', claims('admin')), 'secrets/1')))
  await assertFails(setDoc(doc(as('admin1', claims('admin')), 'secrets/1'), { a: 1 }))
})
