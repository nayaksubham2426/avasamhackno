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

      const width = this.container.clientWidth || 720;
      const height = this.container.clientHeight || 520;

      this.scene = new THREE.Scene();
      this.scene.background = new THREE.Color(0xcfd4da);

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
              customShirtTex = texLoader.load("assets/img/megan_diffuse_sambhav.jpg?v=14");
              customShirtTex.flipY = false;
              customShirtTex.encoding = THREE.sRGBEncoding;
              if (this.renderer && this.renderer.capabilities) {
                customShirtTex.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
              }
            }
            root.traverse((child) => {
              if (child.isSkinnedMesh || child.type === "SkinnedMesh" || child.isMesh) {
                // Hide original jeans mesh so real 3D draped silk saree completely replaces pants
                if (isMegan && String(child.name || "").toLowerCase().includes("pants")) {
                  child.visible = false;
                  return;
                }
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
                    if (isMegan && m.color) m.color.setHex(0x0d0b0a);
                    m.alphaTest = 0.35;
                    m.transparent = true;
                    m.side = THREE.DoubleSide;
                    m.depthWrite = false;
                  } else if (mName.includes("hair")) {
                    // Sleek natural jet-black Indian hair (no boxy added hair blob!)
                    if (isMegan && m.color) m.color.setHex(0x110e0d);
                    m.roughness = 0.80;
                    m.metalness = 0.02;
                    m.side = THREE.DoubleSide;
                    if (m.transparent) {
                      m.alphaTest = 0.28;
                      m.depthWrite = true;
                    }
                  } else if (!isEye && typeof m.roughness === "number") {
                    // Prevent FBX->GLB plastic sheen or accidental translucency on skin and fabric
                    m.roughnessMap = null;
                    m.metalnessMap = null;
                    m.roughness = 0.80;
                    m.metalness = 0.0;
                    m.transparent = false;
                    m.opacity = 1.0;
                    m.depthWrite = true;
                    m.depthTest = true;
                  }
                  m.needsUpdate = true;
                }
                if (isMegan) {
                  const nm = String(child.name || "").toLowerCase();
                  if (nm.includes("body")) child.renderOrder = 2;
                  else if (nm.includes("shirt")) child.renderOrder = 0;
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
            if (isMegan) {
              this._attachIndianJewelry(this.avatar);
            }

            // Auto-frame upper body & draped saree (head to below-thighs) using skeleton bone positions
            const headBone = this.getBone("mixamorigHeadTop_End") || this.getBone("mixamorigHead");
            const hipsBone = this.getBone("mixamorigHips");
            const finalBox = new THREE.Box3().setFromObject(this.avatar);
            let focusY = (finalBox.max.y - finalBox.min.y) * 0.65;
            let camDist = Math.max(1.65, (finalBox.max.y - finalBox.min.y) * 1.08);

            if (headBone && hipsBone) {
              const hp = new THREE.Vector3();
              const hipP = new THREE.Vector3();
              headBone.getWorldPosition(hp);
              hipsBone.getWorldPosition(hipP);
              const topY = Math.max(hp.y, finalBox.max.y) + 0.08;
              const botY = isMegan ? hipP.y - 0.36 : hipP.y - 0.14;
              focusY = (topY + botY) * 0.5;
              const span = Math.max(0.75, topY - botY);
              const fovRad = (this.camera.fov * Math.PI) / 180;
              camDist = (span * 0.5) / Math.tan(fovRad * 0.5) * 1.24;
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

    _attachIndianJewelry(root) {
      if (!root) return;
      root.updateMatrixWorld(true);

      // Warm antique gold, deep burnished gold, and luminous pearl materials for white & gold Kasavu saree
      const goldMat = new THREE.MeshStandardMaterial({
        color: 0xdca52a,
        emissive: 0x422900,
        emissiveIntensity: 0.16,
        metalness: 0.65,
        roughness: 0.24,
      });
      const deepGoldMat = new THREE.MeshStandardMaterial({
        color: 0xb88116,
        emissive: 0x2b1900,
        emissiveIntensity: 0.12,
        metalness: 0.58,
        roughness: 0.30,
      });
      const pearlMat = new THREE.MeshStandardMaterial({
        color: 0xfff5e0,
        emissive: 0x2c2214,
        emissiveIntensity: 0.08,
        metalness: 0.06,
        roughness: 0.26,
      });

      // Procedural Kasavu ivory-white & woven gold zari silk texture for the 3D pleated saree skirt
      const makeSkirtTexture = () => {
        const c = document.createElement("canvas");
        c.width = 1024;
        c.height = 1024;
        const ctx = c.getContext("2d");

        // Luminous warm ivory-white silk base
        ctx.fillStyle = "#faf3e3";
        ctx.fillRect(0, 0, c.width, c.height);

        // Subtle silk warp/weft vertical & horizontal sheen
        for (let x = 0; x < c.width; x += 4) {
          ctx.fillStyle = x % 8 === 0 ? "rgba(218, 198, 152, 0.13)" : "rgba(255, 252, 244, 0.16)";
          ctx.fillRect(x, 0, 2, c.height);
        }
        for (let y = 0; y < c.height; y += 6) {
          ctx.fillStyle = "rgba(206, 182, 130, 0.07)";
          ctx.fillRect(0, y, c.width, 1);
        }

        // Delicate scattered antique-gold diamond butti motifs on body
        ctx.fillStyle = "rgba(202, 148, 36, 0.55)";
        for (let y = 130; y < 780; y += 68) {
          const shift = ((y / 68) | 0) % 2 ? 34 : 0;
          for (let x = 28 + shift; x < c.width; x += 68) {
            ctx.beginPath();
            ctx.moveTo(x, y - 5);
            ctx.lineTo(x + 4, y);
            ctx.lineTo(x, y + 5);
            ctx.lineTo(x - 4, y);
            ctx.closePath();
            ctx.fill();
          }
        }

        // Waist zari piping border (top of UV, V=1 -> y=0)
        const waistGrad = ctx.createLinearGradient(0, 0, 0, 48);
        waistGrad.addColorStop(0, "#b98018");
        waistGrad.addColorStop(0.5, "#e6b94c");
        waistGrad.addColorStop(1, "#a67010");
        ctx.fillStyle = waistGrad;
        ctx.fillRect(0, 0, c.width, 40);
        ctx.fillStyle = "#faf3e3";
        ctx.fillRect(0, 44, c.width, 5);
        ctx.fillStyle = "#c89222";
        ctx.fillRect(0, 50, c.width, 7);

        // Wide Kasavu golden zari border along bottom hem (bottom of UV -> y=820..1024)
        ctx.fillStyle = "#c69020";
        ctx.fillRect(0, 816, c.width, 8);
        ctx.fillStyle = "#faf3e3";
        ctx.fillRect(0, 824, c.width, 10);

        const hemGrad = ctx.createLinearGradient(0, 834, 0, 1024);
        hemGrad.addColorStop(0, "#b87e16");
        hemGrad.addColorStop(0.18, "#e8be56");
        hemGrad.addColorStop(0.45, "#cc9524");
        hemGrad.addColorStop(0.75, "#ecc35d");
        hemGrad.addColorStop(1, "#9f6b0e");
        ctx.fillStyle = hemGrad;
        ctx.fillRect(0, 834, c.width, 190);

        // Woven temple-border diamond strip inside hem border
        ctx.fillStyle = "#96630c";
        for (let x = 0; x < c.width; x += 24) {
          ctx.beginPath();
          ctx.moveTo(x + 12, 846);
          ctx.lineTo(x + 22, 868);
          ctx.lineTo(x + 12, 890);
          ctx.lineTo(x + 2, 868);
          ctx.closePath();
          ctx.fill();
        }
        ctx.fillStyle = "#fff1c2";
        for (let x = 0; x < c.width; x += 24) {
          ctx.fillRect(x + 9, 865, 6, 6);
        }

        // Fine vertical zari pin-stripes near lower edge
        ctx.fillStyle = "rgba(130, 85, 8, 0.45)";
        ctx.fillRect(0, 916, c.width, 5);
        ctx.fillRect(0, 968, c.width, 6);

        const tex = new THREE.CanvasTexture(c);
        tex.encoding = THREE.sRGBEncoding;
        tex.wrapS = THREE.RepeatWrapping;
        tex.wrapT = THREE.ClampToEdgeWrapping;
        if (this.renderer && this.renderer.capabilities) {
          tex.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
        }
        return tex;
      };

      // Procedural Kasavu ivory-white & double-edge gold zari silk texture for the diagonal pallu sash
      const makePalluTexture = () => {
        const c = document.createElement("canvas");
        c.width = 512;
        c.height = 1024;
        const ctx = c.getContext("2d");

        ctx.fillStyle = "#fbf4e6";
        ctx.fillRect(0, 0, c.width, c.height);

        // Soft vertical pleated silk shading across width
        for (let x = 0; x < c.width; x++) {
          const fold = Math.sin((x / c.width) * Math.PI * 8);
          ctx.fillStyle = fold > 0
            ? `rgba(255, 255, 255, ${fold * 0.14})`
            : `rgba(182, 152, 92, ${-fold * 0.16})`;
          ctx.fillRect(x, 0, 1, c.height);
        }

        // Gold woven Kasavu side borders on BOTH long edges (left & right)
        const drawBorder = (x0, w, flip) => {
          const g = ctx.createLinearGradient(x0, 0, x0 + w, 0);
          g.addColorStop(0, flip ? "#a97110" : "#e6bc54");
          g.addColorStop(0.5, "#f0ca68");
          g.addColorStop(1, flip ? "#e6bc54" : "#a97110");
          ctx.fillStyle = g;
          ctx.fillRect(x0, 0, w, c.height);

          ctx.fillStyle = "#94620d";
          ctx.fillRect(flip ? x0 + w + 5 : x0 - 11, 0, 6, c.height);
          ctx.fillStyle = "#d5a028";
          for (let y = 0; y < c.height; y += 22) {
            ctx.beginPath();
            const bx = x0 + w * 0.5;
            ctx.moveTo(bx, y + 3);
            ctx.lineTo(bx + 10, y + 11);
            ctx.lineTo(bx, y + 19);
            ctx.lineTo(bx - 10, y + 11);
            ctx.closePath();
            ctx.fill();
          }
        };
        drawBorder(0, 66, false);
        drawBorder(c.width - 66, 66, true);

        // Rich decorative zari stripes across the pallu end (bottom drape)
        for (let y = 0; y < c.height; y += 84) {
          ctx.fillStyle = "rgba(212, 158, 38, 0.42)";
          for (let x = 112; x < c.width - 100; x += 68) {
            ctx.beginPath();
            ctx.moveTo(x, y + 10);
            ctx.lineTo(x + 7, y + 18);
            ctx.lineTo(x, y + 26);
            ctx.lineTo(x - 7, y + 18);
            ctx.closePath();
            ctx.fill();
          }
        }
        // Heavy woven gold pallu tail end
        const tailGrad = ctx.createLinearGradient(0, 860, 0, 1024);
        tailGrad.addColorStop(0, "#b87e16");
        tailGrad.addColorStop(0.5, "#ebbf56");
        tailGrad.addColorStop(1, "#9f6b0e");
        ctx.fillStyle = tailGrad;
        ctx.fillRect(0, 860, c.width, 164);

        const tex = new THREE.CanvasTexture(c);
        tex.encoding = THREE.sRGBEncoding;
        if (this.renderer && this.renderer.capabilities) {
          tex.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
        }
        return tex;
      };

      const skirtMat = new THREE.MeshStandardMaterial({
        map: makeSkirtTexture(),
        roughness: 0.56,
        metalness: 0.14,
        side: THREE.DoubleSide,
        polygonOffset: true,
        polygonOffsetFactor: 2,
        polygonOffsetUnits: 2,
      });
      // depthWrite: false lets hands/fingers signing right next to the chest ALWAYS draw solidly in front of the pallu!
      const palluMat = new THREE.MeshStandardMaterial({
        map: makePalluTexture(),
        roughness: 0.52,
        metalness: 0.18,
        side: THREE.DoubleSide,
        depthTest: true,
        depthWrite: false,
      });

      // Collect non-hair/non-pants body & blouse meshes for accurate surface raycasting
      const bodyMeshes = [];
      root.traverse((c) => {
        if (!c.isMesh || !c.visible) return;
        const mName = String((c.material && c.material.name) || "").toLowerCase();
        if (mName.includes("hair") || String(c.name || "").toLowerCase().includes("pants")) return;
        bodyMeshes.push(c);
      });
      const raycaster = new THREE.Raycaster();
      const rayFront = (x, y, zStart = 0.6) => {
        raycaster.set(new THREE.Vector3(x, y, zStart), new THREE.Vector3(0, 0, -1));
        const hits = raycaster.intersectObjects(bodyMeshes, false);
        return hits.length ? hits[0].point.clone() : null;
      };

      // Helper: place an object built in world meters onto a Mixamo bone at exact world pos/orientation
      const attachWorld = (bone, obj, worldPos, worldQuat) => {
        if (!bone || !obj) return;
        bone.updateMatrixWorld(true);
        const bwScale = new THREE.Vector3();
        const bwQuat = new THREE.Quaternion();
        bone.getWorldScale(bwScale);
        bone.getWorldQuaternion(bwQuat);

        const s = (bwScale.x + bwScale.y + bwScale.z) / 3 || 1;
        obj.scale.setScalar(1 / s);
        obj.position.copy(bone.worldToLocal(worldPos.clone()));
        if (worldQuat) {
          obj.quaternion.copy(bwQuat.clone().invert().multiply(worldQuat));
        } else {
          obj.quaternion.copy(bwQuat.clone().invert());
        }
        bone.add(obj);
      };

      // ─── 1. Real 3D Pleated Ivory-White & Gold Kasavu Saree Skirt (attached to Hips) ───
      const hipsBone = this.getBone("mixamorigHips");
      if (hipsBone) {
        // Slice specs derived directly from Megan.glb waist-to-ankle geometry: [y, cz, rx, rz]
        // Tailored flat & plain across the waist/belly region (no flare or bulge!)
        const slices = [
          [1.062,  0.020, 0.128, 0.106], // sleek flat waist tucked cleanly under blouse hem
          [1.015,  0.014, 0.144, 0.114],
          [0.945, -0.006, 0.168, 0.126], // smooth hip transition
          [0.865, -0.022, 0.180, 0.136], // hip drape
          [0.740, -0.020, 0.188, 0.130],
          [0.540, -0.024, 0.202, 0.126], // knee drape
          [0.340, -0.048, 0.218, 0.132],
          [0.140, -0.056, 0.234, 0.142],
          [0.050, -0.058, 0.242, 0.148], // graceful floor-grazing hem
        ];
        const segU = 72;
        const segV = slices.length - 1;
        const positions = [];
        const uvs = [];
        const indices = [];

        for (let iv = 0; iv <= segV; iv++) {
          const [y, cz, rx, rz] = slices[iv];
          const v = iv / segV; // 0 = waist, 1 = bottom hem
          for (let iu = 0; iu <= segU; iu++) {
            const u = iu / segU;
            // theta = 0 faces straight forward (+Z)
            const theta = (u - 0.5) * Math.PI * 2;
            const frontWeight = Math.exp(-Math.pow(theta / 0.52, 2));
            // Keep upper waist/belly completely flat & plain; pleats emerge softly only below the hips
            const belowBelly = Math.max(0.0, (v - 0.22) / 0.78);
            const pleatAmp = (0.016 * belowBelly) * frontWeight;
            const pleatWave = Math.sin(theta * 14.0) * pleatAmp;
            const softRipple = Math.sin(theta * 5.0 + v * 1.4) * (0.005 * belowBelly);

            const rModX = rx + softRipple + pleatWave * 0.45;
            const rModZ = rz + softRipple + pleatWave;
            const x = Math.sin(theta) * rModX;
            const z = cz + Math.cos(theta) * rModZ;
            positions.push(x, y, z);
            uvs.push(u * 2.0, 1.0 - v); // V=1 at waist top, V=0 at hem bottom
          }
        }
        const row = segU + 1;
        for (let iv = 0; iv < segV; iv++) {
          for (let iu = 0; iu < segU; iu++) {
            const a = iv * row + iu;
            const b = a + 1;
            const c = a + row;
            const d = c + 1;
            indices.push(a, c, b, b, c, d);
          }
        }
        const skirtGeo = new THREE.BufferGeometry();
        skirtGeo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
        skirtGeo.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
        skirtGeo.setIndex(indices);
        skirtGeo.computeVertexNormals();
        const skirtMesh = new THREE.Mesh(skirtGeo, skirtMat);

        const sareeLower = new THREE.Group();
        sareeLower.add(skirtMesh);
        attachWorld(hipsBone, sareeLower, new THREE.Vector3(0, 0, 0));
      }

      // ─── 2. Wide Pleated Cream-Ivory & Gold Kasavu Pallu (matching reference photo!) ───
      // Sweeps broadly across the ENTIRE front torso from right hip (-X) over left shoulder (+X),
      // carrying the crisp BLACK SAMBHAV logo upright on the upper-left chest panel
      const chestBone = this.getBone("mixamorigSpine2") || this.getBone("mixamorigNeck");
      if (chestBone) {
        const palluPts = [
          // [cx, cy, cz, halfWidth, normalX, normalY, normalZ]
          [-0.124, 1.078,  0.036, 0.068, -0.52, -0.04,  0.85], // sleek flat waist tuck (no belly flare!)
          [-0.044, 1.132,  0.156, 0.114, -0.18,  0.04,  0.98], // plain smooth sweep across belly/waist
          [ 0.015, 1.242,  0.170, 0.136,  0.06,  0.08,  0.99], // draping across full chest center
          [ 0.066, 1.335,  0.142, 0.118,  0.18,  0.18,  0.96], // flat clean upper-left chest logo panel
          [ 0.106, 1.412,  0.088, 0.084,  0.24,  0.34,  0.91], // gathering smoothly toward left shoulder
          [ 0.118, 1.456,  0.008, 0.062,  0.10,  0.99,  0.06], // resting neatly over left shoulder
          [ 0.088, 1.390, -0.088, 0.058,  0.16,  0.24, -0.95], // draping down upper back
          [ 0.056, 1.210, -0.112, 0.058,  0.06,  0.00, -0.99], // tucked cleanly behind torso
          [ 0.046, 1.020, -0.108, 0.058,  0.04,  0.00, -0.99], // flowing tail past waist
        ];

        const pathCurve = new THREE.CatmullRomCurve3(palluPts.map((p) => new THREE.Vector3(p[0], p[1], p[2])));
        const normCurve = new THREE.CatmullRomCurve3(palluPts.map((p) => new THREE.Vector3(p[4], p[5], p[6])));
        const widthCurve = new THREE.CatmullRomCurve3(palluPts.map((p, i) => new THREE.Vector3(i / (palluPts.length - 1), p[3], 0)));

        const nLen = 56;
        const nWid = 22;
        const pPos = [];
        const pUvs = [];
        const pIdx = [];

        for (let i = 0; i <= nLen; i++) {
          const t = i / nLen;
          const center = pathCurve.getPoint(t);
          const tan = pathCurve.getTangent(t).normalize();
          const nrm = normCurve.getPoint(t).normalize();
          const binorm = new THREE.Vector3().crossVectors(tan, nrm).normalize();
          const hw = widthCurve.getPoint(t).y;

          for (let j = 0; j <= nWid; j++) {
            const s = j / nWid;
            const across = (s - 0.5) * 2.0 * hw;
            const bellyFlat = Math.min(1.0, Math.max(0.0, (t - 0.14) / 0.18));
            const chestFlat = 1.0 - 0.65 * Math.exp(-Math.pow((t - 0.37) / 0.14, 2));
            const pleat = Math.sin(s * Math.PI * 5.0) * 0.0038 * chestFlat * bellyFlat;
            const pt = center.clone()
              .addScaledVector(binorm, across)
              .addScaledVector(nrm, pleat);
            pPos.push(pt.x, pt.y, pt.z);
            pUvs.push(s, 1.0 - t);
          }
        }
        const prow = nWid + 1;
        for (let i = 0; i < nLen; i++) {
          for (let j = 0; j < nWid; j++) {
            const a = i * prow + j;
            const b = a + 1;
            const c = a + prow;
            const d = c + 1;
            pIdx.push(a, c, b, b, c, d);
          }
        }
        const palluGeo = new THREE.BufferGeometry();
        palluGeo.setAttribute("position", new THREE.Float32BufferAttribute(pPos, 3));
        palluGeo.setAttribute("uv", new THREE.Float32BufferAttribute(pUvs, 2));
        palluGeo.setIndex(pIdx);
        palluGeo.computeVertexNormals();
        const palluMesh = new THREE.Mesh(palluGeo, palluMat);
        palluMesh.renderOrder = 1;

        const palluGroup = new THREE.Group();
        palluGroup.add(palluMesh);

        // Crisp upright pure-BLACK SAMBHAV logo curved onto upper-left chest panel of the pallu (matching photo!)
        const logoLoader = new THREE.TextureLoader();
        const blackLogoTex = logoLoader.load("assets/img/sambhav_logo_black.png?v=1");
        blackLogoTex.encoding = THREE.sRGBEncoding;
        if (this.renderer && this.renderer.capabilities) {
          blackLogoTex.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
        }
        const logoW = 0.114;
        const logoH = logoW * (410 / 907); // exact aspect ratio of sambhav_logo_black.png
        const logoGeo = new THREE.PlaneGeometry(logoW, logoH, 8, 4);
        palluMesh.updateMatrixWorld(true);
        const lRay = new THREE.Raycaster();
        const lPos = logoGeo.attributes.position;
        const cxLogo = 0.068;
        const cyLogo = 1.326;
        for (let k = 0; k < lPos.count; k++) {
          const lx = cxLogo + lPos.getX(k);
          const ly = cyLogo + lPos.getY(k);
          lRay.set(new THREE.Vector3(lx, ly, 0.55), new THREE.Vector3(0, 0, -1));
          const hits = lRay.intersectObject(palluMesh, false);
          if (hits.length) {
            lPos.setXYZ(k, hits[0].point.x, hits[0].point.y, hits[0].point.z + 0.0028);
          } else {
            lPos.setXYZ(k, lx, ly, 0.156);
          }
        }
        logoGeo.computeVertexNormals();
        const logoMat = new THREE.MeshBasicMaterial({
          map: blackLogoTex,
          transparent: true,
          depthTest: true,
          depthWrite: false,
          polygonOffset: true,
          polygonOffsetFactor: -2,
          side: THREE.DoubleSide,
        });
        const logoMesh = new THREE.Mesh(logoGeo, logoMat);
        logoMesh.renderOrder = 2;
        palluGroup.add(logoMesh);

        attachWorld(chestBone, palluGroup, new THREE.Vector3(0, 0, 0));
      }

      // ─── 3. Delicate Classic Antique-Gold Jhumka Earrings (Head Bone) ───
      const makeJhumka = () => {
        const g = new THREE.Group();
        const stud = new THREE.Mesh(new THREE.SphereGeometry(0.0048, 16, 12), goldMat);
        stud.scale.set(1, 1, 0.55);
        g.add(stud);

        const link = new THREE.Mesh(new THREE.TorusGeometry(0.0026, 0.0009, 8, 16), goldMat);
        link.position.set(0, -0.0058, 0);
        g.add(link);

        const pts = [
          new THREE.Vector2(0.0014, 0.0),
          new THREE.Vector2(0.0036, -0.002),
          new THREE.Vector2(0.0072, -0.0072),
          new THREE.Vector2(0.0100, -0.0140),
          new THREE.Vector2(0.0110, -0.0170),
          new THREE.Vector2(0.0102, -0.0180),
          new THREE.Vector2(0.0020, -0.0165),
        ];
        const bell = new THREE.Mesh(new THREE.LatheGeometry(pts, 20), goldMat);
        bell.position.set(0, -0.0072, 0);
        g.add(bell);

        const band = new THREE.Mesh(new THREE.TorusGeometry(0.0092, 0.0014, 8, 20), deepGoldMat);
        band.rotation.x = Math.PI / 2;
        band.position.set(0, -0.0196, 0);
        g.add(band);

        const beads = 8;
        for (let i = 0; i < beads; i++) {
          const a = (i / beads) * Math.PI * 2;
          const b = new THREE.Mesh(new THREE.SphereGeometry(0.0018, 8, 8), goldMat);
          b.position.set(Math.cos(a) * 0.0100, -0.0268, Math.sin(a) * 0.0100);
          g.add(b);
        }
        return g;
      };

      const headBone = this.getBone("mixamorigHead");
      if (headBone) {
        // Subtle antique-gold Indian hair clutch (claw clip) nestled neatly at the back of her natural hair
        const clutch = new THREE.Group();
        const clipBar = new THREE.Mesh(new THREE.BoxGeometry(0.056, 0.016, 0.016), goldMat);
        clipBar.rotation.x = 0.25;
        clutch.add(clipBar);
        for (let i = -2; i <= 2; i++) {
          const prong = new THREE.Mesh(new THREE.CylinderGeometry(0.0028, 0.002, 0.022, 8), deepGoldMat);
          prong.position.set(i * 0.011, -0.010, -0.004);
          prong.rotation.x = 0.45;
          clutch.add(prong);
        }
        const pearlAccent = new THREE.Mesh(new THREE.SphereGeometry(0.0048, 10, 10), pearlMat);
        pearlAccent.position.set(0, 0.002, -0.009);
        clutch.add(pearlAccent);
        attachWorld(headBone, clutch, new THREE.Vector3(0, 1.595, -0.105));

        const earY = 1.546;
        const earZ = 0.022;
        const findEarX = (side) => {
          raycaster.set(new THREE.Vector3(side * 0.35, earY + 0.004, earZ), new THREE.Vector3(-side, 0, 0));
          const hits = raycaster.intersectObjects(bodyMeshes, false);
          if (hits.length && Math.abs(hits[0].point.x) > 0.055 && Math.abs(hits[0].point.x) < 0.095) {
            return hits[0].point.x + side * 0.003;
          }
          return side * 0.072;
        };
        attachWorld(headBone, makeJhumka(), new THREE.Vector3(findEarX(1), earY, earZ));
        attachWorld(headBone, makeJhumka(), new THREE.Vector3(findEarX(-1), earY, earZ));
      }

      // ─── 4. Very Minimal Delicate Gold Chain Necklace + Tiny Pearl Droplet (Spine2) ───
      if (chestBone) {
        const minGoldMat = new THREE.MeshStandardMaterial({
          color: 0xdca52a,
          emissive: 0x3b2400,
          emissiveIntensity: 0.14,
          metalness: 0.62,
          roughness: 0.25,
          depthWrite: false,
          depthTest: true,
        });
        const minPearlMat = new THREE.MeshStandardMaterial({
          color: 0xfff5e0,
          emissive: 0x261d10,
          emissiveIntensity: 0.08,
          metalness: 0.06,
          roughness: 0.26,
          depthWrite: false,
          depthTest: true,
        });
        const chainGrp = new THREE.Group();
        const arcSpecs = [
          [-0.064, 1.464, 0.006],
          [-0.048, 1.448, 0.016],
          [-0.026, 1.434, 0.022],
          [ 0.000, 1.428, 0.024],
          [ 0.026, 1.434, 0.022],
          [ 0.048, 1.448, 0.016],
          [ 0.064, 1.464, 0.006],
        ];
        const cPts = arcSpecs.map(([x, y, zPad]) => {
          const hit = rayFront(x, y);
          if (hit) return new THREE.Vector3(hit.x, hit.y, hit.z + zPad);
          const t = Math.abs(x) / 0.064;
          return new THREE.Vector3(x, y, 0.068 - t * t * 0.036);
        });
        const f0 = cPts[0];
        const f1 = cPts[cPts.length - 1];
        cPts.unshift(new THREE.Vector3(f0.x + 0.003, f0.y + 0.010, f0.z - 0.034));
        cPts.push(new THREE.Vector3(f1.x - 0.003, f1.y + 0.010, f1.z - 0.034));

        const chainCurve = new THREE.CatmullRomCurve3(cPts);
        const chainMesh = new THREE.Mesh(new THREE.TubeGeometry(chainCurve, 36, 0.0019, 8, false), minGoldMat);
        chainMesh.renderOrder = 2;
        chainGrp.add(chainMesh);

        // One single delicate tiny gold bezel + pearl drop right at the collarbone dip
        const midPt = chainCurve.getPoint(0.5);
        const dropRing = new THREE.Mesh(new THREE.SphereGeometry(0.0042, 12, 10), minGoldMat);
        dropRing.position.set(midPt.x, midPt.y - 0.0055, midPt.z + 0.0015);
        dropRing.renderOrder = 2;
        chainGrp.add(dropRing);
        const tinyPearl = new THREE.Mesh(new THREE.SphereGeometry(0.0034, 12, 10), minPearlMat);
        tinyPearl.position.set(midPt.x, midPt.y - 0.0112, midPt.z + 0.0018);
        tinyPearl.renderOrder = 2;
        chainGrp.add(tinyPearl);

        attachWorld(chestBone, chainGrp, new THREE.Vector3(0, 0, 0));
      }

      // ─── 5. Single Sleek Antique-Gold Bangle per Wrist (matches reference photo!) ───
      const addBangles = (foreArmName, handName) => {
        const foreArm = this.getBone(foreArmName);
        const hand = this.getBone(handName);
        if (!foreArm || !hand) return;

        const fp = new THREE.Vector3();
        const hp = new THREE.Vector3();
        foreArm.getWorldPosition(fp);
        hand.getWorldPosition(hp);
        const dir = hp.clone().sub(fp).normalize();

        const wristPos = hp.clone().addScaledVector(dir, -0.036);
        const bangleGroup = new THREE.Group();
        const ring = new THREE.Mesh(new THREE.TorusGeometry(0.0282, 0.0029, 12, 36), goldMat);
        bangleGroup.add(ring);

        const qAlign = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 0, 1), dir);
        attachWorld(foreArm, bangleGroup, wristPos, qAlign);
      };

      addBangles("mixamorigLeftForeArm", "mixamorigLeftHand");
      addBangles("mixamorigRightForeArm", "mixamorigRightHand");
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

      // Standard raised chest-height signing-ready pose (original SignKit arm frame):
      // Many alphabets (A-Z) and signs (e.g. PERSON, YOU) assume the active hand is already raised
      // in front of the chest. Inject the standard arm-raise ONLY for sides the sign uses when
      // step[0] omits those arm axes, so hands ALWAYS lift UP above the pocket before signing!
      if (clonedSteps.length > 0) {
        const s0 = clonedSteps[0];
        const usesRight = clonedSteps.some(
          (st) => st.some((c) => Array.isArray(c) && String(c[0] || "").startsWith("mixamorigRight"))
        );
        const usesLeft = clonedSteps.some(
          (st) => st.some((c) => Array.isArray(c) && String(c[0] || "").startsWith("mixamorigLeft"))
        );
        const hasCmd = (bone, axis) =>
          s0.some((c) => Array.isArray(c) && c[0] === bone && c[1] === "rotation" && c[2] === axis);

        if (usesRight) {
          if (!hasCmd("mixamorigRightArm", "z")) s0.push(["mixamorigRightArm", "rotation", "z", 1.0472, "-"]);
          if (!hasCmd("mixamorigRightForeArm", "y")) s0.push(["mixamorigRightForeArm", "rotation", "y", 2.0944, "+"]);
        }
        if (usesLeft) {
          if (!hasCmd("mixamorigLeftArm", "z")) s0.push(["mixamorigLeftArm", "rotation", "z", -1.0472, "+"]);
          if (!hasCmd("mixamorigLeftForeArm", "y")) s0.push(["mixamorigLeftForeArm", "rotation", "y", -2.0944, "-"]);
        }
      }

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
            last.push(["mixamorigNeck", "rotation", ax, ax === "x" ? 0.06 : 0, "-"]);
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

    _stripTrailingReturn() {
      while (this.animations.length > 0 && this.animations[this.animations.length - 1]._isReturnStep) {
        this.animations.pop();
      }
    }

    _appendReturnToPocket() {
      this._stripTrailingReturn();
      const targetMap = new Map();
      // Zero out fingers, wrists, head, neck, and arms first
      this.boneState.forEach((st) => {
        const n = st.bone.name.replace(/:/g, "").replace(/^mixamorig\d*/i, "mixamorig");
        if (
          n === "mixamorigNeck" ||
          n === "mixamorigHead" ||
          n.startsWith("mixamorigLeftArm") ||
          n.startsWith("mixamorigLeftForeArm") ||
          n.startsWith("mixamorigLeftHand") ||
          n.startsWith("mixamorigRightArm") ||
          n.startsWith("mixamorigRightForeArm") ||
          n.startsWith("mixamorigRightHand")
        ) {
          targetMap.set(`${n}:x`, [n, "rotation", "x", 0, "-"]);
          targetMap.set(`${n}:y`, [n, "rotation", "y", 0, "-"]);
          targetMap.set(`${n}:z`, [n, "rotation", "z", 0, "-"]);
        }
      });
      // Apply the active natural standing-at-pockets DEFAULT_POSE targets on top
      const def =
        (this.dictionary && this.dictionary.defaultPose) ||
        (global.SAMBHAV_AVATAR_SEED && global.SAMBHAV_AVATAR_SEED.defaultPose) ||
        [];
      for (const step of def) {
        if (!Array.isArray(step)) continue;
        for (const cmd of step) {
          if (Array.isArray(cmd) && cmd.length >= 4 && cmd[1] === "rotation") {
            targetMap.set(`${cmd[0]}:${cmd[2]}`, [...cmd]);
          }
        }
      }
      const retStep = Array.from(targetMap.values());
      if (retStep.length > 0) {
        retStep._isReturnStep = true;
        retStep._speedMult = 1.15;
        retStep._pauseMult = 0;
        retStep._holdMs = 0;
        this.animations.push(retStep);
        this.pending = true;
      }
    }

    _enqueueNLPSequence(res) {
      this._stripTrailingReturn();
      for (const item of res.sequence) {
        if (item.type === "PHRASE" && this.dictionary.phrases && this.dictionary.phrases[item.term]) {
          this.enqueueKeyframes(this.dictionary.phrases[item.term], item.term + " ", item.expression);
        } else if (item.type === "WORD" && this.dictionary.words && this.dictionary.words[item.term]) {
          this.enqueueKeyframes(this.dictionary.words[item.term], item.term + " ", item.expression);
        } else if (item.type === "FINGERSPELL" && Array.isArray(item.letters)) {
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
      // Return smoothly back to pocket rest pose once the entire word/continuous sequence finishes
      this._appendReturnToPocket();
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
      // Always start cleanly from pocket rest pose, sign, and smoothly return to pockets!
      this.resetPose();
      this.processedText = "";
      this.enqueueKeyframes(frames, key + " ", expr);
      this._appendReturnToPocket();
      this._setStatus(`Signing: ${key}`);
      return true;
    }

    /**
     * Streams a newly spoken phrase/clause onto the active animation queue WITHOUT resetting
     * mid-animation so continuous live speech flows seamlessly (and returns to pockets when idle).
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

      // Always start cleanly from pocket rest pose so rapid clicks never mix poses!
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
