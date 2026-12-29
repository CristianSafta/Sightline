const $ = (id) => document.getElementById(id)
const { schema, cohort, seed, schedule } = JSON.parse($('plan').textContent)
const practice = cohort === 'practice'
const codes = Object.keys(schedule)
const tasks = {
  turn: ['Turn freely', 'Let the head follow each target. Look off the bay on “Away”.'],
  steady: [
    'Keep the head steady',
    'Move the eyes between targets while keeping the head roughly still, even on “Away”.',
  ],
  occlusion: [
    'Step and cover',
    'On cue 4, take one short step sideways and briefly block the face from the camera. Resume on cue 5.',
  ],
}
const label = (zone) => (zone === 'off' ? 'Away' : zone)
const seconds = (ms) => (ms / 1000).toFixed(3)
const person = $('person')
const clip = $('clip')
const current = () => schedule[person.value][clip.selectedIndex]
let active = null
let draft = null

function show(section, focus) {
  for (const part of ['setup', 'live', 'review']) $(part).hidden = section !== part
  document.querySelector('header').hidden = section === 'live'
  window.scrollTo(0, 0)
  $(focus).focus({ preventScroll: true })
}

function ready() {
  $('start').disabled = !practice && !($('consent').checked && $('sync').checked)
}

function configure() {
  $('alert').hidden = true
  $('consent').checked = $('sync').checked = false
  $('position').textContent = 'Clip ' + (clip.selectedIndex + 1) + ' of 3'
  const [heading, instruction] = tasks[current().condition]
  $('task').textContent = heading
  $('instruction').textContent = instruction
  ready()
}

function assign() {
  clip.replaceChildren()
  schedule[person.value].forEach(({ condition }, index) => {
    clip.add(new Option(index + 1 + ' · ' + condition[0].toUpperCase() + condition.slice(1)))
  })
  configure()
}

// Only offer speech if the browser identifies an installed, local English voice.
// The clock is always visual. Audio latency still needs an independent check.
const synth = window.speechSynthesis
const localVoice = () => synth?.getVoices().find((v) => v.localService && /^en([-_]|$)/i.test(v.lang))
let speaking = null
function describeVoice() {
  $('method').textContent = $('voice').checked
    ? 'Check the voice against the display and mark any late windows unknown.'
    : 'Read each target aloud when it appears.'
}
function silence() {
  if (!speaking) return
  speaking = null
  synth.cancel()
}
function voiceFailed() {
  $('voice').checked = false
  describeVoice()
  if (active) return abort('Local voice failed or ran late.')
  $('alert').textContent = 'Local voice unavailable. Read each target aloud instead.'
  $('alert').hidden = false
}
function speak(text) {
  const voice = localVoice()
  if (speaking || !voice) return voiceFailed()
  const message = new SpeechSynthesisUtterance(text)
  message.voice = voice
  message.lang = voice.lang
  message.rate = 1.25
  message.onend = () => {
    if (speaking === message) speaking = null
  }
  message.onerror = () => {
    if (speaking !== message) return
    speaking = null
    voiceFailed()
  }
  speaking = message
  try {
    synth.speak(message)
  } catch {
    message.onerror()
  }
}
function checkVoice() {
  if (active) return
  $('audio').hidden = !window.SpeechSynthesisUtterance || !localVoice()
  if ($('audio').hidden) $('voice').checked = false
  describeVoice()
}
$('voice').onchange = describeVoice
$('test').onclick = () => {
  silence()
  speak('A one. Away.')
}
synth?.addEventListener('voiceschanged', checkVoice)
checkVoice()

function abort(reason) {
  if (!active) return
  cancelAnimationFrame(active.frame)
  active = null
  silence()
  configure()
  $('alert').textContent =
    reason +
    ' Timing discarded.' +
    (practice ? '' : ' Stop recording and log the failed attempt separately.')
  $('alert').hidden = false
  show('setup', 'alert')
}

