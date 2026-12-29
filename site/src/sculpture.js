import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import { mergeVertices } from 'three/addons/utils/BufferGeometryUtils.js'

const width = 5, depth = 3.24, height = 0.61, corner = 0.46

// The aluminium enclosure has a broad corner in plan and a small machined
// bevel in profile. All three units share the same smooth, indexed geometry.
function enclosure() {
  const bevel = 0.095
  const x = width / 2 - bevel, z = depth / 2 - bevel, r = corner - bevel
  const shape = new THREE.Shape()
  shape.absarc(x - r, z - r, r, 0, Math.PI / 2)
  shape.absarc(-x + r, z - r, r, Math.PI / 2, Math.PI)
  shape.absarc(-x + r, -z + r, r, Math.PI, 1.5 * Math.PI)
  shape.absarc(x - r, -z + r, r, 1.5 * Math.PI, 2 * Math.PI)
  shape.closePath()
  const raw = new THREE.ExtrudeGeometry(shape, {
    depth: height - bevel * 2, bevelThickness: bevel, bevelSize: bevel,
    bevelSegments: 7, curveSegments: 10,
  })
  raw.rotateX(-Math.PI / 2).center()
  raw.deleteAttribute('normal')
  raw.deleteAttribute('uv')
  const smooth = mergeVertices(raw)
  smooth.computeVertexNormals()
  raw.dispose()
  return smooth
}

function printTexture(w, h, draw) {
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext('2d')
  draw(ctx)
  const texture = new THREE.CanvasTexture(canvas)
  texture.anisotropy = 4
  texture.colorSpace = THREE.SRGBColorSpace
  return texture
}

function lid(ctx) {
  // Recessed hardware, a small debossed monogram, and a bank of cooling ribs.
  for (const x of [104, 1096]) {
    for (const y of [104, 674]) {
      const ring = ctx.createLinearGradient(x, y - 15, x, y + 15)
      ring.addColorStop(0, '#281008')
      ring.addColorStop(0.5, '#6a2609')
      ring.addColorStop(1, '#ff9b69')
      ctx.fillStyle = ring
      ctx.beginPath()
      ctx.arc(x, y, 15, 0, Math.PI * 2)
      ctx.fill()
      ctx.fillStyle = '#502012'
      ctx.beginPath()
      ctx.arc(x, y, 11, 0, Math.PI * 2)
      ctx.fill()
      ctx.fillStyle = '#110e0b'
      ctx.fillRect(x - 8, y - 2, 16, 4)
      ctx.fillRect(x - 2, y - 8, 4, 16)
    }
  }
  ctx.font = '900 196px Arial,sans-serif'
  ctx.fillStyle = '#ff8753'
  ctx.fillText('B', 137, 591)
  ctx.fillStyle = '#29231f'
  ctx.fillText('B', 137, 586)
  for (let i = 0; i < 18; i++) {
    const x = 655 + i * 21
    const rib = ctx.createLinearGradient(x, 0, x + 13, 0)
    rib.addColorStop(0, '#91250b')
    rib.addColorStop(0.38, '#d74510')
    rib.addColorStop(0.75, '#ff6a39')
    rib.addColorStop(1, '#ff9a69')
    ctx.fillStyle = rib
    ctx.beginPath()
    ctx.roundRect(x, 88, 13, 602, 6)
    ctx.fill()
  }
}

function faceplate(ctx, index) {
  ctx.fillStyle = index === 2 ? '#edece6' : '#29251f'
  ctx.font = 'bold 60px monospace'
  ctx.fillText('0' + (index + 1), 172, 86)
  ctx.globalAlpha = 0.52
  ctx.fillRect(282, 45, 2, 42)
  for (let i = 0; i < 10; i++) ctx.fillRect(309 + i * 9, 56, 3, 20)
}

const vertex = `
  varying vec3 p;
  varying vec3 n;
  varying vec2 screen;
  void main() {
    p = position;
    n = normalMatrix * normal;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
    screen = gl_Position.xy / gl_Position.w;
  }
`

