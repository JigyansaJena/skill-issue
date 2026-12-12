# Design plan and how it was built

The UI followed the "9 Claude skills for websites" workflow (plan before code → build with the right motion tool → review for
AI-made patterns → check on a phone and with reduced motion). Which skills were used, and why some weren't:

| Skill | Used? | How |
|---|---|---|
| Frontend Design (Anthropic) | yes | Design plan below, written before any UI code |
| Taste (Leonxlnx) | partly | "Developer tool" page kind: show the real product UI (a real receipt) in the hero instead of generic cards; one dealt moment |
| Impeccable (Paul Bakaus) | yes | `impeccable detect` run on the live landing page and every app page; findings fixed (see BUILD_STATUS) |
| UI UX Pro Max | no | The brief already fixed the palette and mood |
| GSAP skills | yes | `useGSAP` + `gsap.matchMedia` for the single hero moment, with automatic cleanup and a reduced-motion path |
| Emil Kowalski's skills | yes | Press feedback 140 ms strong ease-out, transform/opacity only, hover gated to fine pointers, no motion on frequent actions or on charts |
| Three.js / ThreeUI / Meng To | no, on purpose | This is an "Operate" surface: data people read and act on. 3D would cost phone performance and add nothing to reading a counterexample |

## Plan

- **Fonts:** Space Grotesk (display), IBM Plex Sans (body), JetBrains Mono (IDs, verdicts, code). Self-hosted via @fontsource, so the offline demo works.
- **Colours:** charcoal `#0D0E10`, panels `#15171B` / `#1C1F24`, text `#ECEEF0`, metadata `#8A909A`, electric lime `#C6F432`
  (accent, verified), coral `#FF6B5A` (actual failures only), amber `#F5B54A` (suspected).
- **Layout:** landing with the hero alone on the first screen (left: claim + handle input + demo; right: a real receipt card),
  then the evidence definitions. App: left rail (top tabs on phones), mode badge and provenance always visible.
- **The one special moment:** the hero receipt. The platform verdict is struck through and replaced by the located diagnosis
  (cause, line 10, input, expected vs actual, verified). Values come from the real demo receipt `demo-1003`.
- **Motion rules:** nothing in the app moves for style; charts render without animation; `prefers-reduced-motion` shows the
  final state immediately.
