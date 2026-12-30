#!/usr/bin/env python3
"""Separa um flyer achatado em camadas PNG animáveis.

uso: camadas.py flyer.json PASTA_MODELOS PASTA_SAIDA
Cada etapa pesada roda em um processo próprio, para liberar memória entre modelos.
"""
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np


def ell(n):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))


def rd(p, flag=cv2.IMREAD_COLOR):
    im = cv2.imread(str(p), flag)
    if im is None:
        sys.exit(f"não consegui abrir {p}")
    return im


def boxmask(shape, boxes):
    m = np.zeros(shape, "u1")
    for a, b, c, d in boxes:
        m[b:d, a:c] = 255
    return m


def boxes(it):
    return [it["caixa"], *it.get("extras", [])]


def segment(model, crop, isnet):
    import onnxruntime as ort

    s = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])
    x = cv2.cvtColor(cv2.resize(crop, (1024, 1024)), cv2.COLOR_BGR2RGB) / 255.0
    x = x - 0.5 if isnet else (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    p = s.run(None, {s.get_inputs()[0].name: x.transpose(2, 0, 1)[None].astype("f4")})[0].squeeze()
    p = (p - p.min()) / (p.max() - p.min()) if isnet else 1 / (1 + np.exp(-p))
    return cv2.resize(p, (crop.shape[1], crop.shape[0]))


def lama(models, src, mask, out, scale):
    import torch

    net = torch.jit.load(str(models / "big-lama.pt"), map_location="cpu").eval()
    im, m = rd(src), rd(mask, 0)
    H, W = m.shape
    w, h = int(W * scale) // 8 * 8, int(H * scale) // 8 * 8
    x = cv2.cvtColor(cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
    y = cv2.resize(m, (w, h), interpolation=cv2.INTER_NEAREST) > 127
    with torch.no_grad():
        r = net(torch.tensor(x / 255.0).float().permute(2, 0, 1)[None], torch.tensor(y).float()[None, None])
    r = (r[0].permute(1, 2, 0).numpy().clip(0, 1) * 255).astype("u1")
    r = cv2.resize(cv2.cvtColor(r, cv2.COLOR_RGB2BGR), (W, H), interpolation=cv2.INTER_CUBIC)
    cv2.imwrite(str(out), np.where(m[..., None] > 127, r, im))


def prepare(cfg, models, w):
    im = rd(cfg["arte"])
    if "recorte" in cfg:
        a, b, c, d = cfg["recorte"]
        im = im[b:d, a:c]
    im = cv2.resize(im, tuple(cfg["tamanho"]), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(w / "art.png"), im)
    m = np.zeros(im.shape[:2], "u1")
    for it in cfg.get("sobre_pessoa", []):
        k = boxmask(m.shape, [it["caixa"]])
        if it.get("tipo") == "traco_claro":
            hi, lo = im.max(2).astype(int), im.min(2).astype(int)
            k = cv2.dilate(k & (((hi > 45) & (hi - lo < 50)) * 255).astype("u1"), ell(15))
        m |= k
    cv2.imwrite(str(w / "mask_sobre.png"), m)


def person(cfg, models, w):
    im = rd(w / "sobre_limpo.png")
    a, b, c, d = cfg["pessoa"]["caixa"]
    P = np.zeros(im.shape[:2], "f4")
    P[b:d, a:c] = segment(models / "BiRefNet-portrait-epoch_150.onnx", im[b:d, a:c], False)
    np.save(w / "P.npy", np.clip((P - 0.04) / 0.92, 0, 1))


def masks(cfg, models, w):
    im, P = rd(w / "art.png"), np.load(w / "P.npy")
    shape = P.shape
    base = (im * (1 - P[..., None]) + 190 * P[..., None]).astype("u1")
    M = cv2.dilate((P > 0.08).astype("u1") * 255, ell(75)) | rd(w / "mask_sobre.png", 0)
    for it in cfg.get("solidos", []):
        a, b, c, d = it["caixa"]
        N = np.zeros(shape, "f4")
        # "segmentar" pode ser maior que "caixa": o modelo precisa de contexto
        e, f, g, h = it.get("segmentar", it["caixa"])
        N[f:h, e:g] = segment(models / "isnet-general-use.onnx", base[f:h, e:g], True)
        N = np.clip((N - 0.12) / 0.5, 0, 1) * (boxmask(shape, [it["caixa"]]) > 0)
        for poly in it.get("preencher", []):
            k = cv2.fillPoly(np.zeros(shape, "u1"), [np.array(poly)], 1)
            N = np.maximum(N, k * (N > 0.05))
        for x, y, rx, ry, ang in it.get("furos", []):
            k = cv2.ellipse(np.zeros(shape, "u1"), (x, y), (rx, ry), ang, 0, 360, 1, -1).astype("f4")
            N = N * (1 - cv2.GaussianBlur(k, (0, 0), 1.5))
        np.save(w / f"solido_{it['nome']}.npy", N)
        M |= cv2.dilate((N > 0.1).astype("u1") * 255, ell(41))
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    for it in cfg.get("escuros", []):
        k = boxmask(shape, [it["caixa"]]) & ((gray < it.get("limiar", 165)) * 255).astype("u1")
        n, lab, st, _ = cv2.connectedComponentsWithStats(k)
        k = np.isin(lab, [i for i in range(1, n) if st[i, 4] >= 40]).astype("u1") * 255
        M |= cv2.dilate(k, ell(17))
    M |= boxmask(shape, [b for it in cfg.get("diferenca", []) for b in boxes(it)] + cfg.get("apagar", []))
    cv2.imwrite(str(w / "mask_fundo.png"), M)


def extract(cfg, out, w):
    art = rd(w / "art.png").astype("f4")
    bg = rd(w / "fundo.png").astype("f4")
    clean = rd(w / "sobre_limpo.png").astype("f4")
    P = np.load(w / "P.npy")
    shape = P.shape
    comp = bg.copy()

    def diff(src, ref):
        d = cv2.GaussianBlur(np.abs(src - ref).max(2), (0, 0), 0.8)
        return np.clip((d - 7) / 45, 0, 1)

    def soft(mask, s):
        return cv2.GaussianBlur((mask > 0).astype("f4"), (0, 0), s)

    def save(name, src, ref, a):
        """Resolve a cor F tal que F*a + ref*(1-a) = src: remonta igual ao original."""
        nonlocal comp
        A = a[..., None]
        F = np.where(A > 0.02, (src - (1 - A) * ref) / np.maximum(A, 0.02), src).clip(0, 255)
        F[a * 255 < 0.5] = 0  # sem lixo de cor no transparente: PNG bem menor
        cv2.imwrite(str(out / f"{name}.png"), np.dstack([F, a * 255]).round().clip(0, 255).astype("u1"))
        comp = F * A + comp * (1 - A)

    # onde outra peça encosta na pessoa, "excluir" entrega a borda para essa peça
    livre = boxmask(shape, cfg["pessoa"].get("excluir", [])) > 0
    near = cv2.dilate((P > 0.5).astype("u1"), ell(31)) * ~livre
    D, solid = diff(art, bg), np.zeros(shape, "f4")
    for it in cfg.get("escuros", []) + cfg.get("diferenca", []):
        k = boxmask(shape, boxes(it)) & ~boxmask(shape, it.get("excluir", []))
        # borda macia, exceto onde a caixa encosta na borda da arte ou em outra camada
        e = it.get("borda", 6)
        g = cv2.erode(k, ell(2 * e + 1), borderValue=255) if e else k
        g = soft(g, e / 2) if e else (g > 0).astype("f4")
        save(it["nome"], art, bg, D * g * (1 - near))
    for it in cfg.get("solidos", []):
        N = np.load(w / f"solido_{it['nome']}.npy")
        glow = D * soft(cv2.dilate((N > 0.3).astype("u1"), ell(25)), 6) * (1 - near)
        solid = np.maximum(solid, N)
        save(it["nome"], art, bg, np.maximum(N, glow) * (1 - P))
    ring = soft(cv2.dilate((P > 0.5).astype("u1"), ell(45)), 10)
    ring *= 1 - soft(cv2.dilate((solid > 0.2).astype("u1"), ell(9)), 3)
    halo = diff(clean, bg) * ring * ~livre
    save("pessoa", clean, bg, P + (1 - P) * halo)
    for it in cfg.get("sobre_pessoa", []):
        save(it["nome"], art, clean, diff(art, clean) * (boxmask(shape, [it["caixa"]]) > 0))
    cv2.imwrite(str(out / "fundo.jpg"), bg, [cv2.IMWRITE_JPEG_QUALITY, 95])
    cv2.imwrite(str(w / "conferencia.png"), np.hstack([art, comp, bg]).astype("u1"))
    print(f"erro médio da remontagem: {np.abs(art - comp).mean():.2f}/255 (alvo < 4)")
    print(f"confira: {w / 'conferencia.png'} (original | remontado | fundo limpo)")


def main():
    cfg_p, models, out = map(Path, sys.argv[1:4])
    cfg = json.loads(cfg_p.read_text())
    w = out / "_trabalho"
    w.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) > 4:
        step = sys.argv[4]
        if step == "sobre":
            lama(models, w / "art.png", w / "mask_sobre.png", w / "sobre_limpo.png", 1)
        elif step == "fundo":
            lama(models, w / "sobre_limpo.png", w / "mask_fundo.png", w / "fundo.png", 0.5)
        else:
            {"preparar": prepare, "pessoa": person, "mascaras": masks}[step](cfg, models, w)
        return
    for step in ("preparar", "sobre", "pessoa", "mascaras", "fundo"):
        print("etapa:", step, flush=True)
        subprocess.run([sys.executable, "-W", "ignore", __file__, *sys.argv[1:4], step], check=True)
    extract(cfg, out, w)


if __name__ == "__main__":
    main()
