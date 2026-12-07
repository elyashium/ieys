import { memo, useMemo } from 'react'

/*
 * A painted valley: a snowy range over a lake, conifer forest on both shores, a meadow in front.
 * Everything is generated from a fixed seed, so it is the same picture on every load, and every colour is a
 * theme token, so dusk (dark mode) repaints it. The canvas is 2400 x 700; the scene lives at x = -400..2000
 * inside a shifted group, so wide screens show more valley instead of cropping the peaks.
 *
 * How it reads as "real" rather than flat:
 *  - ridgelines are fractal noise over a few peak shapes, so silhouettes are rugged, not straight segments
 *  - each big peak has a lit face and a shadow face split along a jittered spur, and the shadow also falls on the snow
 *  - snowfields end in a ragged line with tongues down the gullies; gullies are thin streaks clipped to the rock
 *  - aerial perspective: each layer back is lighter, bluer and lower in contrast, with mist at the foot of the range
 *  - the lake holds a vertically blurred reflection of the range and the hills, with ripples and a bright shore edge
 *  - trees are built branch by branch with a lit side; grass is a noise texture plus hundreds of fine blades
 */

type Pt = [number, number]
const X0 = -400, X1 = 2000

function rng(seed: number) { return () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646 }
function noise(seed: number) {
  const r = rng(seed)
  const v = Array.from({ length: 1024 }, () => r() * 2 - 1)
  return (x: number) => {
    const i = Math.floor(x), f = x - i, s = f * f * (3 - 2 * f)
    return v[i & 1023] + (v[(i + 1) & 1023] - v[i & 1023]) * s
  }
}
function fbm(n: (x: number) => number, x: number, oct = 5) {
  let s = 0, a = 1, f = 1, norm = 0
  for (let o = 0; o < oct; o++) { s += a * n(x * f + o * 17.3); norm += a; a *= 0.5; f *= 2.07 }
  return s / norm
}
const f1 = (v: number) => Math.round(v * 10) / 10
const line = (pts: Pt[]) => pts.map(([x, y], i) => `${i ? 'L' : 'M'}${f1(x)} ${f1(y)}`).join('')
const area = (pts: Pt[], bottom = 740) => `${line(pts)}L${f1(pts[pts.length - 1][0])} ${bottom}L${f1(pts[0][0])} ${bottom}Z`
const smooth = (t: number) => { const c = Math.min(1, Math.max(0, t)); return c * c * (3 - 2 * c) }

type Peak = { x: number; top: number; w: number }

function range(seed: number, base: number, peaks: Peak[], rough: number, step = 4) {
  const n1 = noise(seed), n2 = noise(seed + 9)
  const pts: Pt[] = []
  for (let x = X0; x <= X1; x += step) {
    let lift = 18 + 14 * fbm(n1, x / 340, 3)
    for (const p of peaks) {
      const t = Math.abs(x - p.x) / p.w
      if (t < 1) lift = Math.max(lift, (base - p.top) * Math.pow(1 - t, 1.35))
    }
    const k = lift / 260
    const y = base - lift + fbm(n1, x / 70) * rough * (0.5 + k) + fbm(n2, x / 16, 3) * rough * 0.22 * (0.4 + k)
    pts.push([x, y])
  }
  return pts
}
const yAt = (pts: Pt[], x: number) => {
  const i = Math.max(0, Math.min(pts.length - 2, Math.floor((x - pts[0][0]) / (pts[1][0] - pts[0][0]))))
  const [ax, ay] = pts[i], [bx, by] = pts[i + 1]
  return ay + (by - ay) * ((x - ax) / (bx - ax || 1))
}

/** A conifer built tier by tier: ragged branch tips that droop, wider toward the base. Returns the whole
 *  silhouette and its sunlit (left) half separately, so a lighter tone can sit on one side. */
