# Sambhav Avatar (ISL 3D Avatar Module)

Indian Sign Language (ISL) 3D avatar built for **XAMPP (Apache + PHP + MySQL)** with local **Three.js (r136)**, a **Mixamo human avatar (Megan)**, a **multilingual English / Hindi / Odia NLP layer**, and **echo-free live audio signing**.

Built as the avatar module for **Sambhav** so it can run standalone or drop directly into another frontend.

---

## Project Location & Live URL

- **XAMPP folder:** `C:\xampp\htdocs\sambhav-avatar\`
- **Live URL:** `http://localhost/sambhav-avatar/` *(opens `index.html` directly via `.htaccess`)*
- **Pose Studio:** `http://localhost/sambhav-avatar/studio.html`
- **Dictionary Manager:** `http://localhost/sambhav-avatar/dictionary.php`

---

## Folder Structure

```text
sambhav-avatar/
├── .htaccess                  # Serves index.html directly on Apache
├── .gitignore
├── index.html                 # Direct avatar view (Megan + Mic + Tab Audio + Words + A–Z)
├── studio.html                # Visual pose editor for testing/tweaking bone angles
├── index.php                  # Optional full PHP landing page (kept for reference)
├── convert.php                # PHP speech/text-to-ISL page
├── learn.php                  # PHP sign learning grid
├── dictionary.php             # MySQL CRUD page for dictionary entries
├── avatars.php                # Avatar gallery/inspector
├── videos.php / video.php / create-video.php / feedback.php
├── api/
│   ├── dictionary.php         # GET/POST/PUT/DELETE sign dictionary JSON
│   ├── nlp.php                # GET/POST NLP-to-ISL gloss converter
│   ├── transcribe.php         # POST audio chunk -> local Whisper daemon
│   ├── avatars.php            # List/update avatars
│   ├── videos.php             # Video CRUD API
│   └── feedback.php           # Feedback API
├── assets/
│   ├── css/app.css
│   ├── img/
│   │   ├── megan_diffuse_sambhav.jpg   # Megan shirt texture with Sambhav logo
│   │   └── ...
│   ├── js/
│   │   ├── vendor/            # Local Three.js r136, GLTFLoader, OrbitControls (no npm)
│   │   ├── animations-fallback.js      # Embedded A–Z + word + phrase keyframes
│   │   ├── lexicon-data.js             # Generated EN/HI/OR synonym & local lexicon
│   │   ├── nlp-isl.js                  # Client-side ISL grammar, stemmer, transliterator
│   │   ├── audio-arbiter.js            # Echo-free tab audio capture, pause/resume, music gate
│   │   └── avatar-engine.js            # Three.js loader, pose player, fast fingerspelling
│   └── models/avatars/
│       └── Megan.glb          # 3D rigged human avatar (~60 MB)
├── config/
│   └── db.php                 # MySQL connection (defaults to XAMPP root / empty password)
├── database/
│   ├── sambhav_avatar.sql     # Schema + base A–Z and starter words
│   ├── custom_signs.sql       # Custom trained words & phrases SQL seed
│   ├── custom_signs.json      # Custom trained signs JSON source
│   ├── seed_dictionary.json   # Base A–Z + default pose JSON
│   ├── multilingual_lexicon.json       # Single source of truth for EN/HI/OR mappings
│   ├── solved_poses.json      # Hand/arm pose targets
│   └── nlp_test_dataset.json  # 30 base NLP test cases
├── includes/
│   ├── header.php
│   └── footer.php
└── python/
    ├── requirements.txt       # faster-whisper, av, numpy
    ├── whisper_server.py      # Persistent local Whisper daemon (127.0.0.1:8765, tiny int8)
    ├── transcribe_audio.py    # CLI fallback if daemon is stopped
    ├── isl_text_processor.py  # Python mirror of nlp-isl.js (used by api/nlp.php)
    ├── apply_solved_signs.py  # Rebuilds SQL/JSON/JS from solved_poses.json
    ├── parse_sambhav_avatar.py# Legacy keyframe extractor helper
    ├── author_dict_avatar.py  # Pose authoring utility
    ├── video_to_sign.py       # Optional MediaPipe video landmark helper
    └── models/                # Local MediaPipe .task models for video_to_sign.py
```

---

## Quick Setup in XAMPP

