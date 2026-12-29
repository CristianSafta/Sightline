// The builder adds the audited, public study subset before this file.
const one = (q) => document.querySelector(q)
const all = (q) => Array.from(document.querySelectorAll(q))
const player = one('video')
const fields = all('canvas').map((canvas) => canvas.getContext('2d', { alpha: false }))
const seek = one('input')
const play = one('#play')
const text = one('#detail')
const dialog = one('dialog')
const guides = all('.guide')
const cueNames = ['Look', 'Reach', 'Grip', 'Lift', 'Return']
const can = { A: 'Berry', B: 'Apple' }
const { width, height, count, fps, moments, examples } = study
let first = 0
let frame = moments[3]
let guide = true
let ready = false
let preview = true
let pending = null
let tick = 0

function label(letter) {
  const product = can[letter]
  return '<span><i class="' + product.toLowerCase() + '"></i>' + product + '</span>'
}
function node(pair, row, column) {
  const side = column === 1 && pair === 1 ? 1 - row : row
  const { choice } = examples[2 * side + pair]
  return (
    '<button data-open="' +
    side +
    '" data-column="' +
    column +
    '" aria-label="' +
    (column ? 'Reached for ' : 'First look at ') +
    can[choice[column]] +
    ', follow ' +
    can[choice[0]] +
    ' to ' +
    can[choice[1]] +
    '">' +
    label(choice[column]) +
    '</button>'
  )
}
all('.diagram').forEach((el, pair) => {
  el.setAttribute('aria-label', 'Recorded paths for pair ' + (pair + 1))
  const path = (from, to, i) =>
    '<path data-path="' +
    i +
    '" vector-effect="non-scaling-stroke" d="M0 ' +
    from +
    ' C45 ' +
    from +
    ' 55 ' +
    to +
    ' 100 ' +
    to +
    '"/>'
  el.innerHTML =
    '<span>First look</span><span>Reached for</span>' +
    node(pair, 0, 0) +
    node(pair, 0, 1) +
    node(pair, 1, 0) +
    node(pair, 1, 1) +
    '<svg class="links" aria-hidden="true" viewBox="0 0 100 74" preserveAspectRatio="none">' +
    path(17, pair ? 57 : 17, 0) +
    path(57, pair ? 17 : 57, 1) +
    '</svg>'
})
for (const key of ['A', 'B']) {
  const clip = examples.find((e) => e.choice[0] === key)
  const tail = examples.find((e) => e.choice[1] === key)
  const x = clip.choice[0],
    y = tail.choice.slice(1)
  const row = (name, answer, meaning) =>
    '<tr><th scope="row">' +
    name +
    '</th><td><code>' +
    answer +
    '</code></td><td>' +
    meaning +
    '</td></tr>'
  one('#answers').insertAdjacentHTML(
    'beforeend',
    row('Opening ' + key, x, can[x]) + row('Ending ' + key, y, can[y[0]] + ' out and back'),
  )
}
for (const [i, n] of moments.entries()) {
  const button = document.createElement('button')
  button.type = 'button'
  button.disabled = true
  button.innerHTML = cueNames[i] + ' <small>' + (n / fps).toFixed(2) + ' s</small>'
  button.addEventListener('click', () => jump(n))
  one('.cues').append(button)
}
function paintGuide(picture) {
  const [x, y, end, bottom] = picture.target
  const box =
    '<rect x="' +
    (x - 14) +
    '" y="' +
    (y - 14) +
    '" width="' +
    (end - x + 28) +
    '" height="' +
    (bottom - y + 28) +
    '" rx="13"/>'
  if (!picture.eye) return box
  const [[a, b], [c, d]] = [picture.eye, picture.point]
  return (
    box +
    '<path d="M' +
    a +
    ' ' +
    b +
    'L' +
    c +
    ' ' +
    d +
    '" stroke-dasharray="13 9"/><circle cx="' +
    a +
    '" cy="' +
    b +
    '" r="9"/><circle cx="' +
    c +
    '" cy="' +
    d +
    '" r="9"/>'
  )
}
function describe(step) {
  const target = can[examples[first * 2].choice[0]]
  const other = can[examples[first * 2 + 1].choice[1]]
  return [
    'Both visits start with the same look at ' +
      target +
      '. The next four pictures went to a separate reader.',
    'The hand goes toward ' + target + ' in Pair 1 and ' + other + ' in Pair 2.',
    'The hand is around each can. A grip alone cannot tell us whether the can moved out.',
    'Both cans are clear of the shelf. Pair 1 shows ' + target + ' and Pair 2 shows ' + other + '.',
    'Both cans are back. The ending alone hides what happened in between.',
  ][step]
}
const cues = all('.cues button')
function paint(n) {
  frame = Math.max(0, Math.min(n, count - 1))
  const step = moments.indexOf(frame)
  if (!player.seeking) seek.value = String(frame)
  seek.setAttribute('aria-valuetext', 'Frame ' + (frame + 1) + ' of ' + count)
  one('output').textContent = (frame / fps).toFixed(2) + ' / 7 s'
  for (const [i, ctx] of fields.entries()) {
    if (ready && !player.seeking && player.readyState >= 2)
      ctx.drawImage(player, width * i, height * first, width, height, 0, 0, width, height)
    const visible = guide && step >= 0 && player.paused
    guides[i].innerHTML = visible ? paintGuide(examples[2 * first + i].shots[step]) : ''
  }
  for (const [i, b] of cues.entries())
    b.setAttribute('aria-pressed', String(i === step && player.paused))
  const message = !player.paused
    ? 'Both visits play on one clock. Pause or choose a moment to inspect the pictures.'
    : step >= 0
      ? describe(step)
      : 'Paused between readings. Choose one of the five moments to see the evidence.'
  if (text.textContent !== message) text.textContent = message
}
function choose(which) {
  first = which
  for (const el of all('.diagram')) el.dataset.path = String(first)
  for (const b of all('[data-open]'))
    b.setAttribute('aria-pressed', String(Number(b.dataset.open) === first))
  fields.forEach(({ canvas }, side) => {
    const { choice } = examples[2 * first + side]
    canvas.setAttribute(
      'aria-label',
      'First look at ' + can[choice[0]] + ', reach for ' + can[choice[1]] + ', lift and return.',
    )
  })
  if (ready) paint(frame)
}
all('[data-open]').forEach((b) => b.addEventListener('click', () => choose(Number(b.dataset.open))))
function playState() {
  const on = !player.paused
  const action = on ? 'Pause' : player.ended ? 'Replay' : 'Play both'
  play.querySelector('span').textContent = action
  for (const [i, b] of all('.label').entries()) {
    b.setAttribute('aria-label', action + ' from pair ' + (i + 1))
    b.querySelector('span').textContent = on ? 'Ⅱ' : '▶'
  }
  play.querySelector('path').setAttribute('d', on ? 'M5 4H10V20H5ZM14 4H19V20H14Z' : 'M5 4L20 12L5 20Z')
}
function jump(n) {
  if (!ready) return
  player.pause()
  preview = false
  pending = n
  player.currentTime = (n + 0.25) / fps
  seek.value = String(n)
}
// Only commit a new pair at the video's presentation cadence.
const presentation = typeof player.requestVideoFrameCallback === 'function'
function stopDrawing() {
  if (presentation) player.cancelVideoFrameCallback(tick)
  else cancelAnimationFrame(tick)
}
function sendFrame(time, metadata) {
  if (player.paused) return
  if (!player.seeking && (metadata || !presentation)) {
    const n = metadata ? Math.round(metadata.mediaTime * fps) : Math.floor(player.currentTime * fps)
    if (n !== frame || metadata) paint(n)
  }
  tick = presentation ? player.requestVideoFrameCallback(sendFrame) : requestAnimationFrame(sendFrame)
}
for (const b of all('.label')) b.addEventListener('click', () => play.click())
play.addEventListener('click', () => {
  if (!player.paused) {
    player.pause()
    return
  }
  if (preview || frame === count - 1 || player.ended) player.currentTime = 0
  preview = false
  pending = null
  player.play().catch((error) => {
    if (error.name !== 'AbortError') unavailable()
  })
})
seek.addEventListener('input', () => jump(Number(seek.value)))
one('#outline').addEventListener('click', (e) => {
  guide = !guide
  e.currentTarget.setAttribute('aria-pressed', String(guide))
  if (!player.paused || !moments.includes(frame)) {
    const near = moments.reduce((a, b) => (Math.abs(a - frame) <= Math.abs(b - frame) ? a : b))
    if (guide) jump(near)
  }
  if (ready) paint(frame)
})
player.addEventListener('play', () => {
  stopDrawing()
  playState()
  sendFrame()
})
player.addEventListener('pause', () => {
  stopDrawing()
  playState()
  if (!player.seeking) paint(Math.floor(player.currentTime * fps))
})
player.addEventListener('ended', () => {
  playState()
  paint(count - 1)
})
player.addEventListener('seeked', () => {
  if (player.seeking || !ready) return
  const n = Math.floor(player.currentTime * fps)
  if (pending !== null && pending !== n) return
  pending = null
  paint(n)
  playState()
})
function unavailable() {
  ready = false
  for (const b of all('.label')) b.disabled = true
  one('#error').hidden = false
  one('.player').hidden = true
}
function setup() {
  if (ready) return
  if (
    player.videoWidth !== width * 2 ||
    player.videoHeight !== height * 2 ||
    Math.abs(player.duration - 7) > 0.001
  ) {
    unavailable()
    return
  }
  ready = true
  playState()
  for (const control of [...cues, play, seek, ...all('.label')]) control.disabled = false
  pending = frame
  player.currentTime = (frame + 0.25) / fps
}
choose(0)
player.addEventListener('loadeddata', setup)
player.addEventListener('error', unavailable)
if (player.error) unavailable()
else if (player.readyState >= 2) setup()
for (const button of [one('#explain'), one('#read')])
  button.addEventListener('click', () => {
    player.pause()
    dialog.showModal()
    one('.body').scrollTop = 0
  })
one('#close').addEventListener('click', () => dialog.close())
dialog.addEventListener('click', (e) => {
  if (e.target === dialog && e.composedPath()[0] === dialog) {
    const r = dialog.getBoundingClientRect()
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)
      dialog.close()
  }
})
document.addEventListener('visibilitychange', () => {
  if (document.hidden) player.pause()
})