// Analytic rounded-rectangle shadows avoid large shadow maps on integrated GPUs.
const footprint = `
  varying vec3 p;
  varying vec3 n;
  uniform vec2 halfSize;
  uniform float radius;
  float distanceToCase(vec2 here) {
    vec2 q = abs(here) - halfSize + radius;
    return length(max(q, 0.)) + min(max(q.x, q.y), 0.) - radius;
  }
`
const finish = `
  uniform vec3 paint;
  uniform sampler2D marks;
  uniform sampler2D label;
  uniform float topUnit;
  uniform vec2 shadeOffset;
  uniform float spread;
  uniform float thickness;
  void main() {
    vec3 normalV = normalize(n);
    vec3 light = normalize(vec3(-.56, .85, .5));
    float lit = max(dot(normalV, light), 0.);
    vec3 reflected = reflect(vec3(0.,0.,-1.), normalV);
    float glint = pow(max(dot(reflected, normalize(vec3(-.62,.68,.27))), 0.), 14.);
    float rim = pow(1. - max(normalV.z, 0.), 4.);
    float lidSurface = smoothstep(.5 * thickness - .046, .5 * thickness, p.y);
    float side = smoothstep(halfSize.x - .025, halfSize.x, abs(p.x));
    float front = smoothstep(halfSize.y - .025, halfSize.y, p.z);
    vec4 topInk = texture2D(marks, vec2(.5) + vec2(p.x, -p.z) / (2. * halfSize));
    vec4 frontInk = texture2D(label, .5 + p.xy / vec2(2. * halfSize.x, thickness));
    vec3 surface = mix(paint, topInk.rgb, topUnit * topInk.a * lidSurface);
    surface = mix(surface, frontInk.rgb, frontInk.a * front);
    // Side milling and the fine recessed joint between the lid and the base.
    float ribs = smoothstep(.25,.94,cos(p.z * 80.)) *
                 (1. - smoothstep(.83,.86,abs(p.z))) *
                 (1. - smoothstep(.115,.145,abs(p.y - .03))) * side;
    float groove = 1. - smoothstep(.005, .019, abs(p.y + .174));
    float edge = 1. - smoothstep(.004, .018, abs(p.y + .195));
    float bounce = .085 * max(-normalV.x,0.);
    float wash = .55 + .45 * cos(1.6 * p.x + .64 * p.z + normalV.x);
    vec3 color = surface * (.34 + .78 * lit + .08 * normalV.y - .04 * p.z / halfSize.y + bounce);
    color += (.009 * lit * lit + .24 * glint + .12 * rim) * vec3(1.,.96,.92);
    color += vec3(.034,.016,.009) * wash * lidSurface;
    color *= (1. - .59 * ribs) * (1. - .7 * groove);
    color += .074 * edge;
    // The top faces below the orange drive receive a warm, soft contact shadow.
    float d = distanceToCase(p.xz - shadeOffset);
    float ao = (1. - smoothstep(-.6 * spread, .32 * spread, d)) * (1. - topUnit);
    color *= 1. - ao * (.57 * lidSurface + .11);
    color += vec3(.014,.003,0.) * ao * lidSurface;
    if (front > .99) {
      // Cut through the face to reveal the metal tongue set behind the bezel.
      vec2 plug = p.xy - vec2(-.1,.032);
      float recess = length(vec2(max(abs(plug.x) - .232, 0.),plug.y)) - .112;
      if (recess < 0.) discard;
      float shine = .48 - .40 * smoothstep(-.08,.08,plug.y);
      color = mix(color,vec3(shine) * vec3(.9,.88,.82),1. - smoothstep(.017,.031,recess));
      color *= .10 + .90 * smoothstep(.004,.015,recess);

      vec2 led = p.xy - vec2(1.68,.03);
      float dist = length(led);
      float halo = exp(-dist * 20.);
      color = mix(color,vec3(.008),1. - smoothstep(.066,.081,dist));
      color += vec3(.02,.38,.05) * halo;
      vec3 bulb = mix(vec3(.07,.90,.16),vec3(.74,1.,.68),1. - smoothstep(0.,.039,length(led+.013)));
      color = mix(color,bulb,1. - smoothstep(.04,.054,dist));
    }
    float grain = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898,78.233))) * 43758.5453);
    gl_FragColor = vec4(color * (.962 + .076 * grain), 1.);
    #include <colorspace_fragment>
  }
`

