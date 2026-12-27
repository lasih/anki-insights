"""Build the Russian learner list from the original ranked Anki export."""

import csv
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import pymorphy3
from wordfreq import top_n_list, word_frequency

WORD = re.compile(r"[а-яё]+(?:-[а-яё]+)*")


def word_set(text):
    return frozenset(text.split())


# Reviewed against the glosses and examples in the supplied export. In particular
# вина means guilt here, воскресенье is Sunday, and белка is a squirrel.
KEEP = word_set("""
банка безразлично белка больше булочная вежливо ветрено вина воскресенье все всего
глоток горе давай давайте дальше данные деньги должен дома дорогой достичь душ его
замечательно запасной извините издалека их каков ладно лучше математика меньше
местами наличные некого неудивительно обязан ожерелье отвратительно отчего очевидно
пар печенье подержанный подозреваемый поехали позже потрясающий похмелье простите
раньше расстроенный родной сверхурочно сиденье слышно снимок суть счастье трусы
угодно уставший ушиб хуже чаевые морепродукты наручники
""")
CORRECTIONS = {
    "ее": "её",
    "носки": "носок",
    "стой": "стоять",
    "тем": "тот",
    "прибыли": "прибыть",
}
OMIT = word_set("""
фома джон мария сша япония чикаго париж лондон элис йорк китай германия гавайи рим
австралия америка нло россия марс франция канада иисус вашингтон ком сан съем полставки
таки ланч
""")

# Supplemental frequency candidates. Filter proper names, abbreviations,
# fragments, misanalyses and variants already covered by the learner list.
EXCLUDE_TAGS = {
    "Name",
    "Surn",
    "Patr",
    "Geox",
    "Orgn",
    "Trad",
    "Abbr",
    "Init",
    "Erro",
    "Dist",
    "Arch",
    "Slng",
    "Infr",
    "UNKN",
    "LATN",
}
EXCLUDE_WORDS = word_set("""
должный тем деньга больший московский б го многий ж сей э рада чтоб достигнуть мм
счастие наслать среднее де сан ладный кой киевский дон летие ан второе динамо крымский
вица ка кремль сити ван каковой старое индий донецкий топ экс ми таки парка сочить зенит
""")
SUPPLEMENT = """
здравствуй здравствуйте знакомство будни ноль четырнадцать девятнадцать четыреста
седьмой восьмой девятый десятый четверть тётя внучка отчество португальский алфавит
словарь программист пожарный ученица продавщица пёс берёза картошка огурец помидор чеснок капуста лимон груша
клубника ягода арбуз гречка каша макароны борщ сытый вилка ложка лампа плита
стиральный шапка копейка трамвай облако светло ёлка жёлтый оранжевый коричневый
фиолетовый узкий наслаждаться заканчивать кто-то кто-нибудь что-то что-нибудь где-то
где-нибудь когда-то когда-нибудь какой-то какой-нибудь почему-то кто-либо как-то куда-то
всё-таки что-либо чуть-чуть по-моему по-русски по-английски по-испански по-французски
по-разному по-прежнему по-настоящему во-первых во-вторых из-за из-под кажется
"""


def exported_words(path, morph):
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, delimiter="\t")
        for row in rows:
            if not row or row[0].startswith("#"):
                continue
            if len(row) < 2 or not row[0].isdigit():
                raise ValueError(f"Expected rank and word on line {rows.line_num}")
            word = unicodedata.normalize("NFC", row[1].strip().casefold())
            if not WORD.fullmatch(word):
                raise ValueError(f"Unexpected word on line {rows.line_num}: {word!r}")
            if word in OMIT:
                continue
            if word in KEEP:
                yield word
            elif word in CORRECTIONS:
                yield CORRECTIONS[word]
            else:
                yield morph.parse(word)[0].normal_form


def usable(parse):
    return (
        parse.is_known
        and parse.tag.POS
        and parse.tag.grammemes.isdisjoint(EXCLUDE_TAGS)
    )


def frequent_lemmas(morph):
    scores = Counter()
    for word in top_n_list("ru", 60000):
        if not re.fullmatch("[а-яё]+", word):
            continue
        parses = morph.parse(word)
        if not usable(parses[0]) and parses[0].score >= 0.45:
            continue
        best = next((p for p in parses if usable(p)), None)
        if best and re.fullmatch("[а-яё]+", best.normal_form):
            scores[best.normal_form] += word_frequency(word, "ru")
    return [word for word, _ in scores.most_common(2500)]


def build(path):
    morph = pymorphy3.MorphAnalyzer(lang="ru")
    entries = dict.fromkeys(exported_words(path, morph))
    ranked = frequent_lemmas(morph)
    # Preserve the export's relative order. Insert only new frequency candidates.
    result = []
    original = list(entries)
    for index in range(max(len(original), len(ranked))):
        if index < len(original):
            result.append(original[index])
        if index < len(ranked):
            word = ranked[index]
            if word not in entries and word not in EXCLUDE_WORDS:
                result.append(word)
    words = list(dict.fromkeys(result + SUPPLEMENT.split()))
    for word in words:
        if not WORD.fullmatch(word) or not morph.word_is_known(word, strict=True):
            raise ValueError(f"Check dictionary spelling: {word}")
    return words


if __name__ == "__main__":
    source, destination = map(Path, sys.argv[1:])
    if source.resolve() == destination.resolve():
        raise ValueError("Keep the original export separate from the learner list")
    destination.write_text("\n".join(build(source)) + "\n", encoding="utf-8")
