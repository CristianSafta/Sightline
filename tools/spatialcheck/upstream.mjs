/** Run only the pinned parser, mesh builder and route against in-memory fixtures. */
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { resolve } from 'node:path'
import { runInNewContext } from 'node:vm'
import ts from 'typescript'

// SHA-256 of LF-normalized files from the commit and npm packages in README.md.
function verified(file, digest) {
  const source = readFileSync(file, 'utf8').replaceAll('\r\n', '\n')
  assert.equal(createHash('sha256').update(source).digest('hex'), digest, `Unexpected source: ${file}`)
  return source
}

export function loadRoute(root) {
  const local = createRequire(resolve(root, 'deno.lock'))
  const packages = {}
  for (const [name, digest] of Object.entries({
    three: '48d46eb98293e9aceb81a783a7f53a3d40ce4f92e665c6d80c33c93eed5537ed',
    'obj-file-parser': '66b518c14475cb3718fbb0326724d78ea23e4765868c4579880a93d1237fae86',
  })) {
    const file = local.resolve(name)
    verified(file, digest)
    packages[`npm:${name}`] = local(file)
  }

  function load(file, digest, dependencies) {
    const source = verified(resolve(root, 'src', file), digest)
    const { outputText } = ts.transpileModule(source, {
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        target: ts.ScriptTarget.ES2022,
        esModuleInterop: true,
      },
    })
    const exports = {}
    // The route tests `ray instanceof Array`, so share the fixture's Array constructor.
    runInNewContext(
      outputText,
      {
        Array,
        exports,
        console: { log() {} },
        require(name) {
          assert.ok(Object.hasOwn(dependencies, name), `Unexpected import: ${name}`)
          return dependencies[name]
        },
      },
      { filename: file },
    )
    return exports
  }

  const parser = load(
    'utils/parse/objParser.ts',
    '68d1fc08016a5ec51d50f2ecddd1d4e1145ae0befee6411a77fe14e003cc8e3b',
    packages,
  )
  const geometry = load(
    'utils/math/geometry.ts',
    'e010826efcea9bd31383086bc56a5ee6c56184694fdcd5c67ce15aa3076053d5',
    packages,
  )

  return function prepare(obj) {
    const { default: raycast } = load(
      'routes/spatial/raycast.ts',
      '150c1964a55db102f64a6e5acbce920258007612c354a99ea3b452143efdd2cf',
      {
        ...packages,
        '../../utils/parse/objParser.ts': parser,
        '../../utils/math/geometry.ts': geometry,
        '../../utils/domain/enterDomain.ts': {
          EnterDomain(domainId) {
            assert.equal(domainId, 'example-store')
            return {}
          },
        },
        '../../utils/domain/fetchDomainData.ts': {
          fetchDomainDataByNameAndType({ domainId, dataType, dataName }) {
            assert.equal(domainId, 'example-store')
            assert.equal(dataType, 'obj')
            assert.equal(dataName, 'occlusionmesh_v1')
            return { data: obj }
          },
        },
      },
    )
    return async function cast(request) {
      const response = {}
      await raycast({ request: { body: { json: () => structuredClone(request) } }, response })
      assert.equal(response.status, 200, JSON.stringify(response.body))
      return JSON.parse(JSON.stringify(response.body))
    }
  }
}
