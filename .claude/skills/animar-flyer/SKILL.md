---
name: animar-flyer
description: Transforma um flyer ou arte estática (PNG/JPG achatado de evento, festa, show, réveillon, lançamento) em vídeo animado estilo motion flyer para Story/Reels, mantendo a arte original. Use quando a pessoa mandar uma arte e pedir para animar, dar movimento, "fazer motion" ou "flyer animado".
metadata:
  internal: true
---

# Animar flyer

Separa a arte achatada em camadas, limpa o fundo e anima no HyperFrames. No fim da entrada,
o quadro remontado é a própria arte: texto, logo e rosto nunca são redesenhados.

**Limites:** a pessoa da foto só se move como recorte (entrada, zoom). Não anime rosto, boca ou corpo,
nem troque roupa. Não reescreva nenhum texto da arte.

## 1. Ambiente (uma vez por máquina)

`bash <SKILL>/scripts/preparar_ambiente.sh <PASTA>` baixa ~1,4 GB de modelos e cria o Python.
Pico de memória: ~10 GB (BiRefNet), por isso cada etapa roda em processo separado.

## 2. Mapear a arte

Copie `exemplo/flyer.json` para o projeto e troque os valores. Caixas são `[x0, y0, x1, y1]` em
pixels do `tamanho` final (1080×1920). `recorte`, em pixels do arquivo original, tira barras pretas de print.

| Grupo | Para quê |
| --- | --- |
| `pessoa` | caixa com folga em volta do artista; `excluir` devolve a borda a um texto encostado nele |
| `sobre_pessoa` | nome, @, assinatura em cima dele; `traco_claro` = só o traço claro sobre placa escura |
| `solidos` | objetos 3D opacos (números, garrafa); `furos` = elipses vazadas, `preencher` = polígonos que o recorte perdeu |
| `escuros` | silhuetas escuras sobre fundo claro (palmeiras); aceita `limiar` e `excluir` |
| `diferenca` | logo, textos, ícones, fogos, brilhos; `extras` = caixas a mais do mesmo item |
| `apagar` | só some do fundo, sem virar camada |

- A caixa do logo precisa cobrir **todo o brilho**, senão sobra mancha no fundo limpo.
- Caixas vizinhas dividem o mesmo limite, sem sobrepor, com `borda: 0`.

## 3. Separar e conferir

`<PASTA>/env/bin/python <SKILL>/scripts/camadas.py flyer.json <PASTA>/modelos assets` (~1 min)

Erro da remontagem abaixo de 4/255. Abra `assets/_trabalho/conferencia.png`; o erro baixo não prova que
as camadas estão certas: um pedaço de texto na camada da palmeira remonta igual e só aparece em movimento.

## 4. Animar

Leia `/hyperframes` antes (contrato de render). Copie `exemplo/index.html` e ponha
`gsap.min.js` em `assets/` (`npm pack gsap@3.15.0`). Troque camadas, `transform-origin`,
faixa do mar (`TOPO`/`BASE` no shader; sem água, remova o canvas) e centros em `FOGOS`.

Ordem da entrada, toda dentro de ~3,5 s: cenário e artista → objetos 3D saindo de trás dele →
logo bate com flash e tremida → informações linha a linha → ícones, assinatura, @.
Depois, até 10 s: vento, mar, varredura de luz no cromado, fogos, pulso no logo. O último quadro é a arte completa.

- Objeto cortado pelo artista entra saindo de trás dele: assim o corte nunca aparece.
- Peças que dividem um brilho entram juntas, senão a emenda aparece reta.
- Tremida sempre com um pouco de escala, senão mostra a borda.
- Partículas atrás da pessoa e longe dos textos.

## 5. Conferir e entregar

`check`, depois `render --quality high`. Olhe quadros aos 0,2 / 0,8 / 1,2 / 1,8 / 2,4 s (fantasmas
e emendas moram na entrada) e o último contra a arte. Sai sem áudio: a música entra no Instagram,
a não ser que a pessoa mande a trilha.
