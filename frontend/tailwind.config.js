/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        paper: '#F6F4EF',
        surface: '#FFFFFF',
        hair: '#E3DED4',
        ink: '#1C1B19',
        muted: '#6B675F',
        primary: '#0E5A57',
        tint: '#E8F1EF',
        critical: '#A62B1F',
        high: '#B25E09',
        medium: '#3F6B8A',
        ok: '#2F6B4F',
      },
      fontFamily: {
        sans: ['"IBM Plex Sans Arabic"', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
