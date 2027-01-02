'use strict'
const $ = (id) => document.getElementById(id)
const { cases, width, height, fps } = JSON.parse($('dataset').textContent)
const video = $('video')
const labels = {
  reach: 'Reached',
  touch: 'Touched',
  lift: 'Picked up',
  inspect: 'Inspected',
  return: 'Put back',
  held: 'Held at end',
  attempt: 'Reached short',
  adjust: 'Moved on shelf',
  basket: 'Placed in basket',
  misplaced: 'Returned elsewhere',
}
const places = { upper: 'Upper shelf', lower: 'Lower shelf', hand: 'In hand', basket: 'In basket' }
const title = (value) => value.replace(/[_-]/g, ' ').replace(/^./, (c) => c.toUpperCase())
const seconds = (ms) => (ms / 1000).toFixed(3)
const names = (id) => selected.products.find((p) => p.id === id)?.name || id || 'None'
const element = (tag, text) => {
  const node = document.createElement(tag)
  node.textContent = text
  return node
}
let selected, visible, index, frame
const filters = ['split', 'scenario', 'shopper', 'tagsFilter']
for (const key of filters) {
  const options = cases.flatMap((c) => (key === 'tagsFilter' ? c.tags : c[key]))
  for (const value of [...new Set(options)].sort()) {
    $(key).add(new Option(key === 'shopper' ? value : title(value), value))
  }
  $(key).onchange = filter
}
$('totals').textContent =
  cases.length +
  ' clips · ' +
  ($('shopper').length - 1) +
  ' shoppers · ' +
  width +
  ' × ' +
  height +
  ' · ' +
  fps +
  ' fps'
$('stage').style.aspectRatio = width + '/' + height
$('reset').onclick = () => {
  filters.forEach((key) => ($(key).value = ''))
  filter()
}
$('clip').onchange = () => openClip($('clip').selectedIndex)
$('prev').onclick = () => openClip(index - 1)
$('next').onclick = () => openClip(index + 1)

function filter(requested) {
  visible = cases.filter((c) =>
    filters.every((key) => {
      const value = $(key).value
      return !value || (key === 'tagsFilter' ? c.tags.includes(value) : c[key] === value)
    }),
  )
  $('clip').replaceChildren(...visible.map((c) => new Option(c.id, c.id)))
  $('review').hidden = $('clip').disabled = !visible.length
  $('empty').hidden = Boolean(visible.length)
  if (!visible.length) return video.pause()
  const id = typeof requested === 'string' ? requested : selected?.id || location.hash.slice(1)
  openClip(
    Math.max(
      0,
      visible.findIndex((c) => c.id === id),
    ),
  )
}

function openClip(i) {
  index = i
  $('clip').selectedIndex = index
  $('counter').textContent = 'Clip ' + (i + 1) + ' of ' + visible.length
  $('prev').disabled = i === 0
  $('next').disabled = i === visible.length - 1
  if (selected === visible[i]) return
  video.pause()
  selected = visible[i]
  history.replaceState(null, '', '#' + encodeURIComponent(selected.id))
  $('title').textContent = title(selected.scenario)
  $('meta').textContent = title(selected.split) + ' · Shopper ' + selected.shopper + ' · ' + selected.id
  const partner = selected.pair && cases.find((c) => c.pair === selected.pair && c !== selected)
  $('partner').hidden = !partner
  if (partner) {
    $('partner').title = 'Same opening for at least ' + (selected.shared / fps).toFixed(2) + ' s'
    $('partner').onclick = () => {
      const current = frame
      // Preserve matching filters and the current playhead.
      if ($('scenario').value) $('scenario').value = ''
      if (!partner.tags.includes($('tagsFilter').value)) $('tagsFilter').value = ''
      filter(partner.id)
      seek(current)
    }
  }
  $('ticks').replaceChildren(
    ...selected.ticks.map((t, j) => {
      const button = element('button', j + 1)
      button.title = (t / fps).toFixed(2) + ' s'
      button.setAttribute('aria-label', 'Sample ' + (j + 1) + ' at ' + button.title)
      button.onclick = () => seek(t)
      return button
    }),
  )
  $('methods').replaceChildren(
    ...selected.predictions.map((p, j) => {
      const label = element('span', '')
      const dot = element('i', '')
      dot.className = j ? 'second' : 'first'
      label.append(dot, element('span', p.label))
      return label
    }),
  )
  $('movie').href = selected.video
  $('truth').href = selected.truth
  $('tags').replaceChildren(...selected.tags.map((tag) => element('span', title(tag))))
  $('look').textContent = names(selected.first_look)
  $('reach').textContent = names(selected.first_reach)
  $('positions').replaceChildren(
    ...selected.products.map((p) => {
      const row = document.createElement('tr')
      row.append(
        element('th', p.name),
        element('td', places[p.initial] || p.initial),
        element('td', places[p.final] || p.final),
      )
      return row
    }),
  )
  $('events').scrollTop = 0
  $('events').replaceChildren(
    ...selected.events.map((e) => {
      const button = document.createElement('button')
      const inspection = {
        close: 'Brought close',
        turn: 'Turned in hand',
        both: 'Brought close and turned',
      }
      const detail = element(
        'b',
        e.basis ? 'Inspect · ' + inspection[e.basis] : labels[e.kind] || title(e.kind),
      )
      detail.append(element('small', names(e.product)))
      button.append(detail, element('span', seconds(e.start) + '–' + seconds(e.end) + ' s'))
      button.onclick = () => seek(e.first)
      return button
    }),
  )
  if (!selected.events.length) $('events').append(element('p', 'No labeled product actions.'))
  $('scrub').max = selected.gaze.length - 1
  $('error').hidden = true
  video.src = selected.video
  video.playbackRate = Number($('speed').value)
  showFrame(0)
}

