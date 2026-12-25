/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    colors: {
      transparent: 'transparent',
      current: 'currentColor',
      // Neutral grey, like a photographer's grey card: sketches on white paper stand out on it
      bench: { DEFAULT: '#d9dee1', light: '#e9ecee', dark: '#c3cacf' },
      sheet: '#ffffff',
      // Graphite
      ink: { DEFAULT: '#15191d', soft: '#2c343b' },
      lead: '#515b64', // secondary text, 6.9:1 on white and 5.1:1 on the bench
      rule: '#b9c2c9',
      // Evidence-marker yellow. Only for version markers, highlights and the focus ring
      marker: { DEFAULT: '#f6c700', pale: '#fdf1b8' },
      alert: { DEFAULT: '#a61b1b', pale: '#fbe9e7' },
      good: { DEFAULT: '#17613f', pale: '#e2f1ea' },
    },
    fontFamily: {
      sans: ['"Archivo Variable"', 'Archivo', 'system-ui', 'sans-serif'],
      mono: ['"IBM Plex Mono"', 'ui-monospace', 'Consolas', 'monospace'],
    },
    fontSize: {
      xs: ['0.8125rem', '1.15rem'],
      sm: ['0.875rem', '1.25rem'],
      base: ['0.9688rem', '1.5rem'],
      lg: ['1.125rem', '1.6rem'],
      xl: ['1.375rem', '1.75rem'],
      '2xl': ['1.75rem', '2.1rem'],
      '3xl': ['2.5rem', '2.7rem'],
    },
    borderRadius: { none: '0', DEFAULT: '2px', full: '9999px' },
    extend: {
      maxWidth: { page: '80rem' },
      boxShadow: { sheet: '0 1px 0 #b9c2c9, 0 2px 8px rgba(21, 25, 29, 0.10)' },
    },
  },
}
