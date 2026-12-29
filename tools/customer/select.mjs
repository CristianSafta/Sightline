// Use the exact picker in Node for numerical tests on decoded RGBA samples.
// Bundle in memory so the research code needs neither a dev server nor a browser.
import { build } from 'vite'
import { fileURLToPath } from 'node:url'

export async function buildSelector() {
  const result = await build({
    configFile: false,
    logLevel: 'error',
    build: {
      write: false,
      lib: { entry: fileURLToPath(new URL('./measure.mjs', import.meta.url)), formats: ['es'] },
    },
  })
  const output = (Array.isArray(result) ? result[0] : result).output
  if (output.filter((x) => x.type === 'chunk').length !== 1)
    throw Error('Expected a single picker bundle.')
  const bytes = Buffer.from(output.find((x) => x.type === 'chunk').code)
  const { VisitSelection, spaced } = await import(
    'data:text/javascript;base64,' + bytes.toString('base64')
  )
  return (frames) => {
    if (!Array.isArray(frames) || frames.length < 5 || frames.length > 241)
      throw Error('Send 5 to 241 ordered frames.')
    const picker = new VisitSelection()
    for (const frame of frames) picker.observe(frame, frame.seconds)
    const { motion, proposal } = picker.finish()
    return {
      even: spaced(frames.length),
      motion: motion.indices,
      poses: proposal.indices,
      warning: motion.warning,
    }
  }
}