function makeStack(scene) {
  const body = enclosure()
  const marks = printTexture(1200, 778, lid)
  const shared = {
    halfSize: { value: new THREE.Vector2(width / 2, depth / 2) },
    radius: { value: corner },
  }
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(9, 7), new THREE.ShaderMaterial({
    uniforms: shared, transparent: true, depthWrite: false, vertexShader: vertex,
    fragmentShader: footprint + `
      varying vec2 screen;
      void main() {
        float near = distanceToCase(p.xy);
        float far = distanceToCase(p.xy - vec2(.34,.13));
        float alpha = .28 * (1. - smoothstep(-.44,.30,near))
                    + .17 * (1. - smoothstep(-.64,1.05,far));
        alpha *= 1. - smoothstep(.84,1.,max(abs(screen.x),abs(screen.y)));
        gl_FragColor = vec4(.045,.027,.019,alpha);
        #include <colorspace_fragment>
      }
    `,
  }))
  floor.rotation.x = -Math.PI / 2
  scene.add(floor)
  const drives = [0xff5c28, 0xfffef1, 0x323331].map((color, index) => {
    const drive = new THREE.Group()
    scene.add(drive)
    const face = printTexture(1200, 146, ctx => faceplate(ctx, index))
    const material = new THREE.ShaderMaterial({
      uniforms: {
        ...shared,
        thickness: { value: height }, paint: { value: new THREE.Color(color) },
        topUnit: { value: index === 0 ? 1 : 0 },
        marks: { value: marks }, label: { value: face },
        shadeOffset: { value: new THREE.Vector2() }, spread: { value: 1 },
      },
      vertexShader: vertex, fragmentShader: footprint + finish,
    })
    drive.add(new THREE.Mesh(body, material))
    const socket = new THREE.Mesh(
      new THREE.BoxGeometry(.96,.42,.05),
      new THREE.MeshBasicMaterial({ color: 0x100f0e }),
    )
    socket.position.set(-.1, .032, depth / 2 - .108)
    const tongue = new THREE.Mesh(
      new RoundedBoxGeometry(.45, .042, .034, 3, .014),
      new THREE.MeshStandardMaterial({ color: 0x99948d, roughness: .42, metalness: .25 }),
    )
    tongue.position.set(-.1, .032, depth / 2 - .029)
    drive.add(socket, tongue)
    return { drive, uniforms: material.uniforms }
  })
  const packet = new RoundedBoxGeometry(.18, .16, .18, 2, .02)
  const orange = new THREE.MeshStandardMaterial({ color: 0xff5722 })
  const packets = Array.from({ length: 8 }, () => {
    const cube = new THREE.Mesh(packet, orange)
    scene.add(cube)
    return cube
  })
  return (progress) => {
    const gap = .43 + .55 * progress
    const offset = .15 + .18 * progress
    drives.forEach(({ drive, uniforms }, index) => {
      const level = 1 - index
      drive.position.set(-level * offset, level * (height + gap), 0)
      uniforms.shadeOffset.value.set(.12 - offset, -.18)
      uniforms.spread.value = 1 + progress
    })
    floor.position.copy(drives[2].drive.position)
    floor.position.y -= height / 2 + .065
    packets.forEach((cube, i) => {
      const row = i % 2
      const lane = Math.floor(i / 2)
      const t = THREE.MathUtils.clamp((progress * 1.6 - .44 * row - .05 * lane), 0, 1)
      cube.position.copy(drives[row].drive.position)
      cube.position.x += .62 + lane * .255 + t * offset
      cube.position.z += depth / 2 + .17 * Math.sin(Math.PI * t)
      cube.position.y -= height / 2 + t * gap
      cube.scale.setScalar(Math.min(1, 3 * Math.sin(Math.PI * t)))
      cube.visible = cube.scale.x > .01
    })
    return gap
  }
}