1. Place this folder at `C:\xampp\htdocs\sambhav-avatar\`.
2. Start **Apache** and **MySQL** from XAMPP Control Panel.
3. Open **phpMyAdmin** (`http://localhost/phpmyadmin/`):
   - Import `database/sambhav_avatar.sql` *(creates database `sambhav_avatar`)*
   - Import `database/custom_signs.sql` *(loads all custom words and phrases — 60 rows total)*
   - If your MySQL credentials differ from XAMPP defaults (`root` / empty password), edit `config/db.php` or set env vars `SAMBHAV_AVATAR_DB_HOST`, `SAMBHAV_AVATAR_DB_NAME`, `SAMBHAV_AVATAR_DB_USER`, `SAMBHAV_AVATAR_DB_PASS`.
4. Open **`http://localhost/sambhav-avatar/`** in Chrome or Edge.
5. *(Optional, for live YouTube / tab-audio signing)* Install Python dependencies and start the local Whisper daemon:
   ```powershell
   pip install -r python/requirements.txt
   python python/whisper_server.py
   ```
   The daemon keeps Whisper `tiny` (`int8`, 4 CPU threads) warm in RAM at `http://127.0.0.1:8765`, so chunks transcribe in ~1 second without overloading an 8 GB laptop.

---

## Trained Sign Dictionary (60 Signs)

- **Alphabets (26):** `A` – `Z` (used for manual clicks and automatic fast fingerspelling of unknown names/numbers)
- **Phrases (7):** `ARE YOU FINE`, `DONT UNDERSTAND`, `GOOD AFTERNOON`, `GOOD MORNING`, `I AM GOING TO SCHOOL`, `THANK YOU`, `WHAT IS YOUR NAME`
- **Words (26):** `BAD`, `BYE`, `CORRECT`, `DONT`, `FOOD`, `GO`, `GOOD`, `HELLO`, `HOME`, `HOSPITAL`, `HOW`, `I`, `ME`, `NAMASTE`, `NO`, `PERSON`, `SORRY`, `TIME`, `UNDERSTAND`, `WAIT`, `WANT`, `WELCOME`, `WHAT`, `WRONG`, `YES`, `YOU` *(plus `DEFAULT_POSE` in DB)*

### Everyday Language & Grammar Notes
- Supports **English, Hindi (Devanagari + Roman/Hinglish), and Odia (Odia script + Roman)** with a rule-based morphological stemmer (`MORPH_RULES`) covering past, present, future, continuous, gender, and polite endings (`jaunga`, `jaungi`, `jayega`, `gaya`, `jibi`, `khaunga`, `bujhibi`, `samjhe`, `samaj`, `bujhila`, etc.).
- Conceptual mappings avoid unnecessary fingerspelling for related signs:
  - `school`, `college`, `university`, `coaching`, `vidyalaya`, `institute`, `class`, `exam` -> **`I AM GOING TO SCHOOL`**
  - `eat`, `eating`, `hungry`, `khana`, `khaya`, `bhuk`, `bhoka`, `bhata` -> **`FOOD`**
  - `doctor`, `daktar`, `medicine`, `dawai`, `fever`, `bukhar`, `clinic` -> **`HOSPITAL`**
  - `bhai`, `didi`, `dost`, `friend`, `mother`, `father`, `teacher`, `student` -> **`PERSON`**
- Unmapped proper nouns / new words (e.g. `Shubham`, `Nayak`, `water`, `123`) automatically transliterate (Devanagari/Odia -> Latin) and fingerspell at adaptive sentence speed.

---

## Integrating Into Another Frontend / Main Project

You can drop this avatar into an existing web app without replacing your own navbar, theme, mic button, or A–Z buttons.

### 1. Copy the folder & include scripts
Keep `assets/`, `api/`, `config/`, and `database/` together (or point fetch URLs to `/sambhav-avatar/api/...`). Load these scripts before your page JS:

```html
<script src="/sambhav-avatar/assets/js/vendor/three.min.js"></script>
<script src="/sambhav-avatar/assets/js/vendor/GLTFLoader.js"></script>
<script src="/sambhav-avatar/assets/js/vendor/OrbitControls.js"></script>
<script src="/sambhav-avatar/assets/js/animations-fallback.js"></script>
<script src="/sambhav-avatar/assets/js/lexicon-data.js"></script>
<script src="/sambhav-avatar/assets/js/nlp-isl.js"></script>
<script src="/sambhav-avatar/assets/js/audio-arbiter.js"></script>
<script src="/sambhav-avatar/assets/js/avatar-engine.js"></script>
```

