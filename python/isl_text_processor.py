#!/usr/bin/env python3
"""
Multilingual NLP-to-ISL Pipeline (English + Hindi + Odia -> Strict ISL Grammar)
-------------------------------------------------------------------------------
Matches assets/js/nlp-isl.js with filler stripping, Indian-accent phonetic
normalization, guarded Levenshtein fuzzy spell-correction, and strict ISL
grammar ordering (GREETING -> TIME -> SUBJECT -> OBJECT -> VERB -> NEG -> WH).
"""
import json
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
API_BASE = "http://localhost/sambhav-avatar/api"
LEX_PATH = ROOT / "database" / "multilingual_lexicon.json"

WORD_FIX = {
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
}

FILLERS = {
    "um", "umm", "ummm", "uh", "uhh", "uhhh", "er", "erm", "ah", "ahh", "hmm", "hmmm",
    "eh", "oh", "ohh", "hm", "actually", "basically", "literally", "like", "matlab",
    "मतलब", "अरे", "माने", "mane", "ଆରେ",
}

STOPWORDS = {
    "a", "an", "the", "is", "am", "are", "to", "of", "at", "in", "on", "for",
    "be", "been", "being", "was", "were", "do", "does", "did", "will", "shall", "would",
    "could", "should", "have", "has", "had", "having", "taken", "take", "takes", "taking",
    "got", "get", "gets", "getting", "just", "really", "very", "kindly", "please", "it",
    "its", "this", "that", "these", "those", "your", "yours", "his", "her", "their", "our",
    "s", "there", "here", "my", "with", "without", "by", "from", "as", "so", "and", "or",
    "but", "we", "too", "also", "then", "than", "even", "only", "still", "already", "much",
    "many", "more", "some", "any", "all", "both", "each", "every", "about", "into", "onto",
    "over", "under", "after", "before", "again", "such", "may", "might", "must",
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
    "करूंगा", "करूंगी", "करूँगा", "करूँगी", "करेंगे", "करेगा", "करेगी", "करोगे", "करना", "करने", "करो", "करता", "करती", "करते",
    "पास", "लगी", "लगा", "लगे", "सब", "कुछ", "कोई", "बहुत", "थोड़ा", "तो", "ने",
    "का", "की", "के", "को", "में", "से", "पे", "पर", "भी", "और", "यह", "वह", "एक", "जी",
    "achhi", "achi", "achanti", "achhanti", "thila", "thili", "thile", "ku", "re", "ru",
    "pai", "pain", "ebam", "o", "gote", "se", "eha", "hela", "hei", "heigala", "heichi",
    "hauchhi", "hauchi", "karuchi", "karuchhi", "kariba", "kari", "karila", "karili",
    "laguchi", "lagila", "kichhi", "kichi", "tike", "bhi", "ta", "ti", "te", "katha",
    "pakhare", "pakhaku", "kouthi", "kauthi", "puni", "auri", "kintu", "tahele", "madhya", "matra",
    "pass", "samne", "wapas", "kiske", "lene", "lena", "de", "lo", "andar", "bahar",
    "kripya", "thodi", "baat", "pehle", "baad", "bana", "banane", "dikhane", "dikhana",
    "saha", "saath", "sath", "karan", "asuchanti", "pare", "chalu", "milne", "milna", "milo", "mil",
    "see", "saw", "seen", "near", "outside", "inside", "can", "feeling", "feel", "felt",
    "meet", "met", "behind", "front", "beside", "toward", "towards", "away", "back", "together", "alone",
    "ଅଛି", "ଅଛନ୍ତି", "ଅଛ", "ଥିଲା", "ଥିଲି", "ଥିଲେ", "ରେ", "କୁ", "ରୁ", "ପାଇଁ", "ଏବଂ", "ଓ",
    "ଗୋଟେ", "ସେ", "ଏହା", "ହେଲା", "ହୋଇ", "କିଛି", "ସବୁ", "ଟିକେ", "ବହୁତ", "ଲାଗୁଛି", "ଲାଗିଲା", "ପାଖକୁ", "ପାଖରେ", "ନିକଟକୁ",
    "କରିବି", "କରିବୁ", "କରିବେ", "କରୁଛି", "କରିଛି", "କରିବା", "କରି",
}

