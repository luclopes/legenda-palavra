"""Junta as palavras em blocos que cabem na tela e que nunca se sobrepõem."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from .transcritor import Palavra

PAUSA = 0.6  # silêncio, em segundos, que fecha o bloco
SOBRA = 0.3  # quanto o bloco ainda fica na tela depois da última palavra
MINIMO = 0.05  # duração mínima de uma palavra na tela
FIM_DE_FRASE = (".", "?", "!", "…")


@dataclass(frozen=True)
class Bloco:
    linhas: tuple[tuple[Palavra, ...], ...]
    fim: float

    @property
    def palavras(self) -> tuple[Palavra, ...]:
        return tuple(p for linha in self.linhas for p in linha)

    @property
    def inicio(self) -> float:
        return self.linhas[0][0].inicio

    def linhas_de_texto(self) -> list[str]:
        return [" ".join(p.texto for p in linha) for linha in self.linhas]


def arrumar_tempos(palavras: list[Palavra], atraso: float, duracao: float) -> list[Palavra]:
    """Põe os tempos em ordem, desloca pelo atraso do som e corta no fim do vídeo."""
    prontas: list[Palavra] = []
    livre = 0.0  # a partir de quando a próxima palavra pode começar
    for p in palavras:
        inicio = max(p.inicio + atraso, livre)
        fim = min(max(p.fim + atraso, inicio + MINIMO), duracao)
        if fim - inicio < MINIMO / 2:
            continue  # caiu depois do fim do vídeo
        prontas.append(Palavra(p.texto, inicio, fim))
        livre = max(fim, inicio + MINIMO)
    return prontas


def quebrar(
    palavras: list[Palavra], largura: Callable[[str], float], maximo: float
) -> tuple[tuple[Palavra, ...], ...] | None:
    """Uma linha se couber; senão, as duas mais equilibradas; None se nem assim couber."""

    def medir(parte: list[Palavra]) -> float:
        return largura(" ".join(p.texto for p in parte))

    if medir(palavras) <= maximo:
        return (tuple(palavras),)
    if len(palavras) < 2:
        return None
    pior, corte = min(
        (max(medir(palavras[:i]), medir(palavras[i:])), i) for i in range(1, len(palavras))
    )
    return (tuple(palavras[:corte]), tuple(palavras[corte:])) if pior <= maximo else None


def montar(
    palavras: list[Palavra],
    por_bloco: int,
    largura: Callable[[str], float],
    maximo: float,
    duracao: float,
) -> list[Bloco]:
    grupos: list[list[Palavra]] = []
    for p in palavras:
        atual = grupos[-1] if grupos else None
        if (
            atual
            and len(atual) < por_bloco
            and p.inicio - atual[-1].fim <= PAUSA
            and not atual[-1].texto.endswith(FIM_DE_FRASE)
            and quebrar([*atual, p], largura, maximo)
        ):
            atual.append(p)
        else:
            grupos.append([p])

    blocos = [
        # Palavra sozinha que não cabe fica numa linha: quem desenha diminui a letra dela.
        Bloco(quebrar(g, largura, maximo) or (tuple(g),), min(g[-1].fim + SOBRA, duracao))
        for g in grupos
    ]
    seguintes = [b.inicio for b in blocos[1:]] + [duracao]
    return [replace(b, fim=min(b.fim, s)) for b, s in zip(blocos, seguintes, strict=True)]
