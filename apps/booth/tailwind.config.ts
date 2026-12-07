import type { Config } from 'tailwindcss';

const config: Config = {
  darkMode: ['class'],
  content: ['./app/**/*.{ts,tsx}', './components/**/*.{ts,tsx}', './constants/**/*.{ts,tsx}', './lib/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        border: 'hsl(var(--border))',
        input: 'hsl(var(--input))',
        ring: 'hsl(var(--ring))',
        background: 'hsl(var(--background))',
        foreground: 'hsl(var(--foreground))',
        primary: { DEFAULT: 'hsl(var(--primary))', foreground: 'hsl(var(--primary-foreground))' },
        secondary: { DEFAULT: 'hsl(var(--secondary))', foreground: 'hsl(var(--secondary-foreground))' },
        muted: { DEFAULT: 'hsl(var(--muted))', foreground: 'hsl(var(--muted-foreground))' },
        accent: { DEFAULT: 'hsl(var(--accent))', foreground: 'hsl(var(--accent-foreground))' },
        destructive: { DEFAULT: 'hsl(var(--destructive))', foreground: 'hsl(var(--destructive-foreground))' },
        card: { DEFAULT: 'hsl(var(--card))', foreground: 'hsl(var(--card-foreground))' },
        popover: { DEFAULT: 'hsl(var(--card))', foreground: 'hsl(var(--card-foreground))' },
        highlight: {
          DEFAULT: 'hsl(var(--highlight))',
          surface: 'hsl(var(--highlight-surface))',
          foreground: 'hsl(var(--highlight-foreground))',
        },
        'danger-surface': 'hsl(var(--danger-surface))',
        'danger-tint': 'hsl(var(--danger-tint))',
        'secondary-ink': 'hsl(var(--text-secondary))',
      },
      borderRadius: { lg: 'var(--radius)', md: 'calc(var(--radius) - 2px)', sm: 'calc(var(--radius) - 4px)' },
      fontSize: {
        display: ['1.75rem', { lineHeight: '1.3', fontWeight: '600' }],
        title: ['1.5rem', { lineHeight: '1.35', fontWeight: '600' }],
        heading: ['1rem', { lineHeight: '1.4', fontWeight: '600' }],
        body: ['0.9375rem', { lineHeight: '1.5', fontWeight: '400' }],
        'body-strong': ['0.9375rem', { lineHeight: '1.5', fontWeight: '600' }],
        caption: ['0.8125rem', { lineHeight: '1.45', fontWeight: '500' }],
        overline: ['0.6875rem', { lineHeight: '1.4', fontWeight: '600', letterSpacing: '0.08em' }],
      },
    },
  },
  plugins: [require('tailwindcss-animate')],
};

export default config;
