"""Gera um Reel do Achados do Genio: seleciona o produto, monta roteiro e legenda, renderiza.

Uso:
  python main.py --data 2026-11-26 --slot 0            # selecao automatica (slot 0=08h, 1=12h, 2=19h)
  python main.py --produto 58221620099 --slot 0        # forca um produto (teste)
Saida em saida/<data>_<slot>/: reel.mp4, capa.jpg, legenda.txt, meta.json
"""
import argparse
import datetime as dt
import json
import os
import re

import aprendizado
import midia
import selecao
import story
import video2
import video3

BASE = os.path.dirname(os.path.abspath(__file__))
HORARIOS = ["08h", "12h", "19h"]

UNID = ["zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze",
        "treze", "quatorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove"]
DEZ = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa"]
CEM = ["", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos", "setecentos",
       "oitocentos", "novecentos"]


def extenso(n):
    n = int(n)
    if n < 20:
        return UNID[n]
    if n < 100:
        d, u = divmod(n, 10)
        return DEZ[d] + ("" if u == 0 else " e " + UNID[u])
    if n == 100:
        return "cem"
    if n < 1000:
        c, r = divmod(n, 100)
        return CEM[c] + ("" if r == 0 else " e " + extenso(r))
    m, r = divmod(n, 1000)
    pre = "mil" if m == 1 else extenso(m) + " mil"
    return pre + ("" if r == 0 else (" e " if r < 100 or r % 100 == 0 else " ") + extenso(r))


def preco_falado(v):
    reais, cent = int(v), int(round((v - int(v)) * 100))
    if cent == 0:
        return f"{extenso(reais)} reais"
    return f"{extenso(reais)} e {extenso(cent)}"


def brl(v):
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


MEDIDAS = {"polegadas", "polegada", "pol", "cm", "mm", "m", "ml", "l", "g", "kg", "w", "v", "unidades", "unidade", "un",
           "peças", "peça", "pçs", "pcs", "pares", "par", "em", "x", "e", "de", "/", "+", "cores", "modelos"}


def nome_curto(nome, max_palavras=6):
    """Nome reconhecivel do produto: pula numeros e medidas do inicio ('8.5 Polegadas 10.5 16 Prancheta...'
    vira 'Prancheta De Desenho...'), preservando 'Kit' quando houver."""
    n = re.split(r"[,|\-–(]", nome)[0]
    pal = n.split()
    kit = bool(pal) and pal[0].lower() == "kit"
    if kit:
        pal = pal[1:]
    while pal and (re.fullmatch(r"[\d.,/x+%]+[a-zA-Z]{0,3}", pal[0]) or pal[0].lower() in MEDIDAS):
        pal = pal[1:]
    if not pal:  # nome so de numeros/medidas: usa o original
        pal = n.split()
    if kit:
        pal = ["Kit"] + pal
    # tira conectores/simbolos soltos no fim (ex.: "Relogio Moderno +", "Kit de")
    while pal and (not re.search(r"\w", pal[-1]) or pal[-1].lower() in {"de", "da", "do", "e", "com", "para", "pra", "+"}):
        pal.pop()
    return " ".join(pal[:max_palavras]).strip() or nome[:40]


GANCHOS = {
    "Casa e cozinha": "Achado pra deixar sua casa mais prática!",
    "Beleza e saúde": "Achado de beleza com preço de outlet!",
    "Moda": "Olha esse achado de moda na Shopee!",
    "Bebês e crianças": "Achado que vai facilitar a rotina com as crianças!",
    "Eletrônicos": "Achado de eletrônico com desconto de verdade!",
    "Games e informática": "Achado pra turbinar seu setup!",
    "Esporte e lazer": "Achado pra quem gosta de se movimentar!",
    "Pet": "Achado pro seu pet!",
    "Papelaria e hobbies": "Achado de papelaria que vale a pena!",
    "Automotivo": "Achado pro seu carro!",
    "Mercado": "Achado de mercado com preço baixo!",
}

HASHTAGS = {
    "Casa e cozinha": "#casaorganizada", "Beleza e saúde": "#beleza", "Moda": "#moda",
    "Bebês e crianças": "#maternidade", "Eletrônicos": "#tecnologia", "Games e informática": "#setupgamer",
    "Esporte e lazer": "#esporte", "Pet": "#pets", "Papelaria e hobbies": "#papelaria",
    "Automotivo": "#carros", "Mercado": "#economia",
}


