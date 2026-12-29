// Switch foregrounds between steps so even small zone labels stay legible.
const shades = ['#edf2ff', '#dbe7ff', '#bdd1ff', '#94b7ff', '#79a4ff', '#2e58d7', '#244cd3', '#193cac']

export function shelfHeat(fraction: number) {
  const level = Math.round((shades.length - 1) * fraction)
  return { backgroundColor: shades[level], color: level >= 5 ? 'white' : '#102657' }
}
