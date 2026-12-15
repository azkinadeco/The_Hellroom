import * as THREE from 'three';
import { PLAYER, NOISE, hideOf } from './config.js';
import { clamp, damp } from './util/rng.js';
import { bakeMaterial } from './render/bake.js';

const angleWrap = (a) => { while (a > Math.PI) a -= Math.PI * 2; while (a < -Math.PI) a += Math.PI * 2; return a; };

export class Player {
  constructor(camera, scene) {
    this.camera = camera;
    camera.rotation.order = 'YXZ';
    this.pos = new THREE.Vector3();
    this.vel = new THREE.Vector2();
    this.yaw = 0; this.pitch = 0;
    this.eye = PLAYER.eye;
    this.crouched = false;
    this.stamina = PLAYER.staminaMax;
    this.exhausted = false;
    this.breath = PLAYER.breathMax;
    this.battery = 100;
    this.flashlight = false;
    this.nightVision = false;
    this.hidden = null;        // locker reference when hiding
    this.stepDist = 0;
    this.bob = 0;
    this.fear = 0;             // 0..1 drives heartbeat + fx
    this.moving = 0;           // 0..1 movement intensity
    this.alive = true;
    this.lookLock = null;      // forced look target (jumpscare)
    this.inventory = { fuses: 0, keys: 0 };
    this.tps = false;
    this.avatar = null;
    this.mixer = null;
    this.actions = {};
    this.curAnim = null;
    this.bodyYaw = 0;
    this.camDist = 0;

    // flashlight
    this.light = new THREE.SpotLight(0xfff2d8, 0, 22, 0.5, 0.55, 1.6);
    // held low and to the right, so the shadows it throws are visible from the eye
    this.light.position.set(0.32, -0.28, -0.05);
    this.light.target.position.set(0.1, -0.2, -5);
    this.light.shadow.camera.near = 0.25; this.light.shadow.camera.far = 12;
    this.light.shadow.bias = -0.0008; this.light.shadow.normalBias = 0.03;
    camera.add(this.light); camera.add(this.light.target);
    scene.add(camera);
  }

  attachAvatar(assets, scene) {
    if (this.avatar || !assets || !assets.models || !assets.models.player_girl) return;
    const root = assets.models.player_girl;
    const bakeMats = [];
    const seen = new Map();
    root.traverse((o) => {
      if (o.isMesh) {
        o.frustumCulled = false;
        o.castShadow = true;
        o.receiveShadow = true;
        const wrap = (src) => {
          if (!src) return src;
          if (seen.has(src)) return seen.get(src);
          // Convert to Hellroom's native baked-light Lambert shader so the character
          // reacts naturally to ceiling lamps, flicker, blackouts, night vision, and flashlight
          // (zero artificial glow or glowing hair in dark rooms!)
          const clean = {
            uuid: src.uuid,
            name: src.name || 'PlayerMat',
            color: src.color ? src.color.clone() : new THREE.Color(1, 1, 1),
            map: src.map || null,
            transparent: !!src.transparent,
            opacity: src.opacity ?? 1,
            side: src.side ?? THREE.FrontSide,
            alphaTest: src.alphaTest || 0,
            vertexColors: !!src.vertexColors,
            normalMap: null,
          };
          const m = bakeMaterial(clean, 'uniform');
          m.userData.bake.value.set(0.0, 0.0);
          seen.set(src, m);
          bakeMats.push(m);
          return m;
        };
        o.material = Array.isArray(o.material) ? o.material.map(wrap) : wrap(o.material);
      }
    });
    this.avatarBakeMats = bakeMats;
    this.avatarBakeT = 0;
    root.visible = false;
    scene.add(root);
    this.avatar = root;
    this.mixer = new THREE.AnimationMixer(root);
    this.actions = {};
    for (const clip of assets.animations.player_girl || []) {
      this.actions[clip.name] = this.mixer.clipAction(clip);
    }
    this.curAnim = null;
  }

  playAnim(name, speed = 1, fade = 0.18, once = false) {
    const a = this.actions[name];
    if (!a) return;
    if (this.curAnim !== a) {
      a.reset();
      if (once) {
        a.setLoop(THREE.LoopOnce, 1);
        a.clampWhenFinished = true;
      } else {
        a.setLoop(THREE.LoopRepeat, Infinity);
        a.clampWhenFinished = false;
      }
      a.play();
      if (this.curAnim) this.curAnim.crossFadeTo(a, fade, false);
      this.curAnim = a;
    }
    a.timeScale = speed;
  }

