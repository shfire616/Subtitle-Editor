import re

def auto_format_text(text):
    """
    Applies formatting rules to remove specific spaces:
    1. Between CJK characters and ASCII Alphanumerics (English/Numbers).
    2. Around Full-width punctuation.
    """
    if not text:
        return ""
        
    # 1. Remove space between CJK and Alphanumeric (e.g., "今日係 3 號" -> "今日係3號")
    # CJK range \u4e00-\u9fff
    # ASCII Alphanum: [a-zA-Z0-9]
    
    # CJK ... [space] ... Alphanum
    text = re.sub(r'([\u4e00-\u9fff])\s+([a-zA-Z0-9])', r'\1\2', text)
    
    # Alphanum ... [space] ... CJK
    text = re.sub(r'([a-zA-Z0-9])\s+([\u4e00-\u9fff])', r'\1\2', text)
    
    # 2. Remove space around Full-width punctuation
    # \u3000-\u303f: CJK Symbols and Punctuation (e.g. 、 。)
    # \uff00-\uffef: Halfwidth and Fullwidth Forms (e.g. ！ ， ： ； （ ）)
    fw_punct = r'[\u3000-\u303f\uff00-\uffef]'
    
    # [Full-width] ... [space]
    text = re.sub(f'({fw_punct})\s+', r'\1', text)
    
    # [space] ... [Full-width]
    text = re.sub(f'\s+({fw_punct})', r'\1', text)
    
    return text
