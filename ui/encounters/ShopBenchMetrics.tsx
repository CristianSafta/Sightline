export const adaptive = 'astra-video'
export const stills = 'astra-stills'
export const dense = 'astra-video-dense'
export const names: Record<string, string> = {
  [adaptive]: 'Adaptive',
  [stills]: 'Stills',
  [dense]: 'Every frame',
}
export const methods = [adaptive, stills, dense] as const
export type Mode = (typeof methods)[number]
type Metric = string | number
export type Row = [string, Metric, Metric]
export const count = (n: number, total: number) => (total ? n + ' / ' + total : '—')
export const money = (n: number, digits = 2) => '$' + n.toFixed(digits)
export const pct = (n: number | null) => (n == null ? '—' : (100 * n).toFixed(1) + '%')
export function Compare({
  title,
  columns,
  rows,
}: {
  title: string
  columns: [string, string]
  rows: Row[]
}) {
  return (
    <table className="sl-outcomes" aria-label={title}>
      <thead>
        <tr>
          <th scope="col">{title}</th>
          {columns.map((name) => (
            <th key={name} scope="col">
              {name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map(([label, left, right]) => (
          <tr key={label}>
            <th scope="row">{label}</th>
            <td>{left}</td>
            <td>{right}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
