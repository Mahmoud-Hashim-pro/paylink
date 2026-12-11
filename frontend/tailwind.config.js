/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        nile: {
          50: '#ECF7F3',
          100: '#D1EFE4',
          200: '#A7DFCC',
          500: '#0E8A63',
          600: '#0B6E4F',
          700: '#08573E',
          900: '#063728',
        },
        obsidian: {
          800: '#162235',
          900: '#0C1524',
          950: '#080F1B',
        },
        brass: {
          50: '#FDF8EA',
          100: '#F8ECC6',
          500: '#C69214',
          600: '#A6770B',
        },
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', '"Cairo"', 'system-ui', 'sans-serif'],
        arabic: ['"Cairo"', '"Plus Jakarta Sans"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        card: '0 1px 2px rgba(10, 22, 40, 0.04), 0 4px 16px rgba(10, 22, 40, 0.03)',
        elevated: '0 8px 30px rgba(10, 22, 40, 0.08)',
      },
    },
  },
  plugins: [],
};