def falar_preco(p):
    """Frase de preco gerada SEMPRE a partir do preco ao vivo (nunca fixa no roteiro)."""
    po, pp, d = p["preco_original"], p["preco_oferta"], p["desconto_percentual"]
    # beneficio vem antes; aqui o preco entra curto, como "revelacao" no fim
    return {
        "fala": f"E o preço? De {preco_falado(po)}, hoje sai por {preco_falado(pp)}.",
        "legenda": f"E o preço? De {brl(po)}, hoje sai por {brl(pp)}.",
    }


def linhas_titulo(texto, max_chars=12, max_linhas=2):
    """Quebra o titulo em ate 2 linhas curtas para nao estourar a largura do video."""
    linhas, atual = [], ""
    for w in texto.upper().split():
        if len(atual) + len(w) + (1 if atual else 0) <= max_chars:
            atual = f"{atual} {w}".strip()
        else:
            if atual:
                linhas.append(atual)
            if len(linhas) == max_linhas:
                break
            atual = w[:max_chars]
    if atual and len(linhas) < max_linhas:
        linhas.append(atual)
    return linhas


def titulo_curto(nome, max_chars=24):
    """Nome curto que cabe numa linha do cabecalho (corta em palavra inteira)."""
    res = ""
    for w in nome_curto(nome).split():
        if len(res) + len(w) + (1 if res else 0) > max_chars:
            break
        res = f"{res} {w}".strip()
    pal = res.split()
    while pal and (not re.search(r"\w", pal[-1]) or re.fullmatch(r"[\d.,/x]+", pal[-1])
                   or pal[-1].lower() in {"de", "da", "do", "e", "com", "para", "pra"}):
        pal.pop()
    return " ".join(pal) or nome[:max_chars]


def roteiro_auto(p):
    """Roteiro sem IA: usa so dados verificaveis do catalogo (nada inventado)."""
    curto = titulo_curto(p["nome"])
    gancho = GANCHOS.get(p["categoria"], "Olha esse achado da Shopee!")
    return {
        "titulo_tela": curto,
        "capa_titulo": [w.upper() for w in [" ".join(curto.split()[:2]), " ".join(curto.split()[2:4]) or "NA SHOPEE", f"-{p['desconto_percentual']}%"]],
        "beneficios": [],
        "frases": [
            {"cena": "hook", "tela": ["ACHADO", "DO DIA!"], "fala": gancho, "legenda": gancho},
            {"cena": "solucao", "rotulo": "OLHA ISSO", "tela": linhas_titulo(curto), "fala": f"{curto}, direto da Shopee.",
             "legenda": f"{curto}, direto da Shopee."},
            {"cena": "detalhe", "itens": [["principal", f"Nota {p['avaliacao']:.1f}".replace(".", ",") + " de 5"], ["z1", "Achado da Shopee"]],
             "fala": "E com nota " + ("máxima" if p["avaliacao"] >= 4.95 else "alta") + " de quem já comprou.",
             "legenda": "E com nota " + ("máxima" if p["avaliacao"] >= 4.95 else "alta") + " de quem já comprou."},
            {"cena": "preco"},
            {"cena": "cta", "fala": "Confira no link da bio!", "legenda": "Confira no link da bio!"},
        ],
    }


# Padrao de comunicacao do Achados do Genio (vale para TODAS as producoes):
# chamadas comerciais, sem citar afiliados/comissoes; publicidade identificada de forma discreta.
CTAS = [
    {"fala": "Confira essa oferta no link da bio!", "legenda": "Confira essa oferta no link da bio!",
     "tela": ["CONFIRA ESSA", "OFERTA"]},
    {"fala": "Garanta o seu! Acesse o link da bio.", "legenda": "Garanta o seu! Acesse o link da bio.",
     "tela": ["GARANTA", "O SEU"]},
    {"fala": "Acesse o link da bio e garanta o seu!", "legenda": "Acesse o link da bio e garanta o seu!",
     "tela": ["ACESSE O"]},
]


# "Comente QUERO": o cenario 3 do Make responde no direct com o link do produto.
# Liga com a variavel CTA_COMENTARIO=1 (no GitHub: Settings > Variables) somente depois que o cenario 3 estiver ativo.
CTA_QUERO = {"fala": "Comenta QUERO que eu te mando o link no direct!",
             "legenda": "Comenta QUERO que eu te mando o link no direct!",
             "tela": ["COMENTA", "QUERO"], "botao": "LINK NO DIRECT"}


def cta_comentario_ligado():
    return os.environ.get("CTA_COMENTARIO", "").strip() == "1"


def cta_padrao(p):
    import hashlib
    if cta_comentario_ligado():
        return CTA_QUERO
    return CTAS[int(hashlib.md5(str(p["id"]).encode()).hexdigest(), 16) % len(CTAS)]


