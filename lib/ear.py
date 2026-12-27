"""Runs in the program's own Python: writes down what the user says, with Parakeet (sherpa-onnx). ear.py folder_of_the_engine folder_of_the_model. One line of JSON {"file": raw 16 kHz mono float32} in, one line out."""
import array, json, os, re, sys, wave
sys.path.insert(0, sys.argv[1])
import sherpa_onnx
M = sys.argv[2]
r = sherpa_onnx.OfflineRecognizer.from_transducer(encoder=os.path.join(M, "encoder.int8.onnx"), decoder=os.path.join(M, "decoder.int8.onnx"), joiner=os.path.join(M, "joiner.int8.onnx"),
                                                 tokens=os.path.join(M, "tokens.txt"), num_threads=max(2, min(8, (os.cpu_count() or 8) // 2)), model_type="nemo_transducer")
GAP = array.array("f", bytes(4 * 8000))
LEAD = {}


def lead(lang):
    """A sentence in the user's language. Heard first, it keeps the model from writing a short sentence down as another language."""
    if lang not in LEAD:
        with wave.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"lead_{lang}.wav")) as w:
            LEAD[lang] = array.array("f", (x / 32768 for x in array.array("h", w.readframes(w.getnframes())))) + GAP
    return LEAD[lang]


def hear(a, after=0.0):
    s = r.create_stream()
    s.accept_waveform(16000, a)
    r.decode_stream(s)
    return "".join(t for t, at in zip(s.result.tokens, s.result.timestamps) if at >= after).strip()


ENGLISH = set("""hello hi hey yes no ok okay stop go please thanks thank you i me my we us it this that these those the a an and or but not is are am was be do does did can could will would should
make create show open close play start continue again new next last more less one two three five ten second seconds minute what which who where when why how here there now today
want need like give tell say see hear look find help change remove add put use write read send save delete in on at to of for with from up down out off by about clip video picture
image photo film movie song music youtube noira good great nice cool fine sure right wrong yes""".split())


def english(t):
    """A short answer of plain English words needs no second hearing."""
    w = re.findall("[a-zà-ž']+", t.lower())
    return bool(w) and all(x in ENGLISH for x in w)


def cyrillic(t):
    return len(re.findall("[а-яё]", t, re.I)) * 2 > len(re.findall("[a-zà-žа-яё]", t, re.I))


print(json.dumps({"ready": "parakeet"}), flush=True)
for line in sys.stdin:
    try:
        q, a = json.loads(line), array.array("f")
        with open(q["file"], "rb") as f:
            a.frombytes(f.read())
        text, home = hear(a), q.get("lang") or q.get("home")
        if home in ("bg", "ru") and not cyrillic(text) and not english(text):  # English stays English also after the first sentence, so a Cyrillic answer means that it was not English
            b = lead(home)
            t = hear(b + a, len(b) / 16000 - 0.12)
            text = t if cyrillic(t) else text
        out = {"text": text, "lang": ""}
    except Exception as e:
        out = {"error": str(e)[:200]}
    print(json.dumps(out), flush=True)
