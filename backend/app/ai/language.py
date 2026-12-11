"""Which language a question is in, and the fixed sentences the assistant uses."""

import re
from typing import Literal

Language = Literal["en", "hi", "hinglish"]

_HINGLISH = set(
    "kitna kitne kitni hai hain mein ka ki ke ko kya kyu kaun kaunsa kaunse kaunsi kiska kisne kab kahan dikhao "
    "batao bata aaj kal mera meri mere sabse zyada jyada aur bacha bache bika bike biki bani bane hui hua wala wale "
    "wali saare sabhi nahi karo kar mahine hafte udhaar udhar khata doodh maal dukan dukaan chahiye mehnga sasta "
    "hoga hogi namaste shukriya liye tha thi ne raha rahi gaya aaya khatam de dedo dikha "
    # Chat spellings and words that point back to the last answer.
    "kon konsa konse konsi kese kaise kaisa unka unke unki uska uski iska inka inke naam bta btao skta sakta "
    # Short replies: okay, bye.
    "theek thik accha achha acha haan alvida".split()
)


def detect(text: str) -> Language:
    if re.search(r"[ऀ-ॿ]", text):
        return "hi"
    return "hinglish" if _HINGLISH & set(re.findall(r"[a-z]+", text.lower())) else "en"


LANGUAGE_NAME = {"en": "English", "hi": "Hindi (Devanagari script)", "hinglish": "Hinglish (Hindi in Latin letters)"}