  spawn(x, z, yaw) {
    this.pos.set(x, 0, z); this.y = 0;
    this.yaw = yaw; this.pitch = 0; this.bodyYaw = yaw;
    this.vel.set(0, 0);
    this.crouched = false; this.hidden = null; this.alive = true; this.lookLock = null; this.killAnim = 'Knock';
    this.stamina = PLAYER.staminaMax; this.breath = PLAYER.breathMax; this.fear = 0;
    this.eye = PLAYER.eye;
    this.camDist = 0;
    this.avatarBakeT = 0;
    if (this.avatar) {
      this.avatar.position.set(x, 0, z);
      this.avatar.rotation.y = yaw;
    }
  }

  forward() { return new THREE.Vector3(-Math.sin(this.yaw) * Math.cos(this.pitch), Math.sin(this.pitch), -Math.cos(this.yaw) * Math.cos(this.pitch)); }

  update(dt, input, world, game) {
    // ----- look -----
    if (!this.lookLock) {
      const s = 0.0022 * input.sensitivity * (this.lookScale || 1);
      this.yaw -= input.lookDX * s;
      this.pitch -= input.lookDY * s * (input.invertY ? -1 : 1);
      if (this.hidden) { // limited look inside a locker
        const base = this.hidden.viewYaw;
        let d = this.yaw - base;
        while (d > Math.PI) d -= Math.PI * 2; while (d < -Math.PI) d += Math.PI * 2;
        const h = hideOf(this.hidden), yl = h.yaw ?? 0.6;
        this.yaw = base + clamp(d, -yl, yl);
        const pr = h.pitch || [-0.35, 0.3];
        this.pitch = clamp(this.pitch, pr[0], pr[1]);
      }
      this.pitch = clamp(this.pitch, -1.45, 1.45);
    }

    // ----- toggles -----
    if (input.consume('cameraView') && this.alive && !this.hidden) {
      game.settings.cameraView = game.settings.cameraView === 'tps' ? 'fps' : 'tps';
      const sel = document.getElementById('set-cam');
      if (sel) sel.value = game.settings.cameraView;
      if (game.ui && game.ui.onCameraChange) game.ui.onCameraChange(game.settings.cameraView);
      game.audio.click();
      game.hud.toast(game.settings.cameraView === 'tps' ? 'Kamera: Orang Ketiga (TPS)' : 'Kamera: Orang Pertama (FPS)', 1.8);
    }
    this.tps = game.settings.cameraView === 'tps';

    if (input.consume('flashlight') && this.alive) {
      if (this.battery > 0) { this.flashlight = !this.flashlight; game.audio.click(); if (this.flashlight && this.hidden) game.hint('leak', 'Cahaya senter bocor dari celah tempat sembunyi: penghuni yang lewat akan melihatnya. Matikan lagi kalau ada yang mendekat.', 5); }
      else game.hud.toast('Baterai habis');
    }
    if (input.consume('nightvision') && this.alive) {
      if (this.battery > 0) { this.nightVision = !this.nightVision; game.audio.nvToggle(this.nightVision); }
      else game.hud.toast('Baterai habis');
    }
    // hold-to-crouch (keyboard, if chosen in the settings): crouched exactly while the key is down
    if (input.crouchHold && !input.touch && !this.hidden) {
      const held = input.keys.has(input.binds.crouch) || input.keys.has('ControlLeft');
      input.consume('crouch');
      if (held !== this.crouched) { this.crouched = held; }
    } else if (input.consume('crouch') && !this.hidden) {
      this.crouched = !this.crouched;
      const b = document.querySelector('.tbtn[data-action="crouch"]');
      if (b) b.classList.toggle('on', this.crouched);
    }

    // ----- battery -----
    const drain = (this.flashlight ? PLAYER.batteryDrainLight : 0) + (this.nightVision ? PLAYER.batteryDrainNV : 0);
    const prevBatt = this.battery;
    this.battery = Math.max(0, this.battery - drain * dt * (game.def.drainMul || 1));
    if (prevBatt >= 20 && this.battery < 20 && this.battery > 0 && game.voice) {
      game.voice.play('battery_low', { cooldown: 45 });
    }
    if (this.battery <= 0 && (this.flashlight || this.nightVision)) {
      this.flashlight = false; this.nightVision = false;
      game.hud.toast('Baterai kamera habis — cari baterai cadangan');
      if (game.voice) game.voice.play('battery_empty', { cooldown: 30 });
    }
    // dying-battery stutter
    let flash = this.flashlight ? 1 : 0;
    if (this.flashlight && this.battery < 15) flash *= Math.random() < 0.06 ? 0.15 : 0.85 + Math.random() * 0.15;
    this.light.intensity = flash * 11 * (game.def.torchMul || 1);
    // shaking hands: the beam trembles with fear (a slow drift plus a fast tremor)
    { const f = game.calm ? 0 : Math.max(0, (this.fear || 0) - 0.3) / 0.7, t = game.time || 0;
      const sx = (Math.sin(t * 1.7) * 0.6 + Math.sin(t * 13.1) * 0.25 + Math.sin(t * 23.7) * 0.15) * f * 0.35;
      const sy = (Math.cos(t * 1.3) * 0.6 + Math.sin(t * 11.3 + 1) * 0.25 + Math.cos(t * 19.9) * 0.15) * f * 0.25;
      this.light.target.position.set(0.1 + sx, -0.2 + sy, -5); }
    this.light.distance = 22 * (game.def.torchMul || 1);

    // ----- breath (only meaningful while hidden) -----
    const holding = (this.hidden || this.exhausted) && input.holdingBreath() && this.breath > 0;   // also to stifle panting after a run
    this.holdingBreath = holding;
    if (holding) {
      this.breath -= PLAYER.breathDrain * dt * (game.diff.breath ?? 1);   // held breath lasts ~12.8 / 10 / 8.3 / 7.2 s by difficulty
      if (this.breath <= 0) { this.breath = 0; game.audio.gasp(); if (game.voice) game.voice.playRandom(['breath_gasp_1', 'breath_gasp_2'], { cooldown: 4 }); game.emitNoise(this.pos.x, this.pos.z, NOISE.gasp, 'gasp'); game.hud.toast('Kamu terengah-engah!'); }
    } else this.breath = Math.min(PLAYER.breathMax, this.breath + PLAYER.breathRegen * dt);

    if (this.hidden || !this.alive || this.locked) {
      this.vel.set(0, 0);
      this.moving = 0;
      this._updateAvatar(dt, false, game);
      this._applyCamera(dt, world, game);
      return;
    }

    // ----- movement -----
    // keyhole: lean at a closed door and you look through it instead (the body stays put)
    const lw = input.lean ? input.lean() : 0;
    const kd = lw ? game.keyholeDoor() : null;
    if (kd && !this.peekDoor) { this.peekDoor = kd; this.peekBase = this.yaw; game.stats.keyholes = (game.stats.keyholes || 0) + 1; game.audio.click(); }
    if (!kd && this.peekDoor) { this.peekDoor = null; this.yaw = this.peekBase; }
    document.body.classList.toggle('keyhole', !!this.peekDoor);
    if (this.peekDoor) {
      this.yaw = this.peekBase + clamp(angleWrap(this.yaw - this.peekBase), -0.45, 0.45);
      this.pitch = clamp(this.pitch, -0.3, 0.25);
      this.vel.set(0, 0); this.moving = 0; this.lean = 0;
      this._updateAvatar(dt, false, game);
      this._applyCamera(dt, world, game);
      return;
    }
    // a look over the shoulder while you keep running the same way
    this.back = damp(this.back || 0, input.lookingBack && input.lookingBack() && !this.hidden ? 1 : 0, 12, dt);
    const ax = input.axis();
    // lean round a corner: the head moves out, the body stays behind the wall
    const want = input.lean ? input.lean() : 0;
    let room = 0.48;
    if (want) {   // as far as the wall allows
      for (const r of [0.48, 0.34, 0.2]) { const hx = this.pos.x + Math.cos(this.yaw) * r * want, hz = this.pos.z - Math.sin(this.yaw) * r * want, [qx, qz] = world.collide(hx, hz, 0.16); room = r; if (Math.hypot(qx - hx, qz - hz) < 0.02) break; room = 0; }
    }
    this.lean = damp(this.lean || 0, want * room, 9, dt);
    if (Math.abs(this.lean) > 0.05 && !this.leanUsed) { this.leanUsed = true; game.stats.leans = (game.stats.leans || 0) + 1; }
    if (!want) this.leanUsed = false;
    const wantSprint = input.sprint() && !this.crouched && ax.y < 0 && !this.exhausted;
    if (input.sprintPress && (this.exhausted || ax.y >= 0 || this.crouched)) input.kbSprint = false;   // press-to-sprint ends when you stop or tire
    this.wading = !!(this.water && this.water.some((w) => this.pos.x > w.minX && this.pos.x < w.maxX && this.pos.z > w.minZ && this.pos.z < w.maxZ));
    const speed = (this.crouched ? PLAYER.crouch : wantSprint ? PLAYER.sprint * (this.injuredT > 0 ? 0.82 : 1) : PLAYER.walk) * (this.wading ? 0.62 : 1) * (want ? 0.4 : 1);
    const sin = Math.sin(this.yaw), cos = Math.cos(this.yaw);
    const tx = (ax.x * cos + ax.y * sin) * speed;
    const tz = (-ax.x * sin + ax.y * cos) * speed;
    this.vel.x = damp(this.vel.x, tx, PLAYER.accel, dt);
    this.vel.y = damp(this.vel.y, tz, PLAYER.accel, dt);
    const sp = this.vel.length();
    const sprinting = wantSprint && sp > PLAYER.walk * 0.9;
    this.sprinting = sprinting;
    if (sprinting) {
      this.stamina -= PLAYER.staminaDrain * dt * (game.def.staminaMul || 1) * (this.injuredT > 0 ? 1.3 : 1);
      if (this.stamina <= 0) { this.stamina = 0; this.exhausted = true; game.audio.pant(); if (game.voice) game.voice.playRandom(['pant_1', 'pant_2', 'pant_3'], { categoryCooldown: 5 }); }
    } else {
      this.stamina = Math.min(PLAYER.staminaMax, this.stamina + PLAYER.staminaRegen * dt * (sp < 0.2 ? 1.5 : 1));
      if (this.exhausted && this.stamina > 35) this.exhausted = false;
    }
    // out of breath: every few steps of panting can be heard nearby, unless you hold your breath (it costs breath)
    if (this.exhausted && !this.hidden) {
      this.pantT = (this.pantT || 0) - dt;
      if (this.pantT <= 0) {
        this.pantT = 1.1;
        if (this.holdingBreath) game.stats.stifled = (game.stats.stifled || 0) + 1;
        if (!this.holdingBreath) { game.audio.gasp(); if (game.voice) game.voice.playRandom(['pant_1', 'pant_2', 'pant_3'], { categoryCooldown: 4.5 }); game.emitNoise(this.pos.x, this.pos.z, NOISE.pant, 'pant'); game.hint('pant', 'Napasmu terengah setelah berlari, dan penghuni di dekatmu bisa mendengarnya. Tahan napas (' + (input.touch ? 'tombol napas' : input.keyName('breath')) + ') atau jangan berlari sampai habis.', 6); }
      }
    }
    const nx = this.pos.x + this.vel.x * dt, nz = this.pos.z + this.vel.y * dt;
    const [cx, cz] = world.collide(nx, nz, PLAYER.radius);
    // kill velocity into walls so we slide instead of jitter
    this.vel.x = (cx - this.pos.x) / Math.max(dt, 1e-4);
    this.vel.y = (cz - this.pos.z) / Math.max(dt, 1e-4);
    this.pos.x = cx; this.pos.z = cz;
    if (game.verticalStep) game.verticalStep(this);
    this.moving = clamp(sp / PLAYER.walk, 0, 1.6);

    // ----- footsteps / noise -----
    if (sp > 0.3) {
      this.stepDist += sp * dt;
      const stride = this.crouched ? 0.62 : sprinting ? 0.95 : 0.78;
      this.bob += sp * dt / stride * Math.PI;
      if (this.stepDist >= stride) {
        this.stepDist = 0;
        const kind = this.crouched ? 'crouch' : sprinting ? 'sprint' : 'walk';
        if (game.onStep) game.onStep(kind);
        if (this.wading) {
          // wading is loud: every step splashes, crouching only softens it
          game.audio.splash(kind === 'crouch' ? 0.4 : kind === 'sprint' ? 1 : 0.7);
          game.emitNoise(this.pos.x, this.pos.z, NOISE.splash * (kind === 'crouch' ? 0.5 : kind === 'sprint' ? 1.3 : 1), 'step');
        } else {
          // carpet swallows steps, bare tile echoes them
          const surf = game.surfaceAt(this.pos.x, this.pos.z);
          game.audio.footstep(kind, surf);
          game.emitNoise(this.pos.x, this.pos.z, NOISE[kind] * (surf === 'carpet' ? 0.6 : surf === 'tile' ? 1.15 : 1), 'step');
        }
      }
    } else this.bob = damp(this.bob, Math.round(this.bob / Math.PI) * Math.PI, 6, dt);
    this.sprinting = sprinting;
    this._updateAvatar(dt, true, game);
    this._applyCamera(dt, world, game);
  }