FUZZY_BLOCKLIST = {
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
}

GREET_ACK = {"NAMASTE", "HELLO", "BYE", "WELCOME", "GOOD MORNING", "GOOD AFTERNOON", "THANK YOU", "SORRY", "YES"}
TIME_TERMS = {"TIME", "YESTERDAY", "TOMORROW", "TODAY", "TONIGHT", "MORNING", "AFTERNOON", "EVENING", "NIGHT", "NOW", "LATER", "SOON"}
SUBJECTS = {"I", "ME", "YOU", "HE", "SHE", "WE", "THEY", "PERSON"}
KNOWN_VERBS = {
    "GO", "WANT", "UNDERSTAND", "WAIT",
    "EAT", "DRINK", "READ", "WRITE", "PLAY", "BUY", "LIKE", "LOVE", "NEED", "HELP",
    "SEE", "WATCH", "COME", "RUN", "SLEEP", "STUDY", "WORK", "MAKE", "GIVE", "TAKE",
    "OPEN", "CLOSE", "TEACH", "LEARN", "SPEAK", "HEAR", "LISTEN", "DRIVE", "CALL",
    "MEET", "FIND", "KNOW", "THINK", "FEEL", "CLEAN", "COOK", "WALK", "SING", "DANCE",
    "ASK", "TELL", "SAY", "STOP", "START", "SIT", "STAND", "BRING", "SEND",
}
WH_TERMS = {"WHAT", "HOW", "WHERE", "WHEN", "WHO", "WHY", "WHICH"}
NEG_TERMS = {"DONT", "NO", "NOT", "NEVER", "NOBODY", "NOTHING", "CANNOT"}
YN_AUX = {"DO", "DOES", "DID", "IS", "ARE", "AM", "CAN", "COULD", "WILL", "WOULD", "SHOULD", "KYA", "क्या"}
PAST_WORDS = {"YESTERDAY", "AGO", "LAST", "WAS", "WERE", "DID", "WENT", "CAME", "ATE", "DRANK", "UNDERSTOOD", "WANTED", "WAITED", "कल", "ଗତକାଲି"}
FUTURE_WORDS = {"TOMORROW", "WILL", "SHALL", "NEXT", "SOON", "LATER", "ଆସନ୍ତାକାଲି"}
MONTHS = {"JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"}

AMBIGUOUS_PATTERNS = [
    (r"\bsaw her duck\b", "Ambiguous: 'duck' could mean the bird or lowering her head."),
    (r"\braining cats and dogs\b", "Idiom detected: means 'raining very heavily'."),
    (r"\bbreak a leg\b", "Idiom detected: means 'good luck'."),
    (r"\bfeeling blue\b", "Idiom detected: means 'feeling sad'."),
    (r"\bneed a hand\b", "Idiom detected: means 'need help'."),
    (r"\bgoing to the bank\b", "Ambiguous: 'bank' could mean financial bank or riverbank."),
]

SIGN_EXPRESSIONS = {
    "NAMASTE": "HAPPY", "HELLO": "HAPPY", "WELCOME": "HAPPY", "THANK YOU": "HAPPY",
    "GOOD": "HAPPY", "GOOD MORNING": "HAPPY", "GOOD AFTERNOON": "HAPPY",
    "YES": "HAPPY", "CORRECT": "HAPPY", "UNDERSTAND": "HAPPY",
    "ARE YOU FINE": "QUESTION_WH", "WHAT": "QUESTION_WH", "WHAT IS YOUR NAME": "QUESTION_WH", "HOW": "QUESTION_WH",
    "SORRY": "SAD", "BAD": "SAD",
    "WRONG": "NEGATIVE", "NO": "NEGATIVE", "DONT": "NEGATIVE", "DONT UNDERSTAND": "NEGATIVE",
}


def collapse_repeats(s: str) -> str:
    return re.sub(r"([a-z])\1+", r"\1", s)


