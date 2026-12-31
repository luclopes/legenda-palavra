"""A linha de comando."""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from . import Problema, __version__
from .blocos import arrumar_tempos, montar
from .fonte import PADRAO, Fonte
from .legenda import ESTILOS, POSICOES, Aparencia, em_ass, em_srt
from .transcritor import MODELOS, Transcritor, TranscritorWhisper
from .video import FFmpeg, Medidas


def _entre(minimo: float, maximo: float, tipo: type = float):
    def conferir(texto: str):
        try:
            valor = tipo(texto)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{texto!r} não é um número") from None
        if not minimo <= valor <= maximo:
            raise argparse.ArgumentTypeError(f"use um valor de {minimo} a {maximo}")
        return valor

    return conferir


def _cor(texto: str) -> str:
    if not re.fullmatch(r"#?[0-9a-fA-F]{6}", texto):
        raise argparse.ArgumentTypeError(f"{texto!r} não é uma cor como #FFD400")
    return "#" + texto.removeprefix("#")


def _argumentos() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="legenda-palavra",
        description="Põe legenda palavra a palavra no vídeo, no seu próprio computador.",
        epilog="Estilos: " + "; ".join(f"{n} = {d}" for n, d in ESTILOS.items()) + ".",
    )
    p.add_argument("video", type=Path, metavar="VÍDEO")
    p.add_argument("-s", "--saida", type=Path, metavar="ARQUIVO.mp4", help="padrão: VÍDEO.legendado.mp4, na mesma pasta")
    p.add_argument("--sobrescrever", action="store_true", help="substitui a saída que já existe (nunca o vídeo original)")
    modo = p.add_mutually_exclusive_group()
    modo.add_argument("--so-legenda", action="store_true", help="faz só o .ass e o .srt, sem gravar o vídeo")
    modo.add_argument("--usar-ass", type=Path, metavar="ARQUIVO.ass", help="grava no vídeo uma legenda que você corrigiu, sem ouvir de novo")

    v = p.add_argument_group("aparência")
    v.add_argument("-e", "--estilo", choices=ESTILOS, default="destaque", help="padrão: destaque")
    v.add_argument("-p", "--posicao", choices=POSICOES, default="baixo", help="padrão: baixo")
    v.add_argument("-t", "--tamanho", type=_entre(2, 20), metavar="N", help="altura da letra, em %% do lado menor do vídeo (padrão: 12 em pé, 9 deitado)")
    v.add_argument("--margem", type=_entre(0, 40), metavar="N", help="distância da borda de cima ou de baixo, em %% da altura (padrão: 22 em pé, 8 deitado)")
    v.add_argument("--margem-lado", type=_entre(0, 40), metavar="N", help="distância das laterais, em %% da largura (padrão: 12 em pé, 8 deitado)")
    v.add_argument("--palavras", type=_entre(1, 12, int), metavar="N", help="máximo de palavras por bloco (padrão: 4 em pé, 7 deitado)")
    v.add_argument("--cor", type=_cor, default="#FFFFFF", help="padrão: #FFFFFF")
    v.add_argument("--cor-destaque", type=_cor, default="#FFD400", help="cor da palavra falada (padrão: #FFD400)")
    v.add_argument("--fonte", type=Path, default=PADRAO, metavar="ARQUIVO.ttf", help="padrão: Montserrat ExtraBold, que vem junto")
    v.add_argument("--maiusculas", action="store_true", help="TUDO EM MAIÚSCULAS")

    t = p.add_argument_group("transcrição e vídeo")
    t.add_argument("-m", "--modelo", choices=MODELOS, default="small", help="maior acerta mais e demora mais (padrão: small)")
    t.add_argument("-i", "--idioma", default="pt", metavar="CÓDIGO", help='pt, en, es... ou "auto" (padrão: pt)')
    t.add_argument("--dispositivo", choices=("cpu", "cuda"), default="cpu", help="cuda usa a placa NVIDIA (padrão: cpu)")
    t.add_argument("--sem-internet", action="store_true", help="nunca baixa nada; para se o modelo ainda não estiver no computador")
    t.add_argument("--qualidade", type=_entre(0, 40, int), default=18, metavar="CRF", help="menor é melhor e mais pesado (padrão: 18)")
    t.add_argument("--ffmpeg", metavar="CAMINHO", help="usa este FFmpeg em vez do instalado")
    p.add_argument("--versao", action="version", version=f"%(prog)s {__version__}")
    return p