def carregar_roteiro(p):
    arq = os.path.join(BASE, "roteiros", f"{p['id']}.json")
    if os.path.exists(arq):
        with open(arq, encoding="utf-8") as f:
            r = json.load(f)
    else:
        r = roteiro_auto(p)
    # aplica sempre a chamada comercial padrao no fechamento
    for fr in r["frases"]:
        if fr["cena"] == "cta":
            fr.update(cta_padrao(p))
    return r


def nome_limpo(nome, max_chars=110):
    """Nome completo do anuncio, sem lixo de SEO do vendedor, para identificar o produto na legenda."""
    n = re.sub(r"\*\*.*?\*\*", "", nome)
    n = re.sub(r"\s+", " ", n).strip(" -,|")
    return n if len(n) <= max_chars else n[:max_chars].rsplit(" ", 1)[0] + "…"


# Padrao de legenda (todas as lojas): comercial e objetiva. NUNCA explicar afiliacao/comissao/programas
# na legenda; a identificacao publicitaria e o #publi (+ selo "Publicidade" no video).
ABERTURA = {
    "Casa e cozinha": "Olha esse achadinho para sua casa!", "Beleza e saúde": "Achadinho de beleza que vale cada centavo!",
    "Moda": "Olha esse achadinho de moda!", "Bebês e crianças": "Achadinho que facilita a rotina com as crianças!",
    "Eletrônicos": "Olha esse achadinho de tecnologia!", "Games e informática": "Achadinho para deixar seu setup mais completo!",
    "Esporte e lazer": "Achadinho para quem curte se movimentar!", "Pet": "Olha esse achadinho para o seu pet!",
    "Papelaria e hobbies": "Achadinho para quem ama criar e organizar!", "Automotivo": "Achadinho para o seu carro!",
    "Mercado": "Achadinho de mercado com preço baixo!",
}
TAG_CATEGORIA = {
    "Casa e cozinha": "#Casa", "Beleza e saúde": "#Beleza", "Moda": "#Moda", "Bebês e crianças": "#Maternidade",
    "Eletrônicos": "#Tecnologia", "Games e informática": "#SetupGamer", "Esporte e lazer": "#Esporte", "Pet": "#Pets",
    "Papelaria e hobbies": "#Papelaria", "Automotivo": "#Carros", "Mercado": "#Economia",
}


def legenda_instagram(p, r, cta_var=None, loja="Shopee"):
    """Legenda atrativa e profissional: abertura, produto + beneficio real, economia, chamada, site e hashtags."""
    curto = r.get("titulo_tela") or nome_curto(p["nome"])
    abertura = r.get("abertura") or ABERTURA.get(p["categoria"], "Olha esse achadinho!")
    if r.get("beneficios"):
        b = r["beneficios"][0].rstrip(".")
        corpo = f"{curto}: {b[0].lower() + b[1:]}."
    else:
        corpo = f"{curto} com {p['desconto_percentual']}% de desconto na {loja}."
    linhas = [f"🔥 {abertura}", corpo]
    if r.get("palavras_chave"):  # ig-caption: termos de busca na parte visivel da legenda
        linhas.append("🔎 " + " · ".join(r["palavras_chave"][:3]))
    linhas += [
              f"💸 De {brl(p['preco_original'])} por {brl(p['preco_oferta'])}.", ""]
    if cta_var:
        linhas += [cta_var["legenda"], ""]
    linhas += ["🛒 Confira essa e outras ofertas no nosso site:", "achadosdogenio.com.br", "🔗 Link na bio!", ""]
    # ig-caption: no maximo 5 hashtags (#publi obrigatoria)
    tags = ["#publi", "#AchadosDoGenio", f"#{loja}", "#Achadinhos", TAG_CATEGORIA.get(p["categoria"], "#Promocao")]
    linhas.append(" ".join(tags))
    return "\n".join(linhas)


def aplicar_variante(r, var, p):
    """Roteiro final conforme a variante: gancho (com dados reais), formato/duracao, ritmo de edicao e chamada."""
    r = json.loads(json.dumps(r))
    fala, tela = aprendizado.texto_gancho(var["gancho"], p, r)
    c = aprendizado.cta(var["cta"])
    frases = []
    for fr in r["frases"]:
        if fr["cena"] == "hook" and fala:
            fr.update({"fala": fala, "legenda": fala, "tela": tela})
        if fr["cena"] == "problema" and var["formato"] == "direto":
            continue
        if fr["cena"] == "detalhe":
            itens = fr.get("itens", []) or [["principal", ""]]
            # edicao rapida: mais closes (corte ~1 s); media: 2 closes (corte ~1,5-2 s)
            fr["itens"] = itens[:4] if var.get("edicao") == "rapida" else itens[:2]
        if fr["cena"] == "cta":
            fr.update({"fala": c["fala"], "legenda": c["fala"], "tela": c["tela"], "botao": c["botao"]})
        frases.append(fr)
    r["frases"] = frases
    return r


