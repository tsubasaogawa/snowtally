// 雪が見えるよう淡い寒色を使い、動きを減らす設定や強制カラー時は読み込み自体を省く
const canvas = document.getElementById('snow');
if (canvas && !matchMedia('(prefers-reduced-motion: reduce)').matches && !matchMedia('(forced-colors: active)').matches) {
  (async () => {
    try {
      const THREE = await import('https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js');
      const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: false, powerPreference: 'low-power' });
      renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
      renderer.setSize(innerWidth, innerHeight, false);

      const FOV = 60, CAM_Z = 220;
      const tanHalfFov = Math.tan(THREE.MathUtils.degToRad(FOV / 2));
      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(FOV, innerWidth / innerHeight, 1, 1000);
      camera.position.z = CAM_Z;

      const makePowderTexture = () => {
        const c = document.createElement('canvas');
        c.width = c.height = 64;
        const ctx = c.getContext('2d');
        const g = ctx.createRadialGradient(32, 32, 1, 32, 32, 30);
        g.addColorStop(0, 'rgba(255,255,255,1)');
        g.addColorStop(0.45, 'rgba(255,255,255,0.75)');
        g.addColorStop(1, 'rgba(255,255,255,0)');
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, 64, 64);
        return new THREE.CanvasTexture(c);
      };

      const makeCrystalTexture = () => {
        const size = 128, mid = size / 2;
        const c = document.createElement('canvas');
        c.width = c.height = size;
        const ctx = c.getContext('2d');
        const halo = ctx.createRadialGradient(mid, mid, 2, mid, mid, size * 0.42);
        halo.addColorStop(0, 'rgba(255,255,255,0.6)');
        halo.addColorStop(0.55, 'rgba(255,255,255,0.12)');
        halo.addColorStop(1, 'rgba(255,255,255,0)');
        ctx.fillStyle = halo;
        ctx.fillRect(0, 0, size, size);
        ctx.translate(mid, mid);
        ctx.strokeStyle = 'rgba(255,255,255,0.95)';
        ctx.lineCap = 'round';
        // 回転しても四隅で切れないよう外径を 0.40 以内に収める
        const r = size * 0.4;
        for (let i = 0; i < 6; i++) {
          ctx.save();
          ctx.rotate((i * Math.PI) / 3);
          ctx.lineWidth = 4;
          ctx.beginPath();
          ctx.moveTo(0, 0);
          ctx.lineTo(0, -r);
          ctx.stroke();
          ctx.lineWidth = 2.8;
          for (const [y, l] of [[0.42, 0.16], [0.7, 0.2]]) {
            ctx.beginPath();
            ctx.moveTo(0, -r * y);
            ctx.lineTo(-r * l, -r * (y + l * 0.65));
            ctx.moveTo(0, -r * y);
            ctx.lineTo(r * l, -r * (y + l * 0.65));
            ctx.stroke();
          }
          ctx.restore();
        }
        return new THREE.CanvasTexture(c);
      };

      const buildLayer = (cfg) => {
        const { count, color, texture, sizeMin, sizeMax, vyMin, vyMax, vxMin, vxMax, alphaMin, alphaMax, zMin, zMax, swayAmp, swayFreq, spinMax } = cfg;
        const pos = new Float32Array(count * 3);
        const size = new Float32Array(count);
        const alpha = new Float32Array(count);
        const angle = new Float32Array(count);
        const spin = new Float32Array(count);
        const phase = new Float32Array(count);
        const vx = new Float32Array(count);
        const vy = new Float32Array(count);
        const rand = (a, b) => a + Math.random() * (b - a);

        for (let i = 0; i < count; i++) {
          const z = rand(zMin, zMax);
          const halfH = tanHalfFov * (CAM_Z - z);
          const halfW = halfH * camera.aspect;
          pos[i * 3] = rand(-halfW, halfW);
          pos[i * 3 + 1] = rand(-halfH, halfH);
          pos[i * 3 + 2] = z;
          size[i] = rand(sizeMin, sizeMax);
          alpha[i] = rand(alphaMin, alphaMax);
          angle[i] = rand(0, Math.PI * 2);
          spin[i] = rand(-spinMax, spinMax);
          phase[i] = rand(0, Math.PI * 2);
          vx[i] = rand(vxMin, vxMax);
          vy[i] = rand(vyMin, vyMax);
        }

        const geo = new THREE.BufferGeometry();
        geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
        geo.setAttribute('aSize', new THREE.BufferAttribute(size, 1));
        geo.setAttribute('aAlpha', new THREE.BufferAttribute(alpha, 1));
        geo.setAttribute('aAngle', new THREE.BufferAttribute(angle, 1));
        geo.setAttribute('aPhase', new THREE.BufferAttribute(phase, 1));

        const mat = new THREE.ShaderMaterial({
          transparent: true,
          depthTest: false,
          depthWrite: false,
          uniforms: {
            uMap: { value: texture },
            uColor: { value: new THREE.Color(color) },
            uTime: { value: 0 },
            uPixelRatio: { value: renderer.getPixelRatio() },
            uTwinkle: { value: spinMax > 0 ? 0.08 : 0.2 },
          },
          vertexShader: `
            attribute float aSize;
            attribute float aAlpha;
            attribute float aAngle;
            attribute float aPhase;
            uniform float uTime;
            uniform float uPixelRatio;
            uniform float uTwinkle;
            varying float vAlpha;
            varying float vAngle;
            void main() {
              vec4 mv = modelViewMatrix * vec4(position, 1.0);
              gl_PointSize = clamp(aSize * (220.0 / -mv.z), 1.5, 48.0) * uPixelRatio;
              vAlpha = aAlpha * (1.0 - uTwinkle + uTwinkle * sin(uTime * 1.8 + aPhase));
              vAngle = aAngle;
              gl_Position = projectionMatrix * mv;
            }
          `,
          fragmentShader: `
            uniform sampler2D uMap;
            uniform vec3 uColor;
            varying float vAlpha;
            varying float vAngle;
            void main() {
              vec2 p = gl_PointCoord - 0.5;
              float c = cos(vAngle), s = sin(vAngle);
              vec2 uv = vec2(c * p.x - s * p.y, s * p.x + c * p.y) + 0.5;
              if (uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0) discard;
              vec4 tex = texture2D(uMap, uv);
              if (tex.a < 0.01) discard;
              gl_FragColor = vec4(uColor, tex.a * vAlpha);
            }
          `,
        });

        scene.add(new THREE.Points(geo, mat));
        return { geo, mat, pos, angle, spin, phase, vx, vy, count, swayAmp, swayFreq, spins: spinMax > 0 };
      };

      const powderTex = makePowderTexture();
      const crystalTex = makeCrystalTexture();
      const layers = [
        // 札幌らしいサラサラの粉雪（遠景〜中景）
        buildLayer({
          count: 340, color: 0x93acd6, texture: powderTex,
          sizeMin: 2.2, sizeMax: 5.5, vyMin: 14, vyMax: 30, vxMin: 10, vxMax: 24,
          alphaMin: 0.3, alphaMax: 0.62, zMin: -140, zMax: 90,
          swayAmp: 8, swayFreq: 0.7, spinMax: 0,
        }),
        // 季節風でふわりと舞う六花の結晶・ぼたん雪（近景）
        buildLayer({
          count: 38, color: 0x7d98c7, texture: crystalTex,
          sizeMin: 11, sizeMax: 18, vyMin: 10, vyMax: 20, vxMin: 8, vxMax: 18,
          alphaMin: 0.24, alphaMax: 0.44, zMin: 10, zMax: 140,
          swayAmp: 18, swayFreq: 0.48, spinMax: 0.55,
        }),
      ];

      addEventListener('resize', () => {
        renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
        renderer.setSize(innerWidth, innerHeight, false);
        camera.aspect = innerWidth / innerHeight;
        camera.updateProjectionMatrix();
        for (const l of layers) l.mat.uniforms.uPixelRatio.value = renderer.getPixelRatio();
      });

      let raf = 0, last = performance.now(), elapsed = 0, burstBoost = 0;
      addEventListener('snowtally:burst', ev => {
        const power = ev.detail && typeof ev.detail.intensity === 'number' ? ev.detail.intensity : 1;
        burstBoost = Math.max(burstBoost, power);
      });
      const tick = (now) => {
        raf = requestAnimationFrame(tick);
        const dt = Math.min(0.05, (now - last) / 1000);
        last = now;
        elapsed += dt;
        burstBoost = Math.max(0, burstBoost - dt * 1.15);
        // 北西の季節風の息づき（強弱のうねり）と着地時の突風
        const gust = 1 + 0.5 * Math.sin(elapsed * 0.23) + 0.25 * Math.sin(elapsed * 0.57) + burstBoost * 3.4;
        const speedMult = 1 + burstBoost * 1.5;
        for (const l of layers) {
          l.mat.uniforms.uTime.value = elapsed;
          const { pos, angle, spin, phase, vx, vy, count, swayAmp, swayFreq } = l;
          for (let i = 0; i < count; i++) {
            const p = i * 3;
            const halfH = tanHalfFov * (CAM_Z - pos[p + 2]) + 16;
            const halfW = halfH * camera.aspect;
            pos[p] += (vx[i] * gust + Math.sin(elapsed * swayFreq + phase[i]) * swayAmp) * dt;
            pos[p + 1] -= vy[i] * speedMult * dt;
            if (spin[i]) angle[i] += spin[i] * (1 + burstBoost * 2.2) * dt;
            if (pos[p + 1] < -halfH) {
              pos[p + 1] = halfH;
              pos[p] = (Math.random() * 2 - 1) * halfW;
            }
            if (pos[p] > halfW) pos[p] = -halfW;
            else if (pos[p] < -halfW) pos[p] = halfW;
          }
          l.geo.attributes.position.needsUpdate = true;
          if (l.spins) l.geo.attributes.aAngle.needsUpdate = true;
        }
        renderer.render(scene, camera);
      };

      document.addEventListener('visibilitychange', () => {
        if (document.hidden) { cancelAnimationFrame(raf); raf = 0; }
        else if (!raf) { last = performance.now(); raf = requestAnimationFrame(tick); }
      });
      raf = requestAnimationFrame(tick);
    } catch {
      canvas.hidden = true;
    }
  })();
}
