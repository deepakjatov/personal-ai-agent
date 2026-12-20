import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import Home from '../src/app/page'

test('the home page prerenders without browser globals or a user session', t => {
  const fetch = t.mock.method(globalThis, 'fetch', () => {
    throw new Error('Session requests belong in the browser')
  })

  const html = renderToStaticMarkup(createElement(Home))
  assert.match(html, /Welcome to Orbit/)
  assert.match(html, /Checking session/)
  assert.equal(fetch.mock.calls.length, 0)
})