_TEXTS: dict[str, dict[Language, str]] = {
    "thanks": {
        "en": "You are welcome! Ask me anything about your store.",
        "hi": "आपका स्वागत है! स्टोर के बारे में कुछ भी पूछिए।",
        "hinglish": "Koi baat nahi! Store ke baare mein kuch bhi puchiye.",
    },
    "okay": {
        "en": "Okay! Ask me anytime about your store.",
        "hi": "ठीक है! स्टोर के बारे में कभी भी पूछिए।",
        "hinglish": "Theek hai! Store ke baare mein kabhi bhi puchiye.",
    },
    "bye": {
        "en": "Bye! Come back anytime.",
        "hi": "अलविदा! फिर कभी भी पूछिए।",
        "hinglish": "Bye! Jab chahe phir puchiye.",
    },
    "greeting": {
        "en": "Hello! Ask me about stock, prices, sales, bills or customers. I can also help with weather, "
        "web search and flights (demo).",
        "hi": "नमस्ते! स्टॉक, दाम, बिक्री, बिल या ग्राहकों के बारे में पूछिए। मौसम, इंटरनेट और फ्लाइट (डेमो) भी बता सकता हूँ।",
        "hinglish": "Namaste! Stock, price, sales, bill ya customers ke baare mein puchiye. Weather, internet aur "
        "flights (demo) bhi bata sakta hoon.",
    },
    "unclear": {
        "en": "I did not understand. Is this about your store (stock, price, sales), weather, flights or the internet?",
        "hi": "समझ नहीं आया। यह आपके स्टोर (स्टॉक, दाम, बिक्री), मौसम, फ्लाइट या इंटरनेट के बारे में है?",
        "hinglish": "Samajh nahi aaya. Yeh aapke store (stock, price, sales), weather, flight ya internet ke baare "
        "mein hai?",
    },
    "which_one": {
        "en": "Which one do you mean by “{text}”?",
        "hi": "“{text}” से आपका मतलब कौन सा है?",
        "hinglish": "“{text}” se aapka matlab kaunsa hai?",
    },
    "not_found": {
        "en": "I could not find “{text}” in your data. Please check the name.",
        "hi": "आपके डेटा में “{text}” नहीं मिला। कृपया नाम जाँच लें।",
        "hinglish": "Aapke data mein “{text}” nahi mila. Naam check kar lijiye.",
    },
    "no_access": {
        "en": "You do not have access to {text}.",
        "hi": "आपके पास {text} का एक्सेस नहीं है।",
        "hinglish": "Aapke paas {text} ka access nahi hai.",
    },
    "hidden": {
        "en": "This information is not available for staff. Please ask the owner or admin.",
        "hi": "यह जानकारी स्टाफ के लिए उपलब्ध नहीं है। कृपया ओनर या एडमिन से पूछें।",
        "hinglish": "Yeh jaankari staff ke liye available nahi hai. Owner ya admin se puchiye.",
    },
    "read_only": {
        "en": "I can only read data, not change it. Please use the app pages for changes.",
        "hi": "मैं डेटा सिर्फ़ पढ़ सकता हूँ, बदल नहीं सकता। बदलाव के लिए ऐप के पेज इस्तेमाल करें।",
        "hinglish": "Main data sirf dekh sakta hoon, badal nahi sakta. Badlav ke liye app ke pages use kijiye.",
    },
    "unsupported": {
        "en": "I do not have the data to answer this.",
        "hi": "इसका जवाब देने के लिए मेरे पास डेटा नहीं है।",
        "hinglish": "Iska jawab dene ke liye mere paas data nahi hai.",
    },
    "failed": {
        "en": "I could not answer this. Please ask it in another way.",
        "hi": "इसका जवाब नहीं दे पाया। कृपया दूसरे तरीके से पूछें।",
        "hinglish": "Iska jawab nahi de paya. Thoda doosre tareeke se puchiye.",
    },
    "empty": {
        "en": "No records found.",
        "hi": "कोई रिकॉर्ड नहीं मिला।",
        "hinglish": "Koi record nahi mila.",
    },
    "list": {
        "en": "Here is what I found ({text}):",
        "hi": "यह जानकारी मिली ({text}):",
        "hinglish": "Yeh jaankari mili ({text}):",
    },
    "not_sold_here": {
        "en": "{text} is not sold in {store}.",
        "hi": "{text} {store} में नहीं बिकता।",
        "hinglish": "{text} {store} mein nahi milta.",
    },
    "sold_elsewhere": {
        "en": "Available stock in your other stores: {text}.",
        "hi": "आपके दूसरे स्टोर में स्टॉक: {text}।",
        "hinglish": "Aapke doosre stores mein stock: {text}.",
    },
    "no_store": {
        "en": "No store is assigned to you yet. Please ask the owner.",
        "hi": "आपको अभी कोई स्टोर नहीं दिया गया है। कृपया ओनर से पूछें।",
        "hinglish": "Aapko abhi koi store assign nahi hua hai. Owner se puchiye.",
    },
    "ask_city": {"en": "Which city?", "hi": "कौन सा शहर?", "hinglish": "Kaunsa sheher?"},
    "ask_flight": {
        "en": "Please tell me: {text}.",
        "hi": "कृपया बताइए: {text}।",
        "hinglish": "Yeh bataiye: {text}.",
    },
    "busy": {
        "en": "The AI service is busy (rate limit). Please try again in a minute.",
        "hi": "AI सर्विस अभी व्यस्त है। एक मिनट बाद फिर कोशिश करें।",
        "hinglish": "AI service abhi busy hai (rate limit). Ek minute baad phir try kijiye.",
    },
    "error": {
        "en": "Something went wrong with the AI service. Please try again.",
        "hi": "AI सर्विस में कुछ गड़बड़ हुई। कृपया फिर कोशिश करें।",
        "hinglish": "AI service mein kuch gadbad hui. Phir se try kijiye.",
    },
    "not_configured": {
        "en": "AI not configured. Add an API key to .env and restart the backend.",
        "hi": "AI not configured. .env में API key डालकर बैकएंड दोबारा चालू करें।",
        "hinglish": "AI not configured. .env mein API key daal kar backend restart kijiye.",
    },
}


def say(key: str, language: Language, text: str = "", store: str = "") -> str:
    return _TEXTS[key][language].format(text=text, store=store)