function conifer(r: () => number, x: number, y: number, h: number) {
  const tiers = Math.max(5, Math.round(h / 8))
  const maxW = h * (0.19 + r() * 0.07)
  const top = y - h
  const R: Pt[] = [], L: Pt[] = []
  for (let i = 1; i <= tiers; i++) {
    const t = i / tiers
    const yy = top + t * h * 0.9
    const w = maxW * Math.pow(t, 0.85)
    const droop = h * (0.018 + r() * 0.02)
    R.push([x + w * (0.8 + r() * 0.4), yy + droop], [x + w * (0.22 + r() * 0.15), yy + h * 0.012])
    L.push([x - w * (0.8 + r() * 0.4), yy + droop], [x - w * (0.22 + r() * 0.15), yy + h * 0.012])
  }
  const trunk = Math.max(0.8, h * 0.012)
  const tip: Pt = [x + (r() - 0.5) * h * 0.02, top]
  const whole = line([tip, ...R, [x + trunk, y], [x - trunk, y], ...L.reverse()]) + 'Z'
  const lit = line([tip, ...[...L].reverse(), [x - trunk, y], [x, y - h * 0.08]]) + 'Z'
  return { whole, lit }
}

function paint() {
  const r = rng(11)
  const rn = (a: number, b: number) => a + r() * (b - a)

  // --- back range: low contrast, almost sky -----------------------------------------------------------
  const back = range(3, 360, [{ x: -150, top: 255, w: 260 }, { x: 520, top: 230, w: 300 }, { x: 980, top: 220, w: 260 },
    { x: 1480, top: 205, w: 300 }, { x: 1900, top: 240, w: 260 }], 30)

  // --- main range ------------------------------------------------------------------------------------
  const peaks: Peak[] = [{ x: 1235, top: 148, w: 360 }, { x: 300, top: 285, w: 270 }, { x: 1730, top: 212, w: 300 },
    { x: -250, top: 318, w: 210 }, { x: 700, top: 322, w: 190 }, { x: 1510, top: 268, w: 170 }, { x: 930, top: 338, w: 150 },
    { x: 1990, top: 262, w: 170 }]
  const main = range(5, 430, peaks, 30, 3)
  const mainD = area(main)

  // summits, found on the rugged line near each peak
  const summits = peaks.slice(0, 3).concat(peaks[5]).map((p) => {
    let best: Pt = [p.x, 999]
    for (const q of main) if (Math.abs(q[0] - p.x) < 40 && q[1] < best[1]) best = q
    return { ...p, sx: best[0], sy: best[1] }
  })
  const nS = noise(21), nT = noise(22), nJ = noise(23)
  const spur = (sx: number, sy: number, dx: number, down: number) => Array.from({ length: 16 }, (_, i) => {
    const t = i / 15
    return [sx + dx * Math.pow(t, 0.8) + fbm(nJ, sx / 50 + t * 5) * 14 * t, sy + (down - sy) * t] as Pt
  })
  const faces = summits.map((s) => {
    const right = main.filter(([x]) => x >= s.sx && x <= s.sx + s.w * 0.95)
    const left = main.filter(([x]) => x <= s.sx && x >= s.sx - s.w * 0.85)
    const sp = spur(s.sx, s.sy, s.w * 0.42, 470)
    const sp2 = spur(s.sx, s.sy, -s.w * 0.3, 470)
    const shadow = line([...right, [s.sx + s.w * 0.95, 480] as Pt, ...[...sp].reverse()]) + 'Z'
    const lit = line([...[...left].reverse(), [s.sx - s.w * 0.85, 480] as Pt, ...[...sp2].reverse()].reverse()) + 'Z'
    // snow: everything above a ragged line, with tongues running down the gullies
    const depth = Math.min(150, (430 - s.sy) * 0.5)
    const snow: Pt[] = []
    for (let x = s.sx - s.w * 0.85; x <= s.sx + s.w * 0.85; x += 3) {
      const tongue = Math.pow(Math.max(0, fbm(nT, x / 26, 3)), 1.6) * depth * 1.1
      const fall = Math.abs(x - s.sx) / (s.w * 0.85)
      snow.push([x, s.sy + depth * (1 - fall * 1.2) + fbm(nS, x / 34, 4) * 12 + tongue * (1 - fall)])
    }
    const snowD = `M${f1(snow[0][0])} 0` + line(snow).replace(/^M/, 'L') + `L${f1(snow[snow.length - 1][0])} 0Z`
    return { shadow, lit, snow: snowD, sp, sx: s.sx, sy: s.sy, w: s.w }
  })

  // gullies and couloirs: thin streaks down the rock, some of them snow
  let gullyRock = '', gullySnow = ''
  for (let i = 0; i < 110; i++) {
    const x = rn(X0, X1)
    const y0 = yAt(main, x) + 3
    const height = 430 - y0
    if (height < 40) continue
    const pts: Pt[] = [[x, y0]]
    const snowy = y0 < 290 && r() < 0.35
    const len = (snowy ? rn(0.12, 0.3) : rn(0.25, 0.7)) * height
    const segs = 5
    for (let k = 1; k <= segs; k++) {
      const [px, py] = pts[k - 1]
      pts.push([px + rn(-3, 3) + (x > 1235 ? 3 : -3), py + len / segs])
    }
    if (snowy) gullySnow += line(pts)
    else gullyRock += line(pts)
  }

  // --- forested hills between the range and the lake ---------------------------------------------------
  const nH = noise(31)
  const canopy = (base: (x: number) => number, teeth: number, step: number) => {
    const pts: Pt[] = []
    for (let x = X0; x <= X1; x += step) {
      const b = base(x)
      pts.push([x, b - rn(0.3, 1) * teeth], [x + step / 2, b - rn(0, 0.25) * teeth])
    }
    return pts
  }
  const hillsBase = (x: number) => 458 - 34 * (0.5 + 0.5 * fbm(nH, x / 230, 3)) + 18 * (1 - smooth(Math.abs(x - 800) / 700))
  const hills = canopy(hillsBase, 9, 7)
  const side = (x: number) => smooth((Math.abs(x - 800) - 520) / 260)
  const nearBase = (x: number) => 520 - 52 * side(x) + 8 * fbm(nH, x / 90, 2)
  const near = canopy(nearBase, 14, 9).filter(([x]) => side(x) > 0.02)

  // tiny trees along the far shore
  let shoreTrees = ''
  for (let i = 0; i < 110; i++) {
    const x = rn(140, 1460), h = rn(6, 17)
    const y = 491 + rn(-1, 2)
    shoreTrees += `M${f1(x)} ${f1(y - h)}L${f1(x + h * 0.22)} ${f1(y)}L${f1(x - h * 0.22)} ${f1(y)}Z`
  }

  // --- the two forests --------------------------------------------------------------------------------
  const tiers = [
    { n: 90, h: [34, 70], y: [508, 548], fill: 'var(--mid-deep)', litFill: 'var(--mid)' },
    { n: 60, h: [70, 140], y: [540, 582], fill: 'var(--pine)', litFill: 'var(--meadow)' },
    { n: 16, h: [150, 250], y: [585, 625], fill: 'var(--pine-2)', litFill: 'var(--pine)' },
  ]
  const forests = tiers.map((t) => {
    const trees: { x: number; y: number; h: number }[] = []
    for (let i = 0; i < t.n; i++) {
      const leftSide = r() < 0.52
      const x = leftSide ? rn(-400, 330) - (r() < 0.3 ? rn(0, 60) : 0) : rn(1350, 2000)
      trees.push({ x, y: rn(t.y[0], t.y[1]), h: rn(t.h[0], t.h[1]) })
    }
    trees.sort((a, b) => a.y - b.y)
    let whole = '', lit = ''
    for (const tr of trees) { const c = conifer(r, tr.x, tr.y, tr.h); whole += c.whole; lit += c.lit }
    return { whole, lit, fill: t.fill, litFill: t.litFill }
  })

  // --- meadow ----------------------------------------------------------------------------------------
  const nM = noise(41), nF = noise(42)
  const meadowTop = (x: number) => 580 + 12 * fbm(nM, x / 210, 3) - 20 * side(x)
  const meadow: Pt[] = []
  for (let x = X0; x <= X1; x += 5) meadow.push([x, meadowTop(x) - rn(0, 2.5)])
  const fgTop = (x: number) => 648 + 16 * fbm(nF, x / 180, 3)
  const fg: Pt[] = []
  for (let x = X0; x <= X1; x += 4) fg.push([x, fgTop(x) - rn(0, 1)], [x + 2, fgTop(x) - rn(3, 9)])

  // fine grass: short blades in the middle distance, longer ones in front
  const blades = (n: number, y: (x: number) => number, depth: number, h: [number, number]) => {
    let d = ''
    for (let i = 0; i < n; i++) {
      const x = rn(X0, X1), yy = y(x) + rn(0, depth), hh = rn(h[0], h[1]), bend = rn(-0.45, 0.45) * hh
      d += `M${f1(x)} ${f1(yy)}Q${f1(x + bend * 0.2)} ${f1(yy - hh * 0.6)} ${f1(x + bend)} ${f1(yy - hh)}`
    }
    return d
  }
  const grassFar = blades(700, meadowTop, 60, [3, 7])
  const grassNearDark = blades(520, fgTop, 60, [9, 22])
  const grassNearLight = blades(260, fgTop, 50, [8, 18])

  // a few flowers: small, muted, mostly in the foreground
  const flowers = Array.from({ length: 160 }, () => {
    const x = rn(X0, X1)
    const front = r() < 0.65
    const y = front ? fgTop(x) + rn(4, 60) : meadowTop(x) + rn(6, 55)
    return { x, y, rr: front ? rn(1.2, 2.4) : rn(0.7, 1.3), c: ['var(--snow)', 'var(--cloud-top)', 'var(--lime)', 'var(--snow)'][Math.floor(r() * 4)], o: rn(0.55, 0.9) }
  })

  // boulders: irregular, lit on top, with a contact shadow
  const rocks = [[150, 622, 70, 30], [1230, 612, 80, 30], [-250, 640, 52, 22], [1810, 628, 64, 26], [560, 676, 34, 13]].map(([cx, cy, w, h]) => {
    const pts: Pt[] = []
    for (let a = Math.PI; a <= Math.PI * 2 + 0.01; a += Math.PI / 9) {
      const k = 0.82 + r() * 0.3
      pts.push([cx + Math.cos(a) * w * k, cy + Math.sin(a) * h * k * (a > Math.PI * 1.5 ? 0.9 : 1.1)])
    }
    const body = line(pts) + 'Z'
    const top = line(pts.slice(2, 9).map(([x, y]) => [x, y + 2] as Pt).concat([[cx + w * 0.1, cy - h * 0.25], [cx - w * 0.5, cy - h * 0.2]])) + 'Z'
    return { body, top, cx, cy, w }
  })

  // ripples on the lake: denser and longer toward the viewer
  let ripples = ''
  for (let i = 0; i < 90; i++) {
    const t = Math.pow(r(), 0.7)
    const y = 497 + t * 80
    const x = rn(160, 1440)
    ripples += `M${f1(x)} ${f1(y)}h${f1(rn(14, 50) + t * 120)}`
  }

  return { back: area(back), mainD, main, faces, gullyRock, gullySnow, hills: area(hills), near: near.length ? area(near) : '', shoreTrees,
    forests, meadow: area(meadow), fg: area(fg), grassFar, grassNearDark, grassNearLight, flowers, rocks, ripples }
}

