// Turn a drawing with midtones into a hand-tinted engraving on a dark plate.
// Ported from the image mode of The Near Twins by Gleb Kalinin, after John Emslie's planet plates:
// uneven washes, one pass of broken cuts, a second pass in the shadows, paper fibres around the plate.
// `lit` keeps every shape in place and changes only paper, field and pigment, as if light came through the sheet.
// Takes a loaded image and runs without waiting, so that headless Chrome can't print the page too early.
function engrave(image, { width, height, margin, lit, seed }) {
  let state = seed >>> 0
  const random = () => { // mulberry32, so that the same seed gives the same plate
    state = (state + 0x6d2b79f5) >>> 0
    let t = state
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
  const canvas = (w, h) => Object.assign(document.createElement('canvas'), { width: w, height: h })

  const plate = canvas(width, height), p = plate.getContext('2d')
  p.fillStyle = lit ? '#baad94' : '#f7e9ce'
  p.fillRect(0, 0, width, height)
  p.strokeStyle = 'rgba(53,38,23,.11)'
  p.lineWidth = 0.6
  p.beginPath()
  for (let i = 0; i < (width * height) / 36; i++) {
    const x = random() * width, y = random() * height
    p.moveTo(x, y)
    p.lineTo(x + 0.2 + random() * 2.4, y + 0.4)
  }
  p.stroke()
  const w = width - 2 * margin, h = height - 2 * margin
  p.fillStyle = lit ? '#0a1015' : '#211f20'
  p.fillRect(margin, margin, w, h)

  // The drawing keeps its proportions and may bleed to the plate's edge.
  const art = canvas(w, h), a = art.getContext('2d', { willReadFrequently: true })
  const k = Math.min(w / image.naturalWidth, h / image.naturalHeight)
  const aw = image.naturalWidth * k, ah = image.naturalHeight * k
  a.drawImage(image, (w - aw) / 2, (h - ah) / 2, aw, ah)
  const soft = canvas(w, h), s = soft.getContext('2d', { willReadFrequently: true })
  s.filter = 'blur(1.4px)'
  s.drawImage(art, 0, 0)
  const pixels = a.getImageData(0, 0, w, h), blurred = s.getImageData(0, 0, w, h).data, d = pixels.data

  const cols = 48, rows = Math.ceil((cols * h) / w) + 1
  const cloud = Array.from({ length: (cols + 2) * (rows + 2) }, () => random() - 0.5)
  const wash = (x, y) => {
    const u = (x / w) * cols, v = (y / h) * rows, i = u | 0, j = v | 0
    const ease = t => t * t * (3 - 2 * t), fu = ease(u - i), fv = ease(v - j)
    const at = (m, n) => cloud[n * (cols + 2) + m]
    return (at(i, j) * (1 - fu) + at(i + 1, j) * fu) * (1 - fv) + (at(i, j + 1) * (1 - fu) + at(i + 1, j + 1) * fu) * fv
  }
  const ramp = lit ? [[35, 33, 25], [161, 99, 44], [255, 227, 144]] : [[39, 31, 20], [143, 101, 63], [239, 208, 156]]
  const light = (r, g, b) => (0.213 * r + 0.715 * g + 0.072 * b) / 255
  const unit = width / 1200, turn = Math.PI * 2
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const i = (y * w + x) * 4
    if (!d[i + 3]) continue
    const r = d[i], g = d[i + 1], b = d[i + 2]
    const v = Math.min(0.98, Math.max(0.03, 0.75 * light(r, g, b) + 0.25 * light(blurred[i], blurred[i + 1], blurred[i + 2])))
    const X = x / unit, Y = y / unit
    const cut = Math.sin(((Y + 0.49 * X + 1.1 * Math.sin(X / 23) + 0.9 * Math.sin(Y / 18)) * turn) / 7)
    const cross = Math.sin(((Y - 0.61 * X + 0.9 * Math.sin(Y / 21)) * turn) / 9)
    let tone = v + wash(x, y) * 0.1 + (random() + random() - 1) * 0.045
    if (v < 0.87 && random() > 0.08) tone -= Math.min(1, Math.max(0, (cut - 0.5) * 3)) * (0.08 + 0.2 * (1 - v))
    if (v < 0.36 && random() > 0.15) tone -= Math.min(1, Math.max(0, (cross - 0.55) * 3)) * 0.14
    tone = Math.min(1, Math.max(0, tone))
    // Colour in the drawing becomes a second pigment over the warm ink; grey stays ink alone.
    const high = Math.max(r, g, b), pigment = high ? Math.min(1, ((high - Math.min(r, g, b)) / high) * 1.5) * 0.8 : 0
    for (let c = 0; c < 3; c++) {
      const ink = tone < 0.54 ? ramp[0][c] + ((ramp[1][c] - ramp[0][c]) * tone) / 0.54
        : ramp[1][c] + ((ramp[2][c] - ramp[1][c]) * (tone - 0.54)) / 0.46
      const tint = Math.min(255, ([r, g, b][c] / (high || 1)) * 255 * (0.45 + 0.55 * tone) * (lit ? 1.15 : 0.95))
      d[i + c] = ink * (1 - pigment) + tint * pigment
    }
  }
  a.putImageData(pixels, 0, 0)
  p.drawImage(art, margin, margin)
  return plate.toDataURL('image/jpeg', 0.84)
}
