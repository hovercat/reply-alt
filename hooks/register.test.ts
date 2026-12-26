import { expect, test } from 'claude-code/testing'
import { addSent, next, show } from './register'

function session(chosen?: string) {
  const files = new Map([['/skill/minds.json', '{"a":"Model A","b":"Model B","c":"Model C"}']])
  if (chosen) files.set('/home/me/.config/human-reader/model', `${chosen}\n`)
  const status: string[] = []
  const $ = {
    env: { get: async () => '/home/me' },
    plugin: { root: '/skill' },
    fs: {
      exists: async (path: string) => files.has(path),
      read: async (path: string) => files.get(path),
      write: async (path: string, text: string) => void files.set(path, text),
    },
    ui: { status: (text: string) => status.push(text) },
  }
  return { $: $ as never, files, status }
}

test('starts with the first model', async () => {
  const { $, status } = session()
  await show($)
  expect(status).toEqual(['Model A'])
})

test('goes around in a circle and remembers the choice', async () => {
  const { $, files, status } = session()
  expect(await next($)).toBe('Reader now uses Model B')
  await next($)
  expect(files.get('/home/me/.config/human-reader/model')).toBe('c\n')
  await next($)
  expect(status).toEqual(['Model B', 'Model C', 'Model A'])
})

test('falls back to the first model when the chosen one is gone', async () => {
  const { $, status } = session('old-model')
  await show($)
  expect(status).toEqual(['Model A'])
})

test('adds the sent reply of this session to its page', async () => {
  const ran: string[][] = []
  const $ = {
    plugin: { root: '/skill' },
    session: { id: async () => 'abc' },
    process: { run: async (argv: string[]) => (ran.push(argv), { exitCode: 0, stderr: '' }) },
  }
  await addSent($ as never)
  expect(ran).toEqual([['/skill/drafts.py', '--sent', 'abc']])
})
