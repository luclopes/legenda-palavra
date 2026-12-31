"""Escreve o .ass (palavra a palavra) e o .srt (bloco a bloco)."""

from __future__ import annotations

from dataclasses import dataclass

from .blocos import Bloco
from .fonte import Fonte

ESTILOS = {
    "destaque": "o bloco inteiro na tela, com a palavra falada em outra cor",
    "revela": "as palavras aparecem conforme são faladas",
    "uma": "uma palavra de cada vez",
}
# Alinhamento do ASS (o do teclado numérico): 2 embaixo, 5 no meio, 8 em cima.
POSICOES = {"baixo": 2, "meio": 5, "topo": 8}
CONTORNO = 0.07  # espessura do contorno em relação ao tamanho da letra


@dataclass(frozen=True)
class Aparencia:
    """Medidas em pixels do vídeo; cores em #RRGGBB."""

    largura: int
    altura: int
    tamanho: int
    margem_lado: int
    margem_vertical: int
    posicao: str = "baixo"
    estilo: str = "destaque"
    cor: str = "#FFFFFF"
    cor_destaque: str = "#FFD400"

    @property
    def largura_util(self) -> float:
        return self.largura - 2 * self.margem_lado - 2 * self.contorno

    @property
    def contorno(self) -> float:
        return round(self.tamanho * CONTORNO, 1)


def _cor(hexadecimal: str) -> str:
    r, g, b = (hexadecimal[i : i + 2].upper() for i in (1, 3, 5))
    return f"&H00{b}{g}{r}"


def _centesimos(segundos: float) -> int:
    return round(segundos * 100)


def _tempo_ass(centesimos: int) -> str:
    seg, cent = divmod(centesimos, 100)
    return f"{seg // 3600}:{seg // 60 % 60:02}:{seg % 60:02}.{cent:02}"


def _tempo_srt(segundos: float) -> str:
    seg, mil = divmod(round(segundos * 1000), 1000)
    return f"{seg // 3600:02}:{seg // 60 % 60:02}:{seg % 60:02},{mil:03}"


def _texto_ass(texto: str) -> str:
    """Chaves e barra invertida são comandos no ASS."""
    return texto.replace("\\", "/").replace("{", "(").replace("}", ")")


def _letra_menor(bloco: Bloco, fonte: Fonte, a: Aparencia) -> str:
    maior = max(fonte.largura(linha, a.tamanho) for linha in bloco.linhas_de_texto())
    if maior <= a.largura_util:
        return ""
    escala = a.largura_util / maior
    return f"{{\\fs{int(a.tamanho * escala)}\\bord{a.contorno * escala:.1f}}}"


def _pintar(bloco: Bloco, falada: int, a: Aparencia) -> str:
    """O texto do bloco no instante em que a palavra número `falada` está sendo dita."""
    linhas, numero = [], 0
    for linha in bloco.linhas:
        partes = []
        for palavra in linha:
            texto = _texto_ass(palavra.texto)
            if a.estilo == "destaque" and numero == falada:
                texto = f"{{\\1c{_cor(a.cor_destaque)}&}}{texto}{{\\1c{_cor(a.cor)}&}}"
            elif a.estilo == "revela" and numero > falada:
                # Invisível, mas ocupando o lugar: as que já apareceram não se mexem.
                texto = f"{{\\alpha&HFF&}}{texto}"
            partes.append(texto)
            numero += 1
        linhas.append(" ".join(partes))
    return "\\N".join(linhas)


def em_ass(blocos: list[Bloco], fonte: Fonte, a: Aparencia) -> str:
    cabecalho = f"""\
[Script Info]
; Feito com legenda-palavra. Editou? Queime de novo com --usar-ass.
ScriptType: v4.00+
PlayResX: {a.largura}
PlayResY: {a.altura}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, \
Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, \
Alignment, MarginL, MarginR, MarginV, Encoding
Style: Palavra,{fonte.nome},{a.tamanho},{_cor(a.cor)},{_cor(a.cor)},&H00000000,&H80000000,\
0,0,0,0,100,100,0,0,1,{a.contorno},0,\
{POSICOES[a.posicao]},{a.margem_lado},{a.margem_lado},{a.margem_vertical},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    eventos = []
    for bloco in blocos:
        menor = _letra_menor(bloco, fonte, a)
        # Cada palavra vai até o começo da seguinte: um evento por vez, sem buraco no bloco.
        marcos = [_centesimos(p.inicio) for p in bloco.palavras] + [_centesimos(bloco.fim)]
        for numero, (inicio, fim) in enumerate(zip(marcos, marcos[1:])):
            if fim > inicio:
                eventos.append(
                    f"Dialogue: 0,{_tempo_ass(inicio)},{_tempo_ass(fim)},Palavra,,0,0,0,,"
                    f"{menor}{_pintar(bloco, numero, a)}"
                )
    return cabecalho + "\n".join(eventos) + "\n"


def em_srt(blocos: list[Bloco]) -> str:
    return "\n".join(
        f"{n}\n{_tempo_srt(b.inicio)} --> {_tempo_srt(b.fim)}\n" + "\n".join(b.linhas_de_texto()) + "\n"
        for n, b in enumerate(blocos, 1)
    )