function start() {
  ready()
  if (active || draft || $('start').disabled) return
  silence()
  const { condition, targets } = current()
  const participant = person.value
  const order = clip.selectedIndex + 1
  const voice = $('voice').checked
  const cue_ms = []
  const hold_ms = []
  const grid = $('screen').querySelectorAll('b, .away')
  const bars = $('progress').children
  const personLabel = practice ? 'Practice' : participant
  $('session').textContent = personLabel + ' · ' + tasks[condition][0]
  $('call').textContent = '3'
  $('next').textContent = 'First call · ' + label(targets[0])
  $('phase').textContent = 'Get ready'
  $('index').textContent = 'Countdown'
  $('time').textContent = '00.0'
  grid.forEach((cell) => cell.classList.remove('active'))
  for (const bar of bars) bar.style.setProperty('--fill', '0%')
  show('live', 'call')
  let previous = performance.now()
  let wall = Date.now()
  const deadline = previous + 3000
  let zero

  function frame() {
    const now = performance.now()
    const clock = Date.now()
    if (document.hidden) return abort('Tab hidden.')
    if (now - previous > 125 || Math.abs(clock - wall) > 125)
      return abort('Display stalled for over 125 ms.')
    previous = now
    wall = clock
    if (now < deadline) {
      const countdown = String(Math.ceil((deadline - now) / 1000))
      if ($('call').textContent !== countdown) $('call').textContent = countdown
    } else {
      // Anchor to the frame that first displays Start. Never chain timeouts.
      zero ??= now
      const elapsed = now - zero
      const ms = Math.round(elapsed)
      const i = Math.floor(elapsed / 2500)
      if (i >= 8) {
        if (speaking) return voiceFailed()
        active = null
        review({
          schema,
          cohort,
          participant,
          condition,
          order,
          seed,
          rows: 2,
          cols: 3,
          duration_ms: 20000,
          step_ms: 500,
          targets,
          cue_ms,
          hold_ms,
          end_ms: ms,
        })
        return
      }
      const within = elapsed - i * 2500
      if (i === cue_ms.length) {
        cue_ms.push(ms)
        const target = label(targets[i])
        const step = condition === 'occlusion' && i === 3
        $('index').textContent = 'Cue ' + (i + 1) + ' of 8'
        $('phase').textContent = i === 0 ? 'Start · Move' : step ? 'Step · Move' : 'Move'
        $('call').textContent = target
        $('next').textContent = i === 7 ? 'Last call' : 'Next · ' + label(targets[i + 1])
        grid.forEach((cell) => cell.classList.toggle('active', cell.textContent.includes(target)))
        if (i) bars[i - 1].style.setProperty('--fill', '100%')
        if (voice) {
          speak((step ? 'Step. ' : '') + target.replace(/(\d)/, ' $1'))
          if (!active) return
        }
      }
      if (within >= 500 && i === hold_ms.length) {
        hold_ms.push(ms)
        $('phase').textContent = condition === 'occlusion' && i === 3 ? 'Hold · Cover' : 'Hold'
      }
      bars[i].style.setProperty('--fill', within / 25 + '%')
      $('time').textContent = (Math.floor(elapsed / 100) / 10).toFixed(1).padStart(4, '0')
    }
    active.frame = requestAnimationFrame(frame)
  }
  active = { frame: requestAnimationFrame(frame) }
}

function summarize() {
  const pending = draft.reference.filter((z) => z === null).length
  const unknown = draft.reference.filter((z) => z === 'unknown').length
  $('count').textContent = 40 - pending + ' of 40 reviewed · ' + unknown + ' unknown'
  $('attest').disabled = pending > 0
  $('attest').checked = false
  $('save').disabled = $('continue').hidden = $('again').hidden = true
  $('receipt').textContent = ''
}

function addRow(target, i) {
  const row = document.createElement('div')
  const cue = label(target)
  row.className = 'row'
  row.innerHTML =
    '<strong></strong><span class="onsets"></span><div class="windows"></div><div class="bulk"><button>Held</button><button>Unknown</button></div>'
  row.firstElementChild.textContent = i + 1 + ' · ' + cue
  row.querySelector('.onsets').textContent =
    seconds(draft.cue_ms[i]) + ' → ' + seconds(draft.hold_ms[i]) + ' s'
  const offset = i * 5 + 1
  const windows = row.querySelector('.windows')
  function mark(j, zone) {
    draft.reference[offset + j] = zone
    const btn = windows.children[j]
    btn.dataset.state = zone === 'unknown' ? 'unknown' : 'held'
    btn.lastChild.textContent = zone === 'unknown' ? 'Unknown' : cue
  }
  for (let j = 0; j < 4; j++) {
    const btn = document.createElement('button')
    btn.innerHTML = '<span>' + ((offset + j) / 2).toFixed(1) + ' s</span><strong>Open</strong>'
    btn.onclick = () => {
      mark(j, draft.reference[offset + j] === target ? 'unknown' : target)
      summarize()
    }
    windows.append(btn)
  }
  row.querySelectorAll('.bulk button').forEach((btn, k) => {
    btn.setAttribute('aria-label', btn.textContent + ' for cue ' + (i + 1))
    btn.onclick = () => {
      for (let j = 0; j < 4; j++) mark(j, k === 0 ? target : 'unknown')
      summarize()
    }
  })
  $('rows').append(row)
}

