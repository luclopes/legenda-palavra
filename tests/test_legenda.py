"""Nenhum teste baixa modelo nem usa a internet: quem ouve o vídeo aqui é um dublê.

Os testes de `TestVideoDeVerdade` usam o FFmpeg. Sem ele são pulados, menos quando a variável
EXIGIR_FFMPEG existe (é assim no CI): aí a falta do FFmpeg é falha.
"""

from __future__ import annotations

import contextlib
import hashlib
import inspect
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from legenda_palavra import Problema, cli
from legenda_palavra.blocos import arrumar_tempos, montar
from legenda_palavra.fonte import Fonte
from legenda_palavra.legenda import Aparencia, em_ass, em_srt
from legenda_palavra.transcritor import Palavra, TranscritorWhisper, colar_pedacos
from legenda_palavra.video import FFmpeg, interpretar

LONGA = "INCONSTITUCIONALISSIMAMENTE"


def falar(texto: str, passo: float = 0.4) -> list[Palavra]:
    return [Palavra(p, n * passo, (n + 1) * passo) for n, p in enumerate(texto.split())]


def por_letra(texto: str) -> float:
    return len(texto) * 10


class TestPalavras(unittest.TestCase):
    def test_cola_pedacos_sem_espaco_na_frente(self) -> None:
        pedacos = [Palavra(" 10", 0, 1), Palavra("%", 1, 2), Palavra(" guarda", 2, 3), Palavra("-chuva", 3, 4), Palavra(" ", 4, 5)]
        self.assertEqual(
            colar_pedacos(pedacos), [Palavra("10%", 0, 2), Palavra("guarda-chuva", 2, 4)]
        )

    def test_tempos_baguncados_ficam_em_ordem(self) -> None:
        ruins = [Palavra("a", 1, 2), Palavra("b", 1.5, 1.5), Palavra("c", 1.2, 3), Palavra("d", 50, 51)]
        boas = arrumar_tempos(ruins, 0, 10)
        self.assertEqual([p.texto for p in boas], ["a", "b", "c"])
        for antes, depois in zip(boas, boas[1:]):
            self.assertLessEqual(antes.fim, depois.inicio)
        self.assertTrue(all(p.fim > p.inicio for p in boas))

    def test_atraso_do_som_desloca_a_legenda(self) -> None:
        self.assertEqual(arrumar_tempos([Palavra("a", 1, 2)], 1.5, 10), [Palavra("a", 2.5, 3.5)])


class TestBlocos(unittest.TestCase):
    def textos(self, palavras: list[Palavra], por_bloco: int = 4, maximo: float = 100) -> list[list[str]]:
        return [b.linhas_de_texto() for b in montar(palavras, por_bloco, por_letra, maximo, 60)]

    def test_respeita_o_maximo_de_palavras(self) -> None:
        self.assertEqual(self.textos(falar("a b c d e"), 2), [["a b"], ["c d"], ["e"]])

    def test_fecha_no_fim_da_frase_e_na_pausa(self) -> None:
        self.assertEqual(self.textos(falar("oi. tudo bem")), [["oi."], ["tudo bem"]])
        self.assertEqual(self.textos([Palavra("a", 0, 1), Palavra("b", 3, 4)]), [["a"], ["b"]])

    def test_quebra_em_duas_linhas_que_cabem_e_nunca_em_tres(self) -> None:
        for bloco in self.textos(falar("cliente porque demorou para responder"), 5):
            self.assertLessEqual(len(bloco), 2)
            self.assertTrue(all(por_letra(linha) <= 100 for linha in bloco), bloco)

    def test_blocos_nao_se_sobrepoem_nem_passam_do_video(self) -> None:
        blocos = montar(falar("um dois três quatro cinco"), 2, por_letra, 100, 1.9)
        for antes, depois in zip(blocos, blocos[1:]):
            self.assertLessEqual(antes.fim, depois.inicio)
        self.assertLessEqual(blocos[-1].fim, 1.9)