def phonetic_key(s: str) -> str:
    if not re.fullmatch(r"[a-z]+", s):
        return s
    s = s.replace("ph", "f").replace("bh", "b").replace("dh", "d").replace("th", "t")
    s = s.replace("kh", "k").replace("gh", "g").replace("sh", "s").replace("zh", "j")
    s = s.replace("chh", "c").replace("ch", "c").replace("aa", "a").replace("ee", "i").replace("oo", "u")
    s = s.replace("w", "v").replace("z", "j").replace("q", "k")
    s = re.sub(r"c([ei])", r"s\1", s).replace("c", "k")
    return re.sub(r"(.)\1+", r"\1", s)


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if abs(len(a) - len(b)) > 2:
        return 99
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + (0 if ca == cb else 1)))
        prev = curr
    return prev[-1]


def build_tables():
    lex = json.loads(LEX_PATH.read_text(encoding="utf-8")) if LEX_PATH.exists() else {"phrases": {}, "words": {}}
    multi_map, single_map, phonetic_map, fuzzy_pool = {}, {}, {}, []

    def reg(kind, term, lang, variant):
        norm = re.sub(r"\s+", " ", re.sub(r'[.,!?;:"()।]', " ", variant.lower().replace("'", "").replace("’", ""))).strip()
        if not norm:
            return
        entry = {"term": term, "kind": kind, "lang": lang}
        if " " in norm:
            multi_map.setdefault(norm, entry)
        elif norm not in single_map:
            single_map[norm] = entry
            if re.fullmatch(r"[a-z]+", norm) and len(norm) >= 4:
                fuzzy_pool.append((norm, entry))
                pk = phonetic_key(norm)
                if len(pk) >= 4:
                    phonetic_map.setdefault(pk, entry)

    for term, langs in lex.get("phrases", {}).items():
        reg("PHRASE", term, "en", term)
        for lang, arr in langs.items():
            for v in arr:
                reg("PHRASE", term, lang, v)
    for term, langs in lex.get("words", {}).items():
        reg("WORD", term, "en", term)
        for lang, arr in langs.items():
            for v in arr:
                reg("WORD", term, lang, v)

    multi_keys = sorted(multi_map.keys(), key=lambda k: len(k.split()), reverse=True)
    return multi_map, single_map, phonetic_map, fuzzy_pool, multi_keys


def fuzzy_lookup(tok, single_map, phonetic_map, fuzzy_pool):
    if not re.fullmatch(r"[a-z]+", tok) or len(tok) < 4 or tok in FUZZY_BLOCKLIST:
        return None
    col = collapse_repeats(tok)
    if col in single_map:
        return single_map[col]
    pk = phonetic_key(tok)
    if len(pk) >= 4 and pk in phonetic_map:
        return phonetic_map[pk]
    if len(tok) < 5:
        return None
    max_d = 2 if len(tok) >= 7 else 1
    best_d, best = max_d + 1, None
    for cand, info in fuzzy_pool:
        if cand[0] != tok[0]:
            continue
        if abs(len(cand) - len(tok)) > max_d:
            continue
        d = levenshtein(tok, cand)
        if d < best_d:
            best_d, best = d, info
            if d == 1:
                break
    return best


def load_dictionary(api_base: str = API_BASE) -> dict:
    try:
        with urllib.request.urlopen(f"{api_base}/dictionary.php", timeout=2) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("success"):
                return {
                    "phrases": {i["term"].upper(): True for i in data["items"] if i["category"] == "PHRASE"},
                    "words": {i["term"].upper(): True for i in data["items"] if i["category"] == "WORD"},
                    "alphabets": {i["term"].upper(): True for i in data["items"] if i["category"] == "ALPHABET"},
                }
    except Exception:
        pass
    phrases, words, alphabets = {}, {}, {}
    seed_p = ROOT / "database" / "seed_dictionary.json"
    if seed_p.exists():
        seed = json.loads(seed_p.read_text(encoding="utf-8"))
        alphabets.update({k.upper(): True for k in seed.get("alphabets", {})})
        words.update({k.upper(): True for k in seed.get("words", {})})
        phrases.update({k.upper(): True for k in seed.get("phrases", {})})
    cust_p = ROOT / "database" / "custom_signs.json"
    if cust_p.exists():
        cust = json.loads(cust_p.read_text(encoding="utf-8"))
        for term, meta in cust.items():
            if meta.get("category") == "PHRASE":
                phrases[term.upper()] = True
            else:
                words[term.upper()] = True
    return {"phrases": phrases, "words": words, "alphabets": alphabets}


