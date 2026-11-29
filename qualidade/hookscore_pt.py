#!/usr/bin/env python3
"""hookscore_pt.py - versão em português do Brasil do pontuador de ganchos do /ig-reel.

Usa as mesmas cinco propriedades e a mesma fórmula do hookscore.py original (ig-reel), trocando
os vocabulários (números falados, dinheiro, tensão, aberturas fracas, imperativos, quem é o "você")
por equivalentes em português. Não prevê visualizações: só separa gancho fraco de gancho com
os ingredientes certos. O gráfico de retenção do Instagram vale mais que esta nota.

Uso:
  python -X utf8 hookscore_pt.py ganchos.txt         # um gancho por linha, em ranking
  python -X utf8 hookscore_pt.py --gancho "Ninguém te conta que..."
  python -X utf8 hookscore_pt.py ganchos.txt --json
"""
import argparse, json, os, re, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import hookscore as H  # noqa: E402  (o original, sem modificações)

H.WORD_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9$%'’-]+")
H.NUMBER_RE = re.compile(
    r"R\$\s?\d[\d.]*(?:,\d+)?"
    r"|\b\d[\d.]*(?:,\d+)?\s?(?:%|x\b|h\b|horas?\b|min\b|minutos?\b|dias?\b|semanas?\b|meses\b|mês\b|anos?\b"
    r"|litros?\b|l\b|ml\b|kg\b|g\b|cm\b|w\b|reais\b|pe[çc]as\b|unidades\b|potes\b)?", re.IGNORECASE)
H.PROPER_RE = re.compile(r"(?<!^)\b[A-ZÀ-Ý][a-zà-ÿ]{2,}\b")
H.SPOKEN_NUMBERS = {
    "zero", "dois", "duas", "três", "tres", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze",
    "doze", "quinze", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa",
    "cem", "cento", "mil", "milhão", "milhões", "metade", "dobro", "triplo", "dúzia",
}
H.MONEY_WORDS = {
    "reais", "real", "centavos", "conto", "contos", "pila", "desconto", "preço", "barato", "barata",
    "grátis", "frete", "cupom", "cashback", "pix", "off", "promoção", "economia",
}
H.STAKES = {
    "pare", "nunca", "errado", "erro", "erros", "perdi", "perde", "perder", "caro", "cara", "custa", "custou",
    "gastei", "gasto", "desperdício", "ninguém", "não", "nao", "nem", "nada", "sem", "só", "apenas", "ainda",
    "já", "antes", "até", "mas", "menos", "sério", "verdade", "segredo", "escondido", "golpe", "mentira",
    "proibido", "pior", "odeio", "arrependi", "problema", "risco", "cuidado", "atenção", "evite", "troque",
    "trocar", "substitui", "chega", "acabou", "esquece", "esqueça", "grátis", "economizei", "economizar",
    "vale", "vs", "versus", "deveria", "primeiro", "quebrou", "estragou", "metade", "barato", "baratinho",
}
H.WEAK_OPENERS = [
    "oi", "olá", "ola", "e aí", "eai", "gente", "pessoal", "galera", "bom dia", "boa tarde", "boa noite",
    "hoje", "então", "entao", "bom", "tipo", "olha", "olha esse", "olha essa", "neste", "nesse", "no vídeo",
    "vou te", "vou mostrar", "eu vim", "vim mostrar", "quero mostrar", "deixa eu", "tudo bem", "seja bem",
    "bem-vindo", "isso aqui", "esse é", "essa é", "achado", "mais um",
]
H.IMPERATIVES = {
    "pare", "corre", "corra", "salva", "salve", "compra", "compre", "troque", "troca", "use", "usa", "faça",
    "faz", "nunca", "evite", "esquece", "esqueça", "aproveita", "aproveite", "veja", "assiste", "testa",
    "teste", "copia", "copie", "guarda", "guarde", "coloca", "coloque", "descubra", "confere", "confira",
}
H.DEALBREAKERS = [
    (re.compile(r"(?i)^\s*(?:para de rolar|pare de rolar|não passa|nao passa|espera aí|espera ai)"),
     "Abre pedindo atenção (\"para de rolar\"). Pedir atenção mostra que ela não foi conquistada."),
    (re.compile(r"(?i)\b(?:n[eo]ss?e vídeo|no vídeo de hoje|vou te mostrar|vim (?:te )?mostrar|hoje eu vim)\b"),
     "Preâmbulo de vídeo. Apague e abra direto no que interessa."),
    (re.compile(r"(?i)^\s*(?:oi|olá|ola|e aí|eai|fala,? galera|bom dia|boa tarde|boa noite|tudo bem|gente|pessoal)\b"),
     "Saudação. Ninguém abriu o feed para ser cumprimentado."),
    (H.HASHTAG_RE, "Hashtag no gancho. Hashtag vai no fim da legenda, se for."),
    (H.EMOJI_RE, "Emoji no gancho. No texto grande da tela cabem palavras ou emoji, não os dois."),
]


def check_address(text):
    low = text.lower()
    w = [x.lower().strip("'’") for x in H.words(text)]
    if re.search(r"\b(você|voce|vc|te|teu|tua|seu|sua|seus|suas|contigo)\b", low):
        return 100.0, "fala com quem está assistindo"
    if w and w[0] in H.IMPERATIVES:
        return 90.0, f"abre com ordem (\"{w[0]}\")"
    if re.search(r"\b(eu|meu|minha|me|nós|nosso|nossa|a gente)\b", low):
        return 70.0, "primeira pessoa, sem falar com o espectador"
    return 35.0, "terceira pessoa, ninguém na conversa"


H.check_address = check_address
NOMES = {"LENGTH": "TAMANHO", "SPECIFICITY": "CONCRETO", "STAKES": "TENSÃO", "FRONTLOAD": "NA FRENTE", "ADDRESS": "COM VOCÊ"}


def avaliar(g):
    res, nota, veredito, flags = H.run(g)
    fraca = min(H.CHECKS, key=lambda c: res[c][0])
    return {"gancho": g, "nota": round(nota, 1), "veredito": {"STRONG": "FORTE", "OK": "OK", "WEAK": "FRACO"}[veredito],
            "propriedades": {NOMES[k]: round(v[0], 1) for k, v in res.items()}, "mais_fraca": NOMES[fraca],
            "detalhe_mais_fraca": res[fraca][1], "alertas": flags}


def main():
    ap = argparse.ArgumentParser(description="Pontua ganchos de Reels em português.")
    ap.add_argument("arquivo", nargs="?", default="-")
    ap.add_argument("--gancho")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    linhas = [a.gancho] if a.gancho else [l.strip() for l in (sys.stdin.read() if a.arquivo == "-" else open(a.arquivo, encoding="utf-8").read()).splitlines() if l.strip()]
    out = sorted((avaliar(g) for g in linhas), key=lambda r: -r["nota"])
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=2)); return
    print("\nRANKING DE GANCHOS (pt-BR)\n" + "=" * 78)
    for i, r in enumerate(out, 1):
        g = r["gancho"] if len(r["gancho"]) <= 62 else r["gancho"][:59] + "..."
        print(f"{'->' if i == 1 else '  '} {r['nota']:5.1f} {r['veredito']:<6} {g}")
        print(f"        mais fraca: {r['mais_fraca']} - {r['detalhe_mais_fraca']}")
        for f in r["alertas"]:
            print(f"        ALERTA: {f}")
    print("\nGrave o primeiro. Se o primeiro estiver abaixo de 50, nenhum destes é o gancho.\n")
    sys.exit(0 if out and out[0]["nota"] >= 70 else 1)


if __name__ == "__main__":
    main()
