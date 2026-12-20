/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        paper: '#F6F3EC',
        surface: '#FFFFFF',
        hair: '#E3DED4',
        ink: '#1F1D1A',
        muted: '#6B675F',
        primary: '#0E5A57',
        tint: '#E8F1EF',
        critical: '#B42318',
        high: '#B5500B',
        medium: '#8A6100',
        low: '#2F7D4F',
        ok: '#2F7D4F',
      },
      fontFamily: {
        sans: ['"IBM Plex Sans Arabic"', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