def detect_language(raw: str) -> str:
    has_or = bool(re.search(r"[\u0B00-\u0B7F]", raw))
    has_hi = bool(re.search(r"[\u0900-\u097F]", raw))
    has_en = bool(re.search(r"[A-Za-z]", raw))
    if (has_or + has_hi + has_en) > 1:
        return "mixed"
    return "or" if has_or else ("hi" if has_hi else "en")


def split_clauses(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?;।])|\b(?:because|and then|but)\b", text.strip(), flags=re.I)
    return [p.strip() for p in parts if p.strip()]


def tokenize_clause(raw_clause: str) -> list[str]:
    rough = re.sub(r'[.,!?;:"()।]', " ", raw_clause).strip().split()
    out = []
    for orig in rough:
        low = orig.lower()
        no_apos = low.replace("'", "").replace("’", "")
        if low in FILLERS or no_apos in FILLERS:
            continue
        if low in WORD_FIX:
            out.extend(WORD_FIX[low].split())
        elif no_apos in WORD_FIX:
            out.extend(WORD_FIX[no_apos].split())
        elif no_apos:
            out.append(no_apos)
    return out


MORPH_RULES = [
    (re.compile(r"^(?:jaa?y?|jae|chala?|chal(?:t|u|e|i|o|n)|nikl|nikal|pahunch|pohonch)(?:a|aa|e|i|o|u|unga|ungi|oonga|oongi|yunga|yungi|enge|ega|egi|oge|ogi|ta|ti|te|na|ne|ni|iya|iye|lo|li|g)?$"), "GO", "WORD", "hi"),
    (re.compile(r"^(?:जा|चल|निकल|पहुंच|पहुँच)"), "GO", "WORD", "hi"),
    (re.compile(r"^(?:jib(?:i|u|e|a|aku)?|jauc+h(?:i|u|anti)?|gal(?:a|i|u|e|ani)?)$"), "GO", "WORD", "or"),
    (re.compile(r"^(?:ଯା|ଯି|ଗଲ)"), "GO", "WORD", "or"),
    (re.compile(r"^kha+(?:a|e|i|o|u|ya|yi|ye|na|ne|ni|ta|ti|te|unga|ungi|oonga|oongi|yega|yegi|yenge|enge|ega|egi|oge|ogi|lo|li|le|ke|kar|c+hi|c+hu|c+hanti|la|lu|li|le|ba|bi|bu|be|baku)?$"), "FOOD", "WORD", "hi"),
    (re.compile(r"^(?:खा|भूख|भोज|नाश्त)"), "FOOD", "WORD", "hi"),
    (re.compile(r"^(?:bhu+kh?|bho+kh?)(?:a|i|e|la|lag)?$"), "FOOD", "WORD", "hi"),
    (re.compile(r"^(?:ଖା|ଭୋକ|ଭାତ)"), "FOOD", "WORD", "or"),
    (re.compile(r"^(?:sama?jh)(?:a|e|i|o|u|na|ne|ni|ta|ti|te|unga|ungi|ega|egi|enge|oge|ogi|lo|li|le|kar)?$"), "UNDERSTAND", "WORD", "hi"),
    (re.compile(r"^(?:समझ)"), "UNDERSTAND", "WORD", "hi"),
    (re.compile(r"^bujh(?:i(?:bi|bu|be|ba|li|lu|la|le|gali|galu|gala|gale|chhi|chi|chu|chhu|anti|parili|parilu|parila|parile)|a|e|o|u)$"), "UNDERSTAND", "WORD", "or"),
    (re.compile(r"^ବୁଝ(?:ିବି|ିବୁ|ିବେ|ିବା|ିଲି|ିଲୁ|ିଲ|ିଲେ|ିଗଲି|ିଗଲୁ|ିଗଲା|ୁଛି|ୁଛୁ|ୁଛନ୍ତି)"), "UNDERSTAND", "WORD", "or"),
    (re.compile(r"^(?:ruk|thahr|thair|tham)(?:a|e|i|o|u|na|ne|ni|ta|ti|te|unga|ungi|ega|egi|enge|oge|ogi|iye|ja|jao|jaiye)?$"), "WAIT", "WORD", "hi"),
    (re.compile(r"^(?:रुक|ठहर|थम)"), "WAIT", "WORD", "hi"),
    (re.compile(r"^(?:ruh(?:a|o|u|antu)|rahib(?:a|i|u|e)|apeks?hya?)$"), "WAIT", "WORD", "or"),
    (re.compile(r"^(?:ରୁହ|ରହିବ|ଅପେକ୍ଷା)"), "WAIT", "WORD", "or"),
    (re.compile(r"^(?:chah|chaah)(?:a|e|i|o|u|iye|ie|eye|ta|ti|te|unga|ungi|ega|egi|enge|oge|ogi)?$"), "WANT", "WORD", "hi"),
    (re.compile(r"^(?:चाह|जरूर|ज़रूर|मांग|माँग)"), "WANT", "WORD", "hi"),
    (re.compile(r"^(?:dorka?r|darka?r|ଚାହ|ଦରକ|ଦର୍କ)"), "WANT", "WORD", "or"),
    (re.compile(r"^(?:डॉक्टर|हॉस्पिटल|अस्पताल|दवा|इलाज|ଡାକ୍ତର|ଔଷଧ|ହସ୍ପିଟାଲ)"), "HOSPITAL", "WORD", "hi"),
    (re.compile(r"^(?:घर|ଘର)"), "HOME", "WORD", "hi"),
    (re.compile(r"^(?:स्कूल|कॉलेज|यूनिवर्सिटी|विद्यालय|महाविद्यालय|विश्वविद्यालय|कोचिंग|ପଢ଼|ସ୍କୁଲ|କଲେଜ|ବିଦ୍ୟାଳୟ|ୟୁନିଭର୍ସିଟି)"), "I AM GOING TO SCHOOL", "PHRASE", "hi"),
]


