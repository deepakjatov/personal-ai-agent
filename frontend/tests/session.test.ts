import { test } from 'node:test'
import assert from 'node:assert/strict'
import { bootstrap, workspaceWriter } from '../src/lib/session'

test('anonymous bootstrap never requests a workspace', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json({authenticated:false, configured:true}))
  assert.deepEqual(await bootstrap(), {configured:true})
  assert.equal(fetch.mock.calls.length, 1)
  assert.equal(fetch.mock.calls[0].arguments[0], '/api/auth/session')
})

test('session writes coalesce updates, carry the tab ID, and retain the version on conflict', async t => {
  Object.defineProperty(globalThis, 'window', {value:globalThis, configurable:true})
  t.after(() => { Reflect.deleteProperty(globalThis, 'window') })
  const saved: {current: string; version: number}[] = []
  const notices: string[] = []
  t.mock.method(globalThis, 'fetch', async (url: string, options: RequestInit) => {
    if (url === '/api/auth/session') return Response.json({authenticated:true, session:'tab-session'})
    assert.equal(url, '/api/workspace')
    assert.equal(new Headers(options.headers).get('X-Orbit-Session'), 'tab-session')
    if (options.method !== 'PUT') return Response.json({version:1, settings:{}, current:null, chats:[]})
    const {current, version} = JSON.parse(String(options.body))
    saved.push({current, version})
    if (saved.length === 2) return Response.json({detail:'Conflict'}, {status:409})
    return Response.json({version:version + 1})
  })
  const {workspace} = await bootstrap()
  assert.ok(workspace)
  const writer = workspaceWriter(workspace.version, message => notices.push(message))
  writer.schedule({...workspace, current:'older'}, true)
  writer.schedule({...workspace, current:'latest'}, false)
  assert.ok(await writer.flush())
  writer.schedule({...workspace, current:'next'}, false)
  assert.equal(await writer.flush(), false)
  assert.match(notices.at(-1)!, /unsaved.*Conflict/)
  assert.ok(await writer.flush())
  assert.deepEqual(saved, [
    {current:'latest', version:1}, {current:'next', version:2}, {current:'next', version:2},
  ])
})