function review(record) {
  draft = { ...record, reference: Array.from({ length: 40 }, (_, i) => (i % 5 ? null : 'unknown')) }
  const delay = (values, offset) => values.map((v, i) => v - i * 2500 - offset)
  const peak = Math.max(...delay(draft.cue_ms, 0), ...delay(draft.hold_ms, 500), draft.end_ms - 20000)
  $('end').textContent = 'End · ' + seconds(draft.end_ms) + ' s · ' + $('session').textContent
  $('lag').textContent = 'Peak timer delay ' + peak + ' ms'
  $('guidance').textContent = practice
    ? 'Simulate the review without a volunteer. Treat a late or missed cue as unknown.'
    : 'Stop recording. Check the synchronized clip before seeing any predictions. Mark late, missed or ambiguous windows unknown.'
  $('pledge').textContent = practice
    ? 'I understand this practice file is synthetic and cannot count as pilot evidence.'
    : 'I checked all windows against the synchronized 20-second trim without predictions. Uncertain windows are unknown.'
  $('continue').textContent = draft.order < 3 ? 'Next clip' : 'Back to setup'
  $('rows').replaceChildren()
  draft.targets.forEach(addRow)
  summarize()
  show('review', 'review-title')
}

function download() {
  if (!draft || draft.reference.includes(null) || !$('attest').checked) return
  const data = JSON.stringify({ ...draft, reviewed: true }, null, 2) + '\n'
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([data], { type: 'application/json' }))
  link.download = 'sightline-' + draft.participant + '-' + draft.condition + '-reference.json'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
  $('receipt').textContent = 'Check your downloads. Keep this reference separate from model inputs.'
  $('continue').hidden = $('again').hidden = false
}

function closeReview(advance) {
  if (!advance && !confirm('Discard this review? Any files already downloaded will remain on disk.'))
    return
  if (advance) clip.selectedIndex = draft.order % 3
  draft = null
  $('rows').replaceChildren()
  configure()
  show('setup', 'title')
}

$('fallback').hidden = true
$('cohort').textContent = { practice: 'Practice', development: 'Development', 'held-out': 'Held out' }[
  cohort
]
document.title = $('cohort').textContent + ' · Cue runner · Sightline'
$('title').textContent = practice ? 'Rehearse a clip' : 'Prepare a clip'
$('subtitle').textContent = practice
  ? 'Run a synthetic trial without a volunteer or recording. Then practise marking uncertain windows.'
  : 'Use one code per consenting volunteer. Start the separate recording before the countdown.'
$('checks').hidden = $('code').hidden = practice
$('seed').textContent = codes.length * 3 + ' planned clips · Seed ' + seed
$('screen').append(...Array.from($('bay').children, (node) => node.cloneNode(true)))
for (const strip of [$('pattern'), $('progress')]) {
  for (let i = 0; i < 8; i++) strip.append(document.createElement('span'))
}
for (const code of codes) person.add(new Option(code))
person.onchange = assign
clip.onchange = configure
$('checks').onchange = ready
$('start').onclick = start
$('stop').onclick = () => abort('Stopped by operator.')
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') abort('Stopped by operator.')
})
document.addEventListener('visibilitychange', () => {
  if (document.hidden) abort('Tab hidden.')
})
window.addEventListener('pagehide', () => abort('Page closed.'))
$('attest').onchange = () => ($('save').disabled = !$('attest').checked)
$('save').onclick = download
$('again').onclick = () => {
  if (
    confirm(
      'Clear labels for another reviewer and keep the same timing? Check that the first download is stored privately.',
    )
  )
    review(draft)
}
$('discard').onclick = () => closeReview(false)
$('continue').onclick = () => closeReview(true)
assign()
$('setup').hidden = false
