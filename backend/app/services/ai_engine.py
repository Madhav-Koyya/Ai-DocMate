import json
import re
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.services.rag import knowledge_engine

LANG_LABELS = {
    "en": "English",
    "hi": "Hindi (हिन्दी)",
    "te": "Telugu (తెలుగు)",
    "kn": "Kannada (ಕನ್ನಡ)",
    "ta": "Tamil (தமிழ்)",
    "ml": "Malayalam (മലയാളം)",
    "bn": "Bengali (বাংলা)",
    "mr": "Marathi (मराठी)",
    "gu": "Gujarati (ગુજરાતી)",
    "pa": "Punjabi (ਪੰਜਾਬੀ)",
    "ur": "Urdu (اردو)",
    "or": "Odia (ଓଡ଼ିଆ)",
    "as": "Assamese (অসমীয়া)",
}

# Simple, warm, one-question-at-a-time responses for ordinary citizens
PHRASES = {
    "ask_service": {
        "en": "Namaste! I am AI DocMate. What help do you need today? For example, you can say 'I want a passport'.",
        "kn": "ನಮಸ್ಕಾರ! ನಾನು AI DocMate. ನಿಮಗೆ ಇಂದು ಯಾವ ಸಹಾಯ ಬೇಕು? ಉದಾಹರಣೆಗೆ, 'ನನಗೆ ಪಾಸ್‌ಪೋರ್ಟ್ ಬೇಕು' ಎಂದು ಹೇಳಬಹುದು.",
        "hi": "नमस्ते! मैं AI DocMate हूँ। आज आपको किस काम में मदद चाहिए? जैसे आप कह सकते हैं, 'मुझे पासपोर्ट बनवाना है'।",
        "ta": "வணக்கம்! நான் AI DocMate. இன்று உங்களுக்கு என்ன உதவி வேண்டும்? உதாரணமாக, 'எனக்கு பாஸ்போர்ட் வேண்டும்' என்று சொல்லலாம்.",
        "te": "నమస్కారం! నేను AI DocMate. ఈరోజు మీకు ఏ సహాయం కావాలి? ఉదాహరణకు, 'నాకు పాస్‌పోర్ట్ కావాలి' అని చెప్పవచ్చు.",
    },
    "ask_existing_passport": {
        "en": "Okay! I will help you with your passport. Do you already have a passport?",
        "kn": "ಸರಿ! ನಾನು ನಿಮಗೆ ಪಾಸ್‌ಪೋರ್ಟ್‌ಗೆ ಸಹಾಯ ಮಾಡುತ್ತೇನೆ. ನಿಮ್ಮ ಬಳಿ ಈಗಾಗಲೇ ಪಾಸ್‌ಪೋರ್ಟ್ ಇದೆಯೇ?",
        "hi": "ठीक है! मैं पासपोर्ट में आपकी मदद करूँगा। क्या आपके पास पहले से कोई पासपोर्ट है?",
        "ta": "சரி! பாஸ்போர்ட் பெற நான் உதவுகிறேன். உங்களிடம் ஏற்கனவே பாஸ்போர்ட் உள்ளதா?",
        "te": "సరే! పాస్‌పోర్ట్ కోసం నేను సహాయం చేస్తాను. మీ వద్ద ఇప్పటికే పాస్‌పోర్ట్ ఉందా?",
    },
    "fresh_start": {
        "en": "No problem. Let's apply for a new passport.\n\nTo start, you need two main things:\n1. Address Proof (like Aadhaar Card or Bank Passbook)\n2. Date of Birth Proof (like Birth Certificate or 10th Marks Card)\n\nDo you have these documents with you?",
        "kn": "ಪರವಾಗಿಲ್ಲ. ಹೊಸ ಪಾಸ್‌ಪೋರ್ಟ್‌ಗೆ ಅರ್ಜಿ ಸಲ್ಲಿಸೋಣ.\n\nಪ್ರಾರಂಭಿಸಲು ಎರಡು ಮುಖ್ಯ ದಾಖಲೆಗಳು ಬೇಕು:\n1. ವಿಳಾಸದ ಪುರಾವೆ (ಆಧಾರ್ ಕಾರ್ಡ್ ಅಥವಾ ಬ್ಯಾಂಕ್ ಪಾಸ್‌ಬುಕ್)\n2. ಜನ್ಮ ದಿನಾಂಕದ ಪುರಾವೆ (ಜನನ ಪ್ರಮಾಣಪತ್ರ ಅಥವಾ 10ನೇ ತರಗತಿ ಅಂಕಪಟ್ಟಿ)\n\nಈ ದಾಖಲೆಗಳು ನಿಮ್ಮ ಬಳಿ ಇವೆಯೇ?",
        "hi": "कोई बात नहीं। आइए नए पासपोर्ट के लिए आवेदन करें।\n\nशुरू करने के लिए दो मुख्य कागज़ चाहिए:\n1. पते का प्रमाण (जैसे आधार कार्ड या बैंक पासबुक)\n2. जन्म तिथि का प्रमाण (जैसे जन्म प्रमाण पत्र या 10वीं की मार्कशीट)\n\nक्या आपके पास ये कागज़ हैं?",
        "ta": "பரவாயில்லை. புதிய பாஸ்போர்ட்டுக்கு விண்ணப்பிக்கலாம்.\n\nதொடங்க இரண்டு முக்கிய ஆவணங்கள் தேவை:\n1. முகவரிச் சான்று (ஆதார் அட்டை அல்லது வங்கி பாஸ்புக்)\n2. பிறந்த தேதி சான்று (பிறப்புச் சான்றிதழ் அல்லது 10ம் வகுப்பு மதிப்பெண் பட்டியல்)\n\nஇந்த ஆவணங்கள் உங்களிடம் உள்ளனவா?",
        "te": "పర్వాలేదు. కొత్త పాస్‌పోర్ట్ కోసం దరఖాస్తు చేద్దాం.\n\nప్రారంభించడానికి రెండు ముఖ్యమైన పత్రాలు కావాలి:\n1. చిరునామా రుజువు (ఆధార్ కార్డు లేదా బ్యాంక్ పాస్‌బుక్)\n2. పుట్టిన తేదీ రుజువు (జనన ధృవీకరణ పత్రం లేదా 10వ తరగతి మార్కుల పత్రం)\n\nఈ పత్రాలు మీ వద్ద ఉన్నాయా?",
    },
    "reissue_start": {
        "en": "Got it! We will renew or update your existing passport. Please keep your old passport ready. Has your home address changed since your old passport?",
        "kn": "ಸರಿ! ನಿಮ್ಮ ಹಳೆಯ ಪಾಸ್‌ಪೋರ್ಟ್ ಅನ್ನು ನವೀಕರಿಸೋಣ. ದಯವಿಟ್ಟು ನಿಮ್ಮ ಹಳೆಯ ಪಾಸ್‌ಪೋರ್ಟ್ ಸಿದ್ಧವಾಗಿಟ್ಟುಕೊಳ್ಳಿ. ನಿಮ್ಮ ಮನೆ ವಿಳಾಸ ಬದಲಾಗಿದೆಯೇ?",
        "hi": "समझ गया! हम आपका पुराना पासपोर्ट रिन्यू करेंगे। कृपया अपना पुराना पासपोर्ट साथ रखें। क्या आपका घर का पता बदला है?",
        "ta": "புரிந்தது! உங்கள் பழைய பாஸ்போர்ட்டைப் புதுப்பிக்கலாம். பழைய பாஸ்போர்ட்டை தயாராக வைத்திருங்கள். உங்கள் வீட்டு முகவரி மாறியுள்ளதா?",
        "te": "అర్థమైంది! మీ పాత పాస్‌పోర్ట్‌ను రెన్యూ చేద్దాం. దయచేసి మీ పాత పాస్‌పోర్ట్‌ను సిద్ధంగా ఉంచుకోండి. మీ ఇంటి చిరునామా మారిందా?",
    },
    "tatkaal_start": {
        "en": "Okay, you need an urgent (Tatkaal) passport. Along with your address and birth date proof, you will need one more photo ID like a PAN Card or Voter ID. Would you like to upload your documents now?",
        "kn": "ಸರಿ, ನಿಮಗೆ ತುರ್ತು (ತತ್ಕಾಲ್) ಪಾಸ್‌ಪೋರ್ಟ್ ಬೇಕು. ವಿಳಾಸ ಮತ್ತು ಜನ್ಮ ದಿನಾಂಕದ ಪುರಾವೆಯ ಜೊತೆಗೆ ಪ್ಯಾನ್ ಕಾರ್ಡ್ ಅಥವಾ ವೋಟರ್ ಐಡಿ ಬೇಕಾಗುತ್ತದೆ. ಈಗ ನಿಮ್ಮ ದಾಖಲೆಗಳನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಲು ಬಯಸುತ್ತೀರಾ?",
        "hi": "ठीक है, आपको तत्काल पासपोर्ट चाहिए। पते और जन्म तिथि के प्रमाण के साथ पैन कार्ड या वोटर आईडी भी चाहिए होगा। क्या आप अभी अपने कागज़ अपलोड करना चाहेंगे?",
        "ta": "சரி, உங்களுக்கு அவசர (தட்கல்) பாஸ்போர்ட் தேவை. முகவரி மற்றும் பிறந்த தேதி சான்றுடன் பான் கார்டு அல்லது வாக்காளர் அட்டை தேவைப்படும். இப்போது ஆவணங்களைப் பதிவேற்ற விரும்புகிறீர்களா?",
        "te": "సరే, మీకు తత్కాల్ పాస్‌పోర్ట్ కావాలి. చిరునామా మరియు పుట్టిన తేదీ రుజువుతో పాటు పాన్ కార్డు లేదా ఓటర్ ఐడి అవసరం. ఇప్పుడు మీ పత్రాలను అప్‌లోడ్ చేయాలనుకుంటున్నారా?",
    },
    "minor_start": {
        "en": "For a child's (Minor, under 18) passport, you need:\n1. Minor's Birth Certificate (mandatory Date of Birth proof)\n2. Parents' valid Passport copies (or parent's Address Proof if parents do not hold passports)\n3. Annexure 'D' signed by both parents (or Annexure 'C' in single-parent / custody cases)\n\nDo you have the child's Birth Certificate?",
        "kn": "ಸರಿ, ಮಗುವಿನ ಪಾಸ್‌ಪೋರ್ಟ್‌ಗೆ ಅರ್ಜಿ ಸಲ್ಲಿಸೋಣ. ಮಗುವಿನ ಜನನ ಪ್ರಮಾಣಪತ್ರ ಮತ್ತು ತಂದೆ-ತಾಯಿಯ ಪಾಸ್‌ಪೋರ್ಟ್ ಅಥವಾ ವಿಳಾಸದ ಪುರಾವೆ ಬೇಕು. ಮಗುವಿನ ಜನನ ಪ್ರಮಾಣಪತ್ರ ಇದೆಯೇ?",
        "hi": "ठीक है, हम बच्चे के पासपोर्ट के लिए आवेदन कर रहे हैं। बच्चे का जन्म प्रमाण पत्र और माता-पिता के पासपोर्ट या पते का प्रमाण चाहिए। क्या आपके पास जन्म प्रमाण पत्र है?",
        "ta": "சரி, குழந்தையின் பாஸ்போர்ட்டுக்கு விண்ணப்பிக்கிறோம். குழந்தையின் பிறப்புச் சான்றிதழ் மற்றும் பெற்றோரின் பாஸ்போர்ட் அல்லது முகவரிச் சான்று தேவை. பிறப்புச் சான்றிதழ் உள்ளதா?",
        "te": "సరే, చిన్నారి పాస్‌పోర్ట్ కోసం దరఖాస్తు చేస్తున్నాము. చిన్నారి జనన ధృవీకరణ పత్రం మరియు తల్లిదండ్రుల పాస్‌పోర్ట్ లేదా చిరునామా రుజువు కావాలి. జనన ధృవీకరణ పత్రం ఉందా?",
    },
    "missing_address": {
        "en": "No problem! Let's find another accepted document for your address.\n\nDo you have any of these?\n• Bank Account Photo Passbook with your current address\n• Electricity, Water, or Gas Bill in your name\n• Voter ID Card with your current address",
        "kn": "ಚಿಂತಿಸಬೇಡಿ! ನಿಮ್ಮ ವಿಳಾಸಕ್ಕೆ ಬೇರೆ ಅಧಿಕೃತ ದಾಖಲೆ ಇದೆಯೇ ನೋಡೋಣ.\n\nನಿಮ್ಮ ಬಳಿ ಇವುಗಳಲ್ಲಿ ಯಾವುದಾದರೂ ಇದೆಯೇ?\n• ಪ್ರಸ್ತುತ ವಿಳಾಸವಿರುವ ಬ್ಯಾಂಕ್ ಫೋಟೋ ಪಾಸ್‌ಬುಕ್\n• ನಿಮ್ಮ ಹೆಸರಿನಲ್ಲಿರುವ ವಿದ್ಯುತ್, ನೀರು ಅಥವಾ ಗ್ಯಾಸ್ ಬಿಲ್\n• ಪ್ರಸ್ತುತ ವಿಳಾಸವಿರುವ ವೋಟರ್ ಐಡಿ",
        "hi": "कोई बात नहीं! आइए आपके पते के लिए कोई दूसरा मान्य कागज़ देखें।\n\nक्या आपके पास इनमें से कुछ है?\n• वर्तमान पते वाली बैंक फोटो पासबुक\n• आपके नाम का बिजली, पानी या गैस बिल\n• वर्तमान पते वाला वोटर आईडी कार्ड",
        "ta": "கவலைப்பட வேண்டாம்! முகவரிக்கு வேறு ஏற்கப்படும் ஆவணம் உள்ளதா பார்ப்போம்.\n\nஉங்களிடம் இவற்றில் ஏதேனும் உள்ளதா?\n• தற்போதைய முகவரியுடன் வங்கி புகைப்பட பாஸ்புக்\n• உங்கள் பெயரில் மின்சாரம், தண்ணீர் அல்லது எரிவாயு பில்\n• தற்போதைய முகவரியுடன் வாக்காளர் அட்டை",
        "te": "పర్వాలేదు! చిరునామా కోసం వేరే ఆమోదించబడిన పత్రం ఉందో చూద్దాం.\n\nమీ వద్ద వీటిలో ఏదైనా ఉందా?\n• ప్రస్తుత చిరునామాతో బ్యాంక్ ఫోటో పాస్‌బుక్\n• మీ పేరు మీద కరెంట్, నీరు లేదా గ్యాస్ బిల్లు\n• ప్రస్తుత చిరునామాతో ఓటర్ ఐడి కార్డు",
    },
    "next_steps": {
        "en": "Great! Here is your simple next step:\n1. Open 'My Documents' to upload your Aadhaar, Birth Certificate, or Bank Passbook.\n2. Then open 'My Application' to review your details.\n3. Finally, apply on the official website (passportindia.gov.in) and visit your nearest Passport Seva Kendra with original documents.",
        "kn": "ತುಂಬಾ ಒಳ್ಳೆಯದು! ನಿಮ್ಮ ಮುಂದಿನ ಸರಳ ಹಂತಗಳು:\n1. ನಿಮ್ಮ ಆಧಾರ್, ಜನನ ಪ್ರಮಾಣಪತ್ರ ಅಥವಾ ಬ್ಯಾಂಕ್ ಪಾಸ್‌ಬುಕ್ ಅಪ್‌ಲೋಡ್ ಮಾಡಲು 'My Documents' ತೆರೆಯಿರಿ.\n2. ನಂತರ ನಿಮ್ಮ ವಿವರಗಳನ್ನು ಪರಿಶೀಲಿಸಲು 'My Application' ತೆರೆಯಿರಿ.\n3. ಕೊನೆಯದಾಗಿ, ಅಧಿಕೃತ ವೆಬ್‌ಸೈಟ್ (passportindia.gov.in) ನಲ್ಲಿ ಅರ್ಜಿ ಸಲ್ಲಿಸಿ ಮತ್ತು ಮೂಲ ದಾಖಲೆಗಳೊಂದಿಗೆ ಪಾಸ್‌ಪೋರ್ಟ್ ಸೇವಾ ಕೇಂದ್ರಕ್ಕೆ ಭೇಟಿ ನೀಡಿ.",
        "hi": "बहुत बढ़िया! आपके अगले आसान कदम:\n1. अपना आधार, जन्म प्रमाण पत्र या बैंक पासबुक अपलोड करने के लिए 'My Documents' खोलें।\n2. फिर अपनी जानकारी जाँचने के लिए 'My Application' खोलें।\n3. अंत में, आधिकारिक वेबसाइट (passportindia.gov.in) पर आवेदन करें और मूल कागज़ों के साथ पासपोर्ट सेवा केंद्र जाएँ।",
        "ta": "நன்று! உங்கள் அடுத்த எளிய படிகள்:\n1. ஆதார், பிறப்புச் சான்றிதழ் அல்லது வங்கி பாஸ்புக் பதிவேற்ற 'My Documents' திறக்கவும்.\n2. பின்னர் உங்கள் விவரங்களைச் சரிபார்க்க 'My Application' திறக்கவும்.\n3. இறுதியாக, அதிகாரப்பூர்வ இணையதளத்தில் (passportindia.gov.in) விண்ணப்பித்து, அசல் ஆவணங்களுடன் பாஸ்போர்ட் சேவா மையத்திற்குச் செல்லவும்.",
        "te": "చాలా మంచిది! మీ తదుపరి సులభమైన దశలు:\n1. మీ ఆధార్, జనన ధృవీకరణ పత్రం లేదా బ్యాంక్ పాస్‌బుక్ అప్‌లోడ్ చేయడానికి 'My Documents' తెరవండి.\n2. ఆపై మీ వివరాలను సమీక్షించడానికి 'My Application' తెరవండి.\n3. చివరగా, అధికారిక వెబ్‌సైట్ (passportindia.gov.in) లో దరఖాస్తు చేసి, అసలు పత్రాలతో పాస్‌పోర్ట్ సేవా కేంద్రానికి వెళ్లండి.",
    },
}


