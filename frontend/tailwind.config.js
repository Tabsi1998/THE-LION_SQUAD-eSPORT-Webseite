/** @type {import('tailwindcss').Config} */
module.exports = {
    darkMode: ["class"],
    // Tests erzeugen keine Klassen (#936): Klassennamen, die nur in Asserts stehen, landeten sonst im Haupt-CSS.
    content: [
    "./src/**/*.{js,jsx,ts,tsx}",
    "!./src/**/*.{test,spec}.{js,jsx,ts,tsx}",
    "./index.html"
  ],
  theme: {
  	extend: {
  		borderRadius: {
  			lg: 'var(--radius)',
  			md: 'calc(var(--radius) - 2px)',
  			sm: 'calc(var(--radius) - 4px)'
  		},
      // Safe-area-inset spacing utilities für iOS/Android PWA
      spacing: {
        'safe-top': 'env(safe-area-inset-top)',
        'safe-bottom': 'env(safe-area-inset-bottom)',
        'safe-left': 'env(safe-area-inset-left)',
        'safe-right': 'env(safe-area-inset-right)',
        // Abstands-Reihe (#1309): 8 · 16 · 24 · 32 · 48 · 72 px - 72 px (zwischen Abschnitten am PC) fehlte.
        '18': '4.5rem',
      },
      // Zusätzliche Padding-Utilities für BottomNav-Abstand
      padding: {
        'safe-bottom': 'env(safe-area-inset-bottom)',
      },
      // Layout am PC (#426): der Seiten-Container (`max-w-7xl`, 49 Stellen) war 80rem = 1280 px -
      // auf einem breiten Monitor blieb die Hälfte leer. 112rem = 1792 px nutzt die Breite; Handy
      // und Tablet ändert das nicht (dort greift die Viewport-Breite). Lesetexte halten ihre eigene
      // Lesebreite (max-w-3xl/4xl) innerhalb des Containers.
      maxWidth: {
        '7xl': '112rem',
      },
  		colors: {
  			background: 'hsl(var(--background))',
  			foreground: 'hsl(var(--foreground))',
  			card: {
  				DEFAULT: 'hsl(var(--card))',
  				foreground: 'hsl(var(--card-foreground))'
  			},
  			popover: {
  				DEFAULT: 'hsl(var(--popover))',
  				foreground: 'hsl(var(--popover-foreground))'
  			},
  			primary: {
  				DEFAULT: 'hsl(var(--primary))',
  				foreground: 'hsl(var(--primary-foreground))'
  			},
  			secondary: {
  				DEFAULT: 'hsl(var(--secondary))',
  				foreground: 'hsl(var(--secondary-foreground))'
  			},
  			muted: {
  				DEFAULT: 'hsl(var(--muted))',
  				foreground: 'hsl(var(--muted-foreground))',
  				// Nebentext (#1305, #1232): text-muted-text
  				text: 'rgb(var(--tls-text-muted-rgb) / <alpha-value>)'
  			},
  			accent: {
  				DEFAULT: 'hsl(var(--accent))',
  				foreground: 'hsl(var(--accent-foreground))'
  			},
  			destructive: {
  				DEFAULT: 'hsl(var(--destructive))',
  				foreground: 'hsl(var(--destructive-foreground))'
  			},
  			// Farb-Rollen (#1305): jede Farbe eine Aufgabe - Werte in src/styles/system.css. „live“ (#1116) nur für
  			// „läuft gerade“; Rohwerte wie #FFD700 bewacht src/styles/colors.test.js.
  			brand: 'rgb(var(--tls-brand-rgb) / <alpha-value>)',
  			live: 'rgb(var(--tls-live-rgb) / <alpha-value>)',
  			warn: 'rgb(var(--tls-warn-rgb) / <alpha-value>)',
  			ok: 'rgb(var(--tls-ok-rgb) / <alpha-value>)',
  			honor: 'rgb(var(--tls-honor-rgb) / <alpha-value>)',
  			event: 'rgb(var(--tls-event-rgb) / <alpha-value>)',
  			quiet: 'rgb(var(--tls-quiet-rgb) / <alpha-value>)',
  			silver: 'rgb(var(--tls-silver-rgb) / <alpha-value>)',
  			bronze: 'rgb(var(--tls-bronze-rgb) / <alpha-value>)',
  			surface: {
  				'0': 'var(--tls-surface-0)',
  				'1': 'var(--tls-surface-1)',
  				'2': 'var(--tls-surface-2)',
  				'3': 'var(--tls-surface-3)'
  			},
  			border: 'hsl(var(--border))',
  			input: 'hsl(var(--input))',
  			ring: 'hsl(var(--ring))',
  			chart: {
  				'1': 'hsl(var(--chart-1))',
  				'2': 'hsl(var(--chart-2))',
  				'3': 'hsl(var(--chart-3))',
  				'4': 'hsl(var(--chart-4))',
  				'5': 'hsl(var(--chart-5))'
  			}
  		},
  		// Bewegungs-Regeln (#1070): duration-fast/-mid/-slow und ease-tls lesen die Werte aus index.css.
  		transitionDuration: {
  			fast: 'var(--tls-motion-fast)',
  			mid: 'var(--tls-motion-mid)',
  			slow: 'var(--tls-motion-slow)'
  		},
  		transitionTimingFunction: {
  			tls: 'var(--tls-ease)'
  		},
  		keyframes: {
  			'accordion-down': {
  				from: {
  					height: '0'
  				},
  				to: {
  					height: 'var(--radix-accordion-content-height)'
  				}
  			},
  			'accordion-up': {
  				from: {
  					height: 'var(--radix-accordion-content-height)'
  				},
  				to: {
  					height: '0'
  				}
  			}
  		},
  		animation: {
  			'accordion-down': 'accordion-down 0.2s ease-out',
  			'accordion-up': 'accordion-up 0.2s ease-out'
  		}
  	}
  },
  plugins: [require("tailwindcss-animate")],
};