class TestArquivosDeLegenda(unittest.TestCase):
    def setUp(self) -> None:
        self.fonte = Fonte()

    def ass(self, texto: str, **mudancas) -> str:
        a = Aparencia(**{"largura": 1080, "altura": 1920, "tamanho": 130, "margem_lado": 130, "margem_vertical": 420, **mudancas})
        blocos = montar(falar(texto), 4, lambda t: self.fonte.largura(t, a.tamanho), a.largura_util, 60)
        return em_ass(blocos, self.fonte, a)

    def test_um_evento_por_palavra_sem_sobreposicao(self) -> None:
        eventos = re.findall(r"Dialogue: 0,([\d:.]+),([\d:.]+),", self.ass("um dois três quatro cinco"))
        self.assertEqual(len(eventos), 5)
        for (_, fim), (inicio, _) in zip(eventos, eventos[1:]):
            self.assertLessEqual(fim, inicio)

    def test_estilos(self) -> None:
        self.assertIn(r"{\1c&H0000D4FF&}um{\1c&H00FFFFFF&} dois", self.ass("um dois"))
        self.assertIn(r"um {\alpha&HFF&}dois", self.ass("um dois", estilo="revela"))

    def test_chaves_e_barras_nao_viram_comando(self) -> None:
        self.assertIn(r"(/an8)oi", self.ass(r"{\an8}oi", estilo="uma"))

    def test_palavra_gigante_diminui_a_letra(self) -> None:
        tamanho = int(re.search(r"\\fs(\d+)", self.ass(LONGA)).group(1))
        self.assertLess(tamanho, 130)
        self.assertLessEqual(self.fonte.largura(LONGA, tamanho), 1080 - 2 * 130)
        self.assertNotIn(r"\fs", self.ass("oi"))

    def test_srt(self) -> None:
        blocos = montar([Palavra("Olá", 3661.5, 3662)], 4, por_letra, 100, 9999)
        self.assertEqual(em_srt(blocos), "1\n01:01:01,500 --> 01:01:02,300\nOlá\n")

    def test_a_fonte_que_vem_junto_tem_o_portugues(self) -> None:
        self.assertEqual(self.fonte.faltando("áàâãéêíóôõúüçÁÀÂÃÉÊÍÓÔÕÚÜÇºª“”…—%?!"), set())
        self.assertEqual(self.fonte.faltando("oi 你"), {"你"})

    def test_fonte_invalida(self) -> None:
        with self.assertRaises(Problema):
            Fonte(Path(__file__))


class TestMedidas(unittest.TestCase):
    def medir(self, **video):
        return interpretar(
            {
                "streams": [{"codec_type": "video", "width": 1920, "height": 1080, **video},
                            {"codec_type": "audio", "codec_name": "aac", "start_time": "1.5"}],
                "format": {"duration": "10", "start_time": "0.5"},
            }
        )  # fmt: skip

    def test_video_de_celular_girado(self) -> None:
        m = self.medir(side_data_list=[{"rotation": -90}])
        self.assertEqual((m.largura, m.altura, m.vertical, m.ajustar), (1080, 1920, True, False))

    def test_pixel_que_nao_e_quadrado_e_lado_impar(self) -> None:
        m = self.medir(width=720, height=575, sample_aspect_ratio="64:45")
        self.assertEqual((m.largura % 2, m.altura % 2, m.largura, m.ajustar), (0, 0, 1024, True))

    def test_atraso_do_som(self) -> None:
        self.assertEqual(self.medir().atraso_do_som, 1.0)

    def test_so_audio_e_recusado(self) -> None:
        with self.assertRaises(Problema):
            interpretar({"streams": [{"codec_type": "audio"}], "format": {"duration": "1"}})


def _tem_ffmpeg() -> bool:
    try:
        FFmpeg()
    except Problema:
        if "EXIGIR_FFMPEG" in os.environ:
            raise
        return False
    return True


