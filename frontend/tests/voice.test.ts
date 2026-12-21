import assert from 'node:assert/strict'
import test from 'node:test'
import { hasRichContent, pickPreferredVoice, toSpokenText } from '../src/lib/voice'

test('toSpokenText strips markdown, links, and code blocks and notes on-screen code', () => {
  const input = 'Here is a **quick** example:\n\n```ts\nconst x = 1\n```\n\nSee [docs](https://example.com).'
  const spoken = toSpokenText(input)
  assert.ok(!spoken.includes('```'))
  assert.ok(!spoken.includes('https://'))
  assert.ok(!spoken.includes('**'))
  assert.match(spoken, /quick example/i)
  assert.match(spoken, /code on screen/i)
})

test('toSpokenText handles code-only replies cleanly', () => {
  assert.equal(toSpokenText('```py\nprint("hi")\n```'), "I've written the code on screen for you.")
})

test('toSpokenText trims long replies and notes written details on screen', () => {
  const long = 'First sentence is clear and helpful. ' + 'Another concise detail here. '.repeat(25)
  const spoken = toSpokenText(long, 120)
  assert.ok(spoken.length < 220)
  assert.match(spoken, /written answer on screen/i)
})

test('hasRichContent detects code blocks, tables, URLs, and long text', () => {
  assert.equal(hasRichContent('Short reply.'), false)
  assert.equal(hasRichContent('```js\n1\n```'), true)
  assert.equal(hasRichContent('| a | b |\n| - | - |'), true)
  assert.equal(hasRichContent('Check https://orbit.deepakjatov.space'), true)
  assert.equal(hasRichContent('x'.repeat(450)), true)
})

test('pickPreferredVoice prefers natural English voices', () => {
  const voices = [
    { name: 'Default French', lang: 'fr-FR', default: true },
    { name: 'Basic English', lang: 'en-US', default: false },
    { name: 'Microsoft Aria Online (Natural)', lang: 'en-US', default: false },
  ] as SpeechSynthesisVoice[]
  assert.equal(pickPreferredVoice(voices)?.name, 'Microsoft Aria Online (Natural)')
})
