import re

# A line break is part of the subtitle layout, even next to punctuation.
INLINE_SPACE = r'[^\S\r\n\u2028\u2029]+'
CJK_ASCII_RE = re.compile(rf'([\u4e00-\u9fff]){INLINE_SPACE}([a-zA-Z0-9])')
ASCII_CJK_RE = re.compile(rf'([a-zA-Z0-9]){INLINE_SPACE}([\u4e00-\u9fff])')
FW_PUNCT = r'[\u3000-\u303f\uff00-\uffef]'
FW_PUNCT_RIGHT_RE = re.compile(rf'({FW_PUNCT}){INLINE_SPACE}')
FW_PUNCT_LEFT_RE = re.compile(rf'{INLINE_SPACE}({FW_PUNCT})')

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
