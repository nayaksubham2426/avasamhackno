#!/usr/bin/env python3
"""
100% Offline Pre-Trained Multilingual Semantic Matcher (multilingual-e5-small ONNX)
-----------------------------------------------------------------------------------
Uses the open-source pre-trained Transformer `Xenova/multilingual-e5-small`
(100+ languages including Odia, Hindi, and English!) via onnxruntime + tokenizers
with ZERO PyTorch overhead (~113 MB model, ~200 MB RAM, laptop & Raspberry Pi ready).

Why this beats hardcoded phrase lists:
  - Matches *meaning* semantically across English, Hindi, Devanagari, Odia script,
    and Romanized/misspelled local speech — even for sentences NEVER listed before!
  - Pre-computes normalized concept prototypes once into `e5_concepts.npz` (<50 KB).
"""
import json
import pathlib
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
E5_DIR = ROOT / "python" / "models" / "e5_small_onnx"
MODEL_ONNX = E5_DIR / "onnx" / "model_quantized.onnx"
TOKENIZER_JSON = E5_DIR / "tokenizer.json"
CACHE_NPZ = ROOT / "python" / "models" / "e5_concepts.npz"

# Rich multilingual semantic anchors per ISL concept (English + Hindi + Odia meaning)
CONCEPT_DESCRIPTIONS = {
    "GOOD MORNING": "good morning, morning greeting, शुभ प्रभात, सुप्रभात, ଶୁଭ ସକାଳ, ଶୁଭ ପ୍ରଭାତ, subh prabhat, subha sakala",
    "GOOD AFTERNOON": "good afternoon, noon greeting, शुभ दोपहर, ଶୁଭ ଅପରାହ୍ନ, ଶୁଭ ମଧ୍ୟାହ୍ନ, subh dopahar",
    "THANK YOU": "thank you, thanks, grateful, appreciate, धन्यवाद, शुक्रिया, ଧନ୍ୟବାଦ, dhanyawad, shukriya, dhanyabad",
    "ARE YOU FINE": "are you fine, how are you, are you okay, how is it going, आप कैसे हैं, आप ठीक हो ना, तुम कैसे हो, ଆପଣ କେମିତି ଅଛନ୍ତି, ଆପଣ ଭଲ ଅଛନ୍ତି କି, aap thik ho na, kaise ho, kemiti achanti",
    "DONT UNDERSTAND": "i do not understand, cannot understand, confused, unclear, no idea, समझ नहीं आया, मुझे समझ नहीं आ रहा, ମୁଁ ବୁଝିଲି ନାହିଁ, ବୁଝି ପାରୁନି, samajh nahi aaya, bujhili nahi",
    "WHAT IS YOUR NAME": "what is your name, who are you, tell me your name, आपका नाम क्या है, तुम्हारा नाम क्या है, ଆପଣଙ୍କ ନାମ କଣ, ଆପଣଙ୍କ ନାଁ କଣ, naam kya hai, nama kana",
    "I AM GOING TO SCHOOL": "i am going to school, college, university, coaching, education, study, class, मैं स्कूल जा रहा हूँ, कॉलेज, विद्यालय, ମୁଁ ସ୍କୁଲ ଯାଉଛି, କଲେଜ, ବିଦ୍ୟାଳୟ, school college university ja raha",
    "NAMASTE": "namaste, namaskar, pranam, respectful indian greeting, नमस्ते, नमस्कार, प्रणाम, ନମସ୍କାର, ପ୍ରଣାମ, ନମସ୍ତେ",
    "HELLO": "hello, hi, hey, greeting, हैलो, हेलो, हाय, ହେଲୋ, ହାଏ",
    "BYE": "goodbye, bye, see you later, farewell, अलविदा, बाय, फिर मिलेंगे, ବିଦାୟ, ବାଏ, ପୁଣି ଦେଖାହେବ",
    "WELCOME": "welcome, you are welcome, no problem, my pleasure, स्वागत है, कोई बात नहीं, ସ୍ୱାଗତ, କିଛି ଅସୁବିଧା ନାହିଁ",
    "SORRY": "sorry, forgive me, apologize, my mistake, excuse me, माफ़ कीजिए, माफ करो, क्षमा, କ୍ଷମା କରନ୍ତୁ, ଦୁଃଖିତ, ସରି",
    "FOOD": "food, eat, meal, hungry, starving, lunch, dinner, breakfast, खाना, भोजन, भूख लगी है, ଖାଦ୍ୟ, ଭାତ, ଖାଇବା, ଭୋକ ଲାଗୁଛି, khana, bhok",
    "WANT": "want, need, require, wish, would like, चाहिए, जरूरत है, ଦରକାର, ଚାହୁଁଛି, chahiye, darkar",
    "I": "i, myself, i am, मैं, मैंने, ମୁଁ, main, mu",
    "ME": "me, to me, mine, मुझे, मुझको, मेरा, ମୋତେ, ମୋର, mujhe, mote",
    "YOU": "you, yourself, your, आप, तुम, तू, ଆପଣ, ତୁମେ, aap, tum, apana",
    "GO": "go, going, leave, walk, depart, move, जाओ, जाना, जाऊंगा, चलो, ଯାଅ, ଯିବା, ଯାଉଛି, jana, jauchi",
    "HOME": "home, house, residence, apartment, room, hostel, घर, मकान, ଘର, ବାସସ୍ଥାନ, ghar",
    "PERSON": "person, people, human, friend, brother, sister, mother, father, family, teacher, व्यक्ति, इंसान, लोग, दोस्त, भाई, ଲୋକ, ବ୍ୟକ୍ତି, ମଣିଷ, ସାଙ୍ଗ",
    "TIME": "time, clock, hour, minute, when, now, today, tomorrow, yesterday, समय, वक्त, कितने बजे, कब, ସମୟ, ବେଳ, କେତେବେଳେ, ଏବେ",
    "HOSPITAL": "hospital, doctor, clinic, medicine, sick, fever, ill, health, pain, डॉक्टर, अस्पताल, दवा, बीमार, बुखार, ଡାକ୍ତରଖାନା, ଡାକ୍ତର, ହସ୍ପିଟାଲ, ଔଷଧ, ଜର",
    "WAIT": "wait, hold on, pause, stop, stay, one minute, रुको, रुकिए, इंतज़ार करो, ଟିକେ ରୁହନ୍ତୁ, ଅପେକ୍ଷା କର, ruko, ruha",
    "GOOD": "good, great, nice, fine, awesome, happy, well, अच्छा, बढ़िया, ठीक, खुश, ଭଲ, ବଢ଼ିଆ, ଖୁସି, accha, bhala",
    "BAD": "bad, awful, terrible, sad, unhappy, upset, angry, बुरा, खराब, दुखी, ଖରାପ, ଦୁଃଖୀ, ମନ୍ଦ",
    "CORRECT": "correct, right, true, exact, accurate, सही, बिल्कुल सही, सच, ଠିକ୍, ସଠିକ୍, ସତ",
    "WRONG": "wrong, incorrect, false, mistake, error, गलत, झूठ, गलती, ଭୁଲ୍, ମିଛ, ଭୁଲ କଥା",
    "YES": "yes, yeah, sure, okay, agree, हाँ, जी हाँ, बिल्कुल, ହଁ, ଆଜ୍ଞା, ନିଶ୍ଚୟ",
    "NO": "no, nope, never, refuse, negative, नहीं, ना, ନା, ନାହିଁ, ନୁହେଁ",
    "DONT": "do not, don't, stop doing, forbidden, avoid, मत करो, मना है, କର ନାହିଁ, କରନି, ମନା",
    "UNDERSTAND": "understand, got it, comprehend, clear, i see, know, समझ गया, समझ आया, समझे, ବୁଝିଲି, ବୁଝିପାରିଲି, ବୁଝୁଛି",
    "WHAT": "what, which, what happened, क्या, क्या हुआ, କଣ, କଣ ହେଲା, kana",
    "HOW": "how, in what way, how to do, कैसे, किस तरह, କେମିତି, କିପରି, kemiti",
    "MUSIC": "music, song, singing, melody, dance, beat, soundtrack, संगीत, गाना, गीत, नाच, म्यूजिक, ସଙ୍ଗୀତ, ଗୀତ, ନାଚ, gaana, sangeet, geeta",
    "LOVE": "love, affection, heart, care, miss you, प्यार, प्रेम, मोहब्बत, दिल, ଭଲପାଇବା, ପ୍ରେମ, ହୃଦୟ, pyaar, bhalapaiba",
    "HAPPY": "happy, joy, smile, laugh, laughing, fun, enjoy, खुश, खुशी, हंसी, मजा, ଖୁସି, ହସ, ମଜା, khush, khusi",
    "SAD": "sad, cry, crying, tears, lonely, upset, दुखी, उदास, रोना, आंसू, ଦୁଃଖ, ଦୁଃଖୀ, କାନ୍ଦ, dukhi, kanda",
    "SLEEP": "sleep, sleeping, sleepy, tired, rest, nap, dream, सोना, नींद, थकान, आराम, ଶୋଇବା, ନିଦ, ବିଶ୍ରାମ, neend, soiba",
    "WATER": "water, drink, thirsty, thirst, tea, milk, juice, पानी, जल, प्यास, पीना, ପାଣି, ଶୋଷ, ପିଇବା, paani, pani",
    "FORGET": "forget, forgot, dont remember, भूल, भूल गया, याद नहीं, ଭୁଲିଗଲି, ମନେ ନାହିଁ, bhool, bhuli",
    "AGAIN": "again, repeat, once more, one more time, फिर से, दोबारा, ପୁଣି, ଆଉଥରେ, dobara, puni",
    "PLACE": "place, location, address, spot, where, जगह, स्थान, पता, ଜାଗା, ସ୍ଥାନ, jagah, jaga",
    "SHARE": "share, send, distribute, pass, शेयर, बांटना, भेजो, ସେୟାର, ବାଣ୍ଟିବା, bhejo",
    "BUSY": "busy, occupied, no time, व्यस्त, बिज़ी, समय नहीं, ବ୍ୟସ୍ତ, ସମୟ ନାହିଁ, vyast, byasta",
    "PLEASE": "please, kindly, request, कृपया, प्लीज़, ଦୟାକରି, ଅନୁରୋଧ, kripya, dayakari",
    "LEARN": "learn, learning, study, understand new skill, सीखना, सीख रहा, ଶିଖିବା, ଶିଖୁଛି, sikhna, sikhiba",
    "REMEMBER": "remember, recall, keep in mind, याद, याद है, याद रखना, ମନେ ଅଛି, ମନେ ରଖ, yaad, mane",
    "PAY ATTENTION": "pay attention, focus, concentrate, look straight, look here, ध्यान दो, ध्यान से, ଧ୍ୟାନ ଦିଅ, ସିଧା ଦେଖ, dhyan do",
    "WORK": "work, job, office, task, duty, काम, कार्य, नौकरी, ऑफिस, କାମ, ଅଫିସ, kaam, kama",
    "START": "start, begin, launch, turn on, शुरू, शुरू करो, आरंभ, ଆରମ୍ଭ କର, shuru, arambha",
}


