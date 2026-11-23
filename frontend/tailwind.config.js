/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        canvas: '#0b1220',
        surface: '#0f172a',
        card: '#111c30',
        'card-hover': '#16233b',
        line: '#1e2c44',
        'line-strong': '#2a3b57',
        ink: '#e6edf7',
        muted: '#8fa2bf',
        subtle: '#5f7392',
        accent: {
          DEFAULT: '#2dd4bf',
          soft: '#5eead4',
          deep: '#0d9488',
        },
        cyan: {
          brand: '#22d3ee',
        },
        warn: '#f59e0b',
        danger: '#f87171',
        ok: '#34d399',
      },
      fontFamily: {
        sans: [
          'Inter',
          'ui-sans-serif',
          'system-ui',
          '-apple-system',
          'BlinkMacSystemFont',
          'Segoe UI',
          'Roboto',
          'Helvetica Neue',
          'Arial',
          'sans-serif',
        ],
        mono: [
          'ui-monospace',
          'SFMono-Regular',
          'Menlo',
          'Monaco',
          'Consolas',
          'Liberation Mono',
          'monospace',
        ],
      },
      boxShadow: {
        panel: '0 1px 0 0 rgba(255,255,255,0.03) inset, 0 12px 32px -18px rgba(0,0,0,0.8)',
        glow: '0 0 0 1px rgba(45,212,191,0.25), 0 0 24px -6px rgba(45,212,191,0.35)',
      },
      borderRadius: {
        xl: '0.875rem',
        '2xl': '1.125rem',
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
