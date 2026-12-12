/**
 * Colour tokens. `main.ts` writes them to CSS variables; `contrast.spec.ts` checks
 * every text/background pair against WCAG AA so a palette change cannot regress it.
 */
export const colors = {
  bg: '#ffffff',
  surface: '#f4f6f8',
  text: '#1a1f24',
  muted: '#4a5561',
  primary: '#0b5cad',
  primaryText: '#ffffff',
  border: '#7a8794',
  focus: '#b3390a',
  danger: '#a3241b',
} as const

export type ColorToken = keyof typeof colors

/** Pairs that must meet 4.5:1 (normal text) or 3:1 (UI components, focus). */
export const contrastPairs: Array<[ColorToken, ColorToken, number]> = [
  ['text', 'bg', 4.5],
  ['text', 'surface', 4.5],
  ['muted', 'bg', 4.5],
  ['muted', 'surface', 4.5],
  ['primary', 'bg', 4.5],
  ['primary', 'surface', 4.5],
  ['primaryText', 'primary', 4.5],
  ['danger', 'bg', 4.5],
  ['border', 'bg', 3],
  ['focus', 'bg', 3],
  ['focus', 'surface', 3],
]

export function applyColorTokens(root: HTMLElement = document.documentElement): void {
  for (const [name, value] of Object.entries(colors)) {
    root.style.setProperty(`--color-${name}`, value)
  }
}