@unittest.skipUnless(_tem_ffmpeg(), "FFmpeg com libass não instalado")
class TestVideoDeVerdade(unittest.TestCase):
    def setUp(self) -> None:
        provisoria = tempfile.TemporaryDirectory()
        self.addCleanup(provisoria.cleanup)
        # Espaço, acento, apóstrofo e vírgula: o que costuma quebrar o filtro do FFmpeg.
        self.pasta = Path(provisoria.name, "vídeos d'água, 1")
        self.pasta.mkdir()
        self.video = self.pasta / "gravação.mp4"
        self.frase = f"ÀÇÃO {LONGA} Ótima você"

    def criar(self, medida: str = "360x640", som: bool = True) -> None:
        entrada = ["-f", "lavfi", "-i", f"color=black:s={medida}:r=10:d=2"]
        if som:
            entrada += ["-f", "lavfi", "-i", "sine=d=2", "-c:a", "aac"]
        subprocess.run(
            ["ffmpeg", "-v", "error", *entrada, "-pix_fmt", "yuv420p", "-metadata", "comment=lugar-secreto", str(self.video)],
            check=True, stdin=subprocess.DEVNULL,
        )  # fmt: skip

    def rodar(self, *argumentos: object) -> tuple[int, str]:
        duble = mock.Mock()
        duble.ouvir.return_value = falar(self.frase)
        tela = io.StringIO()
        with contextlib.redirect_stdout(tela), contextlib.redirect_stderr(tela):
            codigo = cli.principal([str(self.video), *map(str, argumentos)], fabrica=lambda *_: duble)
        self.duble = duble
        return codigo, tela.getvalue()

    def caixa_do_texto(self, arquivo: Path, segundo: float, largura: int, altura: int):
        """Onde há pixel aceso num quadro de fundo preto: (esquerda, topo, direita, base)."""
        quadro = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", str(segundo), "-i", str(arquivo), "-frames:v", "1",
             "-f", "rawvideo", "-pix_fmt", "gray", "-"],
            check=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        ).stdout  # fmt: skip
        self.assertEqual(len(quadro), largura * altura)
        acesos = [i for i, valor in enumerate(quadro) if valor > 90]
        self.assertTrue(acesos, f"nenhuma legenda no segundo {segundo}")
        colunas = [i % largura for i in acesos]
        return min(colunas), acesos[0] // largura, max(colunas), acesos[-1] // largura

    def test_legenda_aparece_dentro_da_margem(self) -> None:
        for medida, largura, altura in (("360x640", 360, 640), ("640x360", 640, 360)):
            for posicao in ("baixo", "topo", "meio"):
                with self.subTest(medida=medida, posicao=posicao):
                    self.video.unlink(missing_ok=True)
                    self.criar(medida)
                    codigo, tela = self.rodar("-p", posicao, "--sobrescrever", "--margem", 20, "--margem-lado", 10)
                    self.assertEqual(codigo, 0, tela)
                    for segundo in (0.2, 0.6, 1.4):
                        e, t, d, b = self.caixa_do_texto(
                            self.pasta / "gravação.legendado.mp4", segundo, largura, altura
                        )
                        self.assertGreaterEqual(e, largura * 0.1 - 2)
                        self.assertLessEqual(d, largura * 0.9 + 2)
                        if posicao == "baixo":
                            self.assertGreater(t, altura * 0.4)
                            self.assertLessEqual(b, altura * 0.8 + 2)
                        elif posicao == "topo":
                            self.assertGreaterEqual(t, altura * 0.2 - 2)
                            self.assertLess(b, altura * 0.6)
                        else:
                            self.assertAlmostEqual((t + b) / 2, altura / 2, delta=altura * 0.08)

    def test_saidas_original_intacto_e_sem_metadados(self) -> None:
        self.criar()
        antes = hashlib.sha256(self.video.read_bytes()).digest()
        codigo, tela = self.rodar()
        self.assertEqual(codigo, 0, tela)
        self.assertEqual(hashlib.sha256(self.video.read_bytes()).digest(), antes)
        self.assertCountEqual(
            [p.name for p in self.pasta.iterdir()],
            ["gravação.mp4", "gravação.legendado.mp4", "gravação.legendado.ass", "gravação.legendado.srt"],
        )
        self.assertTrue(b"lugar-secreto" in self.video.read_bytes())
        self.assertFalse(b"lugar-secreto" in (self.pasta / "gravação.legendado.mp4").read_bytes())

    def test_nao_sobrescreve_sem_pedir_e_nunca_o_original(self) -> None:
        self.criar()
        self.rodar()
        codigo, tela = self.rodar()
        self.assertEqual(codigo, 2)
        self.assertIn("já existe", tela)
        self.duble.ouvir.assert_not_called()

        antes = self.video.read_bytes()
        codigo, tela = self.rodar("-s", self.video, "--sobrescrever")
        self.assertEqual(codigo, 2)
        self.assertIn("vídeo original", tela)
        self.assertEqual(self.video.read_bytes(), antes)

    def test_corrigir_o_ass_e_gravar_de_novo(self) -> None:
        self.criar()
        self.assertEqual(self.rodar("--so-legenda")[0], 0)
        self.assertFalse((self.pasta / "gravação.legendado.mp4").exists())
        ass = self.pasta / "gravação.legendado.ass"
        codigo, tela = self.rodar("--usar-ass", ass)
        self.assertEqual(codigo, 0, tela)
        self.duble.ouvir.assert_not_called()
        self.caixa_do_texto(self.pasta / "gravação.legendado.mp4", 0.2, 360, 640)

    def test_falha_do_ffmpeg_nao_deixa_video_pela_metade(self) -> None:
        self.criar()
        with mock.patch("os.replace", side_effect=Problema("falhou")):
            codigo, _ = self.rodar()
        self.assertEqual(codigo, 2)
        self.assertEqual(list(self.pasta.rglob("*.mp4")), [self.video])
        self.assertTrue((self.pasta / "gravação.legendado.srt").exists())

    def test_som_que_comeca_atrasado_atrasa_a_legenda(self) -> None:
        self.criar()
        atrasado = self.pasta / "atrasado.mkv"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(self.video), "-itsoffset", "1", "-i", str(self.video),
             "-map", "0:v", "-map", "1:a", "-c", "copy", str(atrasado)],
            check=True, stdin=subprocess.DEVNULL,
        )  # fmt: skip
        self.video = atrasado
        self.assertEqual(self.rodar("--so-legenda")[0], 0)
        srt = (self.pasta / "atrasado.legendado.srt").read_text(encoding="utf-8")
        self.assertRegex(srt, r"^1\n00:00:(00,9|01,0)")

    def test_video_sem_som_ou_sem_fala(self) -> None:
        self.criar(som=False)
        codigo, tela = self.rodar()
        self.assertEqual((codigo, "não tem som" in tela), (2, True), tela)
        self.video.unlink()
        self.criar()
        self.frase = ""
        codigo, tela = self.rodar()
        self.assertEqual((codigo, "nenhuma fala" in tela), (2, True), tela)

    def test_arquivo_que_nao_e_video(self) -> None:
        self.video.write_text("oi", encoding="utf-8")
        codigo, tela = self.rodar()
        self.assertEqual((codigo, "como vídeo" in tela), (2, True), tela)