def _mean_pool(last_hidden_state: np.ndarray, attention_mask: np.ndarray) -> np.ndarray:
    mask = np.expand_dims(attention_mask, -1).astype(np.float32)
    summed = np.sum(last_hidden_state * mask, axis=1)
    denom = np.clip(mask.sum(axis=1), 1e-9, None)
    emb = summed / denom
    norm = np.linalg.norm(emb, axis=1, keepdims=True)
    return emb / np.clip(norm, 1e-9, None)


class SemanticE5Matcher:
    def __init__(self):
        self.ready = False
        self.session = None
        self.tokenizer = None
        self.labels = []
        self.proto_matrix = None
        self._load()

    def _load(self):
        if not MODEL_ONNX.exists() or not TOKENIZER_JSON.exists():
            return
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(TOKENIZER_JSON))
        self.tokenizer.enable_truncation(max_length=64)
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        so = ort.SessionOptions()
        so.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(MODEL_ONNX), sess_options=so, providers=["CPUExecutionProvider"])
        self.input_names = {inp.name for inp in self.session.get_inputs()}

        if CACHE_NPZ.exists():
            data = np.load(str(CACHE_NPZ), allow_pickle=True)
            self.labels = [str(x) for x in data["labels"]]
            self.proto_matrix = data["matrix"].astype(np.float32)
        else:
            self.labels = sorted(CONCEPT_DESCRIPTIONS.keys())
            passages = [f"passage: {CONCEPT_DESCRIPTIONS[k]}" for k in self.labels]
            self.proto_matrix = self.encode(passages).astype(np.float32)
            np.savez_compressed(str(CACHE_NPZ), labels=np.array(self.labels, dtype=object), matrix=self.proto_matrix)
        self.ready = True

    def encode(self, texts):
        encs = self.tokenizer.encode_batch(texts)
        ids = np.array([e.ids for e in encs], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
        feeds = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self.input_names:
            feeds["token_type_ids"] = np.zeros_like(ids, dtype=np.int64)
        out = self.session.run(None, feeds)[0]
        return _mean_pool(out, mask)

    def predict(self, text: str, threshold: float = 0.805):
        if not self.ready:
            return None
        q = self.encode([f"query: {text.strip()}"])[0]
        sims = self.proto_matrix @ q
        order = np.argsort(sims)[::-1][:3]
        top3 = [{"concept": self.labels[i], "confidence": round(float(sims[i]), 4)} for i in order]
        best = top3[0]
        # Note: E5 cosine similarities cluster ~0.75-0.93; margin over 2nd best improves precision
        is_oov = best["confidence"] < threshold
        return {
            "concept": best["concept"] if not is_oov else None,
            "confidence": best["confidence"],
            "is_oov": is_oov,
            "top3": top3,
            "engine": "multilingual-e5-small-onnx",
        }
