import { base } from './base'

export default {
  id: 'jelly',
  name: '果冻',
  en: 'Jelly',
  summary: '奶白底、珊瑚橙、大圆角加厚软阴影，按钮按下去会陷一点。',
  swatch: ['#fff4ea', '#ffffff', '#ff6a3d', '#ffd9bf'],
  vars: {
    ...base,
    '--ax-bg': '#fff4ea',
    '--ax-surface': '#ffffff',
    '--ax-raised': '#ffffff',
    '--ax-sunken': '#ffe9d8',
    '--ax-line': '#ffd9bf',
    '--ax-line-strong': '#ffb98c',
    '--ax-fg': '#2b1d16',
    '--ax-muted': '#7a5c4d',
    '--ax-faint': '#a98a7a',
    '--ax-accent': '#ff6a3d',
    '--ax-accent-fg': '#ffffff',
    '--ax-accent-soft': '#ffe3d6',
    '--ax-accent-2': '#ffb03a',
    '--ax-danger': '#d92d4b',
    '--ax-danger-soft': '#ffe1e6',
    '--ax-self-bg': '#ff6a3d',
    '--ax-self-fg': '#ffffff',
    '--ax-other-bg': '#ffffff',
    '--ax-other-fg': '#2b1d16',
    '--ax-mark': '#ffe08a',
    '--ax-rail-bg': '#fff8f1',
    '--ax-rail-fg': '#7a5c4d',
    '--ax-rail-line': '#ffd9bf',
    '--ax-radius': '24px',
    '--ax-radius-sm': '16px',
    '--ax-radius-bubble': '22px',
    '--ax-border-w': '0px',
    '--ax-shadow': '0 14px 28px -16px rgba(255, 106, 61, 0.5), inset 0 2px 0 rgba(255, 255, 255, 0.9)',
    '--ax-shadow-pop': '0 26px 50px -20px rgba(255, 106, 61, 0.55)',
    '--ax-btn-shadow': '0 6px 14px -8px rgba(255, 106, 61, 0.55)',
    '--ax-btn-shadow-hover': '0 10px 18px -8px rgba(255, 106, 61, 0.7)',
    '--ax-press': 'translateY(2px)',
    '--ax-title-w': '800',
    '--ax-title-scale': '1.08',
    '--ax-btn-w': '700',
    '--ax-card-lift': '-5px',
    '--ax-toast-radius': '999px',
    '--ax-focus': '#ff6a3d'
  },
  css: `
.skin-jelly .ax-btn.is-primary { box-shadow: 0 10px 20px -10px rgba(255, 106, 61, 0.75), inset 0 -3px 0 rgba(0, 0, 0, 0.14); }
.skin-jelly .ax-card { border: 0; }
`
}