class TestOpcoes(unittest.TestCase):
    def test_valores_fora_da_faixa_sao_recusados(self) -> None:
        for ruim in (["-t", "50"], ["--margem", "90"], ["--palavras", "0"], ["--cor", "azul"]):
            with self.subTest(ruim), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                cli.principal(["v.mp4", *ruim])


@unittest.skipUnless(find_spec("faster_whisper"), "faster-whisper não instalado")
class TestBibliotecaDeVerdade(unittest.TestCase):
    """Confere o encaixe com o faster-whisper instalado, ainda sem baixar modelo."""

    def test_os_parametros_que_usamos_existem(self) -> None:
        from faster_whisper import WhisperModel, download_model

        for funcao, nomes in (
            (WhisperModel.transcribe, {"language", "word_timestamps", "vad_filter", "condition_on_previous_text"}),
            (WhisperModel, {"device", "compute_type", "local_files_only"}),
            (download_model, {"local_files_only", "use_auth_token"}),
        ):
            self.assertLessEqual(nomes, set(inspect.signature(funcao).parameters))

    def test_le_o_som_de_verdade(self) -> None:
        """Pega versão do PyAV que não combina com o faster-whisper."""
        import wave

        from faster_whisper import decode_audio

        som = io.BytesIO()
        with wave.open(som, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(b"\x00\x10" * 16000)
        som.seek(0)
        self.assertAlmostEqual(len(decode_audio(som)), 16000, delta=200)

    def test_sem_internet_nunca_baixa(self) -> None:
        falta = FileNotFoundError("sem modelo")
        with mock.patch("faster_whisper.download_model", side_effect=falta) as baixar:
            with self.assertRaises(Problema):
                TranscritorWhisper("tiny", sem_internet=True)._pasta_do_modelo()
        baixar.assert_called_once_with("tiny", local_files_only=True)


if __name__ == "__main__":
    unittest.main()
