/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#F3F5F2",
        surface: "#FFFFFF",
        "surface-muted": "#ECEFE9",
        charcoal: "#17191A",
        "text-secondary": "#777D79",
        lime: {
          accent: "#DFFF65",
          hover: "#D3F849",
          soft: "#F2FBC8",
        },
        border: {
          subtle: "#E7EAE6",
        },
      },
      fontFamily: {
        sans: ["Plus Jakarta Sans", "Inter", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      boxShadow: {
        card: "0 1px 3px rgba(23, 25, 26, 0.04), 0 4px 16px rgba(23, 25, 26, 0.03)",
        soft: "0 8px 30px rgba(23, 25, 26, 0.06)",
      },
    },
  },
  plugins: [],
};
