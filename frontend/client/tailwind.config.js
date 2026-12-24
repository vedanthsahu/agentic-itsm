/** @type {import('tailwindcss').Config} */
module.exports = {
  corePlugins: { preflight: false },
  content: ['./src/**/*.{html,ts,scss}'],
  safelist: [
    {
      pattern: /col-span-(1[0-2]|[1-9])/,
    },
  ],
  theme: {
    extend: {
      animation: {
        heartbeat: 'heartbeat 1.5s infinite',
      },
      keyframes: {
        heartbeat: {
          '0%, 50%, 100%': { transform: 'scale(1)' },
          '25%, 75%': { transform: 'scale(1.1)' },
        },
      },
    },
  },
  plugins: [],
};