def _saidas(op: argparse.Namespace) -> dict[str, Path]:
    """Decide os arquivos de saída e recusa antes de gastar tempo ouvindo o vídeo."""
    if not op.video.is_file():
        raise Problema(f"não achei o vídeo {op.video}")
    if op.usar_ass and not op.usar_ass.is_file():
        raise Problema(f"não achei a legenda {op.usar_ass}")
    mp4 = op.saida or op.video.with_name(f"{op.video.stem}.legendado.mp4")
    if mp4.suffix.lower() != ".mp4":
        raise Problema("a saída precisa terminar em .mp4")

    saidas = {"ass": mp4.with_suffix(".ass"), "srt": mp4.with_suffix(".srt"), "mp4": mp4}
    if op.so_legenda:
        del saidas["mp4"]
    if op.usar_ass:
        saidas = {"mp4": mp4}
    for caminho in saidas.values():
        if not caminho.exists():
            continue
        if caminho.samefile(op.video):
            raise Problema("a saída é o próprio vídeo original. Escolha outro nome.")
        if not op.sobrescrever:
            raise Problema(f"já existe {caminho}. Use --sobrescrever ou escolha outro nome com -s.")
    mp4.parent.mkdir(parents=True, exist_ok=True)
    return saidas


def aparencia(op: argparse.Namespace, m: Medidas) -> Aparencia:
    def escolher(valor: float | None, em_pe: float, deitado: float) -> float:
        return valor if valor is not None else em_pe if m.vertical else deitado

    return Aparencia(
        largura=m.largura,
        altura=m.altura,
        tamanho=max(8, round(min(m.largura, m.altura) * escolher(op.tamanho, 12, 9) / 100)),
        margem_lado=round(m.largura * escolher(op.margem_lado, 12, 8) / 100),
        margem_vertical=round(m.altura * escolher(op.margem, 22, 8) / 100),
        posicao=op.posicao,
        estilo=op.estilo,
        cor=op.cor,
        cor_destaque=op.cor_destaque,
    )


def executar(op: argparse.Namespace, fabrica: Callable[..., Transcritor], avisar: Callable[[str], None]) -> None:
    saidas = _saidas(op)
    fonte = Fonte(op.fonte)
    ffmpeg = FFmpeg(op.ffmpeg)
    medidas = ffmpeg.medir(op.video)

    if op.usar_ass:
        ass = op.usar_ass.read_text(encoding="utf-8-sig")
    else:
        if not medidas.tem_som:
            raise Problema("este vídeo não tem som, então não há o que legendar.")
        avisar("Ouvindo o vídeo...")
        transcritor = fabrica(op.modelo, op.dispositivo, op.sem_internet, avisar)
        palavras = transcritor.ouvir(op.video, None if op.idioma == "auto" else op.idioma)
        palavras = arrumar_tempos(palavras, medidas.atraso_do_som, medidas.duracao)
        if op.maiusculas:
            palavras = [replace(p, texto=p.texto.upper()) for p in palavras]
        if not palavras:
            raise Problema("não ouvi nenhuma fala neste vídeo.")
        faltam = fonte.faltando("".join(p.texto for p in palavras))
        if faltam:
            avisar(f"Aviso: a fonte não tem {' '.join(sorted(faltam))}; vai aparecer com outra letra.")

        visual = aparencia(op, medidas)
        por_bloco = 1 if op.estilo == "uma" else op.palavras or (4 if medidas.vertical else 7)
        blocos = montar(
            palavras,
            por_bloco,
            lambda texto: fonte.largura(texto, visual.tamanho),
            visual.largura_util,
            medidas.duracao,
        )
        ass = em_ass(blocos, fonte, visual)
        # A legenda é salva antes do vídeo: se a gravação falhar, a transcrição não se perde.
        for tipo, conteudo in (("ass", ass), ("srt", em_srt(blocos))):
            saidas[tipo].write_text(conteudo, encoding="utf-8", newline="\n")
            avisar(f"    salvo em {saidas[tipo]}")

    if "mp4" in saidas:
        avisar("Gravando a legenda no vídeo...")
        ffmpeg.queimar(op.video, ass, fonte.arquivo, medidas, saidas["mp4"], op.qualidade)
        avisar(f"    salvo em {saidas['mp4']}")


def principal(
    argv: list[str] | None = None,
    fabrica: Callable[..., Transcritor] = TranscritorWhisper,
) -> int:
    """Devolve 0 se deu certo e 2 se não deu."""
    for fluxo in (sys.stdout, sys.stderr):
        # Nome com emoji não pode derrubar o programa num terminal antigo.
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(errors="replace")
    op = _argumentos().parse_args(argv)
    try:
        executar(op, fabrica, lambda texto: print(texto, flush=True))
    except Problema as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nParado.", file=sys.stderr)
        return 130
    return 0
