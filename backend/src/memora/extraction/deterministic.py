"""Extractor determinista por reglas/regex en español (P1).

Sin LLM, sin red, sin estado: misma entrada -> misma salida. Es el proveedor de pruebas
(`is_test = True`): sus resultados deben etiquetarse como test/deterministic, no como IA.

Estrategia de categorías: cada hecho se emite con UNA sola categoría, igual que
`examples/demo_dataset.json`, y el extractor no conoce perfiles (el motor de políticas decide
después qué perfil puede guardar qué). Cuando un mismo hecho podría ir a varias categorías se
decide por la frase que lo introduce:
  - «me mudé / vivo en X»          -> destination, clave user.current_city (como el demo)
  - «viajaré a X / mi destino es X» -> destination, clave user.destination_city
  - «presupuesto de viaje|vacaciones» -> travel_budget; «presupuesto de compras|comprar» -> shopping_budget
    (un «presupuesto» sin calificar NO se extrae: es ambiguo y no se inventa la categoría)
  - discapacidad/movilidad -> accessibility_needs (sensibilidad `sensitive`); la categoría
    `disability` de las listas de consentimiento no se emite.
Los valores (`value`) son siempre texto, como en el demo: «2000000 COP», «6», «Medellín».
Importancia/confianza son constantes por regla (ver tabla `_RULES`): 0.98 para frases directas
y explícitas, menos para léxicos cerrados o frases de futuro/ambiguas.
Moneda por defecto cuando no se indica: COP (el entorno de la demo es colombiano).
Si varias frases producen la misma `canonical_key` en un mismo texto, gana la última.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterator

from memora.domain.enums import MemoryKind, Sensitivity
from memora.extraction.base import ExtractedCandidate

_SUBJECT = "usuario"

# --------------------------------------------------------------------------- utilidades

_CAP = "A-ZÁÉÍÓÚÑ"
_LOW = "a-záéíóúñ"
_CITY = (
    rf"(?P<city>[{_CAP}][{_LOW}]+(?:\s+(?:(?:de\s+(?:la\s+)?|del\s+)?)[{_CAP}][{_LOW}]+){{0,2}})"
)
_STOP = re.compile(
    r"\s+(?:y\s+(?:tengo|estudio|estoy|mi|me|ahora|quiero|soy|prefiero|uso|vivo|viajo)"
    r"|pero|aunque|porque|desde)\b",
    re.IGNORECASE,
)
_NOT_A_NEW_CLAUSE = r"(?!(?:tengo|estudio|estoy|mi|me|ahora|quiero|soy|prefiero|uso|vivo)\b)"
_MONTH = (
    r"(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre"
    r"|noviembre|diciembre)"
)
_CONNECTORS = {"de", "del", "la", "las", "el", "los", "en", "y", "e", "para"}


def _fold(s: str) -> str:
    """Minúsculas y sin tildes, para comparar."""
    return "".join(
        c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c)
    )


def _slug(s: str, limit: int = 40) -> str:
    return re.sub(r"[^a-z0-9]+", "_", _fold(s)).strip("_")[:limit]


def _cut(s: str) -> str:
    """Recorta una captura libre donde empieza otra cláusula («... y tengo alergia»)."""
    return _STOP.split(s, maxsplit=1)[0].strip(" ,.;:")


def _title(s: str) -> str:
    words = s.split()
    return " ".join(
        w if (i and w.lower() in _CONNECTORS) else w[:1].upper() + w[1:] for i, w in enumerate(words)
    )


def _cand(
    key: str,
    category: str,
    content: str,
    predicate: str,
    value: str,
    importance: float,
    confidence: float,
    sensitivity: Sensitivity = Sensitivity.NORMAL,
) -> ExtractedCandidate:
    return ExtractedCandidate(
        canonical_key=key,
        content=content,
        category=category,
        kind=MemoryKind.SEMANTIC,
        subject=_SUBJECT,
        predicate=predicate,
        value=value,
        importance=importance,
        confidence=confidence,
        sensitivity=sensitivity,
    )


# --------------------------------------------------------------------------- importes

_NUM = r"(?:\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)"
_AMOUNT = (
    r"(?P<c1>US\$|\$|€|USD|COP|EUR)?\s*(?P<num>" + _NUM + r")"
    r"(?:\s*(?P<mult>millones|mill[oó]n|mil|k)\b)?"
    r"(?:\s+(?:de\s+)?(?P<c2>COP|USD|EUR|pesos(?:\s+colombianos)?|d[oó]lares|euros)\b)?"
)
_THOUSANDS = re.compile(r"\d{1,3}(?:[.,]\d{3})+")
_MULT = {"millones": 1_000_000, "millon": 1_000_000, "mil": 1_000, "k": 1_000}
_CURRENCY = {
    "us$": "USD", "usd": "USD", "dolares": "USD",
    "€": "EUR", "eur": "EUR", "euros": "EUR",
}  # fmt: skip


def _parse_amount(m: re.Match[str]) -> tuple[int, str]:
    num, mult = m["num"], m["mult"]
    if mult:
        value = float(num.replace(",", ".")) * _MULT[_fold(mult)]
    elif _THOUSANDS.fullmatch(num):
        value = int(re.sub(r"[.,]", "", num))
    else:
        value = float(num.replace(",", "."))
    cur = _fold(m["c2"] or m["c1"] or "")
    return round(value), _CURRENCY.get(cur.split()[0] if cur else "", "COP")


def _fmt_money(amount: int, cur: str) -> str:
    return f"{amount:,}".replace(",", ".") + f" {cur}"


_BUDGET = re.compile(
    r"\bpresupuesto\s+(?:de|para)\s+(?:(?:el|mi|un|los|las)\s+)?"
    r"(?P<scope>viajes?|vacaciones|compras?|comprar)\b[^\d$€.;]{0,40}?" + _AMOUNT,
    re.IGNORECASE,
)


def _rule_budget(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    for m in _BUDGET.finditer(text):
        amount, cur = _parse_amount(m)
        if amount <= 0:
            continue
        money = _fmt_money(amount, cur)
        if _fold(m["scope"]).startswith(("viaje", "vacacion")):
            yield m.start(), _cand(
                "user.travel_budget", "travel_budget",
                f"El presupuesto de viaje es de {money}.", "tiene_presupuesto_de_viaje",
                f"{amount} {cur}", 0.84, 0.98,
            )  # fmt: skip
        else:
            yield m.start(), _cand(
                "user.shopping_budget", "shopping_budget",
                f"El presupuesto de compras es de {money}.", "tiene_presupuesto_de_compras",
                f"{amount} {cur}", 0.80, 0.95,
            )  # fmt: skip


# --------------------------------------------------------------------------- ciudad / destino

_CURRENT_CITY = re.compile(
    r"(?i:\b(?:me\s+mud[ée]|vivo|resido|estoy\s+viviendo|me\s+mudo|me\s+mudar[ée]))\s+"
    rf"(?i:a|en)\s+{_CITY}"
)
_DEST_CITY = re.compile(
    r"(?i:\b(?:voy\s+a\s+viajar|vamos\s+a\s+viajar|quiero\s+viajar|quisiera\s+viajar"
    r"|planeo\s+viajar|viajar[ée]|viajaremos|viajo))\s+(?i:a|hacia)\s+" + _CITY
)
_DEST_IS = re.compile(r"(?i:\bmi\s+destino\s+(?:es|ser[áa]))\s+" + _CITY)


def _rule_city(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    for m in _CURRENT_CITY.finditer(text):
        future = _fold(m[0]).startswith(("me mudare", "me mudo"))
        yield m.start(), _cand(
            "user.current_city", "destination",
            f"El usuario vive en {m['city']}.", "vive_en", m["city"],
            0.72, 0.80 if future else 0.98,
        )  # fmt: skip
    for pat in (_DEST_CITY, _DEST_IS):
        for m in pat.finditer(text):
            yield m.start(), _cand(
                "user.destination_city", "destination",
                f"El destino del viaje es {m['city']}.", "viaja_a", m["city"], 0.75, 0.90,
            )  # fmt: skip


# --------------------------------------------------------------------------- fechas de viaje

_DATE = (
    rf"(?P<date>del\s+\d{{1,2}}\s+al\s+\d{{1,2}}\s+de\s+{_MONTH}(?:\s+de\s+\d{{4}})?"
    rf"|\d{{1,2}}\s+de\s+{_MONTH}(?:\s+de\s+\d{{4}})?|{_MONTH}(?:\s+de\s+\d{{4}})?)"
)
_TRAVEL_DATES = re.compile(
    r"\b(?:viajo|viajar[ée]|viajamos|viajaremos|voy\s+a\s+viajar|vamos\s+a\s+viajar|salgo|salimos"
    r"|mi\s+viaje\s+(?:es|ser[áa])|el\s+viaje\s+es|las\s+fechas\s+(?:del\s+viaje\s+)?(?:son|ser[áa]n))"
    rf"(?:\s+(?:a|hacia)\s+(?-i:[{_CAP}][{_LOW}]+(?:\s+[{_CAP}][{_LOW}]+){{0,2}}))?"
    rf"\s+(?:(?:el|en|para\s+el|del)\s+)?{_DATE}\b",
    re.IGNORECASE,
)


def _rule_travel_dates(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    for m in _TRAVEL_DATES.finditer(text):
        date = m["date"].lower()
        yield m.start(), _cand(
            "user.travel_dates", "travel_dates",
            f"Las fechas de viaje son {date}.", "viaja_en", date, 0.70, 0.90,
        )  # fmt: skip


# --------------------------------------------------------------------------- preferencias de viaje

_TRAVEL_LEX = {
    "beach": ("playa", r"playas?"),
    "mountain": ("montaña", r"monta[ñn]as?"),
    "hotel": ("hoteles", r"hoteles|hotel"),
    "hostel": ("hostales", r"hostales|hostal"),
    "plane": ("avión", r"avi[óo]n|vuelos\s+directos"),
    "bus": ("bus", r"bus|autob[úu]s"),
    "adventure": ("aventura", r"aventura"),
    "nature": ("naturaleza", r"naturaleza|ecoturismo"),
    "camping": ("camping", r"camping|acampar"),
    "cruise": ("crucero", r"cruceros?"),
}
_TRAVEL_PREF = re.compile(
    r"\b(?:prefiero|me\s+gusta(?:n)?|me\s+encanta(?:n)?)\s+(?:viajar\s+)?"
    r"(?:(?:a|en|por|con|los|las|el|la|un|una)\s+){0,2}"
    r"(?P<kw>" + "|".join(f"(?P<{k}>{v[1]})" for k, v in _TRAVEL_LEX.items()) + r")\b",
    re.IGNORECASE,
)


def _rule_travel_pref(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    for m in _TRAVEL_PREF.finditer(text):
        slug = next(k for k in _TRAVEL_LEX if m[k])
        label = _TRAVEL_LEX[slug][0]
        yield m.start(), _cand(
            f"user.travel_preference.{slug}", "travel_preferences",
            f"Prefiere viajar con/a: {label}.", "prefiere_en_viajes", label, 0.60, 0.80,
        )  # fmt: skip


_ACCESS_LEX = {
    "wheelchair": ("silla de ruedas", r"silla\s+de\s+ruedas"),
    "reduced_mobility": ("movilidad reducida", r"movilidad\s+reducida"),
}
_ACCESS = re.compile(
    r"\b(?:uso|necesito|requiero|viajo\s+con|tengo)\b[^.,;]{0,25}?\b"
    r"(?:" + "|".join(f"(?P<{k}>{v[1]})" for k, v in _ACCESS_LEX.items()) + r")\b",
    re.IGNORECASE,
)


def _rule_accessibility(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    for m in _ACCESS.finditer(text):
        slug = next(k for k in _ACCESS_LEX if m[k])
        label = _ACCESS_LEX[slug][0]
        yield m.start(), _cand(
            f"user.accessibility_need.{slug}", "accessibility_needs",
            f"Tiene una necesidad de accesibilidad: {label}.", "necesita_accesibilidad", label,
            0.90, 0.85, Sensitivity.SENSITIVE,
        )  # fmt: skip


# --------------------------------------------------------------------------- académico

_PROGRAM_STARTERS = {
    "ingenieria", "medicina", "derecho", "administracion", "contaduria", "psicologia",
    "arquitectura", "diseno", "economia", "biologia", "quimica", "fisica", "matematicas",
    "enfermeria", "comunicacion", "odontologia", "licenciatura", "ciencias", "negocios",
    "sistemas", "filosofia", "historia", "sociologia", "veterinaria", "nutricion",
}  # fmt: skip
_STUDY_PROGRAM = re.compile(
    r"(?i:\b(?:estudio|estudiando|soy\s+estudiante\s+de|curso\s+la\s+carrera\s+de))\s+"
    r"(?P<p>[^,.;\n]{3,60})"
)
_CAREER_IS = re.compile(
    r"(?i:\b(?:mi\s+carrera\s+es|mi\s+carrera\s+es\s+la\s+de|estudio\s+la\s+carrera\s+de))\s+"
    r"(?P<p>[^,.;\n]{3,60})"
)


def _rule_program(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    seen: set[int] = set()
    for pat, need_starter in ((_CAREER_IS, False), (_STUDY_PROGRAM, True)):
        for m in pat.finditer(text):
            program = _cut(m["p"])
            first = _fold(program.split()[0]) if program else ""
            if not program or (need_starter and first not in _PROGRAM_STARTERS):
                continue
            if m.start() in seen:
                continue
            seen.add(m.start())
            program = _title(program)
            yield m.start(), _cand(
                "user.academic_program", "academic_program",
                f"El usuario estudia {program}.", "estudia", program, 0.82, 0.98,
            )  # fmt: skip


_ORDINALS = {
    "primer": 1, "primero": 1, "segundo": 2, "tercer": 3, "tercero": 3, "cuarto": 4,
    "quinto": 5, "sexto": 6, "septimo": 7, "octavo": 8, "noveno": 9, "decimo": 10,
}  # fmt: skip
_SEMESTER = re.compile(
    r"(?i:\b(?:estoy\s+cursando|cursando|curso|voy\s+en|estoy\s+en|estoy\s+viendo))\s+(?:el\s+)?"
    r"(?:(?P<word>primer|primero|segundo|tercer|tercero|cuarto|quinto|sexto|s[ée]ptimo|octavo"
    r"|noveno|d[ée]cimo)|(?P<num>\d{1,2})\s*(?:º|°|\.º|to|vo|mo|do|er|ro)?)\s+semestre\b"
)


def _rule_semester(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    for m in _SEMESTER.finditer(text):
        n = _ORDINALS[_fold(m["word"])] if m["word"] else int(m["num"])
        if not 1 <= n <= 14:
            continue
        yield m.start(), _cand(
            "user.current_semester", "academic_progress",
            f"El usuario cursa el semestre {n}.", "cursa_semestre", str(n), 0.75, 0.95,
        )  # fmt: skip


_SUBJ_ITEM = (
    rf"{_NOT_A_NEW_CLAUSE}[^\W\d_][\wáéíóúñ]*"
    rf"(?:\s+(?:de|del|a|la)\s+[^\W\d_][\wáéíóúñ]*|\s+[{_CAP}][\wáéíóúñ]*)*"
)
_SUBJECTS = re.compile(
    r"(?i:\b(?:estoy\s+(?:cursando|viendo|tomando)|curso|veo)\s+"
    r"(?:la|las)\s+(?:materias?|asignaturas?)(?:\s+de)?|\bmis\s+materias\s+"
    r"(?:de\s+este\s+semestre\s+)?(?:son|incluyen))\s+"
    rf"(?P<items>{_SUBJ_ITEM}(?:(?:\s*,\s*y\s+|\s*,\s*|\s+y\s+){_SUBJ_ITEM})*)"
)


def _rule_subjects(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    for m in _SUBJECTS.finditer(text):
        for item in re.split(r"\s*,\s*y\s+|\s*,\s*|\s+y\s+", m["items"]):
            name = _title(item.strip())
            if len(name) < 3:
                continue
            yield m.start(), _cand(
                f"user.subject.{_slug(name)}", "subjects",
                f"El usuario cursa la materia {name}.", "cursa_materia", name, 0.65, 0.90,
            )  # fmt: skip


_LEARN_PREF = re.compile(
    r"(?i:\b(?:aprendo\s+mejor|prefiero\s+aprender))\s+"
    r"(?P<how>(?i:con|viendo|haciendo|de|mediante|por\s+medio\s+de)\s+[^,.;\n]{3,50})"
)


def _rule_learning_pref(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    for m in _LEARN_PREF.finditer(text):
        how = _cut(m["how"]).lower()
        yield m.start(), _cand(
            "user.learning_preference", "learning_preferences",
            f"Aprende mejor {how}.", "aprende_mejor", how, 0.70, 0.90,
        )  # fmt: skip


_STUDY_GOAL = re.compile(
    r"(?i:\b(?:quiero|necesito|planeo|mi\s+meta\s+es|mi\s+objetivo(?:\s+de\s+estudio)?\s+es))\s+"
    r"(?P<g>(?i:aprobar|graduarme|terminar\s+la\s+carrera|sacar\s+\d|mejorar\s+mi\s+promedio"
    r"|mejorar\s+mis\s+notas|dominar|aprender)\b[^,.;\n]{0,50})"
)


def _rule_study_goal(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    for m in _STUDY_GOAL.finditer(text):
        goal = _cut(m["g"]).lower()
        yield m.start(), _cand(
            f"user.study_goal.{_slug(goal)}", "study_goals",
            f"Meta de estudio: {goal}.", "meta_de_estudio", goal, 0.70, 0.85,
        )  # fmt: skip


# --------------------------------------------------------------------------- compras

_SIZE_KIND = {
    "zapatos": "shoes", "calzado": "shoes", "ropa": "clothing", "camisa": "shirt",
    "camisas": "shirt", "camiseta": "shirt", "camisetas": "shirt", "pantalon": "pants",
    "pantalones": "pants",
}  # fmt: skip
_KIND_RE = r"(?:zapatos|calzado|ropa|camisas?|camisetas?|pantal[óo]n(?:es)?)"
_SIZE = re.compile(
    rf"\b(?:mi\s+talla(?:\s+de\s+(?P<k1>{_KIND_RE}))?\s+es|uso\s+talla(?:\s+de\s+(?P<k2>{_KIND_RE}))?"
    rf"|(?P<k3>calzo)(?:\s+talla)?)\s+(?:la\s+)?(?P<v>\d{{2}}(?:[.,]5)?|XXL|XL|XS|S|M|L)\b",
    re.IGNORECASE,
)


def _rule_size(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    for m in _SIZE.finditer(text):
        raw = m["k1"] or m["k2"]
        kind = "shoes" if m["k3"] else _SIZE_KIND.get(_fold(raw or ""), "clothing")
        size = m["v"].upper().replace(",", ".")
        yield m.start(), _cand(
            f"user.size_preference.{kind}", "size_preferences",
            f"Su talla ({kind}) es {size}.", "usa_talla", size, 0.65, 0.92,
        )  # fmt: skip


_BRAND_WORD = rf"[{_CAP}0-9][\wáéíóúñ&-]*"
_BRAND = re.compile(
    r"(?i:\b(?:prefiero|me\s+gusta(?:n)?|compro|siempre\s+compro|solo\s+compro))\s+"
    rf"(?i:(?:comprar\s+)?(?:las?\s+)?marcas?)\s+(?P<b>{_BRAND_WORD}(?:\s+{_BRAND_WORD})?)"
)


def _rule_brand(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    for m in _BRAND.finditer(text):
        brand = m["b"]
        yield m.start(), _cand(
            f"user.brand_preference.{_slug(brand)}", "brand_preferences",
            f"Prefiere la marca {brand}.", "prefiere_marca", brand, 0.60, 0.88,
        )  # fmt: skip


_PRODUCT_PREF = re.compile(
    r"(?i:\bprefiero\s+(?:comprar\s+)?)"
    r"(?P<n>productos|ropa|zapatos|port[áa]tiles|laptops?|celulares|tel[ée]fonos|computadores?)\s+"
    r"(?P<a>(?:de|con|sin|m[áa]s)\s+[^,.;\n]{2,40}|ecol[óo]gic\w+|livian\w+|baratos?"
    r"|econ[óo]mic\w+|ligeros?)",
    re.IGNORECASE,
)


def _rule_product_pref(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    for m in _PRODUCT_PREF.finditer(text):
        noun, attr = m["n"].lower(), _cut(m["a"]).lower()
        yield m.start(), _cand(
            f"user.product_preference.{_slug(noun)}", "product_preferences",
            f"Prefiere {noun} {attr}.", "prefiere_producto", f"{noun} {attr}", 0.60, 0.80,
        )  # fmt: skip


# --------------------------------------------------------------------------- salud (sensible)

_ART = r"(?:a\s+(?:la|los|las)|al|a)"
_ALLERGEN = rf"{_NOT_A_NEW_CLAUSE}[^\W\d_][\wáéíóúñ]*"
_ALLERGY = re.compile(
    rf"(?i:\b(?:alergias?|al[ée]rgic[oa]))\s+(?i:{_ART})\s+(?P<first>{_ALLERGEN})"
    rf"(?P<rest>(?:\s*,\s*y\s+|\s*,\s*|\s+y\s+)(?i:{_ART})\s+{_ALLERGEN})*"
)
_HEALTH = re.compile(
    r"\b(?:tengo|padezco|sufro\s+de)\s+(?:de\s+)?"
    r"(?P<c>diabetes|asma|hipertensi[óo]n|epilepsia|celiaqu[íi]a|migra[ñn]as?)\b",
    re.IGNORECASE,
)


# El demo usa la clave en inglés para la penicilina; el resto de alérgenos usa el slug en español.
_ALLERGEN_SLUG = {"penicilina": "penicillin"}


def _rule_allergy(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    for m in _ALLERGY.finditer(text):
        items = [m["first"]]
        if m["rest"]:
            for part in re.split(r"\s*,\s*y\s+|\s*,\s*|\s+y\s+", " " + m["rest"].strip(" ,")):
                part = re.sub(rf"^(?i:{_ART})\s+", "", part.strip())
                if part:
                    items.append(part)
        for item in items:
            allergen = item.lower()
            slug = _ALLERGEN_SLUG.get(_slug(allergen), _slug(allergen))
            yield m.start(), _cand(
                f"user.allergy.{slug}", "allergy",
                f"El usuario reportó una alergia: {allergen}.", "es_alergico_a", allergen,
                1.0, 0.98, Sensitivity.HEALTH_SENSITIVE,
            )  # fmt: skip


def _rule_health(text: str) -> Iterator[tuple[int, ExtractedCandidate]]:
    for m in _HEALTH.finditer(text):
        cond = m["c"].lower()
        yield m.start(), _cand(
            f"user.health_condition.{_slug(cond)}", "health",
            f"El usuario reportó {cond}.", "tiene_condicion", cond,
            0.95, 0.90, Sensitivity.HEALTH_SENSITIVE,
        )  # fmt: skip


# Tabla de reglas: (nombre, función). El orden desempata posiciones idénticas.
_RULES: tuple[tuple[str, Callable[[str], Iterator[tuple[int, ExtractedCandidate]]]], ...] = (
    ("city", _rule_city),
    ("budget", _rule_budget),
    ("travel_dates", _rule_travel_dates),
    ("travel_pref", _rule_travel_pref),
    ("accessibility", _rule_accessibility),
    ("program", _rule_program),
    ("semester", _rule_semester),
    ("subjects", _rule_subjects),
    ("learning_pref", _rule_learning_pref),
    ("study_goal", _rule_study_goal),
    ("size", _rule_size),
    ("brand", _rule_brand),
    ("product_pref", _rule_product_pref),
    ("allergy", _rule_allergy),
    ("health", _rule_health),
)


class DeterministicExtractor:
    name = "deterministic"
    is_test = True

    def extract(self, text: str) -> list[ExtractedCandidate]:
        text = re.sub(r"\s+", " ", unicodedata.normalize("NFC", text or "")).strip()
        if not text:
            return []
        found: list[tuple[int, int, ExtractedCandidate]] = []
        for order, (_, rule) in enumerate(_RULES):
            for pos, cand in rule(text):
                found.append((pos, order, cand))
        found.sort(key=lambda t: (t[0], t[1]))
        by_key: dict[str, ExtractedCandidate] = {}
        for _, _, cand in found:
            key = cand.canonical_key or ""
            by_key.pop(key, None)  # gana la última mención; se reordena al final
            by_key[key] = cand
        return list(by_key.values())
