/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        display: ["Fraunces", "Georgia", "serif"],
        sans: ["Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "monospace"],
      },
      colors: {
        // Warm copper accent, deliberately not the default AI-app purple/blue gradient.
        accent: {
          50: "#fdf3ee",
          100: "#faE4d8",
          200: "#f2c3a8",
          300: "#e7a077",
          400: "#d97b4d",
          500: "#c1592f",
          600: "#a34424",
          700: "#82351d",
          800: "#642a19",
          900: "#4a2115",
        },
        // Warm neutral (stone) base instead of cool default grays.
        base: {
          50: "#faf9f7",
          100: "#f2f0ec",
          200: "#e6e2da",
          300: "#d3cdc0",
          400: "#a99f8d",
          500: "#7d7364",
          600: "#5c5347",
          700: "#443d34",
          800: "#2e2924",
          900: "#1c1916",
        },
      },
    },
  },
  plugins: [],
};
