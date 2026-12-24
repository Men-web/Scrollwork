// 所有皮肤共用的默认变量。皮肤文件只覆盖自己不一样的那几项。
// 约定：结构性样式（assistant.css / extra.css）只允许引用 --ax-*，
// 想让某个皮肤"长得不一样"，就在皮肤里覆盖变量，不要去改结构 CSS。
export const base = {
  '--ax-bg': '#f3f5fa',
  '--ax-bg-image': 'none',
  '--ax-bg-size': 'auto',
  '--ax-surface': '#ffffff',
  '--ax-raised': '#ffffff',
  '--ax-sunken': '#eef1f7',
  '--ax-line': '#e3e7ef',
  '--ax-line-strong': '#c9d0dc',
  '--ax-fg': '#161a22',
  '--ax-muted': '#5a6272',
  '--ax-faint': '#8b93a3',
  '--ax-accent': '#3558d6',
  '--ax-accent-fg': '#ffffff',
  '--ax-accent-soft': '#e8edfd',
  '--ax-accent-2': '#7c5cff',
  '--ax-danger': '#c0392b',
  '--ax-danger-soft': '#fbe9e6',
  '--ax-success': '#1d7a44',
  '--ax-success-soft': '#e3f5ea',
  '--ax-warn': '#b06a00',
  '--ax-warn-soft': '#fdf1dc',
  '--ax-self-bg': '#3558d6',
  '--ax-self-fg': '#ffffff',
  '--ax-other-bg': '#ffffff',
  '--ax-other-fg': '#161a22',
  '--ax-mark': '#fde68a',
  '--ax-rail-bg': '#ffffff',
  '--ax-rail-fg': '#5a6272',
  '--ax-rail-line': '#e3e7ef',

  // 形状
  '--ax-radius': '14px',
  '--ax-radius-sm': '9px',
  '--ax-radius-bubble': '16px',
  '--ax-chip-radius': '999px',
  '--ax-border-w': '1px',
  '--ax-border-style': 'solid',
  '--ax-rail-w': '252px',

  // 阴影 / 浮起
  '--ax-shadow': '0 1px 2px rgba(16, 24, 40, 0.04), 0 10px 26px -14px rgba(16, 24, 40, 0.16)',
  '--ax-shadow-pop': '0 18px 48px -16px rgba(16, 24, 40, 0.3)',
  '--ax-btn-shadow': 'none',
  '--ax-btn-shadow-hover': '0 4px 12px -6px rgba(16, 24, 40, 0.25)',
  '--ax-press': 'translateY(1px)',
  '--ax-card-lift': '-3px',
  '--ax-ring': '0 0 0 1px color-mix(in srgb, var(--ax-accent) 26%, transparent)',
  '--ax-glow': 'none',

  // 玻璃 / 遮罩
  '--ax-blur': '10px',
  '--ax-backdrop': 'color-mix(in srgb, var(--ax-fg) 38%, transparent)',
  '--ax-glass': 'color-mix(in srgb, var(--ax-surface) 82%, transparent)',

  // 字体
  '--ax-font-display': "'Bricolage Grotesque Variable', 'PingFang SC', 'Microsoft YaHei', sans-serif",
  '--ax-font-body': "'PingFang SC', 'Microsoft YaHei', 'Noto Sans SC', system-ui, sans-serif",
  '--ax-font-mono': "'Martian Mono', ui-monospace, Consolas, 'Microsoft YaHei', monospace",
  '--ax-font-read': "'Songti SC', 'STSong', 'Noto Serif SC', 'Source Han Serif SC', 'SimSun', Georgia, serif",
  '--ax-title-w': '700',
  '--ax-title-track': '-0.01em',
  '--ax-title-scale': '1',
  '--ax-label-size': '11px',
  '--ax-label-track': '0.08em',
  '--ax-label-case': 'uppercase',
  '--ax-body-size': '14px',
  '--ax-leading': '1.6',
  '--ax-btn-w': '600',

  // 间距
  '--ax-pad': '18px',
  '--ax-gap': '12px',
  '--ax-row-pad': '12px',

  // 尺寸
  '--ax-btn-h': '38px',
  '--ax-icon-size': '34px',
  '--ax-tabbar-h': '64px',
  '--ax-toast-radius': '999px',

  // 动效
  '--ax-ease': 'cubic-bezier(0.2, 0.7, 0.2, 1)',
  '--ax-ease-out': 'cubic-bezier(0.16, 1, 0.3, 1)',
  '--ax-spring': 'cubic-bezier(0.34, 1.56, 0.64, 1)',
  '--ax-dur': '160ms',
  '--ax-dur-slow': '340ms',
  '--ax-focus': '#3558d6'
}
