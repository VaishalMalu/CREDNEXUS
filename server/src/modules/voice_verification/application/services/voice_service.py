"""Multilingual Voice Verification Service (Sarvam + Pipecat Adapter)."""

from __future__ import annotations

from typing import Any

from crednexus.shared.config import get_settings

SUPPORTED_LANGUAGES = {"en": "English", "ta": "Tamil", "hi": "Hindi"}

GREETINGS: dict[str, str] = {
    "en": (
        "Hello, I am the CredNexus automated voice assistant. With your consent, I can help explain "
        "your loan application status, missing documents, and verification questions. "
        "Please never share passwords or OTPs."
    ),
    "ta": (
        "வணக்கம், நான் CredNexus தானியங்கி குரல் உதவியாளர். உங்கள் சம்மதத்துடன், உங்கள் கடன் விண்ணப்ப நிலை, "
        "தேவையான ஆவணங்கள் மற்றும் சரிபார்ப்பு கேள்விகளுக்கு உதவ முடியும். "
        "தயவுசெய்து கடவுச்சொல் அல்லது OTP-ஐ பகிர வேண்டாம்."
    ),
    "hi": (
        "नमस्ते, मैं CredNexus स्वचालित वॉइस सहायक हूँ। आपकी सहमति से, मैं आपके ऋण आवेदन की स्थिति, "
        "लंबित दस्तावेजों और सत्यापन प्रश्नों में आपकी सहायता कर सकता हूँ। "
        "कृपया कभी भी पासवर्ड या OTP साझा न करें।"
    ),
}

ESCALATION_KEYWORDS = ("complaint", "dispute", "fraud", "human", "officer", "manager", "அதிகாரி", "अधिकारी")


def generate_voice_assistant_reply(
    *,
    language: str,
    borrower_message: str,
    pending_gaps: list[str],
    application_status: str,
) -> dict[str, Any]:
    lang = language if language in SUPPORTED_LANGUAGES else "en"
    settings = get_settings()
    msg_lower = borrower_message.lower()
    escalate = any(k in msg_lower for k in ESCALATION_KEYWORDS)

    if escalate:
        replies = {
            "en": "I am escalating your request to a human Credit Officer for direct assistance.",
            "ta": "உங்கள் கோரிக்கையை நேரடி உதவிக்காக கடன் அதிகாரியிடம் அனுப்புகிறேன்.",
            "hi": "मैं आपके अनुरोध को सीधे सहायता के लिए मानव क्रेडिट अधिकारी को भेज रहा हूँ।",
        }
        reply_text = replies[lang]
    elif pending_gaps:
        gap_list = "; ".join(pending_gaps[:3])
        replies = {
            "en": f"Your application status is {application_status}. Pending evidence items: {gap_list}. Please upload them in your portal.",
            "ta": f"உங்கள் விண்ணப்ப நிலை: {application_status}. நிலுவையில் உள்ள ஆவணங்கள்: {gap_list}. தயவுசெய்து போர்ட்டலில் பதிவேற்றவும்.",
            "hi": f"आपके आवेदन की स्थिति {application_status} है। लंबित दस्तावेज: {gap_list}। कृपया उन्हें पोर्टल पर अपलोड करें।",
        }
        reply_text = replies[lang]
    else:
        replies = {
            "en": f"Your application status is {application_status}. All required documents are currently on file. A Credit Officer will review the final appraisal.",
            "ta": f"உங்கள் விண்ணப்ப நிலை: {application_status}. தேவையான அனைத்து ஆவணங்களும் பெறப்பட்டுள்ளன. கடன் அதிகாரி இறுதி மதிப்பாய்வை செய்வார்.",
            "hi": f"आपके आवेदन की स्थिति {application_status} है। सभी आवश्यक दस्तावेज प्राप्त हो चुके हैं। क्रेडिट अधिकारी अंतिम समीक्षा करेंगे।",
        }
        reply_text = replies[lang]

    provider_mode = "sarvam_api" if settings.sarvam_api_key else "local_multilingual_adapter"
    return {
        "language": lang,
        "greeting": GREETINGS[lang],
        "reply_text": reply_text,
        "escalated_to_human": escalate,
        "stt_provider": settings.sarvam_stt_model if settings.sarvam_api_key else "browser_web_speech_or_text",
        "tts_provider": settings.sarvam_tts_model if settings.sarvam_api_key else "browser_speech_synthesis",
        "adapter_mode": provider_mode,
        "disclaimer": "Automated assistant. Cannot approve loans or collect OTPs/passwords.",
    }