def morph_lookup(tok: str):
    for rx, term, kind, lang in MORPH_RULES:
        if rx.search(tok):
            return {"term": term, "kind": kind, "lang": lang}
    return None


def reorder_isl(seq: list[dict]) -> list[dict]:
    if not seq:
        return seq
    has_school = any(x["type"] == "PHRASE" and x["term"] == "I AM GOING TO SCHOOL" for x in seq)
    cleaned = [x for x in seq if not (has_school and x["type"] == "WORD" and x["term"] in {"I", "GO"})]
    if any(x["term"] in {"UNDERSTAND", "DONT UNDERSTAND", "WAIT"} for x in cleaned):
        tmp = []
        for x in cleaned:
            if x["type"] == "WORD" and x["term"] == "GO" and tmp and tmp[-1]["term"] in {"UNDERSTAND", "DONT UNDERSTAND", "WAIT"}:
                continue
            tmp.append(x)
        cleaned = tmp

    def dedup(arr):
        out = []
        for item in arr:
            if out and out[-1]["type"] == item["type"] and out[-1]["term"] == item["term"]:
                continue
            out.append(item)
        return out

    cleaned = dedup(cleaned)
    if len(cleaned) <= 1:
        return cleaned
    if any(x["type"] == "PHRASE" and x["term"] in {"WHAT IS YOUR NAME", "ARE YOU FINE", "I AM GOING TO SCHOOL"} for x in cleaned):
        return cleaned
    b_greet, b_time, b_subj, b_obj, b_verb, b_neg, b_wh = [], [], [], [], [], [], []
    for item in cleaned:
        t = item["term"].upper()
        if item["type"] == "PHRASE" and item["term"] == "DONT UNDERSTAND":
            b_verb.append(item)
        elif t in GREET_ACK:
            b_greet.append(item)
        elif t in TIME_TERMS:
            b_time.append(item)
        elif t in WH_TERMS:
            b_wh.append(item)
        elif t in NEG_TERMS:
            b_neg.append(item)
        elif t in SUBJECTS:
            b_subj.append(item)
        elif t in KNOWN_VERBS:
            b_verb.append(item)
        else:
            b_obj.append(item)
    return dedup(b_greet + b_time + b_subj + b_obj + b_verb + b_neg + b_wh)