def _is_yes(text: str) -> bool:
    t = text.strip().lower()
    return any(w in t for w in ["yes", "yeah", "yep", "have", "i do", "ಹೌದು", "हाँ", "हां", "ஆம்", "அவுனு", "అవును"])


def _is_no(text: str) -> bool:
    t = text.strip().lower()
    return t in ("no", "nope", "nah", "ಇಲ್ಲ", "नहीं", "இல்லை", "లేదు") or any(
        w in t for w in ["don't have", "do not have", "never had", "no passport", "not yet", "ಇಲ್ಲ", "नहीं है", "இல்லை", "లేదు"]
    )


_NEGATIVE_AADHAAR_RE = re.compile(
    r"\b(no|don'?t have|do not have|dont have|without|missing|not have)\s+(an?\s+)?aadha?ar(\s+card)?\b",
    re.IGNORECASE,
)

_QUESTION_HINT_RE = re.compile(
    r"(\?|\b(what|how|when|where|who|why|which|can|could|do|does|is|are|tell|explain|fee|fees|cost|price|charge|charges|eligib\w*|police|verif\w*|appoint\w*|non-ecr|ecnr|ecr|10th|matric\w*|track\w*|status)\b)",
    re.IGNORECASE,
)


def detect_intent_and_update_state(user_text: str, state: Dict[str, Any], language: str) -> Dict[str, Any]:
    lower = user_text.lower().strip()
    new_state = dict(state)
    new_state["preferred_language"] = language
    prev_step = state.get("current_step", "greeting")

    # 1. Negative Aadhaar statements (must run before any positive Aadhaar keyword match)
    if _NEGATIVE_AADHAAR_RE.search(lower):
        new_state["service"] = "passport"
        new_state["current_step"] = "missing_aadhaar_recovery"
        new_state["missing_focus"] = "aadhaar"
        return new_state

    # 2. Document upload / scan / My Documents help
    if any(
        k in lower
        for k in [
            "upload",
            "scan my form",
            "my documents",
            "document vault",
            "how do i add a document",
            "attach a document",
            "attach document",
        ]
    ):
        new_state["current_step"] = "document_upload_help"
        return new_state

    # 3. Application tracking questions
    if any(k in lower for k in ["track", "application status", "check status", "file number", "where is my application"]):
        new_state["current_step"] = "tracking_help"
        return new_state

    # 4. Pure greetings
    if lower.strip("!.?, ") in (
        "hi",
        "hello",
        "hey",
        "namaste",
        "good morning",
        "good afternoon",
        "good evening",
        "help",
        "start",
    ):
        new_state["current_step"] = "ask_service"
        return new_state

    # Detect passport service
    if any(k in lower for k in ["passport", "ಪಾಸ್", "पासपोर्ट", "பாஸ்போர்ட்", "పాస్‌పోర్ట్", "psk"]):
        new_state["service"] = "passport"

    # Specific RAG-backed passport questions (fees, eligibility, police verification, appointments, Non-ECR, processing time, PAN)
    if any(
        k in lower
        for k in [
            "fee",
            "fees",
            "cost",
            "price",
            "charge",
            "eligib",
            "police",
            "verification",
            "appointment",
            "non-ecr",
            "ecnr",
            "ecr",
            "10th",
            "matriculation",
            "pan card",
            "pan ",
            "processing",
            "how long",
            "working days",
        ]
    ):
        new_state["service"] = "passport"
        new_state["current_step"] = "rag_answer"
        return new_state

    # Explicit application type keywords
    if any(k in lower for k in ["fresh", "new passport", "first time", "ಹೊಸ", "नया", "புதிய", "కొత్త"]):
        new_state["service"] = "passport"
        new_state["application_type"] = "fresh"
        new_state["current_step"] = "explain_fresh_docs"
        return new_state

    if any(k in lower for k in ["reissue", "re-issue", "renew", "renewal", "expired", "lost", "ಮರು", "नवीनीकरण"]):
        new_state["service"] = "passport"
        new_state["application_type"] = "reissue"
        new_state["current_step"] = "explain_reissue_docs"
        return new_state

    if any(k in lower for k in ["tatkaal", "tatkal", "urgent", "ತತ್ಕಾಲ್", "तत्काल"]):
        new_state["service"] = "passport"
        new_state["application_type"] = "tatkaal"
        new_state["current_step"] = "explain_tatkaal_docs"
        return new_state

    if any(k in lower for k in ["minor", "child", "kid", "baby", "ಅಪ್ರಾಪ್ತ", "नाबालिग"]):
        new_state["service"] = "passport"
        new_state["application_type"] = "minor"
        new_state["current_step"] = "explain_minor_docs"
        return new_state

    # Missing address proof intent
    if any(
        k in lower
        for k in [
            "don't have address",
            "no address proof",
            "missing address",
            "without address",
            "ವಿಳಾಸ ಇಲ್ಲ",
            "पता नहीं",
            "முகவரி இல்லை",
            "చిరునామా లేదు",
        ]
    ):
        new_state["service"] = "passport"
        new_state["current_step"] = "missing_document_recovery"
        new_state["missing_focus"] = "present_address_proof"
        return new_state

    # Handle conversational yes/no follow-ups cleanly
    if prev_step == "ask_existing_passport":
        if _is_no(lower):
            new_state["application_type"] = "fresh"
            new_state["current_step"] = "explain_fresh_docs"
            return new_state
        if _is_yes(lower):
            new_state["application_type"] = "reissue"
            new_state["current_step"] = "explain_reissue_docs"
            return new_state

    if prev_step in ("explain_fresh_docs", "explain_reissue_docs", "explain_tatkaal_docs", "explain_minor_docs"):
        if _is_no(lower):
            new_state["current_step"] = "missing_document_recovery"
            return new_state
        if _is_yes(lower):
            new_state["current_step"] = "next_steps"
            return new_state

    if any(k in lower for k in ["bank passbook", "passbook", "electricity bill", "water bill", "voter id", "aadhaar", "aadhar"]):
        new_state["answered_questions"] = {**new_state.get("answered_questions", {}), "mentioned_doc": user_text}
        new_state["current_step"] = "next_steps"
        return new_state

    if new_state.get("service") == "passport" and not new_state.get("application_type"):
        new_state["current_step"] = "ask_existing_passport"
    elif _QUESTION_HINT_RE.search(lower):
        new_state["current_step"] = "rag_answer"
    elif new_state.get("service") == "passport":
        new_state["current_step"] = "document_assessment"
    else:
        new_state["current_step"] = "rag_answer"

    return new_state