export function mountSculpture(canvas, onFail, context) {
  const scene = new THREE.Scene()
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, .1, 40)
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
  let renderer, resize, compose, frame = 0, stopped = false, visible = true
  let progress = 0, desired = 0, yaw = 0, pitch = 0, dx = 0, dy = 0

  function draw() {
    frame = 0
    if (stopped) return
    const w = canvas.clientWidth, h = canvas.clientHeight
    if (!w || !h) return
    const ease = (from, to) => motion.matches || Math.abs(to - from) < .0004
      ? to : from + (to - from) * .14
    progress = ease(progress, desired)
    yaw = ease(yaw, dx)
    pitch = ease(pitch, dy)
    const gap = compose(progress)
    const azimuth = .59 + yaw, elevation = .47 + pitch
    camera.position.setFromSphericalCoords(14, Math.PI / 2 - elevation, azimuth)
    camera.lookAt(0, 0, 0)
    const aspect = w / h
    const half = Math.max(3.32 / aspect, 2.54 + gap * .93)
    camera.left = -half * aspect
    camera.right = half * aspect
    camera.top = half - .095
    camera.bottom = -half - .095
    camera.updateProjectionMatrix()
    renderer.render(scene, camera)
    if (yaw !== dx || pitch !== dy || progress !== desired) invalidate()
  }
  function invalidate() {
    if (!frame && !stopped && visible) frame = requestAnimationFrame(draw)
  }
  function point(event) {
    if (!visible || motion.matches || event.pointerType === 'touch') return
    dx = .075 * (event.clientX * 2 / innerWidth - 1)
    dy = .048 * (1 - event.clientY * 2 / innerHeight)
    invalidate()
  }
  function center() {
    dx = dy = 0
    invalidate()
  }
  function destroy() {
    if (stopped) return
    stopped = true
    cancelAnimationFrame(frame)
    resize?.disconnect()
    window.removeEventListener('pointermove', point)
    window.removeEventListener('blur', center)
    motion.removeEventListener('change', center)
    canvas.removeEventListener('webglcontextlost', fail)
    const resources = new Set()
    scene.traverse(object => {
      if (object.isMesh) {
        resources.add(object.geometry)
        resources.add(object.material)
        for (const uniform of Object.values(object.material.uniforms ?? {})) {
          if (uniform.value?.isTexture) resources.add(uniform.value)
        }
      }
    })
    resources.forEach(resource => resource.dispose())
    renderer?.dispose()
  }
  function fail() {
    destroy()
    onFail?.()
  }
  function setProgress(value) {
    if (!Number.isFinite(value)) return
    desired = THREE.MathUtils.clamp(value, 0, 1)
    invalidate()
  }
  function setVisible(value) {
    if (visible === value) return
    visible = value
    if (visible) return invalidate()
    cancelAnimationFrame(frame)
    frame = dx = dy = 0
  }
  try {
    context ??= canvas.getContext('webgl2', { alpha: true, antialias: true })
    if (!context) throw new Error('WebGL2 unavailable')
    renderer = new THREE.WebGLRenderer({ canvas, context, alpha: true, antialias: true })
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
    renderer.setClearColor(0, 0)
    const key = new THREE.DirectionalLight(0xfff8ee, 2.4)
    key.position.set(-3, 6, 5)
    scene.add(key, new THREE.HemisphereLight(0xffffff, 0xd8d1c3, 1.7))
    compose = makeStack(scene)
    resize = new ResizeObserver(() => {
      renderer.setSize(canvas.clientWidth, canvas.clientHeight, false)
      invalidate()
    })
    resize.observe(canvas)
    window.addEventListener('pointermove', point, { passive: true })
    window.addEventListener('blur', center)
    motion.addEventListener('change', center)
    canvas.addEventListener('webglcontextlost', fail)
    renderer.setSize(canvas.clientWidth, canvas.clientHeight, false)
    draw()
  } catch {
    fail()
  }
  return { setProgress, setVisible, destroy }
}