export const Landscape = memo(function Landscape() {
  const p = useMemo(paint, [])
  const birds = [[560, 196, 0.8], [590, 210, 0.65], [622, 190, 0.7], [1520, 160, 0.55], [1544, 172, 0.5]]
  return (
    <svg viewBox="0 0 2400 700" preserveAspectRatio="xMidYMax slice" aria-hidden
      className="relative z-[1] -mb-px block h-[300px] w-full bg-[linear-gradient(transparent_calc(100%-6px),var(--meadow-dark)_0)] sm:h-[380px] lg:h-[max(470px,26vw)]">
      <defs>
        <linearGradient id="sc-back" x1="0" y1="0" x2="0" y2="1">
          <stop offset=".3" stopColor="var(--far)" stopOpacity=".55" /><stop offset=".62" stopColor="var(--sky)" stopOpacity=".4" />
        </linearGradient>
        <linearGradient id="sc-main" x1="0" y1="140" x2="0" y2="470" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="var(--far)" /><stop offset=".55" stopColor="var(--mid)" /><stop offset="1" stopColor="var(--mid)" stopOpacity=".85" />
        </linearGradient>
        <linearGradient id="sc-shade" x1="0" y1="140" x2="0" y2="470" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="var(--mid-deep)" stopOpacity=".62" /><stop offset=".7" stopColor="var(--mid-deep)" stopOpacity=".4" /><stop offset="1" stopColor="var(--mid-deep)" stopOpacity=".12" />
        </linearGradient>
        <linearGradient id="sc-lit" x1="0" y1="140" x2="0" y2="440" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="var(--far-lit)" stopOpacity=".85" /><stop offset="1" stopColor="var(--far-lit)" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="sc-snow" x1="0" y1="140" x2="0" y2="330" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="var(--snow)" /><stop offset="1" stopColor="var(--snow)" stopOpacity=".78" />
        </linearGradient>
        <linearGradient id="sc-mist" x1="0" y1="330" x2="0" y2="500" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="var(--sky)" stopOpacity="0" /><stop offset=".6" stopColor="var(--sky)" stopOpacity=".72" /><stop offset="1" stopColor="var(--sky)" stopOpacity=".2" />
        </linearGradient>
        <linearGradient id="sc-hills" x1="0" y1="410" x2="0" y2="500" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="var(--mid)" /><stop offset="1" stopColor="var(--mid-deep)" />
        </linearGradient>
        <linearGradient id="sc-lake" x1="0" y1="488" x2="0" y2="590" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="var(--lake-top)" /><stop offset=".45" stopColor="var(--lake)" /><stop offset="1" stopColor="var(--mid-deep)" stopOpacity=".9" />
        </linearGradient>
        <linearGradient id="sc-meadow" x1="0" y1="560" x2="0" y2="700" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="var(--meadow)" /><stop offset=".55" stopColor="var(--meadow-deep)" /><stop offset="1" stopColor="var(--meadow-dark)" />
        </linearGradient>
        <linearGradient id="sc-rock" x1="0" y1="0" x2=".35" y2="1">
          <stop offset="0" stopColor="var(--rock)" /><stop offset=".55" stopColor="var(--rock)" /><stop offset="1" stopColor="var(--mid-deep)" />
        </linearGradient>
        <radialGradient id="sc-sun" cx="1235" cy="330" r="250" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="var(--cloud-top)" stopOpacity=".75" /><stop offset=".4" stopColor="var(--cloud-top)" stopOpacity=".28" /><stop offset="1" stopColor="var(--cloud-top)" stopOpacity="0" />
        </radialGradient>
        <filter id="sc-edge" x="-5%" y="-5%" width="110%" height="110%"><feGaussianBlur stdDeviation="1.6" /></filter>
        <filter id="sc-reflect" x="-5%" y="-20%" width="110%" height="140%"><feGaussianBlur stdDeviation="1.5 4" /></filter>
        <filter id="sc-rockn" x="0" y="0" width="100%" height="100%">
          <feTurbulence type="fractalNoise" baseFrequency=".022 .012" numOctaves="4" seed="7" />
          <feColorMatrix type="saturate" values="0" />
          <feComponentTransfer><feFuncR type="linear" slope="2.4" intercept="-.75" /><feFuncG type="linear" slope="2.4" intercept="-.75" /><feFuncB type="linear" slope="2.4" intercept="-.75" /></feComponentTransfer>
        </filter>
        <filter id="sc-grassn" x="0" y="0" width="100%" height="100%">
          <feTurbulence type="fractalNoise" baseFrequency=".018 .09" numOctaves="3" seed="3" />
          <feColorMatrix type="saturate" values="0" />
          <feComponentTransfer><feFuncR type="linear" slope="2.6" intercept="-.8" /><feFuncG type="linear" slope="2.6" intercept="-.8" /><feFuncB type="linear" slope="2.6" intercept="-.8" /></feComponentTransfer>
        </filter>
        <mask id="sc-rockm" maskUnits="userSpaceOnUse" x="-400" y="130" width="2400" height="360">
          <rect x="-400" y="130" width="2400" height="360" fill="#fff" filter="url(#sc-rockn)" />
        </mask>
        <mask id="sc-grassm" maskUnits="userSpaceOnUse" x="-400" y="540" width="2400" height="200">
          <rect x="-400" y="540" width="2400" height="200" fill="#fff" filter="url(#sc-grassn)" />
        </mask>
        {p.faces.map((f, i) => (
          <radialGradient key={i} id={`sc-fade${i}`} cx={f.sx} cy={f.sy} r={f.w * 0.95} gradientUnits="userSpaceOnUse">
            <stop offset="0" stopColor="#fff" /><stop offset=".55" stopColor="#fff" stopOpacity=".8" /><stop offset="1" stopColor="#fff" stopOpacity="0" />
          </radialGradient>
        ))}
        {p.faces.map((_, i) => (
          <mask key={i} id={`sc-facem${i}`} maskUnits="userSpaceOnUse" x="-400" y="0" width="2400" height="700">
            <rect x="-400" y="0" width="2400" height="700" fill={`url(#sc-fade${i})`} />
          </mask>
        ))}
        <clipPath id="sc-mainclip"><path d={p.mainD} /></clipPath>
        <clipPath id="sc-lakeclip"><path d="M120 492 Q520 484 800 489 T1480 493 Q1545 530 1462 566 Q800 594 96 567 Q52 530 120 492 Z" /></clipPath>
        <clipPath id="sc-meadowclip"><path d={p.meadow} /></clipPath>
      </defs>

      <g transform="translate(400 0)">
        {/* light behind the big peak, a few birds far off */}
        <circle cx="1235" cy="330" r="250" fill="url(#sc-sun)" />
        <g fill="none" stroke="var(--pine)" strokeWidth="1.5" strokeLinecap="round" opacity=".45">
          {birds.map(([x, y, k], i) => <path key={i} d={`M${x} ${y}q${6 * k} ${-5 * k} ${12 * k} 0q${6 * k} ${-5 * k} ${12 * k} 0`} />)}
        </g>

        {/* the far range, almost lost in the sky */}
        <path d={p.back} fill="url(#sc-back)" />

        {/* the main range: rock, texture, light and shadow, snow, gullies */}
        <path d={p.mainD} fill="url(#sc-main)" />
        <g clipPath="url(#sc-mainclip)">
          <rect x="-400" y="130" width="2400" height="360" fill="var(--mid-deep)" opacity=".16" mask="url(#sc-rockm)" />
          <g filter="url(#sc-edge)">{p.faces.map((f, i) => <path key={`l${i}`} d={f.lit} fill="url(#sc-lit)" opacity=".6" mask={`url(#sc-facem${i})`} />)}</g>
          <path d={p.gullyRock} fill="none" stroke="var(--mid-deep)" strokeWidth="1.1" strokeLinecap="round" opacity=".28" />
          {p.faces.map((f, i) => <path key={`s${i}`} d={f.snow} fill="url(#sc-snow)" />)}
          <path d={p.gullySnow} fill="none" stroke="var(--snow)" strokeWidth="1.2" strokeLinecap="round" opacity=".3" />
          <g filter="url(#sc-edge)">{p.faces.map((f, i) => <path key={`d${i}`} d={f.shadow} fill="url(#sc-shade)" mask={`url(#sc-facem${i})`} />)}</g>
        </g>
        <rect x="-400" y="330" width="2400" height="170" fill="url(#sc-mist)" />

        {/* forested hills, then the nearer dark shoulders on both sides */}
        <path d={p.hills} fill="url(#sc-hills)" />
        <rect x="-400" y="440" width="2400" height="60" fill="url(#sc-mist)" opacity=".45" />
        {p.near && <path d={p.near} fill="var(--mid-deep)" opacity=".85" />}

        {/* the lake: reflections of the range and hills, a bright far edge, ripples */}
        <path d="M120 492 Q520 484 800 489 T1480 493 Q1545 530 1462 566 Q800 594 96 567 Q52 530 120 492 Z" fill="url(#sc-lake)" />
        <g clipPath="url(#sc-lakeclip)">
          <g transform="translate(0 982) scale(1 -1)" filter="url(#sc-reflect)">
            <path d={p.mainD} fill="var(--far)" opacity=".3" />
            {p.faces.map((f, i) => <path key={i} d={f.snow} fill="var(--snow)" opacity=".22" clipPath="url(#sc-mainclip)" />)}
            <path d={p.hills} fill="var(--mid-deep)" opacity=".42" />
            <path d={p.shoreTrees} fill="var(--mid-deep)" opacity=".5" />
          </g>
          <path d="M100 491 Q520 483 800 488 T1490 492" fill="none" stroke="var(--snow)" strokeWidth="1.6" opacity=".5" />
          <path d={p.ripples} stroke="var(--snow)" strokeWidth="1" strokeLinecap="round" opacity=".28" />
          <g stroke="var(--snow)" strokeLinecap="round" opacity=".55">
            {[506, 514, 523, 533, 545, 558].map((y, i) => <path key={i} d={`M${1205 + i * 4 - (i % 2) * 12} ${y}h${70 - i * 8}`} strokeWidth={1.8 - i * 0.15} strokeDasharray={`${10 + i * 2} ${7 + i}`} />)}
          </g>
        </g>
        <path d={p.shoreTrees} fill="var(--mid-deep)" />

        {/* forests, back to front; each tree has a lit side */}
        {p.forests.map((f, i) => (
          <g key={i}>
            <path d={f.whole} fill={f.fill} />
            <path d={f.lit} fill={f.litFill} opacity={i === 0 ? 0.35 : 0.28} />
          </g>
        ))}

        {/* meadow with a grass texture, fine blades, rocks and a few flowers */}
        <path d={p.meadow} fill="url(#sc-meadow)" />
        <g clipPath="url(#sc-meadowclip)">
          <rect x="-400" y="540" width="2400" height="200" fill="var(--meadow-dark)" opacity=".28" mask="url(#sc-grassm)" />
          <rect x="-400" y="540" width="2400" height="40" fill="var(--lime)" opacity=".12" />
        </g>
        <path d={p.grassFar} fill="none" stroke="var(--meadow-deep)" strokeWidth=".9" strokeLinecap="round" opacity=".75" />
        {p.rocks.map((k, i) => (
          <g key={i}>
            <ellipse cx={k.cx + 6} cy={k.cy + 2} rx={k.w * 1.05} ry={k.w * 0.12} fill="var(--meadow-dark)" opacity=".45" />
            <path d={k.body} fill="url(#sc-rock)" />
            <path d={k.top} fill="var(--snow)" opacity=".22" filter="url(#sc-reflect)" />
            <path d={k.body} fill="none" stroke="var(--mid-deep)" strokeWidth="1" opacity=".35" />
          </g>
        ))}
        {p.flowers.filter((f) => f.rr < 1.4).map((f, i) => <circle key={i} cx={f.x} cy={f.y} r={f.rr} fill={f.c} opacity={f.o} />)}
        <path d={p.fg} fill="var(--meadow-dark)" />
        <path d={p.grassNearDark} fill="none" stroke="var(--meadow-dark)" strokeWidth="1.5" strokeLinecap="round" />
        <path d={p.grassNearLight} fill="none" stroke="var(--meadow-deep)" strokeWidth="1.2" strokeLinecap="round" opacity=".8" />
        {p.flowers.filter((f) => f.rr >= 1.4).map((f, i) => <circle key={i} cx={f.x} cy={f.y} r={f.rr} fill={f.c} opacity={f.o} />)}
      </g>
    </svg>
  )
})

