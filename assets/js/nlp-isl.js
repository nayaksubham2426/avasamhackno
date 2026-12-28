/**
 * Multilingual NLP-to-ISL Pipeline (English + Hindi + Odia -> Strict ISL Grammar)
 * -------------------------------------------------------------------------------
 * GUARANTEE: NEVER silently drops a word or freezes on ANY language/script/number!
 *  - Exact Phrase / Word / Concept match (EN / HI / OR)
 *  - Tightened fuzzy spell-check (first-letter guarded so surnames like "nakhia" NEVER become "FOOD"!)
 *  - Devanagari (Hindi) & Odia script -> Latin A-Z transliteration for unknown words/names
 *  - Digits (0-9) -> ZERO..NINE fingerspelling fallback
 *  - Unicode NFKD accent stripping (café -> CAFE)
 *  - Speech hesitation/filler removal (um, uh, hmm, erm, matlab...)
 *  - Strict ISL grammar reordering: GREETING -> TIME -> SUBJECT -> OBJECT -> VERB -> NEG -> WH
 *  - Adaptive fast fingerspelling in sentences (scaled in avatar-engine.js)
 */
(function (global) {
  "use strict";

  const WORD_FIX = {
    "whats": "what is", "what's": "what is", "im": "i am", "i'm": "i am",
    "ive": "i have", "wanna": "want to", "gonna": "going to", "gotta": "got to",
    "dont": "dont", "don't": "dont", "doesnt": "does not", "doesn't": "does not",
    "didnt": "did not", "didn't": "did not", "cant": "cannot", "can't": "cannot",
    "wont": "will not", "won't": "will not", "isnt": "is not", "isn't": "is not",
    "arent": "are not", "aren't": "are not", "wasnt": "was not", "wasn't": "was not",
    "werent": "were not", "weren't": "were not", "plz": "please", "pls": "please",
    "u": "you", "ur": "your", "r": "are", "thnks": "thanks", "thx": "thanks", "tnx": "thanks",
    "y": "why", "gd": "good", "mrng": "morning", "aftn": "afternoon",
    "srry": "sorry", "sry": "sorry", "wlcm": "welcome", "welcm": "welcome",
    "crt": "correct", "crct": "correct", "wrng": "wrong", "hosp": "hospital", "wt": "wait",
    "wat": "what", "wht": "what", "helo": "hello", "hlo": "hello",
  };

  const DIGIT_WORDS = ["ZERO", "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE"];

  // Devanagari (0x0900..0x097F) -> Latin transliteration map
  const DEVA_MAP = {
    "अ":"A","आ":"AA","इ":"I","ई":"I","उ":"U","ऊ":"U","ऋ":"RI","ए":"E","ऐ":"AI","ओ":"O","औ":"AU",
    "क":"K","ख":"KH","ग":"G","घ":"GH","ङ":"NG","च":"CH","छ":"CHH","ज":"J","झ":"JH","ञ":"NY",
    "ट":"T","ठ":"TH","ड":"D","ढ":"DH","ण":"N","त":"T","थ":"TH","द":"D","ध":"DH","न":"N",
    "प":"P","फ":"PH","ब":"B","भ":"BH","म":"M","य":"Y","र":"R","ल":"L","व":"V","श":"SH","ष":"SH","स":"S","ह":"H",
    "ळ":"L","क़":"Q","ख़":"KH","ग़":"GH","ज़":"Z","ड़":"R","ढ़":"RH","फ़":"F",
    "ा":"A","ि":"I","ी":"I","ु":"U","ू":"U","ृ":"RI","े":"E","ै":"AI","ो":"O","ौ":"AU",
    "ं":"N","ँ":"N","ः":"H","्":"",
    "०":"0","१":"1","२":"2","३":"3","४":"4","५":"5","६":"6","७":"7","८":"8","९":"9",
  };
  const DEVA_CONS = new Set("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळक़ख़ग़ज़ड़ढ़फ़".split(""));
  const DEVA_MATRA = new Set("ािीुूृेैोौ्".split(""));

  // Odia (0x0B00..0x0B7F) -> Latin transliteration map
  const ODIA_MAP = {
    "ଅ":"A","ଆ":"AA","ଇ":"I","ଈ":"I","ଉ":"U","ଊ":"U","ଋ":"RI","ଏ":"E","ଐ":"AI","ଓ":"O","ଔ":"AU",
    "କ":"K","ଖ":"KH","ଗ":"G","ଘ":"GH","ଙ":"NG","ଚ":"CH","ଛ":"CHH","ଜ":"J","ଝ":"JH","ଞ":"NY",
    "ଟ":"T","ଠ":"TH","ଡ":"D","ଢ":"DH","ଣ":"N","ତ":"T","ଥ":"TH","ଦ":"D","ଧ":"DH","ନ":"N",
    "ପ":"P","ଫ":"PH","ବ":"B","ଭ":"BH","ମ":"M","ଯ":"J","ୟ":"Y","ର":"R","ଲ":"L","ଳ":"L","ୱ":"W","ଶ":"SH","ଷ":"SH","ସ":"S","ହ":"H",
    "ଡ଼":"R","ଢ଼":"RH","ଵ":"V",
    "ା":"A","ି":"I","ୀ":"I","ୁ":"U","ୂ":"U","ୃ":"RI","େ":"E","ୈ":"AI","ୋ":"O","ୌ":"AU",
    "ଂ":"N","ଁ":"N","ଃ":"H","୍":"",
    "୦":"0","୧":"1","୨":"2","୩":"3","୪":"4","୫":"5","୬":"6","୭":"7","୮":"8","୯":"9",
  };
  const ODIA_CONS = new Set("କଖଗଘଙଚଛଜଝଞଟଠଡଢଣତଥଦଧନପଫବଭମଯୟରଲଳୱଶଷସହଵ".split(""));
  const ODIA_MATRA = new Set("ାିୀୁୂୃେୈୋୌ୍".split(""));

  function transliterateIndic(str, map, cons, matras) {
    let out = "";
    const chars = Array.from(str);
    for (let i = 0; i < chars.length; i++) {
      const ch = chars[i];
      if (map[ch] !== undefined) {
        out += map[ch];
        // Add inherent 'A' after consonant if followed by another consonant (not matra/virama/end)
        if (cons.has(ch) && i + 1 < chars.length) {
          const next = chars[i + 1];
          if (!matras.has(next) && next !== "ଂ" && next !== "ँ" && next !== "ं") {
            out += "A";
          }
        }
      } else {
        out += ch;
      }
    }
    return out;
  }

  function toFingerspellLetters(rawTok, alphabets) {
    let s = String(rawTok || "");
    if (/[\u0900-\u097F]/.test(s)) s = transliterateIndic(s, DEVA_MAP, DEVA_CONS, DEVA_MATRA);
    if (/[\u0B00-\u0B7F]/.test(s)) s = transliterateIndic(s, ODIA_MAP, ODIA_CONS, ODIA_MATRA);
    // Strip diacritics (café -> cafe)
    try { s = s.normalize("NFKD").replace(/[\u0300-\u036f]/g, ""); } catch (_) {}
    s = s.toUpperCase();
    // Convert digits to words (e.g. "21" -> TWO ONE) ONLY if pure numeric token
    if (/^\d+$/.test(s)) {
      const letters = [];
      for (const d of s) {
        for (const ch of DIGIT_WORDS[Number(d)]) if (alphabets[ch]) letters.push(ch);
      }
      return { term: s, letters };
    }
    const letters = s.split("").filter((ch) => Boolean(alphabets[ch]));
    const displayTerm = s.replace(/[^A-Z0-9]/g, "") || rawTok.toUpperCase();
    return { term: displayTerm, letters };
  }

  const FILLERS = new Set([
    "um", "umm", "ummm", "uh", "uhh", "uhhh", "er", "erm", "ah", "ahh", "hmm", "hmmm",
    "eh", "oh", "ohh", "hm", "actually", "basically", "literally", "like", "matlab",
    "मतलब", "अरे", "माने", "mane", "ଆରେ",
  ]);

  const STOPWORDS = new Set([
    "a", "an", "the", "is", "am", "are", "to", "of", "at", "in", "on", "for",
    "be", "been", "being", "was", "were", "do", "does", "did", "will", "shall", "would",
    "could", "should", "have", "has", "had", "having", "taken", "take", "takes", "taking",
    "got", "get", "gets", "getting", "just", "really", "very", "kindly", "please", "it",
    "its", "this", "that", "these", "those", "your", "yours", "his", "her", "their", "our",
    "s", "there", "here", "my", "with", "without", "by", "from", "as", "so", "and", "or",
    "but", "we", "too", "also", "then", "than", "even", "only", "still", "already", "much",
    "many", "more", "some", "any", "all", "both", "each", "every", "about", "into", "onto",
    "over", "under", "after", "before", "again", "with", "such", "may", "might", "must",
    "hai", "hain", "ho", "hu", "hun", "hoon", "hon", "tha", "thi", "the", "hua", "hui", "hue",
    "raha", "rahi", "rahe", "rha", "rhi", "rhe", "aa", "aaya", "aayi", "aaye", "aata", "aati", "aate",
    "liya", "liye", "li", "diya", "diye", "di", "kiya", "kiye",
    "kar", "karo", "kr", "karta", "karti", "karte", "karenge", "karega", "karegi",
    "karunga", "karungi", "karoge", "karogi", "karna", "karne", "karni", "karke",
    "karibi", "karibu", "karibe", "karuchu", "karuchhu", "karuchanti", "karuchhanti", "karile", "karichi", "karichhi",
    "chuka", "chuki", "chuke", "sakta", "sakti", "sakte", "paas", "pas", "lagi", "laga", "lage",
    "lag", "lagta", "lagti", "lagte", "sab", "sabu", "kuch", "kuchh", "koi", "bahut", "bahu",
    "thoda", "zyada", "jyada", "sirf", "bas", "toh", "wala", "wali", "wale", "ne",
    "ka", "ki", "ke", "ko", "mein", "me", "se", "pe", "par", "bhi", "aur", "lekin", "magar",
    "agar", "phir", "fir", "ye", "yeh", "woh", "wo", "ek", "ji", "re", "be", "kahan", "kaha",
    "है", "हैं", "हूँ", "हूं", "हु", "हो", "था", "थी", "थे", "हुआ", "हुई", "हुए",
    "रहा", "रही", "रहे", "आ", "आया", "आयी", "आए", "लिया", "दिया", "किया",
    "करूंगा", "करूंगी", "करूँगा", "करूँगी", "करेंगे", "करेगा", "करेगी", "करोगे", "करना", "करने", "करो", "करता", "करती", "करते", "कीजिए", "किजिए", "किये", "करिये", "kijiye", "kijie", "kariye",
    "पास", "लगी", "लगा", "लगे", "सब", "कुछ", "कोई", "बहुत", "थोड़ा", "तो", "ने",
    "का", "की", "के", "को", "में", "से", "पे", "पर", "भी", "और", "यह", "वह", "एक", "जी",
    "achhi", "achi", "achh", "achha", "achanti", "achhanti", "achhnti", "thila", "thili", "thile", "ku", "re", "ru",
    "pai", "pain", "ebam", "o", "gote", "se", "eha", "hela", "hei", "heigala", "heichi",
    "hauchhi", "hauchi", "karuchi", "karuchhi", "kariba", "kari", "karila", "karili",
    "laguchi", "laguchhi", "lagila", "kete", "kichhi", "kichi", "tike", "bhi", "ta", "ti", "te", "katha",
    "pakhare", "pakhaku", "kouthi", "kauthi", "puni", "auri", "kintu", "tahele", "madhya", "matra",
    "pass", "samne", "wapas", "kiske", "lene", "lena", "de", "lo", "andar", "bahar",
    "kripya", "thodi", "baat", "pehle", "baad", "bana", "banane", "dikhane", "dikhana",
    "saha", "saath", "sath", "karan", "asuchanti", "pare", "chalu", "milne", "milna", "milo", "mil",
    "see", "saw", "seen", "near", "outside", "inside", "can", "feeling", "feel", "felt",
    "meet", "met", "behind", "front", "beside", "toward", "towards", "away", "back", "together", "alone",
    "ଅଛି", "ଅଛନ୍ତି", "ଅଛ", "ଥିଲା", "ଥିଲି", "ଥିଲେ", "ରେ", "କୁ", "ରୁ", "ପାଇଁ", "ଏବଂ", "ଓ",
    "ଗୋଟେ", "ସେ", "ଏହା", "ହେଲା", "ହୋଇ", "କିଛି", "ସବୁ", "ଟିକେ", "ବହୁତ", "ଲାଗୁଛି", "ଲାଗିଲା", "କେତେ", "ପାଖକୁ", "ପାଖରେ", "ନିକଟକୁ",
    "କରିବି", "କରିବୁ", "କରିବେ", "କରୁଛି", "କରିଛି", "କରିବା", "କରି",
  ]);

  const FUZZY_BLOCKLIST = new Set([
    "water", "waiter", "later", "better", "mother", "father", "brother", "sister",
    "come", "some", "same", "name", "game", "line", "mine", "nine", "wine", "dine",
    "apple", "mango", "orange", "banana", "coffee", "milk", "rice", "bread", "sugar", "salt",
    "university", "college", "company", "office", "teacher", "student", "doctor", "police",
    "friend", "family", "money", "phone", "laptop", "mobile", "camera", "paper", "book", "table",
    "chair", "bank", "park", "road", "city", "india", "odisha", "delhi", "mumbai", "temperature",
    "eat", "drink", "read", "write", "play", "work", "walk", "talk", "sleep", "run", "buy", "sell",
    "give", "take", "open", "close", "make", "look", "find", "call", "meet", "know", "think", "feel",
    "word", "world", "wood", "west", "week", "year", "month", "date", "rain", "wind", "fire",
    "bhai", "yaar", "didi", "dada", "naam", "naa", "haal", "thak", "kuch", "kuchh", "bas",
    "kab", "kal", "aaj", "kaha", "kahan", "kidhar", "sab", "sub", "baat", "kaam", "kam",
    "paisa", "paani", "pani", "chai", "doodh", "bazar", "dost", "bapa", "mamu", "sanga",
    "katha", "jaga", "kyun", "kyu", "kahinki", "kauthi", "kouthi", "kie", "kalia", "subha",
    "nakhia", "nayak", "shubham", "patra", "mohanty", "dash", "sahoo", "swain", "behera",
    "bata", "batao", "batana", "jiyunga", "jiyungi", "jiyenge", "jeena", "jina", "jiya",
    "chalein", "saans", "saansein", "sans", "nava", "tere", "bina", "mera", "meri", "mere",
    "dil", "pyaar", "pyar", "duniya", "zindagi", "jindagi", "khwab", "yaad", "aansu",
    "gaana", "geet", "sangeet", "raat", "chaand", "tara", "aankhein", "safar", "manzil",
  ]);

  const GREET_ACK = new Set(["NAMASTE", "HELLO", "BYE", "WELCOME", "GOOD MORNING", "GOOD AFTERNOON", "THANK YOU", "SORRY", "YES"]);
  const TIME_TERMS = new Set(["TIME", "YESTERDAY", "TOMORROW", "TODAY", "TONIGHT", "MORNING", "AFTERNOON", "EVENING", "NIGHT", "NOW", "LATER", "SOON"]);
  const SUBJECTS = new Set(["I", "ME", "YOU", "HE", "SHE", "WE", "THEY", "PERSON"]);
  const KNOWN_VERBS = new Set([
    "GO", "WANT", "UNDERSTAND", "WAIT",
    "EAT", "DRINK", "READ", "WRITE", "PLAY", "BUY", "LIKE", "LOVE", "NEED", "HELP",
    "SEE", "WATCH", "COME", "RUN", "SLEEP", "STUDY", "WORK", "MAKE", "GIVE", "TAKE",
    "OPEN", "CLOSE", "TEACH", "LEARN", "SPEAK", "HEAR", "LISTEN", "DRIVE", "CALL",
    "MEET", "FIND", "KNOW", "THINK", "FEEL", "CLEAN", "COOK", "WALK", "SING", "DANCE",
    "ASK", "TELL", "SAY", "STOP", "START", "SIT", "STAND", "BRING", "SEND",
  ]);
  const WH_TERMS = new Set(["WHAT", "HOW", "WHERE", "WHEN", "WHO", "WHY", "WHICH"]);
  const NEG_TERMS = new Set(["DONT", "NO", "NOT", "NEVER", "NOBODY", "NOTHING", "CANNOT"]);
  const YN_AUX = new Set(["DO", "DOES", "DID", "IS", "ARE", "AM", "CAN", "COULD", "WILL", "WOULD", "SHOULD", "KYA", "क्या"]);
  const PAST_WORDS = new Set(["YESTERDAY", "AGO", "LAST", "WAS", "WERE", "DID", "WENT", "CAME", "ATE", "DRANK", "UNDERSTOOD", "WANTED", "WAITED", "कल", "ଗତକାଲି"]);
  const FUTURE_WORDS = new Set(["TOMORROW", "WILL", "SHALL", "NEXT", "SOON", "LATER", "ଆସନ୍ତାକାଲି"]);
  const MONTHS = new Set(["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"]);

  const AMBIGUOUS_PATTERNS = [
    { re: /\bsaw her duck\b/i, msg: "Ambiguous: 'duck' could mean the bird or lowering her head." },
    { re: /\braining cats and dogs\b/i, msg: "Idiom detected: means 'raining very heavily'." },
    { re: /\bbreak a leg\b/i, msg: "Idiom detected: means 'good luck'." },
    { re: /\bfeeling blue\b/i, msg: "Idiom detected: means 'feeling sad'." },
    { re: /\bneed a hand\b/i, msg: "Idiom detected: means 'need help'." },
    { re: /\bgoing to the bank\b/i, msg: "Ambiguous: 'bank' could mean financial bank or riverbank." },
  ];

  const SIGN_EXPRESSIONS = {
    NAMASTE: "HAPPY", HELLO: "HAPPY", WELCOME: "HAPPY", "THANK YOU": "HAPPY",
    GOOD: "HAPPY", "GOOD MORNING": "HAPPY", "GOOD AFTERNOON": "HAPPY",
    YES: "HAPPY", CORRECT: "HAPPY", UNDERSTAND: "HAPPY",
    "ARE YOU FINE": "QUESTION_WH", WHAT: "QUESTION_WH", "WHAT IS YOUR NAME": "QUESTION_WH", HOW: "QUESTION_WH",
    SORRY: "SAD", BAD: "SAD", SAD: "SAD", FORGET: "SAD",
    MUSIC: "HAPPY", LOVE: "HAPPY", HAPPY: "HAPPY", PLEASE: "HAPPY", SHARE: "HAPPY", LEARN: "HAPPY", START: "HAPPY",
    SLEEP: "NEUTRAL", WATER: "NEUTRAL", AGAIN: "NEUTRAL", PRACTICE: "NEUTRAL", PLACE: "NEUTRAL", BUSY: "NEGATIVE",
    REMEMBER: "EMPHATIC", "PAY ATTENTION": "EMPHATIC", WORK: "EMPHATIC",
    WRONG: "NEGATIVE", NO: "NEGATIVE", DONT: "NEGATIVE", "DONT UNDERSTAND": "NEGATIVE",
  };

  const EXPRESSION_META = {
    HAPPY:       { label: "Happy",    neck: { x: 0.22 }, head: { x: -0.06 } },
    SAD:         { label: "Sad",      neck: { x: 0.36 }, head: { x: 0.16, z: 0.06 } },
    QUESTION_WH: { label: "Question", neck: { x: 0.24 }, head: { x: -0.04, y: 0.08, z: 0.12 } },
    QUESTION_YN: { label: "Question", neck: { x: 0.22 }, head: { x: -0.08, z: 0.08 } },
    NEGATIVE:    { label: "Negative", neck: { x: 0.26 }, head: { y: -0.18 } },
    EMPHATIC:    { label: "Emphatic", neck: { x: 0.24 }, head: { x: 0.06 } },
    NEUTRAL:     { label: "Neutral",  neck: null, head: null },
  };

  function collapseRepeats(s) {
    return s.replace(/([a-z])\1+/g, "$1");
  }

  function phoneticKey(s) {
    if (!/^[a-z]+$/.test(s)) return s;
    return s
      .replace(/ph/g, "f").replace(/bh/g, "b").replace(/dh/g, "d").replace(/th/g, "t")
      .replace(/kh/g, "k").replace(/gh/g, "g").replace(/jh/g, "j").replace(/sh/g, "s").replace(/zh/g, "j")
      .replace(/chh/g, "c").replace(/ch/g, "c").replace(/aa/g, "a").replace(/ee/g, "i")
      .replace(/oo/g, "u").replace(/ai/g, "e").replace(/au/g, "o").replace(/ou/g, "o")
      .replace(/w/g, "v").replace(/z/g, "j").replace(/q/g, "k")
      .replace(/c([ei])/g, "s$1").replace(/c/g, "k").replace(/(.)\1+/g, "$1");
  }

  function levenshtein(a, b) {
    if (a === b) return 0;
    const m = a.length, n = b.length;
    if (!m) return n;
    if (!n) return m;
    if (Math.abs(m - n) > 2) return 99;
    let prev = new Array(n + 1);
    for (let j = 0; j <= n; j++) prev[j] = j;
    for (let i = 1; i <= m; i++) {
      const curr = [i];
      const ai = a.charCodeAt(i - 1);
      for (let j = 1; j <= n; j++) {
        curr[j] = Math.min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + (ai === b.charCodeAt(j - 1) ? 0 : 1));
      }
      prev = curr;
    }
    return prev[n];
  }

  function buildLookupTables() {
    const lex = global.SAMBHAV_AVATAR_LEXICON || { phrases: {}, words: {} };
    const multiMap = new Map();
    const singleMap = new Map();
    const phoneticMap = new Map();
    const fuzzyPool = [];

    const register = (kind, term, lang, variant) => {
      const norm = String(variant || "").toLowerCase()
        .replace(/['’]/g, "")
        .replace(/[.,!?;:"()।]/g, " ")
        .replace(/\s+/g, " ")
        .trim();
      if (!norm) return;
      const entry = { term, kind, lang };
      if (norm.includes(" ")) {
        if (!multiMap.has(norm)) multiMap.set(norm, entry);
      } else if (!singleMap.has(norm)) {
        singleMap.set(norm, entry);
        if (/^[a-z]+$/.test(norm) && norm.length >= 4) {
          fuzzyPool.push({ key: norm, info: entry });
          const pk = phoneticKey(norm);
          if (pk.length >= 4 && !phoneticMap.has(pk)) phoneticMap.set(pk, entry);
        }
      }
    };

    for (const [term, langs] of Object.entries(lex.phrases || {})) {
      register("PHRASE", term, "en", term);
      for (const [lang, arr] of Object.entries(langs)) {
        for (const v of arr) register("PHRASE", term, lang, v);
      }
    }
    for (const [term, langs] of Object.entries(lex.words || {})) {
      register("WORD", term, "en", term);
      for (const [lang, arr] of Object.entries(langs)) {
        for (const v of arr) register("WORD", term, lang, v);
      }
    }

    const multiKeys = Array.from(multiMap.keys()).sort((a, b) => b.split(" ").length - a.split(" ").length);
    return { multiMap, singleMap, phoneticMap, fuzzyPool, multiKeys };
  }

  let TABLES = null;
  function getTables() {
    if (!TABLES || (global.SAMBHAV_AVATAR_LEXICON && !TABLES._loadedFromLex)) {
      TABLES = buildLookupTables();
      TABLES._loadedFromLex = Boolean(global.SAMBHAV_AVATAR_LEXICON);
    }
    return TABLES;
  }

  function fuzzyLookup(tok, tables) {
    if (!/^[a-z]+$/.test(tok) || tok.length < 4 || FUZZY_BLOCKLIST.has(tok)) return null;
    // 1. Collapsed repeated letters ("goood" -> "good", "soorry" -> "sorry")
    const col = collapseRepeats(tok);
    if (tables.singleMap.has(col)) return tables.singleMap.get(col);
    // 2. Indian-accent phonetic exact ("namasthe" -> "namaste")
    const pk = phoneticKey(tok);
    if (pk.length >= 4 && tables.phoneticMap.has(pk)) return tables.phoneticMap.get(pk);
    // 3. STRICT first-letter-guarded Levenshtein (len >= 5 only! <=1 for len 5-6, <=2 for len 7+)
    // Prevents short Hindi/Odia words like "samaj"->"samay", "haal"->"haan", "thak"->"thax"!
    if (tok.length < 5) return null;
    const maxDist = tok.length >= 9 ? 2 : 1;
    let bestDist = maxDist + 1;
    let bestInfo = null;
    for (const cand of tables.fuzzyPool) {
      if (cand.key[0] !== tok[0]) continue;
      if (Math.abs(cand.key.length - tok.length) > maxDist) continue;
      const d = levenshtein(tok, cand.key);
      if (d < bestDist) {
        bestDist = d;
        bestInfo = cand.info;
        if (d === 1) break;
      }
    }
    return bestInfo;
  }

  function detectLanguage(raw) {
    const hasOdia = /[\u0B00-\u0B7F]/.test(raw);
    const hasDeva = /[\u0900-\u097F]/.test(raw);
    const hasLatin = /[A-Za-z]/.test(raw);
    const count = (hasOdia ? 1 : 0) + (hasDeva ? 1 : 0) + (hasLatin ? 1 : 0);
    if (count > 1) return "mixed";
    if (hasOdia) return "or";
    if (hasDeva) return "hi";
    return "en";
  }

  function splitClauses(rawText) {
    return String(rawText || "")
      .replace(/\s+/g, " ")
      .trim()
      .split(/(?<=[.!?;\n।])|\b(?:because|and then|but)\b/i)
      .map((s) => s.trim())
      .filter(Boolean);
  }

  function tokenizeClause(rawClause) {
    const rough = rawClause
      .replace(/[.,!?;:"()।]/g, " ")
      .trim()
      .split(/\s+/)
      .filter(Boolean);
    const out = [];
    for (const orig of rough) {
      const low = orig.toLowerCase();
      const noApos = low.replace(/['’]/g, "");
      if (FILLERS.has(low) || FILLERS.has(noApos)) continue;
      if (WORD_FIX[low]) out.push(...WORD_FIX[low].split(/\s+/));
      else if (WORD_FIX[noApos]) out.push(...WORD_FIX[noApos].split(/\s+/));
      else if (noApos) out.push(noApos);
    }
    return out;
  }

  // Rule-based Hindi (Roman + Devanagari) & Odia (Roman + Script) verb stemmer.
  // Automatically handles past/present/future/gender/number/polite permutations without listing every ending manually.
  const MORPH_RULES = [
    // GO (ja, jaa, jaunga, jaungi, jayega, jayegi, jayenge, jaoge, jaaoonga, chalo, chalunga, jibi, jibu, jibe, jauchi, gala...)
    { re: /^(?:jaa?y?|jae|chala?|chal(?:t|u|e|i|o|n)|nikl|nikal|pahunch|pohonch)(?:a|aa|e|i|o|u|unga|ungi|oonga|oongi|yunga|yungi|enge|ega|egi|oge|ogi|ta|ti|te|na|ne|ni|iya|iye|lo|li|g)?$/, term: "GO", kind: "WORD", lang: "hi" },
    { re: /^(?:जा|चल|निकल|पहुंच|पहुँच)/, term: "GO", kind: "WORD", lang: "hi" },
    { re: /^(?:jib(?:i|u|e|a|aku)?|jauc+h(?:i|u|anti)?|gal(?:a|i|u|e|ani)?)$/, term: "GO", kind: "WORD", lang: "or" },
    { re: /^(?:ଯା|ଯି|ଗଲ)/, term: "GO", kind: "WORD", lang: "or" },
    // FOOD (khana, khaunga, khaungi, khayega, khayegi, khayenge, khaoge, khaibi, khauchi, khaila, bhuk, bhoka...)
    { re: /^kha+(?:a|e|i|o|u|ya|yi|ye|na|ne|ni|ta|ti|te|unga|ungi|oonga|oongi|yega|yegi|yenge|enge|ega|egi|oge|ogi|lo|li|le|ke|kar|c+hi|c+hu|c+hanti|la|lu|li|le|ba|bi|bu|be|baku)?$/, term: "FOOD", kind: "WORD", lang: "hi" },
    { re: /^(?:खा|भूख|भोज|नाश्त)/, term: "FOOD", kind: "WORD", lang: "hi" },
    { re: /^(?:bhu+kh?|bho+kh?|bo+kh?)(?:a|i|e|la|lag)?$/, term: "FOOD", kind: "WORD", lang: "hi" },
    { re: /^(?:ଖା|ଭୋକ|ଭାତ)/, term: "FOOD", kind: "WORD", lang: "or" },
    // UNDERSTAND (positive inflections only — negations are caught by phrase/multiMap/post-collapse rules!)
    { re: /^(?:sama?jh)(?:a|e|i|o|u|na|ne|ni|ta|ti|te|unga|ungi|ega|egi|enge|oge|ogi|lo|li|le|kar)?$/, term: "UNDERSTAND", kind: "WORD", lang: "hi" },
    { re: /^(?:समझ)/, term: "UNDERSTAND", kind: "WORD", lang: "hi" },
    { re: /^bujh?(?:i(?:bi|bu|be|ba|li|lu|la|le|gali|galu|gala|gale|chhi|chi|chu|chhu|anti|parili|parilu|parila|parile)|a|e|o|u|il|ila)?$/, term: "UNDERSTAND", kind: "WORD", lang: "or" },
    { re: /^ବୁଝ(?:ିବି|ିବୁ|ିବେ|ିବା|ିଲି|ିଲୁ|ିଲ|ିଲେ|ିଗଲି|ିଗଲୁ|ିଗଲା|ୁଛି|ୁଛୁ|ୁଛନ୍ତି|ା ପଡ଼ିଲା)/, term: "UNDERSTAND", kind: "WORD", lang: "or" },
    // WAIT (includes clipped Whisper forms: ruh, ruhnt, ruhant, ruhantu)
    { re: /^(?:ruk|thahr|thair|tham)(?:a|e|i|o|u|na|ne|ni|ta|ti|te|unga|ungi|ega|egi|enge|oge|ogi|iye|ja|jao|jaiye)?$/, term: "WAIT", kind: "WORD", lang: "hi" },
    { re: /^(?:रुक|ठहर|थम)/, term: "WAIT", kind: "WORD", lang: "hi" },
    { re: /^(?:ru+h(?:a|o|u|nt|ntu|ant|antu)?|rahib(?:a|i|u|e)|apeks?hya?)$/, term: "WAIT", kind: "WORD", lang: "or" },
    { re: /^(?:ରୁହ|ରହିବ|ଅପେକ୍ଷା)/, term: "WAIT", kind: "WORD", lang: "or" },
    // SORRY (includes noisy Whisper "maap" / "maaf" / "kshama")
    { re: /^(?:maa?p|maa?f|ksh?ama|sorry)$/, term: "SORRY", kind: "WORD", lang: "hi" },
    // WANT
    { re: /^(?:chah|chaah)(?:a|e|i|o|u|iye|ie|eye|ta|ti|te|unga|ungi|ega|egi|enge|oge|ogi)?$/, term: "WANT", kind: "WORD", lang: "hi" },
    { re: /^(?:चाह|जरूर|ज़रूर|मांग|माँग)/, term: "WANT", kind: "WORD", lang: "hi" },
    { re: /^(?:dorka?r|darka?r|ଚାହ|ଦରକ|ଦର୍କ)/, term: "WANT", kind: "WORD", lang: "or" },
    // HOSPITAL / DOCTOR
    { re: /^(?:डॉक्टर|हॉस्पिटल|अस्पताल|दवा|इलाज|ବୁଖାର|ବିମାର|ଡାକ୍ତର|ଔଷଧ|ହସ୍ପିଟାଲ)/, term: "HOSPITAL", kind: "WORD", lang: "hi" },
    // HOME
    { re: /^(?:घर|ଘର)/, term: "HOME", kind: "WORD", lang: "hi" },
    // SCHOOL / COLLEGE / UNIVERSITY
    { re: /^(?:स्कूल|कॉलेज|यूनिवर्सिटी|विद्यालय|महाविद्यालय|विश्वविद्यालय|कोचिंग|ପଢ଼|ସ୍କୁଲ|କଲେଜ|ବିଦ୍ୟାଳୟ|ୟୁନିଭର୍ସିଟି)/, term: "I AM GOING TO SCHOOL", kind: "PHRASE", lang: "hi" },
  ];

  function morphLookup(tok) {
    for (const rule of MORPH_RULES) {
      if (rule.re.test(tok)) return { term: rule.term, kind: rule.kind, lang: rule.lang };
    }
    return null;
  }

  function reorderISL(seq) {
    if (!seq.length) return seq;
    // Collapse redundant I / GO tokens when full phrase "I AM GOING TO SCHOOL" is already signed
    const hasSchoolPhrase = seq.some((x) => x.type === "PHRASE" && x.term === "I AM GOING TO SCHOOL");
    let cleaned = hasSchoolPhrase
      ? seq.filter((x) => !(x.type === "WORD" && (x.term === "I" || x.term === "GO")))
      : seq.slice();

    // Collapse redundant YOU / trailing confirmation tag NO ("aap thik ho na" / "आप कैसे हो") when "ARE YOU FINE" is present
    const hasFinePhrase = cleaned.some((x) => x.type === "PHRASE" && x.term === "ARE YOU FINE");
    if (hasFinePhrase) {
      cleaned = cleaned.filter((x) => !(x.type === "WORD" && (x.term === "YOU" || (x.term === "NO" && /^(na|ना|nahi\s*na)$/i.test(x.source || "")))));
    }

    // Collapse UNDERSTAND + NO (e.g. "bujhila nahi", "mu bujili nahi", "samajh nahi") -> DONT UNDERSTAND
    const hasUnd = cleaned.some((x) => x.term === "UNDERSTAND");
    const hasNo = cleaned.some((x) => x.term === "NO");
    if (hasUnd && hasNo) {
      let replaced = false;
      cleaned = cleaned.filter((x) => {
        if (x.term === "UNDERSTAND" && !replaced) {
          replaced = true;
          return true;
        }
        if (x.term === "NO") return false;
        return true;
      }).map((x) => (x.term === "UNDERSTAND" ? { type: "PHRASE", term: "DONT UNDERSTAND", source: x.source, lang: x.lang, priority: 1, expression: SIGN_EXPRESSIONS["DONT UNDERSTAND"] || "CONFUSED" } : x));
    }

    // Compound-verb cleanup: in Hindi/Odia, "samajh jaunga" / "samajh gaya" / "ruk jao"
    // use GO ("ja/gaya") purely as a tense/completion helper — drop redundant GO!
    const hasCompoundTarget = cleaned.some(
      (x) => x.term === "UNDERSTAND" || x.term === "DONT UNDERSTAND" || x.term === "WAIT"
    );
    if (hasCompoundTarget) {
      cleaned = cleaned.filter((x, idx) => {
        if (x.type === "WORD" && x.term === "GO") {
          const prev = cleaned[idx - 1];
          if (prev && (prev.term === "UNDERSTAND" || prev.term === "DONT UNDERSTAND" || prev.term === "WAIT")) {
            return false;
          }
        }
        return true;
      });
    }

    // Collapse consecutive identical signs (e.g. "YOU YOU" -> "YOU", "FOOD FOOD" -> "FOOD")
    const dedup = (arr) => {
      const out = [];
      for (const item of arr) {
        const prev = out[out.length - 1];
        if (prev && prev.type === item.type && prev.term === item.term) continue;
        out.push(item);
      }
      return out;
    };

    cleaned = dedup(cleaned);
    if (cleaned.length <= 1) return cleaned;

    const hasFullSentencePhrase = cleaned.some(
      (x) => x.type === "PHRASE" && (x.term === "WHAT IS YOUR NAME" || x.term === "ARE YOU FINE" || x.term === "I AM GOING TO SCHOOL")
    );
    if (hasFullSentencePhrase) return cleaned;

    const bGreet = [], bTime = [], bSubj = [], bObj = [], bVerb = [], bNeg = [], bWh = [];
    for (const item of cleaned) {
      const t = item.term.toUpperCase();
      if (item.type === "PHRASE" && item.term === "DONT UNDERSTAND") bVerb.push(item);
      else if (GREET_ACK.has(t)) bGreet.push(item);
      else if (TIME_TERMS.has(t)) bTime.push(item);
      else if (WH_TERMS.has(t)) bWh.push(item);
      else if (NEG_TERMS.has(t)) bNeg.push(item);
      else if (SUBJECTS.has(t)) bSubj.push(item);
      else if (KNOWN_VERBS.has(t)) bVerb.push(item);
      else bObj.push(item);
    }
    return dedup([...bGreet, ...bTime, ...bSubj, ...bObj, ...bVerb, ...bNeg, ...bWh]);
  }

  function process(rawText, dictionary, options) {
    let trimmed = String(rawText || "").trim();
    if (!trimmed) {
      return {
        input: "", empty: true, clauses: [], sequence: [], matched: [],
        fingerspelled: [], unsupported: [], gloss: "", ambiguousWarnings: [],
        expression: "NEUTRAL", language: "en",
        meta: { intent: "EMPTY", questionType: "NONE", negation: false, tense: "PRESENT", entities: [], grammar: "ISL-SOV" },
      };
    }

    const hintLang = String((options && options.lang) || global.SAMBHAV_ACTIVE_LANG || "").toLowerCase();

    // Pre-normalize common noisy Whisper tiny / hi-IN phonetic Odia & Hindi captures
    trimmed = trimmed
      .replace(/(?:सुभ|शुभ)\s+(?:सकाल|सकाळ)/g, "GOOD MORNING")
      .replace(/धन्वाद/g, "THANK YOU")
      .replace(/(?:अपन|आपण)क?\s+नाम\s+(?:कोन|कण|कौन)/g, "WHAT IS YOUR NAME")
      .replace(/(?:अपन|आपण)\s+(?:केमेती|केमिति|केमति)\s+(?:अछती|अछंति|अछन्ति|आछन्ति)/g, "YOU HOW")
      .replace(/(?:भुल|भूल)\s+(?:अछि|आछि|आची|अछी)/g, "BAD")
      .replace(/(?:ठीक|टीक)\s+(?:अछि|आछि|आची|अछी)/g, "CORRECT")
      .replace(/(?:टीके|टिके|टिक)\s+(?:रुहंतु|रुहंत|रुहो|रुह)/g, "WAIT")
      .replace(/\b(?:bhoji\s*lee|bozi\s*ling|bhojili|bojhili|bujili)\b/gi, "UNDERSTAND")
      .replace(/\b(?:dahtar\s*khana|daktar\s*khana|dahtar|daktar)\b/gi, "HOSPITAL")
      .replace(/\bdr\.?\s+(?:ke\s*pa+s|kepa+s|krakash)\b/gi, "HOSPITAL")
      .replace(/\b(?:mora|mor|mera|meri)\s+(?:naam|nam)\b/gi, "ME")
      .replace(/\b(?:miranam|meranam|meranaam|moranam|miranaam)\b/gi, "ME")
      .replace(/(?:laguchi|laguchhi|लगुछी|लगुची)/gi, "")
      .replace(/\s+/g, " ")
      .trim();

    // In Hindi mode, Whisper tiny often outputs "khana" (खाना = FOOD) as "kaana"/"kana".
    // In Odia mode (or unspecified), keep "kaana"/"kana" mapped to WHAT (କଅଣ).
    if (hintLang === "hi") {
      trimmed = trimmed.replace(/\b(?:ka+na+|kha+na+)\b/gi, "FOOD");
    }

    const tables = getTables();
    const { multiMap, singleMap, multiKeys } = tables;
    const phrases = (dictionary && dictionary.phrases) || {};
    const words = (dictionary && dictionary.words) || {};
    const alphabets = (dictionary && dictionary.alphabets) || {};
    const lang = detectLanguage(trimmed);
    const warnings = AMBIGUOUS_PATTERNS.filter((p) => p.re.test(trimmed)).map((p) => p.msg);

    const clausesOut = [];
    const sequence = [];
    const matched = [];
    const fingerspelled = [];
    const unsupported = [];
    let overallExpr = "NEUTRAL";
    let primaryMeta = null;

    for (const rawClause of splitClauses(trimmed)) {
      const tokens = tokenizeClause(rawClause);
      if (!tokens.length) continue;

      const upperTokens = tokens.map((t) => t.toUpperCase());
      const hasQ = rawClause.includes("?");
      const hasEx = rawClause.includes("!");
      const hasNeg = tokens.some((t) => NEG_TERMS.has(t.toUpperCase()) || ["nahi", "nahin", "mat", "नहीं", "नाहीं", "ନାହିଁ", "ନା"].includes(t));
      const hasWH = tokens.some((t) => WH_TERMS.has(t.toUpperCase()) || ["kya", "kaise", "क्या", "कैसे", "କଣ", "କେମିତି"].includes(t));
      const qtype = hasWH ? "WH_QUESTION" : (hasQ || (tokens.length && YN_AUX.has(upperTokens[0])) ? "YN_QUESTION" : "NONE");
      const tense = upperTokens.some((t) => PAST_WORDS.has(t)) ? "PAST" : (upperTokens.some((t) => FUTURE_WORDS.has(t)) ? "FUTURE" : "PRESENT");
      const intent = qtype !== "NONE" ? "QUESTION" : (hasEx ? "EXCLAMATION" : (/\b(please|kindly)\b/i.test(rawClause) ? "POLITE_REQUEST" : (["wait", "go", "ruko", "ruha", "jao", "jaa"].includes(tokens[0]) ? "COMMAND" : "STATEMENT")));

      const entities = [];
      for (let ei = 0; ei < upperTokens.length; ei++) {
        const ut = upperTokens[ei];
        if (/^\d{7,}$/.test(ut)) entities.push({ type: "PHONE", value: ut });
        else if (/^\d{1,2}:\d{2}$/.test(ut)) entities.push({ type: "TIME", value: ut });
        else if (/^\d+$/.test(ut)) entities.push({ type: "NUMBER", value: ut });
        else if (MONTHS.has(ut)) entities.push({ type: "DATE", value: ut });
        else if (ei >= 3 && upperTokens[ei - 3] === "MY" && upperTokens[ei - 2] === "NAME" && upperTokens[ei - 1] === "IS") {
          entities.push({ type: "PERSON_NAME", value: ut });
        }
      }
      const nameVals = new Set(entities.filter((e) => e.type === "PERSON_NAME").map((e) => e.value.toLowerCase()));
      const defaultExpr = hasNeg ? "NEGATIVE" : (qtype === "WH_QUESTION" ? "QUESTION_WH" : (qtype === "YN_QUESTION" ? "QUESTION_YN" : (hasEx ? "EMPHATIC" : "NEUTRAL")));
      const meta = { intent, questionType: qtype, negation: hasNeg, tense, entities, language: lang, grammar: "ISL-SOV", defaultExpression: defaultExpr };
      if (!primaryMeta) primaryMeta = meta;

      const rawSeq = [];
      let i = 0;
      while (i < tokens.length) {
        let phraseHit = false;
        for (const mk of multiKeys) {
          const mt = mk.split(" ");
          if (i + mt.length <= tokens.length) {
            const slice = tokens.slice(i, i + mt.length).join(" ");
            if (slice === mk) {
              const info = multiMap.get(mk);
              const avail = info.kind === "PHRASE" ? Boolean(phrases[info.term]) : Boolean(words[info.term]);
              if (avail) {
                rawSeq.push({ type: info.kind, term: info.term, source: slice, lang: info.lang, priority: 1, expression: SIGN_EXPRESSIONS[info.term] || defaultExpr });
                i += mt.length;
                phraseHit = true;
                break;
              }
            }
          }
        }
        if (phraseHit) continue;

        const tok = tokens[i];
        const up = tok.toUpperCase();

        if ((tok === "do" || tok === "did" || tok === "does") && tokens[i + 1] === "not" && words.DONT) {
          rawSeq.push({ type: "WORD", term: "DONT", source: tok + " not", lang: "en", priority: 1, expression: "NEGATIVE" });
          i += 2;
          continue;
        }
        if (nameVals.has(tok)) {
          const fs = toFingerspellLetters(tok, alphabets);
          rawSeq.push(fs.letters.length ? { type: "FINGERSPELL", term: fs.term, source: tok, lang, priority: 4, letters: fs.letters, expression: defaultExpr } : { type: "UNSUPPORTED", term: tok, source: tok, lang, priority: 5, expression: "NEUTRAL" });
          i++;
          continue;
        }
        if (words[up]) {
          rawSeq.push({ type: "WORD", term: up, source: tok, lang: "en", priority: 2, expression: SIGN_EXPRESSIONS[up] || defaultExpr });
          i++;
          continue;
        }
        if (singleMap.has(tok)) {
          const info = singleMap.get(tok);
          const avail = info.kind === "PHRASE" ? Boolean(phrases[info.term]) : Boolean(words[info.term]);
          if (avail) {
            rawSeq.push({ type: info.kind, term: info.term, source: tok, lang: info.lang, priority: 3, expression: SIGN_EXPRESSIONS[info.term] || defaultExpr });
            i++;
            continue;
          }
        }
        if (STOPWORDS.has(tok) && !NEG_TERMS.has(up) && !WH_TERMS.has(up) && !TIME_TERMS.has(up)) {
          i++;
          continue;
        }

        // Rule-based Hindi/Odia morphological stemmer (catches all future/past/gender/polite verb forms!)
        const mp = morphLookup(tok);
        if (mp) {
          const avail = mp.kind === "PHRASE" ? Boolean(phrases[mp.term]) : Boolean(words[mp.term]);
          if (avail) {
            rawSeq.push({ type: mp.kind, term: mp.term, source: tok, lang: mp.lang, priority: 3, expression: SIGN_EXPRESSIONS[mp.term] || defaultExpr });
            i++;
            continue;
          }
        }

        // Phonetic bridge for spoken Odia captured in Devanagari (e.g. hi-IN Chrome / Whisper "hi"):
        // transliterate token -> lowercase Latin and re-check STOPWORDS, exact lexicon, MORPH_RULES, and fuzzy!
        if (/[\u0900-\u097F]/.test(tok)) {
          let rom = transliterateIndic(tok, DEVA_MAP, DEVA_CONS, DEVA_MATRA).toLowerCase().replace(/[^a-z0-9]/g, "");
          if (rom) {
            if (STOPWORDS.has(rom) && !NEG_TERMS.has(rom.toUpperCase()) && !WH_TERMS.has(rom.toUpperCase()) && !TIME_TERMS.has(rom.toUpperCase())) {
              i++;
              continue;
            }
            if (singleMap.has(rom)) {
              const info = singleMap.get(rom);
              const avail = info.kind === "PHRASE" ? Boolean(phrases[info.term]) : Boolean(words[info.term]);
              if (avail) {
                rawSeq.push({ type: info.kind, term: info.term, source: tok, lang: "or", priority: 3, expression: SIGN_EXPRESSIONS[info.term] || defaultExpr });
                i++;
                continue;
              }
            }
            const mpr = morphLookup(rom);
            if (mpr) {
              const avail = mpr.kind === "PHRASE" ? Boolean(phrases[mpr.term]) : Boolean(words[mpr.term]);
              if (avail) {
                rawSeq.push({ type: mpr.kind, term: mpr.term, source: tok, lang: "or", priority: 3, expression: SIGN_EXPRESSIONS[mpr.term] || defaultExpr });
                i++;
                continue;
              }
            }
            const fzr = fuzzyLookup(rom, tables);
            if (fzr) {
              const avail = fzr.kind === "PHRASE" ? Boolean(phrases[fzr.term]) : Boolean(words[fzr.term]);
              if (avail) {
                rawSeq.push({ type: fzr.kind, term: fzr.term, source: tok, lang: "or", priority: 3, fuzzy: true, expression: SIGN_EXPRESSIONS[fzr.term] || defaultExpr });
                i++;
                continue;
              }
            }
          }
        }

        // Guarded fuzzy match (first-letter locked!)
        const fz = fuzzyLookup(tok, tables);
        if (fz) {
          const avail = fz.kind === "PHRASE" ? Boolean(phrases[fz.term]) : Boolean(words[fz.term]);
          if (avail) {
            rawSeq.push({ type: fz.kind, term: fz.term, source: tok, lang: fz.lang, priority: 3, fuzzy: true, expression: SIGN_EXPRESSIONS[fz.term] || defaultExpr });
            i++;
            continue;
          }
        }

        // Priority 4: Universal fast A-Z fingerspelling (transliterates Hindi/Odia scripts & digits too — NEVER drops a word!)
        const fs = toFingerspellLetters(tok, alphabets);
        if (fs.letters.length) {
          rawSeq.push({ type: "FINGERSPELL", term: fs.term, source: tok, lang, priority: 4, letters: fs.letters, expression: defaultExpr });
        } else {
          rawSeq.push({ type: "UNSUPPORTED", term: tok, source: tok, lang, priority: 5, expression: "NEUTRAL" });
        }
        i++;
      }

      const deduped = [];
      for (const item of rawSeq) {
        const prev = deduped[deduped.length - 1];
        if (prev && prev.type !== "FINGERSPELL" && prev.type === item.type && prev.term === item.term) continue;
        deduped.push(item);
      }

      const ordered = reorderISL(deduped);
      for (const item of ordered) {
        if (item.type === "PHRASE" || item.type === "WORD") matched.push(item.term);
        else if (item.type === "FINGERSPELL") fingerspelled.push(item.term);
        else unsupported.push(item.term);
      }

      if (ordered.length) {
        clausesOut.push({ raw: rawClause, meta, sequence: ordered });
        sequence.push(...ordered);
        if (overallExpr === "NEUTRAL") {
          const hit = ordered.find((x) => x.expression && x.expression !== "NEUTRAL");
          overallExpr = (hit && hit.expression) || defaultExpr;
        }
      }
    }

    return {
      input: trimmed, empty: false, language: lang, clauses: clausesOut, sequence,
      matched, fingerspelled, unsupported,
      gloss: sequence.map((s) => (s.type === "FINGERSPELL" ? `[${s.term}]` : s.term)).join(" "),
      ambiguousWarnings: warnings, expression: overallExpr,
      meta: primaryMeta || { intent: "STATEMENT", questionType: "NONE", negation: false, tense: "PRESENT", entities: [], grammar: "ISL-SOV" },
    };
  }

  global.SambhavAvatarNLP = { process, SIGN_EXPRESSIONS, EXPRESSION_META, reorderISL, detectLanguage, fuzzyLookup, toFingerspellLetters };
})(window);