def process_text(text: str, dictionary: dict) -> dict:
    trimmed = (text or "").strip()
    if not trimmed:
        return {
            "input": "", "empty": True, "language": "en", "clauses": [], "sequence": [],
            "matched": [], "fingerspelled": [], "unsupported": [], "gloss": "",
            "ambiguousWarnings": [], "expression": "NEUTRAL",
            "meta": {"intent": "EMPTY", "questionType": "NONE", "negation": False, "tense": "PRESENT", "entities": [], "grammar": "ISL-SOV"},
        }

    multi_map, single_map, phonetic_map, fuzzy_pool, multi_keys = build_tables()
    phrases, words, alphabets = dictionary.get("phrases", {}), dictionary.get("words", {}), dictionary.get("alphabets", {})
    lang = detect_language(trimmed)
    warnings = [msg for pat, msg in AMBIGUOUS_PATTERNS if re.search(pat, trimmed, re.I)]

    clauses_out, sequence, matched, fingerspelled, unsupported = [], [], [], [], []
    overall_expr = "NEUTRAL"
    primary_meta = None

    for raw_clause in split_clauses(trimmed):
        tokens = tokenize_clause(raw_clause)
        if not tokens:
            continue
        upper_tokens = [t.upper() for t in tokens]
        has_q = "?" in raw_clause
        has_ex = "!" in raw_clause
        has_neg = any((t.upper() in NEG_TERMS or t in {"nahi", "nahin", "mat", "नहीं", "नाहीं", "ନାହିଁ", "ନା"}) for t in tokens)
        has_wh = any((t.upper() in WH_TERMS or t in {"kya", "kaise", "क्या", "कैसे", "କଣ", "କେମିତି"}) for t in tokens)
        qtype = "WH_QUESTION" if has_wh else ("YN_QUESTION" if (has_q or (upper_tokens and upper_tokens[0] in YN_AUX)) else "NONE")
        tense = "PAST" if any(t in PAST_WORDS for t in upper_tokens) else ("FUTURE" if any(t in FUTURE_WORDS for t in upper_tokens) else "PRESENT")
        intent = "QUESTION" if qtype != "NONE" else ("EXCLAMATION" if has_ex else ("POLITE_REQUEST" if re.search(r"\b(please|kindly)\b", raw_clause, re.I) else ("COMMAND" if tokens[0] in {"wait", "go", "ruko", "ruha", "jao", "jaa"} else "STATEMENT")))
        entities = []
        for ei, ut in enumerate(upper_tokens):
            if re.fullmatch(r"\d{7,}", ut):
                entities.append({"type": "PHONE", "value": ut})
            elif re.fullmatch(r"\d{1,2}:\d{2}", ut):
                entities.append({"type": "TIME", "value": ut})
            elif ut.isdigit():
                entities.append({"type": "NUMBER", "value": ut})
            elif ut in MONTHS:
                entities.append({"type": "DATE", "value": ut})
            elif ei >= 3 and upper_tokens[ei - 3:ei] == ["MY", "NAME", "IS"]:
                entities.append({"type": "PERSON_NAME", "value": ut})
        name_vals = {e["value"].lower() for e in entities if e["type"] == "PERSON_NAME"}
        default_expr = "NEGATIVE" if has_neg else ("QUESTION_WH" if qtype == "WH_QUESTION" else ("QUESTION_YN" if qtype == "YN_QUESTION" else ("EMPHATIC" if has_ex else "NEUTRAL")))
        meta = {"intent": intent, "questionType": qtype, "negation": has_neg, "tense": tense, "entities": entities, "language": lang, "grammar": "ISL-SOV", "defaultExpression": default_expr}
        if primary_meta is None:
            primary_meta = meta

        raw_seq, i = [], 0
        while i < len(tokens):
            hit_p = False
            for mk in multi_keys:
                mt = mk.split()
                if tokens[i:i + len(mt)] == mt:
                    info = multi_map[mk]
                    avail = (info["term"] in phrases) if info["kind"] == "PHRASE" else (info["term"] in words)
                    if avail:
                        raw_seq.append({"type": info["kind"], "term": info["term"], "source": mk, "lang": info["lang"], "priority": 1, "expression": SIGN_EXPRESSIONS.get(info["term"], default_expr)})
                        i += len(mt)
                        hit_p = True
                        break
            if hit_p:
                continue

            tok, up = tokens[i], upper_tokens[i]
            if tok in {"do", "did", "does"} and i + 1 < len(tokens) and tokens[i + 1] == "not" and "DONT" in words:
                raw_seq.append({"type": "WORD", "term": "DONT", "source": f"{tok} not", "lang": "en", "priority": 1, "expression": "NEGATIVE"})
                i += 2
                continue
            if tok in name_vals:
                letters = [ch for ch in up if ch in alphabets]
                raw_seq.append({"type": "FINGERSPELL", "term": up, "source": tok, "lang": lang, "priority": 4, "letters": letters, "expression": default_expr} if letters else {"type": "UNSUPPORTED", "term": tok, "source": tok, "lang": lang, "priority": 5, "expression": "NEUTRAL"})
                i += 1
                continue
            if up in words:
                raw_seq.append({"type": "WORD", "term": up, "source": tok, "lang": "en", "priority": 2, "expression": SIGN_EXPRESSIONS.get(up, default_expr)})
                i += 1
                continue
            if tok in single_map:
                info = single_map[tok]
                avail = (info["term"] in phrases) if info["kind"] == "PHRASE" else (info["term"] in words)
                if avail:
                    raw_seq.append({"type": info["kind"], "term": info["term"], "source": tok, "lang": info["lang"], "priority": 3, "expression": SIGN_EXPRESSIONS.get(info["term"], default_expr)})
                    i += 1
                    continue
            if tok in STOPWORDS and up not in NEG_TERMS and up not in WH_TERMS and up not in TIME_TERMS:
                i += 1
                continue

            mp = morph_lookup(tok)
            if mp:
                avail = (mp["term"] in phrases) if mp["kind"] == "PHRASE" else (mp["term"] in words)
                if avail:
                    raw_seq.append({"type": mp["kind"], "term": mp["term"], "source": tok, "lang": mp["lang"], "priority": 3, "expression": SIGN_EXPRESSIONS.get(mp["term"], default_expr)})
                    i += 1
                    continue

            fz = fuzzy_lookup(tok, single_map, phonetic_map, fuzzy_pool)
            if fz:
                avail = (fz["term"] in phrases) if fz["kind"] == "PHRASE" else (fz["term"] in words)
                if avail:
                    raw_seq.append({"type": fz["kind"], "term": fz["term"], "source": tok, "lang": fz["lang"], "priority": 3, "fuzzy": True, "expression": SIGN_EXPRESSIONS.get(fz["term"], default_expr)})
                    i += 1
                    continue

            letters = [ch for ch in up if ch in alphabets]
            if letters:
                raw_seq.append({"type": "FINGERSPELL", "term": up, "source": tok, "lang": lang, "priority": 4, "letters": letters, "expression": default_expr})
            else:
                raw_seq.append({"type": "UNSUPPORTED", "term": tok, "source": tok, "lang": lang, "priority": 5, "expression": "NEUTRAL"})
            i += 1

        deduped = []
        for item in raw_seq:
            if deduped and deduped[-1]["type"] != "FINGERSPELL" and deduped[-1]["type"] == item["type"] and deduped[-1]["term"] == item["term"]:
                continue
            deduped.append(item)

        ordered = reorder_isl(deduped)
        for item in ordered:
            if item["type"] in {"PHRASE", "WORD"}:
                matched.append(item["term"])
            elif item["type"] == "FINGERSPELL":
                fingerspelled.append(item["term"])
            else:
                unsupported.append(item["term"])

        if ordered:
            clauses_out.append({"raw": raw_clause, "meta": meta, "sequence": ordered})
            sequence.extend(ordered)
            if overall_expr == "NEUTRAL":
                overall_expr = next((x["expression"] for x in ordered if x["expression"] != "NEUTRAL"), default_expr)

    return {
        "input": trimmed, "empty": False, "language": lang, "clauses": clauses_out, "sequence": sequence,
        "matched": matched, "fingerspelled": fingerspelled, "unsupported": unsupported,
        "gloss": " ".join(f"[{s['term']}]" if s["type"] == "FINGERSPELL" else s["term"] for s in sequence),
        "ambiguousWarnings": warnings, "expression": overall_expr,
        "meta": primary_meta or {},
    }


if __name__ == "__main__":
    sample = " ".join(sys.argv[1:]) or "um helo! I understnd water"
    print(json.dumps(process_text(sample, load_dictionary()), indent=2, ensure_ascii=False))