/** The meadow carried on below the valley: the same dark grass with its texture and blades, thinning out and
 *  dissolving into the page on an eased curve, so the picture never ends on a hard line. */
export const MeadowFade = memo(function MeadowFade({ className = '' }: { className?: string }) {
  const d = useMemo(() => {
    const r = rng(77)
    const rn = (a: number, b: number) => a + r() * (b - a)
    let dark = '', light = ''
    for (let i = 0; i < 900; i++) {
      const y = Math.pow(r(), 1.8) * 300            // dense at the top, sparse further down
      const x = rn(0, 2400), h = rn(7, 20) * (1 - y / 420), bend = rn(-0.45, 0.45) * h
      const blade = `M${f1(x)} ${f1(y + h)}Q${f1(x + bend * 0.2)} ${f1(y + h * 0.4)} ${f1(x + bend)} ${f1(y)}`
      if (r() < 0.62) dark += blade; else light += blade
    }
    const flowers = Array.from({ length: 70 }, () => ({ x: rn(0, 2400), y: Math.pow(r(), 1.6) * 200 + 6, rr: rn(0.9, 1.9),
      c: ['var(--snow)', 'var(--cloud-top)', 'var(--lime)'][Math.floor(r() * 3)] }))
    return { dark, light, flowers }
  }, [])
  return (
    <svg viewBox="0 0 2400 360" preserveAspectRatio="xMidYMin slice" aria-hidden className={`-mt-px block w-full ${className}`}>
      <defs>
        <linearGradient id="mf-fade" x1="0" y1="0" x2="0" y2="1">
          {[[0, 1], [0.1, 1], [0.24, 0.9], [0.38, 0.72], [0.52, 0.5], [0.66, 0.3], [0.8, 0.13], [0.92, 0.04], [1, 0]].map(([o, a]) =>
            <stop key={o} offset={o} stopColor="#fff" stopOpacity={a} />)}
        </linearGradient>
        <mask id="mf-mask" maskUnits="userSpaceOnUse" x="0" y="0" width="2400" height="360">
          <rect width="2400" height="360" fill="url(#mf-fade)" />
        </mask>
        <filter id="mf-n" x="0" y="0" width="100%" height="100%">
          <feTurbulence type="fractalNoise" baseFrequency=".016 .08" numOctaves="3" seed="9" />
          <feColorMatrix type="saturate" values="0" />
          <feComponentTransfer><feFuncR type="linear" slope="2.6" intercept="-.8" /><feFuncG type="linear" slope="2.6" intercept="-.8" /><feFuncB type="linear" slope="2.6" intercept="-.8" /></feComponentTransfer>
        </filter>
        <mask id="mf-tex" maskUnits="userSpaceOnUse" x="0" y="0" width="2400" height="360">
          <rect width="2400" height="360" fill="#fff" filter="url(#mf-n)" />
        </mask>
        <linearGradient id="mf-ground" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--meadow-dark)" /><stop offset=".6" stopColor="var(--meadow-deep)" /><stop offset="1" stopColor="var(--meadow)" />
        </linearGradient>
      </defs>
      <g mask="url(#mf-mask)">
        <rect width="2400" height="360" fill="url(#mf-ground)" />
        <rect width="2400" height="360" fill="var(--meadow-dark)" opacity=".35" mask="url(#mf-tex)" />
        <path d={d.dark} fill="none" stroke="var(--meadow-dark)" strokeWidth="1.5" strokeLinecap="round" />
        <path d={d.light} fill="none" stroke="var(--meadow-deep)" strokeWidth="1.2" strokeLinecap="round" opacity=".8" />
        {d.flowers.map((f, i) => <circle key={i} cx={f.x} cy={f.y} r={f.rr} fill={f.c} opacity=".75" />)}
      </g>
    </svg>
  )
})
