/**
 * Sambhav Avatar Unified Mixamo Avatar Engine (Three.js r136)
 * -----------------------------------------------------
 * - Works with ANY Mixamo-rigged GLB avatar (human or robot)
 * - Auto-normalizes scale/height & centers camera on upper body/hands
 * - Resolves mixamorig / mixamorig: / numbered prefix bone names automatically
 * - Loads dictionary (ALPHABET, WORD, PHRASE) from PHP/MySQL API (api/dictionary.php)
 *   with automatic fallback to window.SAMBHAV_AVATAR_SEED
 * - Supports longest-match multi-word phrase lookup before fingerspelling A-Z
 * - Safe against punctuation, digits, missing bones, and stale text state
 */
(function (global) {
  "use strict";

  const DEFAULT_AVATARS = [
    {
      slug: "megan",
      display_name: "Megan",
      model_path: "assets/models/avatars/Megan.glb",
      preview_image: "assets/img/avatar_megan.png",
      gender_style: "Human Female",
      is_human: 1,
      is_active: 1,
    },
  ];

  async function fetchAvatars() {
    try {
      const res = await fetch("api/avatars.php", { cache: "no-store" });
      if (!res.ok) throw new Error("API unavailable");
      const data = await res.json();
      if (data && data.success && Array.isArray(data.avatars) && data.avatars.length) {
        return data.avatars;
      }
    } catch (e) {
      // Offline / static preview fallback
    }
    return DEFAULT_AVATARS;
  }

  async function fetchDictionary() {
    const dict = {
      defaultPose: (global.SAMBHAV_AVATAR_SEED && global.SAMBHAV_AVATAR_SEED.defaultPose) || [],
      alphabets: {},
      words: {},
      phrases: {},
      items: [],
      source: "fallback",
    };

    if (global.SAMBHAV_AVATAR_SEED) {
      Object.assign(dict.alphabets, global.SAMBHAV_AVATAR_SEED.alphabets || {});
      Object.assign(dict.words, global.SAMBHAV_AVATAR_SEED.words || {});
      Object.assign(dict.phrases, global.SAMBHAV_AVATAR_SEED.phrases || {});
    }

    try {
      const res = await fetch("api/dictionary.php", { cache: "no-store" });
      if (!res.ok) throw new Error("API unavailable");
      const data = await res.json();
      if (data && data.success && Array.isArray(data.items) && data.items.length) {
        dict.alphabets = {};
        dict.words = {};
        dict.phrases = {};
        dict.items = data.items;
        dict.source = "mysql";

        for (const item of data.items) {
          const term = String(item.term || "").trim().toUpperCase();
          let frames = item.keyframes;
          if (typeof frames === "string") {
            try {
              frames = JSON.parse(frames);
            } catch (_) {
              frames = [];
            }
          }
          if (!Array.isArray(frames)) continue;

          if (term === "DEFAULT_POSE") {
            dict.defaultPose = frames;
          } else if (item.category === "ALPHABET") {
            dict.alphabets[term] = frames;
          } else if (item.category === "PHRASE") {
            dict.phrases[term] = frames;
          } else {
            dict.words[term] = frames;
          }
        }
      }
    } catch (e) {
      // Keep fallback seed dictionary
    }

    return dict;
  }

  class SambhavAvatar {
    constructor(containerEl, options = {}) {
      this.container =
        typeof containerEl === "string"
          ? document.querySelector(containerEl)
          : containerEl;
      if (!this.container) throw new Error("Avatar container element not found");

      this.speed = options.speed ?? 0.1;
      this.pause = options.pause ?? 650;
      this.onText = options.onText || null;
      this.onStatus = options.onStatus || null;
      this.onCaption = options.onCaption || null;
      this.dictionary = options.dictionary || null;

      this.animations = [];
      this.pending = false;
      this.flag = false;
      this.pauseTimer = null;
      this.rafId = null;
      this.boneMap = new Map();
      this.boneState = new Map(); // virtual Sambhav Avatar Euler (x,y,z) + rest quaternions per bone
      this.activeStep = null;
      this.lastFrameTime = performance.now();
      this.processedText = "";
      this.avatar = null;
      this.currentModelPath = null;
      this.statusEl = null;
      this.captionEl = null;
      this.loadToken = 0;

      this._initScene();
      this._startRenderLoop();
    }

    _initScene() {
      this.container.innerHTML = "";

      this.statusEl = document.createElement("div");
      this.statusEl.className = "avatar-overlay-status";
      this.statusEl.textContent = "Initializing 3D viewer…";
      this.container.appendChild(this.statusEl);

      this.captionEl = document.createElement("div");
      this.captionEl.className = "avatar-overlay-caption";
      this.container.appendChild(this.captionEl);

      const width = this.container.clientWidth || 720;
      const height = this.container.clientHeight || 520;

      this.scene = new THREE.Scene();
      this.scene.background = new THREE.Color(0xdce4ef);

      // Soft studio lighting tuned for realistic human skin & clothes
      const hemiLight = new THREE.HemisphereLight(0xffffff, 0x8fa1b8, 1.05);
      hemiLight.position.set(0, 4, 0);
      this.scene.add(hemiLight);

      const keyLight = new THREE.DirectionalLight(0xffffff, 1.0);
      keyLight.position.set(2.2, 3.8, 3.5);
      this.scene.add(keyLight);

      const fillLight = new THREE.DirectionalLight(0xdfe9ff, 0.55);
      fillLight.position.set(-2.5, 2.0, 2.0);
      this.scene.add(fillLight);

      const rimLight = new THREE.DirectionalLight(0xffffff, 0.35);
      rimLight.position.set(0, 3.0, -3.0);
      this.scene.add(rimLight);

      // Subtle floor circle for spatial grounding
      const floorGeo = new THREE.CircleGeometry(1.15, 48);
      const floorMat = new THREE.MeshStandardMaterial({
        color: 0xc8d3e2,
        roughness: 0.9,
        metalness: 0.0,
      });
      const floor = new THREE.Mesh(floorGeo, floorMat);
      floor.rotation.x = -Math.PI / 2;
      floor.position.y = 0;
      this.scene.add(floor);

      this.camera = new THREE.PerspectiveCamera(32, width / height, 0.05, 100);
      this.camera.position.set(0, 1.38, 1.65);

      this.renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
      this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      this.renderer.setSize(width, height);
      this.renderer.outputEncoding = THREE.sRGBEncoding;
      this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
      this.renderer.toneMappingExposure = 1.05;
      this.container.appendChild(this.renderer.domElement);

      if (THREE.OrbitControls) {
        this.controls = new THREE.OrbitControls(this.camera, this.renderer.domElement);
        this.controls.target.set(0, 1.28, 0);
        this.controls.enableDamping = true;
        this.controls.dampingFactor = 0.08;
        this.controls.minDistance = 0.55;
        this.controls.maxDistance = 4.2;
        this.controls.maxPolarAngle = Math.PI * 0.52;
        this.controls.update();
      }

      this._resizeHandler = () => this.resize();
      window.addEventListener("resize", this._resizeHandler);
    }

    resize() {
      const width = this.container.clientWidth || 720;
      const height = this.container.clientHeight || 520;
      this.camera.aspect = width / height;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(width, height);
    }

    _setStatus(msg) {
      if (this.statusEl) this.statusEl.textContent = msg;
      if (this.onStatus) this.onStatus(msg);
    }

    _setCaption(msg) {
      if (this.captionEl) {
        if (msg) {
          this.captionEl.textContent = msg;
          this.captionEl.style.display = "block";
        } else {
          this.captionEl.style.display = "none";
        }
      }
      if (this.onCaption) this.onCaption(msg);
    }

    _indexBones(root) {
      this.boneMap.clear();
      this.boneState.clear();
      root.updateMatrixWorld(true);
      const rootWorldQ = new THREE.Quaternion();
      root.getWorldQuaternion(rootWorldQ);
      const rootWorldQInv = rootWorldQ.clone().invert();

      root.traverse((obj) => {
        if (obj.name) {
          this.boneMap.set(obj.name, obj);
          const stripped = obj.name.replace(/:/g, "");
          this.boneMap.set(stripped, obj);
          const normalized = stripped.replace(/^mixamorig\d*/i, "mixamorig");
          if (!this.boneMap.has(normalized)) {
            this.boneMap.set(normalized, obj);
          }

          if (obj.isBone || stripped.startsWith("mixamorig")) {
            const worldQ = new THREE.Quaternion();
            obj.getWorldQuaternion(worldQ);
            // Express bone rest orientation in avatar-root frame (Y-up, +Z forward)
            const modelRestQ = rootWorldQInv.clone().multiply(worldQ);
            const state = {
              bone: obj,
              restLocalQ: obj.quaternion.clone(),
              modelRestQ: modelRestQ,
              modelRestQInv: modelRestQ.clone().invert(),
              euler: { x: 0, y: 0, z: 0 },
            };
            this.boneState.set(obj.uuid, state);
          }
        }
      });
    }

    getBone(name) {
      if (!this.avatar) return null;
      return (
        this.boneMap.get(name) ||
        this.boneMap.get(name.replace(/:/g, "")) ||
        this.boneMap.get(name.replace(/^mixamorig\d*/i, "mixamorig")) ||
        this.avatar.getObjectByName(name) ||
        null
      );
    }

    _getBoneState(name) {
      const bone = this.getBone(name);
      if (!bone) return null;
      return this.boneState.get(bone.uuid) || null;
    }

    _applyBoneEuler(state) {
      if (!state || !state.bone) return;
      const e = state.euler;
      const qAnim = new THREE.Quaternion().setFromEuler(
        new THREE.Euler(e.x, e.y, e.z, "XYZ")
      );
      // Conjugate animation delta from Y-Bot/model space into target bone's local rest frame:
      //   localQ = restLocalQ * (modelRestQ^-1 * qAnim * modelRestQ)
      const qLocalDelta = state.modelRestQInv
        .clone()
        .multiply(qAnim)
        .multiply(state.modelRestQ);
      state.bone.quaternion.copy(state.restLocalQ).multiply(qLocalDelta);
    }

    async loadAvatar(modelPath, label) {
      const token = ++this.loadToken;
      this.stop();
      this.currentModelPath = modelPath;
      this._setStatus(`Loading ${label || "avatar"}…`);

      return new Promise((resolve, reject) => {
        const loader = new THREE.GLTFLoader();
        loader.load(
          modelPath,
          (gltf) => {
            if (token !== this.loadToken) return;

            if (this.avatar) {
              this.scene.remove(this.avatar);
              this.avatar = null;
            }

            const root = gltf.scene;
            const isMegan = String(modelPath || "").toLowerCase().includes("megan.glb");
            let customShirtTex = null;
            if (isMegan) {
              const texLoader = new THREE.TextureLoader();
              customShirtTex = texLoader.load("assets/img/megan_diffuse_sambhav.jpg?v=3");
              customShirtTex.flipY = false;
              customShirtTex.encoding = THREE.sRGBEncoding;
              if (this.renderer && this.renderer.capabilities) {
                customShirtTex.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
              }
            }
            root.traverse((child) => {
              if (child.isSkinnedMesh || child.type === "SkinnedMesh" || child.isMesh) {
                child.frustumCulled = false;
                const mats = Array.isArray(child.material) ? child.material : [child.material];
                for (const m of mats) {
                  if (!m) continue;
                  const mName = (m.name || "").toLowerCase();
                  if (customShirtTex && mName.includes("ch22_body")) {
                    m.map = customShirtTex;
                    m.needsUpdate = true;
                  }
                  if (m.map) {
                    m.map.encoding = THREE.sRGBEncoding;
                  }
                  const isEye = mName.includes("eye") && !mName.includes("eyelash") && !mName.includes("brow");
                  const isLash = mName.includes("eyelash") || mName.includes("lash") || mName.includes("brow");
                  if (isLash) {
                    m.alphaTest = 0.45;
                    m.transparent = true;
                    m.side = THREE.DoubleSide;
                    m.depthWrite = false;
                  } else if (mName.includes("hair")) {
                    m.roughness = 0.78;
                    m.metalness = 0.0;
                    m.side = THREE.DoubleSide;
                    if (m.transparent) {
                      m.alphaTest = 0.4;
                      m.depthWrite = true;
                    }
                  } else if (!isEye && typeof m.roughness === "number") {
                    // Prevent FBX->GLB plastic sheen or accidental translucency on skin and fabric
                    m.roughnessMap = null;
                    m.metalnessMap = null;
                    m.roughness = 0.84;
                    m.metalness = 0.0;
                    m.transparent = false;
                    m.opacity = 1.0;
                    m.depthWrite = true;
                  }
                  m.needsUpdate = true;
                }
              }
            });

            // Auto-normalize height to ~1.72 meters & place feet at y = 0
            root.updateMatrixWorld(true);
            const rawBox = new THREE.Box3().setFromObject(root);
            const rawSize = new THREE.Vector3();
            rawBox.getSize(rawSize);

            if (rawSize.y > 0.01 && isFinite(rawSize.y)) {
              const targetHeight = 1.72;
              const scale = targetHeight / rawSize.y;
              root.scale.setScalar(scale);
              root.updateMatrixWorld(true);
            }

            const box = new THREE.Box3().setFromObject(root);
            const center = new THREE.Vector3();
            box.getCenter(center);
            root.position.x -= center.x;
            root.position.z -= center.z;
            root.position.y -= box.min.y;
            root.updateMatrixWorld(true);

            this.avatar = root;
            this.scene.add(this.avatar);
            this._indexBones(this.avatar);

            // Auto-frame upper body (head to hips) using actual skeleton bone positions
            const headBone = this.getBone("mixamorigHeadTop_End") || this.getBone("mixamorigHead");
            const hipsBone = this.getBone("mixamorigHips");
            const finalBox = new THREE.Box3().setFromObject(this.avatar);
            let focusY = (finalBox.max.y - finalBox.min.y) * 0.72;
            let camDist = Math.max(1.55, (finalBox.max.y - finalBox.min.y) * 1.0);

            if (headBone && hipsBone) {
              const hp = new THREE.Vector3();
              const hipP = new THREE.Vector3();
              headBone.getWorldPosition(hp);
              hipsBone.getWorldPosition(hipP);
              const topY = Math.max(hp.y, finalBox.max.y) + 0.08;
              const botY = hipP.y - 0.14;
              focusY = (topY + botY) * 0.5;
              const span = Math.max(0.75, topY - botY);
              const fovRad = (this.camera.fov * Math.PI) / 180;
              camDist = (span * 0.5) / Math.tan(fovRad * 0.5) * 1.28;
            }

            if (this.controls) {
              this.controls.target.set(0, focusY, 0);
              this.camera.position.set(0, focusY + 0.04, camDist);
              this.controls.update();
            }

            // Apply resting pose immediately (snap) so user sees natural arms down right away
            if (this.dictionary && this.dictionary.defaultPose) {
              this.snapToPose(this.dictionary.defaultPose);
            } else if (global.SAMBHAV_AVATAR_SEED && global.SAMBHAV_AVATAR_SEED.defaultPose) {
              this.snapToPose(global.SAMBHAV_AVATAR_SEED.defaultPose);
            }

            this._setStatus(`Ready · ${label || "Avatar loaded"}`);
            resolve(this.avatar);
          },
          (xhr) => {
            if (token !== this.loadToken) return;
            if (xhr.total) {
              const pct = Math.min(100, Math.round((xhr.loaded / xhr.total) * 100));
              this._setStatus(`Loading ${label || "avatar"}… ${pct}%`);
            }
          },
          (err) => {
            if (token !== this.loadToken) return;
            console.error("GLTF load error:", err);
            this._setStatus(`Failed to load ${label || modelPath}`);
            reject(err);
          }
        );
      });
    }

    stop() {
      this.animations = [];
      this.activeStep = null;
      this.pending = false;
      this.flag = false;
      if (this.pauseTimer) {
        clearTimeout(this.pauseTimer);
        this.pauseTimer = null;
      }
      this._setCaption("");
    }

    snapToPose(steps) {
      if (!this.avatar || !Array.isArray(steps)) return;
      for (const step of steps) {
        if (!Array.isArray(step)) continue;
        for (const cmd of step) {
          if (!Array.isArray(cmd) || cmd.length < 4) continue;
          const [boneName, action, axis, limit] = cmd;
          if (action === "rotation") {
            const st = this._getBoneState(boneName);
            if (st && (axis === "x" || axis === "y" || axis === "z")) {
              st.euler[axis] = Number(limit);
              this._applyBoneEuler(st);
            }
          } else {
            const bone = this.getBone(boneName);
            if (bone && bone[action] && typeof bone[action][axis] === "number") {
              bone[action][axis] = Number(limit);
            }
          }
        }
      }
    }

    resetPose() {
      this.stop();
      if (!this.avatar) return;
      this.boneState.forEach((st) => {
        st.euler.x = 0;
        st.euler.y = 0;
        st.euler.z = 0;
        st.bone.quaternion.copy(st.restLocalQ);
      });
      const def =
        (this.dictionary && this.dictionary.defaultPose) ||
        (global.SAMBHAV_AVATAR_SEED && global.SAMBHAV_AVATAR_SEED.defaultPose) ||
        [];
      this.snapToPose(def);
      this._setStatus("Ready · Default pose");
    }

    enqueueKeyframes(steps, caption = "", expression = "NEUTRAL", timing = null) {
      if (!Array.isArray(steps) || !steps.length) return;
      const exprKey = expression || "NEUTRAL";
      const speedMult = (timing && timing.speedMult) || 1;
      const pauseMult = (timing && timing.pauseMult !== undefined) ? timing.pauseMult : 1;
      const holdMs = (timing && timing.holdMs) || 0;
      if (caption) {
        this.animations.push(["add-text", caption, exprKey]);
      }

      // Check if this sign already animates Neck/Head (keep SORRY/NAMASTE/YES/NO/BAD/THANK YOU/WELCOME untouched!)
      const touchesHeadOrNeck = steps.some(
        (st) => Array.isArray(st) && st.some((c) => Array.isArray(c) && (c[0] === "mixamorigNeck" || c[0] === "mixamorigHead"))
      );
      const exprMeta =
        global.SambhavAvatarNLP &&
        global.SambhavAvatarNLP.EXPRESSION_META &&
        global.SambhavAvatarNLP.EXPRESSION_META[exprKey];
      const addExprBones = !touchesHeadOrNeck && exprMeta && (exprMeta.neck || exprMeta.head);

      const clonedSteps = steps
        .filter((s) => Array.isArray(s))
        .map((step) => step.map((cmd) => (Array.isArray(cmd) ? [...cmd] : cmd)));

      if (addExprBones && clonedSteps.length > 0) {
        const inject = (targetStep, neckVals, headVals) => {
          if (neckVals) {
            for (const [ax, v] of Object.entries(neckVals)) {
              targetStep.push(["mixamorigNeck", "rotation", ax, v, "+"]);
            }
          }
          if (headVals) {
            for (const [ax, v] of Object.entries(headVals)) {
              targetStep.push(["mixamorigHead", "rotation", ax, v, "+"]);
            }
          }
        };
        inject(clonedSteps[0], exprMeta.neck, exprMeta.head);
        const last = clonedSteps[clonedSteps.length - 1];
        if (exprMeta.neck) {
          for (const ax of Object.keys(exprMeta.neck)) {
            last.push(["mixamorigNeck", "rotation", ax, ax === "x" ? Math.PI / 12 : 0, "-"]);
          }
        }
        if (exprMeta.head) {
          for (const ax of Object.keys(exprMeta.head)) {
            last.push(["mixamorigHead", "rotation", ax, 0, "-"]);
          }
        }
      }

      clonedSteps.forEach((step, idx) => {
        step._speedMult = speedMult;
        step._pauseMult = pauseMult;
        // Hold crisply on the letter pose step (first pose, before returning to rest)
        step._holdMs = idx === 0 ? holdMs : 0;
        this.animations.push(step);
      });
      if (!this.pending) {
        this.pending = true;
      }
    }

    _enqueueNLPSequence(res) {
      for (const item of res.sequence) {
        if (item.type === "PHRASE" && this.dictionary.phrases && this.dictionary.phrases[item.term]) {
          this.enqueueKeyframes(this.dictionary.phrases[item.term], item.term + " ", item.expression);
        } else if (item.type === "WORD" && this.dictionary.words && this.dictionary.words[item.term]) {
          this.enqueueKeyframes(this.dictionary.words[item.term], item.term + " ", item.expression);
        } else if (item.type === "FINGERSPELL" && Array.isArray(item.letters)) {
          // Intelligent human-readable ISL fingerspelling cadence:
          // brisk enough for continuous sentences, never blurry, with clear per-letter hold
          // and a micro-bounce pause on repeated double letters (e.g. PP in APPLE).
          const n = item.letters.length;
          const speedMult = n <= 3 ? 1.45 : (n <= 6 ? 1.70 : (n <= 9 ? 1.95 : 2.15));
          const pauseMult = n <= 3 ? 0.55 : (n <= 6 ? 0.42 : (n <= 9 ? 0.34 : 0.28));
          const holdMs = n <= 3 ? 160 : (n <= 6 ? 130 : (n <= 9 ? 115 : 100));
          item.letters.forEach((ch, idx) => {
            if (this.dictionary.alphabets && this.dictionary.alphabets[ch]) {
              const suffix = idx === n - 1 ? " " : "";
              const isRepeat = idx > 0 && item.letters[idx - 1] === ch;
              const extraHold = isRepeat ? 70 : 0;
              this.enqueueKeyframes(
                this.dictionary.alphabets[ch],
                ch + suffix,
                item.expression,
                { speedMult, pauseMult, holdMs: holdMs + extraHold }
              );
            }
          });
        }
      }
    }

    playSingle(term, category = "WORD") {
      if (!this.dictionary) return false;
      const key = String(term || "").trim().toUpperCase();
      let frames = null;
      if (category === "ALPHABET") frames = this.dictionary.alphabets[key];
      else if (category === "PHRASE") frames = this.dictionary.phrases[key];
      else frames = this.dictionary.words[key] || this.dictionary.phrases[key] || this.dictionary.alphabets[key];

      if (!frames) return false;
      const expr =
        (global.SambhavAvatarNLP &&
          global.SambhavAvatarNLP.SIGN_EXPRESSIONS &&
          global.SambhavAvatarNLP.SIGN_EXPRESSIONS[key]) ||
        "NEUTRAL";
      // Always start cleanly from defaultPose so rapid clicks never mix poses!
      this.resetPose();
      this.processedText = "";
      this.enqueueKeyframes(frames, key + " ", expr);
      this._setStatus(`Signing: ${key}`);
      return true;
    }

    /**
     * Streams a newly spoken phrase/clause onto the active animation queue WITHOUT resetting
     * mid-animation so continuous live speech flows seamlessly.
     */
    enqueueTextLive(rawText) {
      if (!this.dictionary || !global.SambhavAvatarNLP) return null;
      const res = global.SambhavAvatarNLP.process(rawText, this.dictionary);
      if (res.empty || !res.sequence.length) return res;
      this._enqueueNLPSequence(res);
      this._setStatus(`Live ISL: ${res.gloss || "—"}`);
      return res;
    }

    /**
     * Converts a sentence into a sequence of ISL signs using SambhavAvatarNLP
     * (multilingual EN/HI/OR + fuzzy matching + strict ISL grammar + adaptive fingerspelling),
     * falling back safely to direct lookup if SambhavAvatarNLP is not loaded.
     */
    signText(rawText) {
      if (!this.dictionary) return { matched: [], fingerspelled: [], unsupported: [], ambiguousWarnings: [], gloss: "" };

      // Always start cleanly from defaultPose so rapid clicks never mix poses!
      this.resetPose();
      this.processedText = "";
      if (this.onText) this.onText("");

      if (global.SambhavAvatarNLP && typeof global.SambhavAvatarNLP.process === "function") {
        const res = global.SambhavAvatarNLP.process(rawText, this.dictionary);
        if (res.empty) {
          this._setStatus("Enter text to animate");
          return res;
        }
        this._enqueueNLPSequence(res);
        const warnNote = res.ambiguousWarnings.length ? " · Clarification needed" : "";
        this._setStatus(
          `ISL: ${res.gloss || "—"} (${res.matched.length} sign, ${res.fingerspelled.length} spelled${res.unsupported.length ? ", " + res.unsupported.length + " unsupported" : ""})${warnNote}`
        );
        return res;
      }

      // Direct fallback if nlp-isl.js is absent
      const cleaned = String(rawText || "")
        .toUpperCase()
        .replace(/['’]/g, "")
        .replace(/[^A-Z0-9\s]/g, " ")
        .replace(/\s+/g, " ")
        .trim();
      if (!cleaned) {
        this._setStatus("Enter text to animate");
        return { matched: [], fingerspelled: [], unsupported: [], ambiguousWarnings: [], gloss: "" };
      }

      const tokens = cleaned.split(" ");
      const phraseKeys = Object.keys(this.dictionary.phrases || {}).sort(
        (a, b) => b.split(" ").length - a.split(" ").length
      );
      const matched = [];
      const fingerspelled = [];

      let i = 0;
      while (i < tokens.length) {
        let phraseFound = false;
        for (const pKey of phraseKeys) {
          const pTokens = pKey.split(" ");
          if (i + pTokens.length <= tokens.length) {
            const slice = tokens.slice(i, i + pTokens.length).join(" ");
            if (slice === pKey) {
              this.enqueueKeyframes(this.dictionary.phrases[pKey], pKey + " ");
              matched.push(pKey);
              i += pTokens.length;
              phraseFound = true;
              break;
            }
          }
        }
        if (phraseFound) continue;

        const word = tokens[i];
        if (this.dictionary.words && this.dictionary.words[word]) {
          this.enqueueKeyframes(this.dictionary.words[word], word + " ");
          matched.push(word);
        } else {
          fingerspelled.push(word);
          const letters = word.split("");
          letters.forEach((ch, idx) => {
            if (this.dictionary.alphabets && this.dictionary.alphabets[ch]) {
              const suffix = idx === letters.length - 1 ? " " : "";
              this.enqueueKeyframes(this.dictionary.alphabets[ch], ch + suffix);
            }
          });
        }
        i++;
      }

      this._setStatus(`Signing (${matched.length} word/phrase, ${fingerspelled.length} fingerspelled)`);
      return { matched, fingerspelled, unsupported: [], ambiguousWarnings: [], gloss: matched.join(" ") };
    }

    _tickAnimations(dtSec = 0.016) {
      if (!this.avatar || (this.animations.length === 0 && !this.activeStep)) {
        if (this.pending) {
          this.pending = false;
          this._setCaption("");
          this._setStatus("Ready");
        }
        return;
      }

      if (this.flag) return;

      // Advance current synchronized smoothstep gesture step
      if (this.activeStep) {
        const s = this.activeStep;
        s.elapsed += dtSec;
        const u = Math.min(1, s.elapsed / s.duration);
        const eased = u * u * (3 - 2 * u); // smoothstep

        for (const tr of s.tracks) {
          const val = tr.start + (tr.target - tr.start) * eased;
          if (tr.kind === "euler") {
            tr.state.euler[tr.axis] = val;
            tr.dirty = true;
          } else {
            tr.bone[tr.action][tr.axis] = val;
          }
        }
        // Apply each touched bone once per frame
        const applied = new Set();
        for (const tr of s.tracks) {
          if (tr.kind === "euler" && !applied.has(tr.state)) {
            this._applyBoneEuler(tr.state);
            applied.add(tr.state);
          }
        }

        if (u >= 1) {
          this.activeStep = null;
          const pMult = s.pauseMult !== undefined ? s.pauseMult : 1;
          if (s.holdMs && s.holdMs > 0) {
            this.flag = true;
            if (this.pauseTimer) clearTimeout(this.pauseTimer);
            this.pauseTimer = setTimeout(() => { this.flag = false; }, s.holdMs);
          } else if (this.animations.length > 0 && this.animations[0][0] !== "add-text") {
            const delay = Math.max(0, Number(this.pause) || 0) * 0.45 * pMult;
            if (delay > 0) {
              this.flag = true;
              if (this.pauseTimer) clearTimeout(this.pauseTimer);
              this.pauseTimer = setTimeout(() => { this.flag = false; }, delay);
            }
          } else if (this.animations.length > 0) {
            const delay = Math.max(0, Number(this.pause) || 0) * pMult;
            if (delay > 0) {
              this.flag = true;
              if (this.pauseTimer) clearTimeout(this.pauseTimer);
              this.pauseTimer = setTimeout(() => { this.flag = false; }, delay);
            }
          }
        }
        return;
      }

      const head = this.animations.shift();
      if (!Array.isArray(head) || head.length === 0) return;

      if (head[0] === "add-text") {
        const piece = head[1] || "";
        this.processedText += piece;
        if (this.onText) this.onText(this.processedText);
        this._setCaption(piece.trim());
        return;
      }

      // Build synchronized tracks for this keyframe step
      const tracks = [];
      let maxDelta = 0.01;
      for (const cmd of head) {
        if (!Array.isArray(cmd) || cmd.length < 4) continue;
        const [boneName, action, axis, limitRaw] = cmd;
        const target = Number(limitRaw);
        if (action === "rotation" && (axis === "x" || axis === "y" || axis === "z")) {
          const st = this._getBoneState(boneName);
          if (!st) continue;
          const start = st.euler[axis];
          const delta = Math.abs(target - start);
          if (delta < 0.001) continue;
          maxDelta = Math.max(maxDelta, delta);
          tracks.push({ kind: "euler", state: st, axis, start, target });
        } else {
          const bone = this.getBone(boneName);
          if (!bone || !bone[action] || typeof bone[action][axis] !== "number") continue;
          const start = bone[action][axis];
          const delta = Math.abs(target - start);
          if (delta < 0.001) continue;
          maxDelta = Math.max(maxDelta, delta);
          tracks.push({ kind: "raw", bone, action, axis, start, target });
        }
      }

      if (tracks.length === 0) return;

      const sMult = head._speedMult || 1;
      const pMult = head._pauseMult !== undefined ? head._pauseMult : 1;
      const holdMs = head._holdMs || 0;
      const radPerSec = Math.max(0.8, (Number(this.speed) || 0.09) * 34 * sMult);
      const minDur = sMult > 1 ? Math.max(0.105, 0.22 / sMult) : 0.22;
      const duration = Math.max(minDur, Math.min(1.15 / Math.sqrt(sMult), maxDelta / radPerSec));
      this.activeStep = { tracks, elapsed: 0, duration, pauseMult: pMult, holdMs };
    }

    _startRenderLoop() {
      this.lastFrameTime = performance.now();
      const loop = (now) => {
        this.rafId = requestAnimationFrame(loop);
        const dt = Math.min(0.05, Math.max(0.001, ((now || performance.now()) - this.lastFrameTime) / 1000));
        this.lastFrameTime = now || performance.now();
        this._tickAnimations(dt);
        if (this.controls) this.controls.update();
        if (this.renderer && this.scene && this.camera) {
          this.renderer.render(this.scene, this.camera);
        }
      };
      loop();
    }

    dispose() {
      this.stop();
      if (this.rafId) cancelAnimationFrame(this.rafId);
      if (this._resizeHandler) window.removeEventListener("resize", this._resizeHandler);
      if (this.renderer) this.renderer.dispose();
    }
  }

  global.SambhavAvatarEngine = {
    DEFAULT_AVATARS,
    fetchAvatars,
    fetchDictionary,
    SambhavAvatar,
  };
})(window);