function showFrame(i) {
  const n = selected.gaze.length
  frame = Math.max(0, Math.min(n - 1, i))
  $('scrub').value = frame
  $('back').disabled = frame === 0
  $('forward').disabled = frame === n - 1
  $('frame').textContent = 'Frame ' + (frame + 1) + ' of ' + n
  $('time').textContent =
    (frame / fps).toFixed(2) + ' / ' + (selected.duration_ms / 1000).toFixed(2) + ' s'
  const gaze = selected.gaze[frame]
  const onTarget = Array.isArray(gaze)
  selected.ticks.forEach((t, j) => {
    const button = $('ticks').children[j]
    if (frame === t) button.setAttribute('aria-current', 'time')
    else button.removeAttribute('aria-current')
  })
  for (let j = 0; j < 2; j++) {
    const marker = $('p' + j)
    const prediction = selected.predictions[j]
    const value = prediction?.points[frame]
    const mapped = Array.isArray(value)
    marker.hidden = !mapped || video.seeking || video.readyState < 2
    if (!prediction) continue
    if (mapped) {
      marker.style.left = value[0] * 100 + '%'
      marker.style.top = value[1] * 100 + '%'
    }
    const distance =
      mapped &&
      onTarget &&
      Math.round(Math.hypot(width * (value[0] - gaze[0]), height * (value[1] - gaze[1])))
    const detail = mapped ? (onTarget ? distance + ' px' : 'mapped') : value
    $('methods').children[j].lastChild.textContent = prediction.label + (detail ? ' · ' + detail : '')
  }
  $('target').toggleAttribute(
    'hidden',
    !$('overlay').checked || !onTarget || video.seeking || video.readyState < 2,
  )
  if (onTarget) {
    $('target').style.left = gaze[0] * 100 + '%'
    $('target').style.top = gaze[1] * 100 + '%'
    $('aim').textContent = gaze[2] ? names(gaze[2]) : 'In frame'
  } else {
    $('aim').textContent = gaze === 'away' ? 'Offscreen' : 'Unscored'
  }
  selected.events.forEach((e, j) => {
    const button = $('events').children[j]
    if (frame >= e.first && frame < e.stop) button.setAttribute('aria-current', 'time')
    else button.removeAttribute('aria-current')
  })
}

function seek(i) {
  video.pause()
  // Aim just inside each frame, clear of decoder rounding at the boundary.
  video.currentTime = (i + 0.1) / fps
  showFrame(i)
}
$('jumpEnd').onclick = () => seek(selected.gaze.length - 1)
$('back').onclick = () => seek(frame - 1)
$('forward').onclick = () => seek(frame + 1)
$('scrub').oninput = () => seek(Number($('scrub').value))
$('overlay').onchange = () => showFrame(frame)
$('speed').onchange = () => (video.playbackRate = Number($('speed').value))
$('play').onclick = video.onclick = () => {
  if (!video.paused) return video.pause()
  if (frame === selected.gaze.length - 1) video.currentTime = 0
  video.play().catch((error) => {
    if (error.name !== 'AbortError') $('error').hidden = false
  })
}
video.onplay =
  video.onpause =
  video.onloadedmetadata =
    () => {
      $('play').ariaLabel = video.paused ? 'Play video' : 'Pause video'
      $('playIcon').setAttribute('d', video.paused ? 'M4 2l14 8L4 18Z' : 'M4 2h4v16H4zm8 0h4v16h-4Z')
    }
video.onerror = () => {
  $('target').setAttribute('hidden', '')
  $('error').hidden = false
}
const sync = () => showFrame(Math.floor(video.currentTime * fps))
video.onloadeddata = video.onseeked = video.onended = sync
if (video.requestVideoFrameCallback) {
  function present(_, { mediaTime }) {
    if (!video.seeking && !video.paused) showFrame(Math.round(mediaTime * fps))
    video.requestVideoFrameCallback(present)
  }
  video.requestVideoFrameCallback(present)
} else {
  video.ontimeupdate = sync
}
const example = cases.find(
  (c) => c.split === 'dev' && c.scenario === 'return_then_take' && c.shopper === 'S01',
)
const query = new URLSearchParams(location.search)
for (const key of ['split', 'tagsFilter']) {
  const value = query.get(key === 'split' ? key : 'tag')
  if (value && [...$(key).options].some((o) => o.value === value)) $(key).value = value
}
const requested = cases.find((c) => c.id === location.hash.slice(1))
if (requested) {
  if ($('split').value !== requested.split) $('split').value = ''
  if (!requested.tags.includes($('tagsFilter').value)) $('tagsFilter').value = ''
}
filter(requested?.id || example?.id)
