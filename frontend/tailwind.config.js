/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        canvas: '#141210',
        surface: '#1c1815',
        card: '#211d19',
        'card-hover': '#2a2520',
        line: '#3a342e',
        'line-strong': '#514a41',
        ink: '#f2eee7',
        muted: '#b6afa4',
        subtle: '#8a8378',
        accent: {
          DEFAULT: '#e0793b',
          soft: '#f0a069',
          deep: '#b85f2a',
        },
        cyan: {
          brand: '#7aa9d4',
        },
        warn: '#e0793b',
        danger: '#d96a5a',
        ok: '#8fae86',
      },
      fontFamily: {
        sans: ['Switzer', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"Geist Mono"', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        panel: 'none',
        glow: 'none',
      },
      borderRadius: {
        none: '0',
        sm: '0',
        DEFAULT: '0',
        md: '0',
        lg: '0',
        xl: '0',
        '2xl': '0',
        '3xl': '0',
        full: '0',
      },
      keyframes: {
        'fade-in': {
          from: { opacity: '0', transform: 'translateY(4px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
        'pulse-soft': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.35' },
        },
      },
      animation: {
        'fade-in': 'fade-in 220ms ease-out both',
        'pulse-soft': 'pulse-soft 1.8s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
