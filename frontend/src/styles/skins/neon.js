import { base } from './base'

export default {
  id: 'neon',
  name: '霓虹',
  en: 'Neon',
  summary: '近黑底、品红强调、青色点缀，面板和按钮带一圈辉光。',
  swatch: ['#09090f', '#11111b', '#ff3ea5', '#26263c'],
  vars: {
    ...base,
    '--ax-bg': '#09090f',
    '--ax-surface': '#11111b',
    '--ax-raised': '#171726',
    '--ax-sunken': '#0d0d16',
    '--ax-line': '#2a2a44',
    '--ax-line-strong': '#4a4a78',
    '--ax-fg': '#f2f2ff',
    '--ax-muted': '#a3a3c7',
    '--ax-faint': '#6f6f99',
    '--ax-accent': '#ff3ea5',
    '--ax-accent-fg': '#ffffff',
    '--ax-accent-soft': '#2a1030',
    '--ax-accent-2': '#4de1ff',
    '--ax-danger': '#ff5c7a',
    '--ax-danger-soft': '#2e1020',
    '--ax-self-bg': '#ff3ea5',
    '--ax-self-fg': '#ffffff',
    '--ax-other-bg': '#171726',
    '--ax-other-fg': '#f2f2ff',
    '--ax-mark': '#4a1440',
    '--ax-rail-bg': '#0d0d16',
    '--ax-rail-fg': '#a3a3c7',
    '--ax-rail-line': '#2a2a44',
    '--ax-radius': '10px',
    '--ax-radius-sm': '8px',
    '--ax-radius-bubble': '14px',
    '--ax-shadow': '0 0 0 1px rgba(255, 62, 165, 0.16), 0 14px 40px -22px rgba(124, 77, 255, 0.6)',
    '--ax-shadow-pop': '0 0 0 1px rgba(255, 62, 165, 0.35), 0 26px 70px -26px rgba(124, 77, 255, 0.8)',
    '--ax-btn-shadow-hover': '0 0 18px -6px rgba(255, 62, 165, 0.75)',
    '--ax-card-lift': '-4px',
    '--ax-glow': '0 0 24px -10px rgba(255, 62, 165, 0.75)',
    '--ax-ring': '0 0 0 1px rgba(255, 62, 165, 0.4)',
    '--ax-toast-radius': '14px',
    '--ax-focus': '#ff3ea5'
  },
  css: `
.skin-neon .ax-h1 { text-shadow: 0 0 18px rgba(255, 62, 165, 0.45); }
.skin-neon .ax-btn.is-primary { box-shadow: 0 0 18px -6px rgba(255, 62, 165, 0.8); }
`
}
