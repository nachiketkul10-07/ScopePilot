/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: '#292326',
        'navy-deep': '#211B1F',
        teal: {
          DEFAULT: '#642B38',
          dark: '#873F4C',
          tint: '#F6F0E8',
          border: '#D9BFA5',
        },
        canvas: '#F6F0E8',
        surface: '#FCFAF7',
        ink: '#40383A',
        muted: '#B9A9A0',
        'ink-muted': '#8E8180',
        line: '#E6DDD4',
        confirmed: {
          DEFAULT: '#28734E',
          bg: '#EAF3EE',
          text: '#1F5C3E',
          border: '#B8D6C6',
        },
        unclear: {
          DEFAULT: '#B77932',
          bg: '#F8EFE4',
          text: '#8F5D22',
          border: '#E5CFAF',
        },
        missing: {
          DEFAULT: '#A13D47',
          bg: '#F7EAEC',
          text: '#7F2C35',
          border: '#DFB6BA',
        },
        info: {
          DEFAULT: '#526A85',
          bg: '#EDF1F5',
          text: '#3C5168',
          border: '#C2CFDC',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        serif: ['"Noto Serif"', 'Georgia', 'serif'],
        mono: ['"Spline Sans Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        soft: '0 1px 2px rgba(41, 35, 38, 0.05), 0 4px 16px rgba(41, 35, 38, 0.06)',
        card: '0 1px 3px rgba(41, 35, 38, 0.07), 0 1px 2px rgba(41, 35, 38, 0.04)',
        elevated: '0 12px 32px rgba(41, 35, 38, 0.14), 0 2px 6px rgba(41, 35, 38, 0.07)',
      },
    },
  },
  plugins: [],
};
