/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "sans-serif"],
        mono: ["var(--font-jetbrains-mono)", "Menlo", "monospace"],
      },
      colors: {
        // Mule Shield design tokens — matches static/index.html palette
        bg: {
          primary: "#040d1a",
          card: "rgba(8,24,52,0.88)",
        },
        accent: {
          cyan:   "#00c8ff",
          purple: "#7b2fff",
        },
        risk: {
          low:      "#00e676",
          medium:   "#ffd600",
          high:     "#ff6d00",
          critical: "#ff1744",
        },
        text: {
          primary:   "#e8f4ff",
          secondary: "#7ba3cc",
          muted:     "#3d6080",
        },
      },
      backgroundImage: {
        "gradient-brand": "linear-gradient(135deg, #00c8ff, #7b2fff)",
      },
      animation: {
        "pulse-live": "pulse-live 1.4s ease-in-out infinite",
        "fade-in":    "fadeIn 0.5s ease-in-out",
      },
      keyframes: {
        "pulse-live": {
          "0%, 100%": { opacity: "1", transform: "scale(1)" },
          "50%":      { opacity: "0.4", transform: "scale(0.7)" },
        },
        fadeIn: {
          "0%":   { opacity: "0", transform: "translateY(-8px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
      },
    },
  },
  plugins: [],
};
