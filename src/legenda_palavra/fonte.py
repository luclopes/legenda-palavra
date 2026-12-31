"""Mede o texto com a própria fonte, para a legenda nunca passar da borda."""

from __future__ import annotations

from pathlib import Path

from fontTools.ttLib import TTFont, TTLibError

from . import Problema

PADRAO = Path(__file__).with_name("fontes") / "Montserrat-ExtraBold.ttf"


class Fonte:
    def __init__(self, arquivo: Path = PADRAO) -> None:
        self.arquivo = arquivo
        try:
            with open(arquivo, "rb") as aberto, TTFont(aberto, lazy=True) as ttf:
                self.nome = ttf["name"].getDebugName(4) or ttf["name"].getDebugName(1)
                self._mapa = dict(ttf.getBestCmap())
                metricas = ttf["hmtx"].metrics
                self._largura = {c: metricas[g][0] for c, g in self._mapa.items()}
                self._ausente = metricas[ttf.getGlyphOrder()[0]][0]
                # No ASS, o tamanho da fonte é a altura inteira da linha, e não o "em".
                os2 = ttf["OS/2"]
                self._altura = os2.usWinAscent + os2.usWinDescent or ttf["head"].unitsPerEm
        except (TTLibError, OSError, KeyError, TypeError) as erro:
            raise Problema(f"não consegui ler a fonte {arquivo}. Use um arquivo .ttf ou .otf.") from erro

    def largura(self, texto: str, tamanho: float) -> float:
        """Largura em pixels. Ignora o ajuste fino entre letras, que só aproxima as letras."""
        return sum(self._largura.get(ord(c), self._ausente) for c in texto) * tamanho / self._altura

    def faltando(self, texto: str) -> set[str]:
        return {c for c in texto if not c.isspace() and ord(c) not in self._mapa}