  _updateAvatar(dt, allowShow, game = null) {
    if (!this.avatar) return;
    const knocked = !this.alive;
    const killCam = !!(game && game.deathCam);
    const show = killCam || (allowShow && this.tps && !this.hidden && !this.peekDoor && !this.zooming && !this.lookLock) || (knocked && this.tps && !this.lookLock);
    this.avatar.visible = show;
    if (!show) return;
    this.avatar.position.set(this.pos.x, this.y || 0, this.pos.z);
    // Sample native room light field with a soft bounce floor so Laura stays legible
    // in dark corridors without ever glowing unnaturally or turning pitch-black
    if (game && game.field && this.avatarBakeMats && this.avatarBakeMats.length) {
      this.avatarBakeT = (this.avatarBakeT || 0) - dt;
      if (this.avatarBakeT <= 0 || killCam) {
        this.avatarBakeT = 0.08;
        const b = game.field.sample(this.pos.x, (this.y || 0) + 1.35, this.pos.z, null, null, null, null);
        const base = Math.max(killCam ? 0.42 : 0.12, b[0] * 0.95 + 0.08);
        for (const m of this.avatarBakeMats) m.userData.bake.value.set(base, b[1]);
      }
    }
    // Smoothly turn character body toward movement direction (natural turning inertia)
    const sp = this.vel.length();
    if (!knocked) {
      let targetYaw = this.yaw;
      if (sp > 0.30) targetYaw = Math.atan2(-this.vel.x, -this.vel.y);
      let dy = angleWrap(targetYaw - (this.bodyYaw ?? this.yaw));
      this.bodyYaw = (this.bodyYaw ?? this.yaw) + dy * (1 - Math.exp(-10 * dt));
    }
    this.avatar.rotation.y = this.bodyYaw ?? this.yaw;
    // Smooth 60fps animation state machine with natural crossfades
    if (knocked) {
      const ka = (this.killAnim && this.actions[this.killAnim]) ? this.killAnim : 'Knock';
      this.playAnim(ka, 1.0, 0.06, true);
    } else if (this.hidden || this.entering) {
      this.playAnim('Hide', 1.0, 0.22);
    } else if (this.crouched) {
      if (sp > 0.22) this.playAnim('CrouchWalk', clamp(sp / PLAYER.crouch, 0.72, 1.35), 0.22);
      else this.playAnim('Crouch', 1.0, 0.26);
    } else if (this.sprinting && sp > PLAYER.walk * 0.82) {
      this.playAnim('Run', clamp(sp / PLAYER.sprint, 0.85, 1.32), 0.20);
    } else if (sp > 0.22) {
      this.playAnim('Walk', clamp(sp / PLAYER.walk, 0.68, 1.35), 0.22);
    } else {
      this.playAnim('Idle', 1.0, 0.28);
    }
    if (this.mixer) this.mixer.update(dt);
  }