### 2. Mount the avatar canvas inside any container

```html
<div id="avatarCanvas" style="width:100%; height:520px;"></div>

<script>
  async function initAvatar() {
    const dict = await SambhavAvatarEngine.fetchDictionary(); // reads api/dictionary.php (falls back to SAMBHAV_AVATAR_SEED)
    const engine = new SambhavAvatarEngine.SambhavAvatar("#avatarCanvas", {
      speed: 0.09,
      pause: 650,
      dictionary: dict
    });
    await engine.loadAvatar("/sambhav-avatar/assets/models/avatars/Megan.glb", "Megan");
    return engine;
  }
</script>
```

### 3. Connect your existing buttons (Mic, Text, A–Z, Words)

```js
// Any existing A–Z button
azBtn.addEventListener("click", () => engine.playSingle("A", "ALPHABET"));

// Any existing Word or Phrase button
wordBtn.addEventListener("click", () => engine.playSingle("NAMASTE", "WORD"));
phraseBtn.addEventListener("click", () => engine.playSingle("ARE YOU FINE", "PHRASE"));

// Any existing Text input / Submit button
sendBtn.addEventListener("click", () => {
  const result = engine.signText(myInput.value);
  console.log("ISL gloss:", result.gloss);
});

// Any existing Mic button (call from Web Speech onresult or your STT callback)
mySpeechRecognition.onresult = (event) => {
  const transcript = event.results[event.results.length - 1][0].transcript;
  engine.enqueueTextLive(transcript);
};

// Reset avatar back to neutral resting pose
resetBtn.addEventListener("click", () => engine.resetPose());
```

### 4. Optional: Connect tab / YouTube audio with Pause & Resume
`SambhavAvatarAudioArbiter` analyzes tab audio without routing it back to speakers (no echo), filters music, and lets you pause/resume so the user can interrupt on the mic:

```js
const arbiter = new SambhavAvatarAudioArbiter({
  onState: (state) => console.log(state.mode, state.message),
  onInternalChunk: async (blob) => {
    const fd = new FormData();
    fd.append("audio", blob, "chunk.webm");
    fd.append("lang", "auto");
    const res = await fetch("/sambhav-avatar/api/transcribe.php", { method: "POST", body: fd });
    const data = await res.json();
    if (data.success && data.text) engine.enqueueTextLive(data.text);
  }
});

// Button handlers
shareBtn.onclick  = () => arbiter.startInternalAudio();
pauseBtn.onclick  = () => arbiter.pauseInternalAudio();
resumeBtn.onclick = () => arbiter.resumeInternalAudio();
stopBtn.onclick   = () => arbiter.stopInternalAudio();
```

### 5. Backend REST Endpoints

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/sambhav-avatar/api/dictionary.php` | `GET` / `POST` / `PUT` / `DELETE` | Fetch or manage all 60 signs from MySQL |
| `/sambhav-avatar/api/nlp.php?text=...` | `GET` / `POST` | Convert English/Hindi/Odia text into ISL gloss JSON |
| `/sambhav-avatar/api/transcribe.php` | `POST` (`audio`, `lang`) | Transcribe audio chunk via local Whisper daemon |
| `/sambhav-avatar/api/avatars.php` | `GET` | List registered avatars |

---

## Customizing Vocabulary or Shirt Logo

- **Add local words / synonyms:** Edit `database/multilingual_lexicon.json`, update `assets/js/lexicon-data.js` to match, and bump `?v=` on the `<script>` tags in `index.html`.
- **Add / tweak 3D poses:** Open `studio.html` in the browser to preview bone rotations live, or save directly via `dictionary.php`.
- **Change shirt logo:** Replace `assets/img/megan_diffuse_sambhav.jpg` (loaded onto Megan's `Ch22_body` material in `assets/js/avatar-engine.js`, keeping `Megan.glb` untouched).

---

## Notes for GitHub

- `assets/models/avatars/Megan.glb` is **60 MB** — under GitHub's 100 MB per-file limit, though GitHub may show a large-file warning (Git LFS is optional if you expect to update the `.glb` frequently).
- `python/models/` holds local MediaPipe `.task` models (~13 MB total) used only by `python/video_to_sign.py`.