async def generate_assistant_reply(
    user_text: str,
    language: str,
    state: Dict[str, Any],
    user_documents: List[Dict[str, Any]],
    is_staff_mode: bool = False,
    history: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    updated_state = detect_intent_and_update_state(user_text, state, language)
    app_type = updated_state.get("application_type") or "fresh"

    retrieved = knowledge_engine.retrieve(user_text, top_k=2)
    citations = []
    seen_ids = set()
    for r in retrieved:
        src = r.get("source", {})
        if src.get("id") and src["id"] not in seen_ids:
            seen_ids.add(src["id"])
            citations.append(src)

    checklist_eval = None
    if updated_state.get("service") == "passport" or user_documents:
        checklist_eval = knowledge_engine.evaluate_checklist(app_type, user_documents)

    doc_context_items = []
    for d in user_documents[:3]:
        if d.get("raw_text_redacted") or d.get("doc_category"):
            doc_context_items.append(
                {
                    "file_name": d.get("file_name"),
                    "category": d.get("doc_category"),
                    "text_excerpt": (d.get("raw_text_redacted") or "")[:1200],
                    "extracted_fields": [
                        {f["field_key"]: f["field_value_masked"]} for f in d.get("extracted_fields", [])
                    ],
                }
            )

    if settings.llm_provider == "gemini":
        llm_reply = await _call_gemini(user_text, language, updated_state, retrieved, checklist_eval, is_staff_mode, doc_context_items)
        if llm_reply:
            return {
                "reply": llm_reply,
                "state": updated_state,
                "citations": citations,
                "checklist_summary": checklist_eval,
                "llm_mode": "gemini",
            }
    elif settings.llm_provider == "openai":
        llm_reply = await _call_openai(user_text, language, updated_state, retrieved, checklist_eval, is_staff_mode, doc_context_items, history)
        if llm_reply:
            return {
                "reply": llm_reply,
                "state": updated_state,
                "citations": citations,
                "checklist_summary": checklist_eval,
                "llm_mode": "openai",
            }

    reply = _build_simple_conversational_reply(user_text, language, updated_state, retrieved, checklist_eval, is_staff_mode, doc_context_items)
    return {
        "reply": reply,
        "state": updated_state,
        "citations": citations,
        "checklist_summary": checklist_eval,
        "llm_mode": "grounded_rag_fallback",
    }


def _build_simple_conversational_reply(
    user_text: str,
    language: str,
    state: Dict[str, Any],
    retrieved: List[Dict[str, Any]],
    checklist_eval: Optional[Dict[str, Any]],
    is_staff_mode: bool,
    doc_context_items: Optional[List[Dict[str, Any]]] = None,
) -> str:
    lower = user_text.lower()
    if doc_context_items and any(
        k in lower for k in ["this document", "this form", "this field", "my document", "what is this", "fill this", "scanned"]
    ):
        latest = doc_context_items[0]
        cat = (latest.get("category") or "other").replace("_", " ")
        excerpt = (latest.get("text_excerpt") or "").strip()
        if not excerpt:
            return (
                f"You uploaded '{latest.get('file_name')}'. No readable text was extracted from it yet. "
                "Please open 'My Documents' and tap 'Confirm Details' or upload a clearer PDF/image."
            )
        return (
            f"Based on your uploaded document ({latest.get('file_name')}, identified as {cat}):\n\n"
            f"Read text excerpt: \"{excerpt[:280]}{'...' if len(excerpt) > 280 else ''}\"\n\n"
            "Use 'Scan My Form' in My Documents to see every field explained simply, or tell me which field you need help filling."
        )

    step = state.get("current_step", "ask_service")
    lang = language if language in PHRASES["ask_service"] else "en"

    if step == "ask_service":
        return PHRASES["ask_service"][lang]

    if step == "ask_existing_passport":
        return PHRASES["ask_existing_passport"][lang]

    if step == "explain_fresh_docs":
        msg = PHRASES["fresh_start"][lang]
        if checklist_eval and not is_staff_mode:
            avail = [c["document_name"] for c in checklist_eval["checklist"] if c["match_status"] in ("available", "needs_user_confirmation")]
            if avail:
                msg += f"\n\nGood news: You already uploaded documents for {', '.join(avail)}."
        return msg

    if step == "explain_reissue_docs":
        return PHRASES["reissue_start"][lang]

    if step == "explain_tatkaal_docs":
        return PHRASES["tatkaal_start"][lang]

    if step == "explain_minor_docs":
        return PHRASES["minor_start"][lang]

    if step == "missing_document_recovery":
        return PHRASES["missing_address"][lang]

    if step == "missing_aadhaar_recovery":
        return (
            "You can still apply for an Indian passport without an Aadhaar card using other official documents:\n\n"
            "• For Proof of Present Address (any one): Running Bank Account Photo Passbook (Scheduled Public/Private/RRB), "
            "Electricity/Water/Gas/Landline-Postpaid Bill, Voter ID (EPIC) with current address, or Registered Rent Agreement.\n"
            "• For Proof of Date of Birth (any one): Birth Certificate, 10th / Matriculation / School Leaving Certificate, "
            "PAN Card, Driving Licence, or Voter ID showing Date of Birth.\n\n"
            "Note: PAN Card is NOT accepted as Proof of Present Address."
        )

    if step == "document_upload_help":
        return (
            "To upload or scan a document in AI DocMate:\n"
            "1. Open 'My Documents' from the top menu (or tap 'Upload a Document' on the home screen).\n"
            "2. In 'Upload or Capture a Document', select a PDF, PNG, JPG, or DOCX file (or take a photo).\n"
            "3. After it uploads, tap 'Confirm Details' to review and save ('Save & Confirm'), or tap 'Scan My Form' to have AI DocMate explain the form fields."
        )

    if step == "tracking_help":
        return (
            "To track your application:\n"
            "• Inside AI DocMate: Open 'My Application' from the top menu to view your document readiness score, checklist status, and preparation steps.\n"
            "• Official Passport Seva status: After submitting your application at passportindia.gov.in, track your live status on the official Passport Seva Portal (passportindia.gov.in) using your File Number and Date of Birth. "
            "(AI DocMate cannot check live government portal status directly.)"
        )

    if step == "next_steps":
        return PHRASES["next_steps"][lang]

    # Use TF-IDF retrieved official knowledge for citizen and staff questions
    if retrieved:
        lines = [r["text"] for r in retrieved[:2]]
        src = retrieved[0].get("source", {})
        citation_note = f"\n\nOfficial Source: {src['title']} ({src['official_url']})" if src.get("title") else ""
        return "\n\n".join(lines) + citation_note

    return (
        "I don't have verified official information for that specific question in my current knowledge base. "
        "I can help with Indian Passport requirements, fees, Tatkaal/Re-issue/Minor rules, Non-ECR eligibility, "
        "Police Verification, or uploading and scanning documents in 'My Documents'."
    )


async def _call_gemini(
    user_text: str,
    language: str,
    state: Dict[str, Any],
    retrieved: List[Dict[str, Any]],
    checklist_eval: Optional[Dict[str, Any]],
    is_staff_mode: bool,
    doc_context_items: Optional[List[Dict[str, Any]]] = None,
) -> Optional[str]:
    lang_name = LANG_LABELS.get(language, "English")
    context_text = "\n".join(f"- [{r['source']['title']}] {r['text']}" for r in retrieved)
    vault_summary = json.dumps(checklist_eval, ensure_ascii=False) if checklist_eval else "No vault documents."
    docs_summary = json.dumps(doc_context_items or [], ensure_ascii=False)
    system_prompt = (
        f"You are AI DocMate, a warm, simple voice assistant for ordinary Indian citizens with limited digital literacy. "
        f"Respond in {lang_name} using short, clear sentences. Ask only ONE simple follow-up question at a time. "
        f"Avoid technical jargon. Explain any official term in simple words. Never invent personal details. "
        f"Use ONLY facts from the Official Knowledge Context and the User's Uploaded Documents. Never invent URLs or rules. "
        f"State: {json.dumps(state)}. Staff mode: {is_staff_mode}."
    )
    user_prompt = f"Official Context:\n{context_text}\n\nUser Uploaded Documents:\n{docs_summary}\n\nChecklist:\n{vault_summary}\n\nUser said: {user_text}"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(
                url,
                json={
                    "system_instruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"parts": [{"text": user_prompt}]}],
                },
            )
            if resp.status_code == 200:
                return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return None
    return None


async def _call_openai(
    user_text: str,
    language: str,
    state: Dict[str, Any],
    retrieved: List[Dict[str, Any]],
    checklist_eval: Optional[Dict[str, Any]],
    is_staff_mode: bool,
    doc_context_items: Optional[List[Dict[str, Any]]] = None,
    history: Optional[List[Dict[str, Any]]] = None,
) -> Optional[str]:
    lang_name = LANG_LABELS.get(language, "English")
    context_text = "\n".join(f"- [{r['source']['title']}] {r['text']}" for r in retrieved)
    vault_summary = json.dumps(checklist_eval, ensure_ascii=False) if checklist_eval else "No vault documents."
    docs_summary = json.dumps(doc_context_items or [], ensure_ascii=False)

    messages: List[Dict[str, str]] = [
        {
            "role": "system",
            "content": (
                f"You are AI DocMate, a warm, helpful voice assistant for Indian citizens. "
                f"ALWAYS reply in {lang_name} using short, clear, easy-to-speak sentences. "
                f"Preserve names, addresses, and official document details accurately. Never invent personal info. "
                f"Use the Official Context and User Documents when relevant, and answer general citizen questions helpfully. "
                f"State: {json.dumps(state)}. Staff mode: {is_staff_mode}."
            ),
        }
    ]
    for msg in (history or [])[-8:]:
        role = "assistant" if msg.get("sender") == "assistant" else "user"
        if msg.get("content"):
            messages.append({"role": role, "content": msg["content"]})
    messages.append(
        {
            "role": "user",
            "content": f"Official Context:\n{context_text}\n\nUser Documents:\n{docs_summary}\n\nChecklist:\n{vault_summary}\n\nUser Question: {user_text}",
        }
    )

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                json={"model": settings.OPENAI_MODEL, "messages": messages},
            )
            if resp.status_code == 200:
                return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        return None
    return None
