import type { EngineInterface, Register } from 'claude-code'

// Alt+M switches which model reads. The choice is one small file, so it counts for every session and for reader.py.
const chosenFile = async ($: EngineInterface) => `${await $.env.get('HOME')}/.config/human-reader/model`

async function minds($: EngineInterface): Promise<Record<string, string>> {
  return JSON.parse(await $.fs.read(`${$.plugin.root}/minds.json`))
}

async function current($: EngineInterface, names: string[]) {
  const file = await chosenFile($)
  const chosen = (await $.fs.exists(file)) ? (await $.fs.read(file)).trim() : ''
  return names.includes(chosen) ? chosen : names[0]!
}

export async function show($: EngineInterface) {
  const all = await minds($)
  $.ui.status(all[await current($, Object.keys(all))]) // drawn as "reply-alt: …"
}

export async function next($: EngineInterface) {
  const all = await minds($)
  const names = Object.keys(all)
  const name = names[(names.indexOf(await current($, names)) + 1) % names.length]!
  await $.fs.write(await chosenFile($), `${name}\n`)
  await show($)
  return `Reader now uses ${all[name]}`
}

// The page of a reply is written while it is still a draft. This adds the version that was sent.
export async function addSent($: EngineInterface) {
  const { exitCode, stderr } = await $.process.run([`${$.plugin.root}/drafts.py`, '--sent', await $.session.id()])
  if (exitCode) $.ui.log(`Could not add the sent reply to its page: ${stderr.trim().split('\n').at(-1)}`, { to: 'debug' })
}

export const register: Register = on => {
  on('session.start', async ($, e, following) => {
    const started = await following(e)
    await show($)
    // Another session may have switched.
    $.clock.every(5000, () => void show($).catch(() => {}))
    return started
  })
  on('turn.complete', ($, e, following) => {
    // Not awaited: the reply should not wait for it. Subagents (agentId) don't answer the user.
    if (!e.agentId && e.reason === 'answer') void addSent($).catch(() => {})
    return following(e)
  })
  on('ui.key', { component: 'Prompt', key: 'm', meta: true }, $ => {
    // Not awaited: a key hook has 50 ms.
    void next($)
      .catch(error => `Switching the reader failed: ${error}`)
      .then(message => $.ui.toast(message))
    return {}
  })
}