def linhas_capa(r):
    """Capa com pouco texto: ate 2 linhas curtas."""
    hook = next((f for f in r["frases"] if f["cena"] == "hook"), {})
    linhas = r.get("capa_titulo") or hook.get("tela") or ["OLHA ISSO"]
    return [l for l in linhas if not l.startswith("-")][:2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(dt.date.today()))
    ap.add_argument("--slot", type=int, default=0)
    ap.add_argument("--produto")
    ap.add_argument("--registrar", action="store_true", help="marca o produto como usado (producao)")
    ap.add_argument("--variante", help='forca variante (teste), ex.: {"gancho":"descobri","voz":"antonio"}')
    a = ap.parse_args()
    data = dt.date.fromisoformat(a.data)
    p = selecao.selecionar(data, a.slot, a.produto)
    r_base = carregar_roteiro(p)
    pasta = os.path.join(BASE, "saida", f"{data}_{HORARIOS[a.slot]}")
    os.makedirs(pasta, exist_ok=True)
    # teste de variacoes guiado pelos dados reais (aprendizado.py)
    semente = f"{data}-{a.slot}-{p['id']}"
    contexto = {"problema": any(f["cena"] == "problema" for f in r_base["frases"]), "preco": p["preco_oferta"]}
    var, motivo = aprendizado.sortear_variante(semente, contexto)
    # orquestrador (Skills ig-reel/achados-instagram): gancho do roteiro com nota pt-BR >= 70 vence o sorteio do gancho;
    # os outros testes A/B (voz, formato, edicao, CTA, trilha) continuam valendo
    if float(r_base.get("gancho_nota") or 0) >= 70:
        var["gancho"] = "roteiro"
        motivo = f"{motivo} · gancho do roteiro (nota {float(r_base['gancho_nota']):.0f})"
    if r_base.get("formula"):
        var["formula"] = str(r_base["formula"])
    if a.variante:
        var.update(json.loads(a.variante))
    r = aplicar_variante(r_base, var, p)
    vz = aprendizado.voz(var["voz"])
    trilha = os.path.join(BASE, "assets", "musica", f"{var['trilha']}.mp3")
    # materiais: cenas de contexto com licenca comercial (Pixabay) + foto oficial (tela cheia / recorte)
    cenas = midia.buscar_cenas(r.get("broll") or midia.BROLL_CATEGORIA.get(p["categoria"], ["lifestyle"]), 2, semente)
    try:
        info = video3.renderizar(p, r, os.path.join(pasta, "reel.mp4"), os.path.join(pasta, "capa.jpg"), falar_preco,
                                 voz=vz["voz"], taxa=vz["taxa"], cenas=cenas, capa_linhas=linhas_capa(r),
                                 musica=trilha if os.path.exists(trilha) else None)
    except Exception as e:  # seguranca: se o formato novo falhar, publica no formato anterior
        print("formato descoberta falhou, usando o anterior:", e)
        info = video2.renderizar(p, r, os.path.join(pasta, "reel.mp4"), os.path.join(pasta, "capa.jpg"), falar_preco)
        info["formato_video"] = "classico_v2"
    info["variante"], info["motivo_variante"] = var, motivo
    leg = legenda_instagram(p, r, aprendizado.cta(var["cta"]))
    with open(os.path.join(pasta, "legenda.txt"), "w", encoding="utf-8") as f:
        f.write(leg)
    # Story do Reel: arte + link de afiliado original para a figurinha de link (colada no app)
    story.gerar_story(p, r, os.path.join(pasta, "story.jpg"))
    with open(os.path.join(pasta, "link.txt"), "w", encoding="utf-8") as f:
        f.write(p["link_feed"])
    meta = {"data": str(data), "horario": HORARIOS[a.slot], "produto": p, "roteiro": r, "legenda": leg, **info}
    with open(os.path.join(pasta, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    if a.registrar:
        selecao.registrar_publicado(p, data, a.slot, {**var, "duracao": "curta" if info["duracao"] <= 15 else "media"})
    print(json.dumps({"pasta": pasta, "produto": p["id"], "categoria": p["categoria"], "duracao": info["duracao"],
                      "variante": var, "recorte": info.get("recorte"), "cenas": len(cenas)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
