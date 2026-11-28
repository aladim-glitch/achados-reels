"""Checklist obrigatorio antes de entregar um Reel ao Make (e antes de pedir aprovacao).

Para cada saida/<data>_<horario>/ confere, com dados reais:
  1. Produto no site ao vivo (achadosdogenio.com.br/data/todos.json) e preco igual ao do video.
  2. Link comercial: redireciona ao produto certo com utm_source=an_<ID> (selecao.validar_link).
  3. Preco e desconto: preco "de" maior que o atual e % coerente com os dois.
  4. Divulgacao: #publi, sem explicar afiliacao/comissao, chamada para o site/link na bio,
     todo "R$" da legenda igual ao preco do dia; aviso se houver mais de 5 hashtags.
  5. Video: 1080x1920, >= 24 fps, 7 a 90 s, com audio; bitrate < 1,5 Mbps reprova, < 2,5 Mbps avisa.
  6. Gancho: nota pt-BR (qualidade/hookscore_pt.py); abaixo de 50 vira aviso.
Grava checklist.json em cada pasta e saida/checklist-<data>.md (vai para as notas do release).
REPROVADO em qualquer item = o Reel nao e entregue ao Make. Nada aqui publica.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request

import selecao

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "qualidade"))
SITE_JSON = "https://achadosdogenio.com.br/data/todos.json"
PROIBIDAS = ("comissão", "comissao", "afiliad", "influenciador magalu")


def brl(v):
    return "R$ " + f"{float(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def item(lista, nome, status, detalhe):
    lista.append({"item": nome, "status": status, "detalhe": detalhe})


def video_info(path):
    ff = shutil.which("ffprobe")
    if not ff or not os.path.exists(path):
        return None
    p = subprocess.run([ff, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path],
                       capture_output=True, text=True)
    return json.loads(p.stdout or "{}")


def checar(pasta, site):
    meta = json.load(open(os.path.join(pasta, "meta.json"), encoding="utf-8"))
    p, leg = meta["produto"], meta.get("legenda", "")
    r = []
    v = site.get(str(p["id"]))
    if not v:
        item(r, "Produto no site", "REPROVADO", "não está no catálogo ao vivo")
    else:
        mesmo = abs(float(v[2]) - float(p["preco_oferta"])) < 0.01
        item(r, "Produto no site", "APROVADO" if mesmo else "REPROVADO",
             f"preço no site {brl(v[2])}" + ("" if mesmo else f" ≠ vídeo {brl(p['preco_oferta'])}"))
    ok, det = selecao.validar_link(p["link_feed"], p["id"])
    item(r, "Link comercial", "APROVADO" if ok else "REPROVADO", "redireciona com o ID de afiliado" if ok else det)
    po, pp, d = float(p["preco_original"]), float(p["preco_oferta"]), int(p["desconto_percentual"])
    if po > pp > 0:
        calc = round((po - pp) / po * 100)
        item(r, "Preço e desconto", "APROVADO" if abs(calc - d) <= 2 else "REPROVADO", f"de {brl(po)} por {brl(pp)} = {calc}% (informado {d}%)")
    else:
        item(r, "Preço e desconto", "REPROVADO", f"preço 'de' {brl(po)} não é maior que {brl(pp)}")
    low = leg.lower()
    item(r, "#publi", "APROVADO" if "#publi" in low else "REPROVADO", "presente" if "#publi" in low else "ausente")
    proib = [w for w in PROIBIDAS if w in low]
    item(r, "Sem explicar afiliação", "REPROVADO" if proib else "APROVADO", ", ".join(proib) or "ok")
    citados = {c.replace("R$", "R$ ").replace("  ", " ") for c in re.findall(r"R\$\s?\d[\d.]*,\d{2}", leg)}
    errados = sorted(citados - {brl(pp), brl(po)})
    item(r, "Preços na legenda", "REPROVADO" if errados else "APROVADO", ", ".join(errados) or "conferem com o dia")
    item(r, "Chamada para o site", "APROVADO" if ("achadosdogenio.com.br" in low or "link na bio" in low) else "AVISO", "site/link na bio")
    n = len(re.findall(r"(?:^|\s)#\w+", leg))
    item(r, "Hashtags", "AVISO" if n > 5 else "APROVADO", f"{n} hashtags" + (" (confira o limite atual do Instagram)" if n > 5 else ""))
    info = video_info(os.path.join(pasta, "reel.mp4"))
    if not info:
        item(r, "Vídeo", "AVISO", "ffprobe indisponível ou vídeo ausente")
    else:
        vs = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
        au = any(s.get("codec_type") == "audio" for s in info.get("streams", []))
        w, h = vs.get("width"), vs.get("height")
        n_, d_ = (vs.get("avg_frame_rate") or "0/1").split("/")
        fps = float(n_) / float(d_) if float(d_ or 0) else 0
        dur = float(info.get("format", {}).get("duration", 0))
        br = int(vs.get("bit_rate") or info.get("format", {}).get("bit_rate") or 0)
        item(r, "Resolução", "APROVADO" if (w, h) == (1080, 1920) else "REPROVADO", f"{w}x{h}")
        item(r, "Quadros/s", "APROVADO" if fps >= 24 else "REPROVADO", f"{fps:.0f} fps")
        item(r, "Duração", "APROVADO" if 7 <= dur <= 90 else "REPROVADO", f"{dur:.1f} s")
        item(r, "Áudio", "APROVADO" if au else "REPROVADO", "com áudio" if au else "sem áudio")
        item(r, "Bitrate", "APROVADO" if br >= 2_500_000 else ("AVISO" if br >= 1_500_000 else "REPROVADO"), f"{br / 1e6:.1f} Mbps")
    gancho = next((f.get("fala") or f.get("legenda") for f in meta.get("roteiro", {}).get("frases", []) if f.get("fala") or f.get("legenda")), "")
    if gancho:
        try:
            import hookscore_pt
            g = hookscore_pt.avaliar(gancho)
            item(r, "Gancho (pt-BR)", "APROVADO" if g["nota"] >= 50 else "AVISO", f"{g['nota']:.0f}/100 · \"{gancho[:60]}\" · mais fraca: {g['mais_fraca']}")
        except Exception as e:  # o gancho nunca derruba a entrega
            item(r, "Gancho (pt-BR)", "AVISO", f"não avaliado: {e}")
    aprovado = not any(x["status"] == "REPROVADO" for x in r)
    res = {"horario": meta["horario"], "produto": p["id"], "aprovado": aprovado, "itens": r}
    json.dump(res, open(os.path.join(pasta, "checklist.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return res, meta


def main():
    data = sys.argv[1]
    with urllib.request.urlopen(urllib.request.Request(SITE_JSON, headers=selecao.UA), timeout=40) as f:
        site = {str(x[0]): x for x in json.loads(f.read().decode("utf-8"))}
    md = [f"\n## Checklist antes de publicar ({data})\n"]
    for pasta in sorted(glob.glob(os.path.join(BASE, "saida", f"{data}_*"))):
        res, meta = checar(pasta, site)
        md.append(f"\n**{res['horario']}** · {meta['produto']['nome'][:70]} · " + ("✅ APROVADO no checklist" if res["aprovado"] else "⛔ REPROVADO (não será entregue)"))
        for x in res["itens"]:
            if x["status"] != "APROVADO":
                md.append(f"- {x['status']}: {x['item']} — {x['detalhe']}")
        print(res["horario"], "APROVADO" if res["aprovado"] else "REPROVADO")
    md.append("\nPara publicar (quando a aprovação estiver ligada): Actions › Aprovar Reels › Run workflow, "
              "ou peça ao Claude \"aprovar os Reels de hoje\".\n")
    open(os.path.join(BASE, "saida", f"checklist-{data}.md"), "w", encoding="utf-8").write("\n".join(md))


if __name__ == "__main__":
    main()
