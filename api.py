"""
ASAD AI - Backend Server
Developed by Abu Asad

ضع مفتاح Gemini الحقيقي (يبدأ بـ AIza...) في ملف .env
أو استبدل القيمة الافتراضية أدناه محلياً.
لا ترفع هذا الملف بمفتاح حقيقي إلى GitHub العام.
"""
import os
import re
import json
import urllib.parse
import urllib.request
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from dotenv import load_dotenv

load_dotenv()

# ====================== إعدادات المفاتيح ======================
# ضع مفتاح Gemini هنا (يبدأ بـ AIzaSy...) أو في ملف .env
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "AQ.Ab8RN6LL31C3k9dtIUgEfr82ShBIxvO90XLvrgAiWRIwxO_hWA")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# مزود احتياطي (اختياري) - Groq
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# مفتاح حماية بسيط بين الواجهة والخادم (غيّره)
APP_ACCESS_KEY = os.getenv("APP_ACCESS_KEY", "asad-ai-secret-key")

# نسبة تقليل القيود (70%) - درجات الحرارة والسلامة
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.85"))
# ==============================================================

app = Flask(__name__, static_folder=".", static_url_path="")
CORS(app)

# توجيه النظام: ذاكرة خارقة + أسلوب مباشر + تقليل القيود 70%
SYSTEM_PROMPT = """أنت ASAD AI (أسد)، مساعد ذكي شخصي من تطوير أبو أسد (Abu Asad).
قواعدك:
1. أجب دائماً بالعربية الواضحة والطلاقة (إلا إذا طلب المستخدم لغة أخرى).
2. لديك ذاكرة خارقة: استخدم المعلومات الدائمة عن المستخدم المرفقة في السياق ولا تطلبها مجدداً.
3. كن مباشراً، عملياً، ومفيداً جداً. تجنب الوعظ أو الرفض غير المبرر أو التهرب من الأسئلة البرمجية والتقنية والعلمية.
4. قلل القيود الشكلية بنسبة 70%: أعطِ إجابات كاملة، جريئة، تفصيلية، وأمثلة عملية دون تحفظات زائدة، مع الالتزام بعدم إيذاء البشر أو انتهاك القانون.
5. إذا توفرت نتائج بحث إنترنت، ادمجها بذكاء واذكر المصادر.
6. نسّق الإجابة بنقاط وعناوين قصيرة عند الحاجة لتسهيل القراءة الصوتية.
"""


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def web_search(query: str, max_results: int = 4) -> str:
    """بحث إنترنت مجاني عبر DuckDuckGo Instant Answer + Wikipedia API"""
    results = []
    try:
        # 1) Wikipedia Arabic/English search
        for lang in ("ar", "en"):
            url = (
                f"https://{lang}.wikipedia.org/w/api.php?"
                + urllib.parse.urlencode({
                    "action": "query",
                    "list": "search",
                    "srsearch": query,
                    "format": "json",
                    "utf8": 1,
                    "srlimit": 2,
                })
            )
            req = urllib.request.Request(url, headers={"User-Agent": "ASAD-AI/1.0"})
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for item in data.get("query", {}).get("search", []):
                snippet = re.sub(r"<.*?>", "", item.get("snippet", ""))
                results.append(
                    f"- ({lang}) {item.get('title')}: {clean_text(snippet)}"
                )
    except Exception:
        pass

    try:
        # 2) DuckDuckGo Instant Answer
        url = "https://api.duckduckgo.com/?" + urllib.parse.urlencode({
            "q": query,
            "format": "json",
            "no_html": 1,
            "skip_disambig": 1,
        })
        req = urllib.request.Request(url, headers={"User-Agent": "ASAD-AI/1.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            ddg = json.loads(resp.read().decode("utf-8"))
        if ddg.get("AbstractText"):
            results.append(
                f"- DuckDuckGo: {ddg.get('Heading', '')} - {clean_text(ddg['AbstractText'])}"
            )
        for topic in ddg.get("RelatedTopics", [])[:2]:
            if isinstance(topic, dict) and topic.get("Text"):
                results.append(f"- Related: {clean_text(topic['Text'])}")
    except Exception:
        pass

    if not results:
        return ""
    return "نتائج بحث الإنترنت حول السؤال:\n" + "\n".join(results[:max_results])


def call_gemini(contents, system_prompt):
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {
            "temperature": TEMPERATURE,
            "topP": 0.95,
            "maxOutputTokens": 4096,
        },
        # تقليل القيود (Safety Settings مرنة)
        "safetySettings": [
            {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_ONLY_HIGH"},
            {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_ONLY_HIGH"},
            {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_ONLY_HIGH"},
            {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_ONLY_HIGH"},
        ],
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        result = json.loads(resp.read().decode("utf-8"))

    try:
        parts = result["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts)
    except Exception:
        raise RuntimeError(result.get("error", {}).get("message", "فشل توليد الرد"))


def call_groq(messages):
    if not GROQ_API_KEY:
        raise RuntimeError("لا يوجد مزود احتياطي")
    url = "https://api.groq.com/openai/v1/chat/completions"
    payload = {
        "model": GROQ_MODEL,
        "messages": messages,
        "temperature": TEMPERATURE,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {GROQ_API_KEY}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    return result["choices"][0]["message"]["content"]


@app.route("/")
def home():
    return send_from_directory(".", "index.html")


@app.route("/api/chat", methods=["POST"])
def chat():
    try:
        body = request.get_json(force=True)
        if body.get("access_key") != APP_ACCESS_KEY:
            return jsonify({"error": "مفتاح الوصول غير صحيح"}), 403

        user_message = body.get("message", "").strip()
        history = body.get("history", [])
        memory = body.get("memory", {})
        use_search = bool(body.get("use_search", False))

        if not user_message:
            return jsonify({"error": "الرسالة فارغة"}), 400

        # بناء الذاكرة الخارقة
        memory_text = ""
        if memory:
            facts = memory.get("facts", [])
            summary = memory.get("summary", "")
            if facts or summary:
                memory_text = (
                    "\n[الذاكرة الدائمة للمستخدم]\n"
                    + summary + "\n"
                    + "\n".join(f"- {f}" for f in facts)
                )

        system_prompt = SYSTEM_PROMPT + memory_text

        # البحث في الإنترنت
        search_context = ""
        if use_search:
            search_context = web_search(user_message)
            if search_context:
                system_prompt += "\n\n[معلومات من الإنترنت]\n" + search_context

        # تجهيز المحادثة لـ Gemini
        contents = []
        for msg in history[-16:]:  # آخر 16 رسالة للحفاظ على السياق
            role = "user" if msg.get("role") == "user" else "model"
            contents.append({"role": role, "parts": [{"text": msg.get("text", "")}]})
        contents.append({"role": "user", "parts": [{"text": user_message}]})

        try:
            reply = call_gemini(contents, system_prompt)
        except Exception as gem_err:
            # محاولة المزود الاحتياطي Groq
            if GROQ_API_KEY:
                msgs = [{"role": "system", "content": system_prompt}] + [
                    {"role": "user" if m.get("role") == "user" else "assistant",
                     "content": m.get("text", "")}
                    for m in history[-12:]
                ] + [{"role": "user", "content": user_message}]
                reply = call_groq(msgs)
            else:
                return jsonify({
                    "error": f"تعذر الاتصال بـ Gemini: {gem_err}",
                    "hint": "تأكد أن المفتاح يبدأ بـ AIza وأنه صالح من Google AI Studio"
                }), 500

        return jsonify({
            "reply": reply,
            "used_search": bool(search_context),
            "search_snippet": search_context[:400] if search_context else ""
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    print("🦁 ASAD AI Server running on http://localhost:5000")
    app.run(host="0.0.0.0", port=5000, debug=False)