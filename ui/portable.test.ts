import { afterEach, assert, expect, it, vi } from 'vitest'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.resetModules()
})

async function site(name?: string) {
  const data = new TextEncoder().encode('original')
  const hash = Buffer.from(await crypto.subtle.digest('SHA-256', data)).toString('hex')
  const file = name ?? 'media/' + hash + '.jpg'
  const preview = 'media/' + 'b'.repeat(64) + '.webp'
  const textContent = JSON.stringify({
    json: {},
    assets: {},
    files: { '/sample': { file, preview, type: 'image/jpeg', bytes: data.length } },
  })
  const prefix = 'https://example.invalid/previews/sightline/'
  vi.stubGlobal('window', { location: { href: prefix + 'index.html#/photos/sample?photo=4' } })
  vi.stubGlobal('document', { getElementById: () => ({ textContent }) })
  const read = vi.fn(async () => new Response(data))
  vi.stubGlobal('fetch', read)
  const api = await import('./portable')
  return { api, read, url: prefix + file, preview: prefix + preview, data }
}

it('the site resolves relative files without substituting a thumbnail for original pixels', async () => {
  const { api, read, url, preview, data } = await site()
  expect(api.hosted).toBe(true)
  expect(api.asset('/sample')).toBe(url)
  expect(api.thumbnail('/sample')).toBe(preview)
  expect(read).not.toHaveBeenCalled()
  const file = await api.exampleFile('/sample', 'sample.jpg')
  expect(file.type).toBe('image/jpeg')
  expect(new Uint8Array(await file.arrayBuffer())).toEqual(data)
  expect(read).toHaveBeenCalledWith(
    url,
    expect.objectContaining({ mode: 'same-origin', credentials: 'omit', redirect: 'error' }),
  )
  expect(() => api.embeddedFile('/sample', 'sample.jpg')).toThrow()
})

it('the site rejects stale bytes and missing files', async () => {
  const { api, read } = await site()
  read.mockResolvedValueOnce(new Response('otherpic'))
  await expect(api.exampleFile('/sample', 'sample.jpg')).rejects.toThrow(/does not match/)
  read.mockResolvedValueOnce(new Response('missing', { status: 404 }))
  await expect(api.exampleFile('/sample', 'sample.jpg')).rejects.toThrow(/unavailable/)
})

it.each(['https://example.invalid/file', '../local.jpg', 'media/private.txt'])(
  'rejects unregistered asset paths like %s',
  async (name) => {
    const { api, read } = await site(name)
    await expect(api.exampleFile('/sample', 'test')).rejects.toThrow(/path/)
    expect(read).not.toHaveBeenCalled()
  },
)

it.each(['native', 'fallback'])('preserves offline binary assets with %s decoding', async (mode) => {
  const bytes = Buffer.from(Array.from({ length: 256 }, (_, i) => i))
  const sample = { data: bytes.toString('base64'), type: 'video/mp4' }
  const textContent = JSON.stringify({ json: {}, assets: { '/clip': sample } })
  vi.stubGlobal('document', { getElementById: () => ({ textContent }) })
  const native = vi.fn((data: string) => Buffer.from(data, 'base64'))
  vi.stubGlobal(
    'Uint8Array',
    Object.assign(class extends Uint8Array {}, { fromBase64: mode === 'native' ? native : undefined }),
  )
  const create = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:clip')
  const { asset, embeddedFile } = await import('./portable')

  expect(asset('/clip')).toBe('blob:clip')
  expect(asset('/clip')).toBe('blob:clip')
  expect(create).toHaveBeenCalledTimes(1)
  const file = embeddedFile('/clip', 'film.mp4')
  expect(file.name).toBe('film.mp4')
  for (const binary of [create.mock.calls[0][0], file]) {
    assert.instanceOf(binary, Blob)
    expect(binary.type).toBe(sample.type)
    expect(Buffer.from(await binary.arrayBuffer())).toEqual(bytes)
  }
  expect(native).toHaveBeenCalledTimes(mode === 'native' ? 2 : 0)
})

it('reads only requested standalone blocks and preserves short final words and gzip files', async () => {
  // Vectors from Python b85encode, including the HTML-safe substitute for '<'.
  const blocks: Record<string, string> = {
    photo: '0000:|NsC0',
    one: '{{',
    two: '|Nj',
    three: '|Ns9',
    credits: 'ABzY8000000t(AW&B@6J0EVUzHU$6x00',
  }
  const assets = Object.fromEntries(
    Object.keys(blocks).map((key) => [key, { type: 'image/webp', base85: key }]),
  )
  const manifest = JSON.stringify({
    json: {},
    assets: { ...assets, credits: { type: 'text/plain', base85: 'credits', encoding: 'gzip' } },
  })
  const lookup = vi.fn((id: string) => ({
    textContent: id === 'sightline-demo' ? manifest : blocks[id],
  }))
  vi.stubGlobal('document', { getElementById: lookup })
  const { embeddedFile } = await import('./portable')
  expect(lookup).toHaveBeenCalledTimes(1)
  const read = (key: string) => embeddedFile(key, key)
  expect(await read('credits').text()).toBe('hello')
  expect(lookup).toHaveBeenCalledTimes(2)
  for (const [key, hex] of Object.entries({
    photo: '00000049ffffffff',
    one: 'ff',
    two: 'ffff',
    three: 'ffffff',
  }))
    expect(Buffer.from(await read(key).arrayBuffer()).toString('hex')).toBe(hex)
})