  _applyCamera(dt, world = null, game = null) {
    if (game && game.deathCam) return;
    const targetEye = this.hidden ? (hideOf(this.hidden).eye ?? 1.55) : this.crouched ? PLAYER.eyeCrouch : PLAYER.eye;
    this.eye = damp(this.eye, targetEye, 10, dt);
    const bobAmt = this.hidden ? 0 : Math.min(this.moving, 1.4) * (this.sprinting ? 0.055 : 0.035) * (this.bobScale ?? 1);
    const by = Math.abs(Math.sin(this.bob)) * bobAmt;
    const bx = Math.cos(this.bob) * bobAmt * 0.5;
    const c = this.camera;
    if (this.peekDoor) {   // the eye at the keyhole, on the far side of the leaf
      const d = this.peekDoor, nx = d.kind === 'v' ? Math.sign(d.x - this.pos.x) || 1 : 0, nz = d.kind === 'h' ? Math.sign(d.z - this.pos.z) || 1 : 0;
      c.position.set(d.x + nx * 0.14, (this.y || 0) + 1.02, d.z + nz * 0.14);
      c.rotation.set(this.pitch, this.yaw, 0);
      return;
    }
    const useTps = this.tps && !this.hidden && !this.zooming && this.alive && !this.lookLock && !(game && game.deathT >= 0);
    if (useTps) {
      const lookYaw = this.yaw + (this.back || 0) * Math.PI * 0.92;
      const lookPitch = clamp(this.pitch * (1 - (this.back || 0)), -0.65, 0.72);
      const pivotY = (this.y || 0) + (this.crouched ? 1.02 : 1.46) + by * 0.4;
      const shoulder = 0.28 + (this.lean || 0) * 0.65;
      const rightX = Math.cos(lookYaw) * shoulder, rightZ = -Math.sin(lookYaw) * shoulder;
      const backX = Math.sin(lookYaw) * Math.cos(lookPitch);
      const backY = -Math.sin(lookPitch);
      const backZ = Math.cos(lookYaw) * Math.cos(lookPitch);
      let wantDist = 2.05;
      // Ray-march against walls so TPS camera NEVER clips through walls or doors
      if (world && world.map) {
        const px = this.pos.x, pz = this.pos.z;
        for (let r = 0.35; r <= wantDist; r += 0.15) {
          const tx = px + rightX * Math.min(1, r / 0.8) + backX * r;
          const tz = pz + rightZ * Math.min(1, r / 0.8) + backZ * r;
          const [qx, qz] = world.collide(tx, tz, 0.22);
          if (!world.map.los(px, pz, tx, tz) || Math.hypot(qx - tx, qz - tz) > 0.04) {
            wantDist = Math.max(0.32, r - 0.18);
            break;
          }
        }
      }
      this.camDist = damp(this.camDist || wantDist, wantDist, 16, dt);
      const cx = this.pos.x + rightX * Math.min(1, this.camDist / 0.8) + backX * this.camDist;
      const cy = clamp(pivotY + 0.14 + backY * this.camDist, (this.y || 0) + 0.35, (this.y || 0) + 2.75);
      const cz = this.pos.z + rightZ * Math.min(1, this.camDist / 0.8) + backZ * this.camDist;
      c.position.set(cx, cy, cz);
      c.rotation.set(lookPitch, lookYaw, 0);
      // Place flashlight slightly forward of the camera in TPS so it lights the corridor ahead of the character
      this.light.position.set(0.22, -0.18, -Math.max(0.1, this.camDist * 0.65));
      return;
    }
    this.camDist = 0;
    this.light.position.set(0.32, -0.28, -0.05);
    if (this.hidden) {
      c.position.set(this.hidden.camX, this.eye, this.hidden.camZ);
    } else {
      const ln = this.lean || 0;
      c.position.set(this.pos.x + Math.cos(this.yaw) * (bx + ln), (this.y || 0) + this.eye + by - Math.abs(ln) * 0.12, this.pos.z - Math.sin(this.yaw) * (bx + ln));
    }
    c.rotation.set(this.pitch * (1 - (this.back || 0)), this.yaw + (this.back || 0) * Math.PI * 0.92, Math.cos(this.bob) * bobAmt * 0.25 - (this.hidden ? 0 : (this.lean || 0) * 0.32));
  }
  // where a resident would see you: your head when you lean out, otherwise your body
  headPos() {
    const ln = this.hidden ? 0 : this.lean || 0;
    return { x: this.pos.x + Math.cos(this.yaw) * ln, z: this.pos.z - Math.sin(this.yaw) * ln, leaning: Math.abs(ln) > 0.15 };
  }

  // visibility multiplier used by entity perception (0..~1.6)
  visibility(world) {
    if (this.hidden) return 0;
    let v = world.isLit(this.pos.x, this.pos.z) ? 1.0 : 0.45;
    if (this.flashlight) v += 0.55;
    if (this.crouched) v *= 0.6;
    v *= 0.85 + Math.min(this.moving, 1.5) * 0.15;
    return v;
  }
}
