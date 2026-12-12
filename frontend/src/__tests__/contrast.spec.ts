import { describe, expect, it } from 'vitest'

import { contrastRatio } from '@/styles/contrast'
import { colors, contrastPairs } from '@/styles/tokens'

describe('colour tokens meet WCAG AA', () => {
  it('computes known ratios', () => {
    expect(contrastRatio('#000000', '#ffffff')).toBeCloseTo(21, 5)
    expect(contrastRatio('#ffffff', '#ffffff')).toBeCloseTo(1, 5)
  })

  it.each(contrastPairs)('%s on %s ≥ %s:1', (fg, bg, minimum) => {
    expect(contrastRatio(colors[fg], colors[bg])).toBeGreaterThanOrEqual(minimum)
  })
})
