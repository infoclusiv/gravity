"""Safe archive symbol names, including single-letter and Unicode bases."""
import unicodedata


def valid_usdt_symbol(symbol):
    if not isinstance(symbol,str) or not symbol.endswith("USDT"):
        return False
    base=symbol[:-4]
    return (1<=len(base)<=30 and all(
        "A"<=c<="Z" or "0"<=c<="9" or unicodedata.category(c)=="Lo"
        for c in base))
