"""Conversa com o FFmpeg: lê as medidas do vídeo e grava a legenda nele."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from . import Problema


@dataclass(frozen=True)
class Medidas:
    """Como o vídeo aparece na tela, já girado e com pixel quadrado."""

    largura: int
    altura: int
    duracao: float
    ajustar: bool  # o quadro gravado precisa ser redimensionado para estas medidas
    tem_som: bool
    atraso_do_som: float
    som: str | None

    @property
    def vertical(self) -> bool:
        return self.altura > self.largura


def _par(valor: float) -> int:
    return max(2, round(valor / 2) * 2)  # o H.264 comum só aceita lado par


def interpretar(dados: dict) -> Medidas:
    """Transforma a resposta do ffprobe em medidas de tela."""
    faixas = dados.get("streams", [])
    video = next(
        (
            f
            for f in faixas
            if f.get("codec_type") == "video" and not f.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    if video is None:
        raise Problema("este arquivo não tem imagem de vídeo.")
    som = next((f for f in faixas if f.get("codec_type") == "audio"), None)

    largura, altura = video["width"], video["height"]
    proporcao = video.get("sample_aspect_ratio", "1:1").replace(":", "/")
    if proporcao not in ("0/1", "1/1", "N/A"):
        largura = largura * Fraction(proporcao)
    giro = next((int(d["rotation"]) for d in video.get("side_data_list", []) if "rotation" in d), 0)
    quadro = (video["width"], video["height"])
    if giro % 180:  # celular em pé grava deitado e avisa para girar
        largura, altura, quadro = altura, largura, quadro[::-1]
    largura, altura = _par(largura), _par(altura)

    formato = dados.get("format", {})
    duracao = float(formato.get("duration") or video.get("duration") or 0)
    if duracao <= 0:
        raise Problema("não consegui saber a duração deste vídeo. O arquivo pode estar incompleto.")
    comeco = float(formato.get("start_time") or 0)
    return Medidas(
        largura,
        altura,
        duracao,
        ajustar=(largura, altura) != quadro,
        tem_som=som is not None,
        atraso_do_som=float(som.get("start_time") or comeco) - comeco if som else 0.0,
        som=som.get("codec_name") if som else None,
    )


class FFmpeg:
    def __init__(self, programa: str | None = None) -> None:
        ffmpeg = shutil.which(programa or "ffmpeg")
        if not ffmpeg:
            raise Problema(
                f"não achei o FFmpeg em {programa}."
                if programa
                else "o FFmpeg não está instalado. Veja no README como instalar."
            )
        self.ffmpeg = ffmpeg
        # O ffprobe vem junto; ao lado do ffmpeg, se a pessoa apontou um.
        self.ffprobe = shutil.which("ffprobe", path=str(Path(ffmpeg).parent)) or shutil.which("ffprobe")
        if not self.ffprobe:
            raise Problema("achei o ffmpeg, mas não o ffprobe, que vem junto com ele.")
        filtros = self._rodar([self.ffmpeg, "-hide_banner", "-filters"]).stdout
        if not re.search(r"^\s*\S+\s+ass\s", filtros, re.MULTILINE):
            raise Problema(
                "este FFmpeg foi feito sem a libass e não desenha legenda. "
                'No Mac: "brew install ffmpeg-full" e veja no README como apontar para ele.'
            )

    @staticmethod
    def _rodar(comando: list[str], **extra) -> subprocess.CompletedProcess:
        return subprocess.run(
            comando,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            errors="replace",
            **extra,
        )

    def medir(self, video: Path) -> Medidas:
        r = self._rodar(
            [self.ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)]
        )
        if r.returncode:
            raise Problema(f"não consegui abrir {video.name} como vídeo.")
        return interpretar(json.loads(r.stdout))

    def queimar(
        self, video: Path, ass: str, fonte: Path, medidas: Medidas, saida: Path, qualidade: int
    ) -> None:
        """Grava a legenda na imagem. `saida` só aparece quando o vídeo está inteiro."""
        with tempfile.TemporaryDirectory(prefix="legenda-palavra-") as nome:
            pasta = Path(nome)
            # O FFmpeg roda dentro desta pasta: com nomes curtos e fixos no filtro, não existe
            # caminho com acento, espaço, aspas ou "C:" para ele entender errado.
            (pasta / "legenda.ass").write_text(ass, encoding="utf-8", newline="\n")
            (pasta / "fontes").mkdir()
            shutil.copy(fonte, pasta / "fontes")
            filtro = "ass=filename=legenda.ass:fontsdir=fontes"
            if medidas.ajustar:
                filtro = f"scale={medidas.largura}:{medidas.altura},setsar=1,{filtro}"

            provisorio = saida.with_name(f".{saida.stem}.parcial.mp4")
            som = ["-c:a", "copy"] if medidas.som == "aac" else ["-c:a", "aac", "-b:a", "192k"]
            comando = [
                self.ffmpeg, "-hide_banner", "-v", "error", "-y",
                "-i", str(video.resolve()),
                "-map", "0:V:0", "-map", "0:a:0?",
                "-vf", filtro,
                "-c:v", "libx264", "-preset", "medium", "-crf", str(qualidade), "-pix_fmt", "yuv420p",
                *som,
                # Vídeo de celular guarda o lugar da gravação: não vai para o vídeo a publicar.
                "-map_metadata", "-1",
                "-movflags", "+faststart",
                str(provisorio.resolve()),
            ]  # fmt: skip
            try:
                r = self._rodar(comando, cwd=pasta)
                if r.returncode:
                    raise Problema(f"o FFmpeg não conseguiu gravar o vídeo:\n{r.stderr.strip()[-800:]}")
                os.replace(provisorio, saida)
            finally:
                provisorio.unlink(missing_ok=True)
