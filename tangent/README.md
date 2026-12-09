# Tangent

A one-thumb geometry arcade game for the web, drawn on graph paper. It is a single self-contained HTML file with no dependencies, and it runs fully offline. See [ABOUT.md](ABOUT.md) for how to play.

## Play
Download `index.html` and open it in any modern browser, on a phone or a computer. There is nothing to install or build.

## Tech
- **Renderer:**
  - Canvas 2D in a fixed 360-unit world column, scaled to fit the screen. Wide screens get paper on both sides.
  - Device pixel ratio is capped at 2, or 1.5 on low-memory devices. If frames run slow, the game lowers the resolution first, then trims effects.
  - The hatched pencil shading is drawn once per theme and screen size, then stamped onto every circle.
  - Paths are batched by style. Particles, rings and floating notes live in preallocated typed-array pools, so a frame allocates almost nothing.
  - The ink trail is stored in 64-point chunks with vertical bounds, and only chunks on screen are drawn. It keeps up to 16,384 points and drops the oldest half when full.
- **Simulation:**
  - Fixed 120 Hz steps with an accumulator and a clamped frame delta.
  - You land when the flight line crosses a circle's dotted edge. The tangent bonus comes from the flight line's closest approach to the center.
  - Circles are generated with guaranteed spacing. Difficulty ramps over the first 40 circles: orbit speed, circle size, gaps, eraser time, guide length, sliding circles and red scribbles.
  - Gold stars are placed on a reachable tangent line to the next circle.
- **Audio:** Web Audio synthesis, unlocked on the first tap. Landings play pentatonic notes, and filtered noise makes the pencil flicks and the eraser.
- **Themes:** graph paper with pencil and blue ink in light mode, and a slate chalkboard in dark mode. It follows the system or host theme and switches live.
- **Hardening:**
  - All state lives inside one closure with frozen config. Nothing is exposed on `window`.
  - Text is set through `textContent` only. There is no `innerHTML`, no `eval` and no network access.
  - The best score is saved with a signature and strict validation, so an edited value resets to 0.
  - A run saved for a hot reload is validated field by field before it is restored.
- **Compatibility:** ES2015 syntax, pointer events with touch and mouse fallbacks, `webkitAudioContext`, safe-area insets and reduced motion.
- **Font:** Caveat by The Caveat Project Authors, under the SIL Open Font License 1.1 ([OFL.txt](OFL.txt)). It is subset to the characters the game uses and embedded as WOFF2.

## Test
The suite runs the game in headless Chromium. An autopilot plays real runs through the generated circles, and the suite checks layouts at phone, small phone and desktop sizes, theme switching, pause and resume, storage tampering, hot-reload restore and the console.

```
pip install playwright
python -m playwright install chromium
python tests/run_tests.py
```

Set `CHROME_PATH` to use an installed Chrome instead. Screenshots go to a temporary folder printed at the end.
