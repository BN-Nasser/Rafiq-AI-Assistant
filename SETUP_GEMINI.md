# تشغيل Rafiq مع Google Gemini API

تم تعديل المشروع لاستخدام **Gemini API فقط** (بدون Ollama محلي أو OpenAI).

## الخطوات:

### 1. احصل على Google Gemini API Key
- اذهب إلى [Google AI Studio](https://aistudio.google.com/app/apikey)
- سجّل الدخول بحسابك Google
- اضغط "Create API Key"
- انسخ المفتاح

### 2. حدّث الـ API Key في الـ config

قم بأحد الخيارات:

**الخيار A:** أضِف إلى متغيّر البيئة (الأفضل):
```bash
export GOOGLE_API_KEY="your-api-key-here"
source /home/mo/miniconda/etc/profile.d/conda.sh
conda activate rafiq
run
```

**الخيار B:** حدّث `config/config.json` مباشرة:
```json
{
  "model_config": {
    "api_provider": "gemini",
    "api_model": "gemini-1.5-flash",
    "api_key": "your-api-key-here",
    ...
  }
}
```

### 3. شغّل الخادم
```bash
cd /home/mo/rafiq
source /home/mo/miniconda/etc/profile.d/conda.sh
conda activate rafiq
run
```

### 4. استخدم الواجهة
- افتح: http://localhost:8000
- كاتب رسالة واختبر

## الموديلات المتاحة:
- `gemini-1.5-flash` (سريع، مجاني) ← الافتراضي
- `gemini-1.5-flash-8b`
- `gemini-2.0-flash-exp`

## الملاحظات:
- الـ config الآن مضبوط على `mode: "api_only"` و `api_provider: "gemini"`
- تم إزالة fallback إلى OpenAI أو موديلات أخرى
- الـ wrapper يفصل OpenAI-specific kwargs قبل الاستدعاء (مثل `logprobs`)

---

**تم:**
✅ إزالة الموديلات المحلية غير الصحيحة (`qwen3:4b`)
✅ إزالة fallback ل OpenAI
✅ تفعيل Gemini API كمزود الوحيد
✅ إضافة SafeLLMWrapper للتعامل مع kwargs
