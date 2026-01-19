import re

CJK_ASCII_RE = re.compile(r'([\u4e00-\u9fff])\s+([a-zA-Z0-9])')
ASCII_CJK_RE = re.compile(r'([a-zA-Z0-9])\s+([\u4e00-\u9fff])')
FW_PUNCT = r'[\u3000-\u303f\uff00-\uffef]'
FW_PUNCT_RIGHT_RE = re.compile(rf'({FW_PUNCT})\s+')
FW_PUNCT_LEFT_RE = re.compile(rf'\s+({FW_PUNCT})')

def auto_format_text(text):
    """
    Applies formatting rules to remove specific spaces:
    1. Between CJK characters and ASCII Alphanumerics (English/Numbers).
    2. Around Full-width punctuation.
    """
    if not text:
        return ""
        
    # 1. Remove space between CJK and Alphanumeric (e.g., "今日係 3 號" -> "今日係3號")
    text = CJK_ASCII_RE.sub(r"\1\2", text)
    text = ASCII_CJK_RE.sub(r"\1\2", text)

    # 2. Remove space around Full-width punctuation
    text = FW_PUNCT_RIGHT_RE.sub(r"\1", text)
    text = FW_PUNCT_LEFT_RE.sub(r"\1", text)

    return text
