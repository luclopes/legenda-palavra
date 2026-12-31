"""O que ouve o vídeo. O resto do programa só conhece o protocolo `Transcritor`."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from . import Problema

# Tamanho do download de cada modelo, em MB.
MODELOS = {
    "tiny": 76,
    "base": 145,
    "small": 484,
    "medium": 1528,
    "large-v3": 3087,
    "large-v3-turbo": 1618,
}

# Escritas sem espaço entre as palavras: a montagem dos blocos daqui não serve para elas.
SEM_ESPACO = {"zh", "ja", "th", "lo", "my", "yue", "km", "bo"}


@dataclass(frozen=True)
class Palavra:
    texto: str
    inicio: float
    fim: float


class Transcritor(Protocol):
    def ouvir(self, video: Path, idioma: str | None) -> list[Palavra]: ...


def colar_pedacos(pedacos: list[Palavra]) -> list[Palavra]:
    """O Whisper marca palavra nova com um espaço na frente. "10" + "%" é uma palavra só."""
    palavras: list[Palavra] = []
    for p in pedacos:
        if not p.texto.strip():
            continue
        if palavras and not p.texto[0].isspace():
            anterior = palavras[-1]
            palavras[-1] = Palavra(anterior.texto + p.texto.rstrip(), anterior.inicio, p.fim)
        else:
            palavras.append(Palavra(p.texto.strip(), p.inicio, p.fim))
    return palavras


class TranscritorWhisper:
    """Roda o faster-whisper no próprio computador."""

    def __init__(
        self,
        modelo: str = "small",
        dispositivo: str = "cpu",
        sem_internet: bool = False,
        avisar: Callable[[str], None] = lambda _: None,
    ) -> None:
        self.modelo = modelo
        self.dispositivo = dispositivo
        self.sem_internet = sem_internet
        self.avisar = avisar

    def _pasta_do_modelo(self) -> str:
        # Precisam existir antes de a biblioteca de download ser importada.
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
        from faster_whisper import download_model

        # Primeiro só no disco: com o modelo já baixado, nenhuma conexão é aberta.
        try:
            pasta = download_model(self.modelo, local_files_only=True)
            if Path(pasta, "model.bin").exists():
                return pasta
        except (OSError, ValueError):
            pass  # ainda não foi baixado
        if self.sem_internet:
            raise Problema(
                f'o modelo "{self.modelo}" ainda não está neste computador. '
                "Rode uma vez sem --sem-internet para baixar."
            )
        self.avisar(
            f'Baixando o modelo "{self.modelo}" (cerca de {MODELOS[self.modelo]} MB). '
            "É só na primeira vez."
        )
        try:
            return download_model(self.modelo, use_auth_token=False)
        except Exception as erro:
            raise Problema(
                "o modelo não foi baixado. Confira a internet e tente de novo em alguns minutos. "
                f"Detalhe: {str(erro).splitlines()[0] if str(erro) else type(erro).__name__}"
            ) from erro

    def ouvir(self, video: Path, idioma: str | None) -> list[Palavra]:
        pasta = self._pasta_do_modelo()
        from av import FFmpegError
        from faster_whisper import WhisperModel

        try:
            whisper = WhisperModel(
                pasta,
                device=self.dispositivo,
                compute_type="int8" if self.dispositivo == "cpu" else "float16",
                local_files_only=True,
            )
        except (RuntimeError, ValueError) as erro:
            raise Problema(f'não consegui carregar o modelo "{self.modelo}": {erro}') from erro
        try:
            trechos, info = whisper.transcribe(
                str(video),
                language=idioma,
                word_timestamps=True,
                vad_filter=True,
                # O padrão (400 ms de folga) emenda falas curtas e repetidas, e o modelo pula uma parte.
                vad_parameters={"speech_pad_ms": 200},
                condition_on_previous_text=False,
            )
        except FFmpegError as erro:
            raise Problema(f"não consegui ler o som deste vídeo: {erro}") from erro
        if info.language in SEM_ESPACO:
            raise Problema(f'o idioma "{info.language}" não separa palavras com espaço e não é aceito.')
        return colar_pedacos(
            [Palavra(p.word, float(p.start), float(p.end)) for t in trechos for p in t.words or ()]
        )
