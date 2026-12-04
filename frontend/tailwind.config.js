/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        teal: {
          deep: '#174F4B',
          primary: '#247A70',
          soft: '#359387',
          mist: '#E6F1EF',
        },
        sand: {
          base: '#D6C1A1',
          light: '#E9DDC9',
          ivory: '#F8F6F0',
          warm: '#F2ECE1',
          dark: '#B59B76',
        },
        civic: {
          text: '#263A38',
          muted: '#5A6E6B',
          terracotta: '#C77B60',
          terracottaDark: '#A85C42',
          amber: '#C98A3C',
          emerald: '#2A7B62',
        },
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'Inter', 'system-ui', 'sans-serif'],
        display: ['"Instrument Serif"', 'Georgia', 'serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      boxShadow: {
        civic: '0 8px 30px -8px rgba(23, 79, 75, 0.10)',
        card: '0 2px 14px -3px rgba(38, 58, 56, 0.08)',
      },
    },
  },
  plugins: [],
}
