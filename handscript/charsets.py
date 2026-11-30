"""Character sets per language. Each language lists the characters the user is asked to write."""

LOWER = "abcdefghijklmnopqrstuvwxyz"
UPPER = LOWER.upper()
DIGITS = "0123456789"
PUNCT_BASIC = ".,!?-:;'\"()"
PUNCT_EXTRA = "/&+=@#%*_€$<>[]"

LANGUAGES = {
    "English": "",
    "Deutsch (German)": "äöüÄÖÜß„“",
    "Français (French)": "àâæçéèêëîïôœùûüÿÀÂÆÇÉÈÊËÎÏÔŒÙÛÜŸ«»",
    "Español (Spanish)": "áéíñóúüÁÉÍÑÓÚÜ¿¡",
    "Italiano (Italian)": "àèéìíîòóùúÀÈÉÌÍÎÒÓÙÚ",
    "Português (Portuguese)": "áâãàçéêíóôõúÁÂÃÀÇÉÊÍÓÔÕÚ",
    "Nederlands (Dutch)": "éëïóöüÉËÏÓÖÜ",
    "Svenska (Swedish)": "åäöÅÄÖ",
    "Dansk / Norsk": "æøåÆØÅ",
    "Polski (Polish)": "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ",
    "Čeština (Czech)": "áčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ",
    "Slovenščina (Slovenian)": "čšžćđČŠŽĆĐ",
    "Türkçe (Turkish)": "çğıöşüÇĞİÖŞÜ",
}

GROUPS = {
    "lower": ("Lowercase letters", LOWER),
    "upper": ("Uppercase letters", UPPER),
    "digits": ("Digits", DIGITS),
    "punct": ("Basic punctuation", PUNCT_BASIC),
    "extra": ("Extra symbols", PUNCT_EXTRA),
    "lang": ("Language-specific letters", None),
}

DEFAULT_GROUPS = ["lower", "upper", "digits", "punct", "lang"]


def characters_for(language: str, groups) -> str:
    out = []
    for g in groups:
        chars = LANGUAGES.get(language, "") if g == "lang" else GROUPS[g][1]
        for c in chars:
            if c not in out:
                out.append(c)
    return "".join(out)
