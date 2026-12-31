<div align="center">

# legenda-palavra

**Legenda palavra a palavra no seu vídeo, em português, sem mandar o vídeo para site nenhum.**

[![CI](https://github.com/luclopes/legenda-palavra/actions/workflows/ci.yml/badge.svg)](https://github.com/luclopes/legenda-palavra/actions/workflows/ci.yml)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green.svg)](LICENSE)

[Instalar](#instalar) · [Usar](#usar) · [Corrigir](#corrigir-uma-palavra) · [Privacidade](#privacidade) · [English](#in-english) · [Contribuir](CONTRIBUTING.md)

<img src="docs/demo.gif" alt="O mesmo vídeo vertical nos três estilos: palavra falada em destaque, palavras que vão aparecendo e uma palavra de cada vez" width="860">

*Os três estilos: `destaque`, `revela` e `uma`. Saída real, com o modelo `base` e voz sintética.*

</div>

```bash
legenda-palavra meu-video.mp4
```

Saem três arquivos ao lado do original, que fica como estava:

| Arquivo | Para quê |
|---|---|
| `meu-video.legendado.mp4` | pronto para publicar, com a legenda na imagem |
| `meu-video.legendado.ass` | a legenda palavra a palavra, para corrigir ou editar |
| `meu-video.legendado.srt` | a legenda comum, para enviar ao YouTube ou a um editor |

- **Vídeo em pé tem margem própria**, para a legenda ficar longe dos botões e do texto dos aplicativos.
- **Nada sai cortado:** o texto é medido com a própria fonte; palavra comprida demais diminui até caber.
- Entende vídeo de celular gravado de lado e vídeo em que o som começa atrasado.

## Do que você precisa

- **Python 3.10 ou mais novo** ([python.org](https://www.python.org/downloads/); no Windows, marque
  "Add python.exe to PATH").
- **FFmpeg com libass:**
  - Windows: `winget install Gyan.FFmpeg` e abra um terminal novo.
  - Linux (Debian, Ubuntu): `sudo apt install ffmpeg`
  - Mac: `brew install ffmpeg-full`. O `ffmpeg` comum do Homebrew **não desenha legenda**. O `ffmpeg-full` não
    entra no caminho sozinho; aponte para ele com `--ffmpeg "$(brew --prefix ffmpeg-full)/bin/ffmpeg"`.
- **Internet na instalação e no primeiro uso**, para baixar o modelo que entende a fala: 484 MB no padrão
  (`small`). Os outros: `tiny` 76 MB, `base` 145 MB, `medium` 1,5 GB, `large-v3-turbo` 1,6 GB, `large-v3` 3,1 GB.
  O maior acerta mais e demora mais. Placa de vídeo não é necessária.

## Instalar

```bash
python -m pip install https://github.com/luclopes/legenda-palavra/archive/refs/heads/main.zip
```

Se o terminal disser que não conhece o comando `legenda-palavra`, use `python -m legenda_palavra` no lugar dele.

## Usar

```bash
legenda-palavra video.mp4 --estilo uma --maiusculas --tamanho 18
legenda-palavra video.mp4 --posicao meio --cor-destaque "#00E5FF"
legenda-palavra aula.mp4 --modelo medium --so-legenda
```

| Opção | O que faz | Padrão |
|---|---|---|
| `-e`, `--estilo` | `destaque`, `revela` ou `uma` | `destaque` |
| `-p`, `--posicao` | `baixo`, `meio` ou `topo` | `baixo` |
| `-t`, `--tamanho` | altura da letra, em % do lado menor do vídeo | 12 em pé, 9 deitado |
| `--margem` | distância da borda de cima ou de baixo, em % da altura | 22 em pé, 8 deitado |
| `--margem-lado` | distância das laterais, em % da largura | 12 em pé, 8 deitado |
| `--palavras` | máximo de palavras por bloco | 4 em pé, 7 deitado |
| `--cor`, `--cor-destaque` | cores em `#RRGGBB` | branco e amarelo |
| `--fonte` | um arquivo `.ttf` ou `.otf` seu | Montserrat ExtraBold |
| `--maiusculas` | tudo em maiúsculas | |
| `-m`, `--modelo` | tamanho do modelo | `small` |
| `-i`, `--idioma` | `pt`, `en`, `es`... ou `auto` | `pt` |
| `-s`, `--saida` | nome do `.mp4` que vai sair | `VÍDEO.legendado.mp4` |
| `--sobrescrever` | substitui uma saída anterior, nunca o original | |
| `--so-legenda` | faz só o `.ass` e o `.srt` | |
| `--usar-ass` | grava uma legenda que você corrigiu | |
| `--sem-internet` | nunca abre conexão | |

`legenda-palavra --help` mostra as outras. As margens em pé são uma escolha conservadora nossa, não uma medida
oficial: cada aplicativo muda a tela quando quer. Confira no celular.

### Corrigir uma palavra

O modelo erra, principalmente em nome próprio. Para consertar sem ouvir tudo de novo:

1. `legenda-palavra video.mp4 --so-legenda`
2. Abra o `video.legendado.ass` no Bloco de Notas e use **Substituir tudo** (a palavra aparece várias vezes,
   uma para cada momento do destaque). Dá para abrir no [Aegisub](https://aegisub.org/) também.
3. `legenda-palavra video.mp4 --usar-ass video.legendado.ass`

## Privacidade

**O vídeo, o som e a legenda não saem do seu computador.** Não tem conta, chave nem estatística de uso.

A única conexão é o download do modelo no [Hugging Face](https://huggingface.co/Systran), na primeira vez que
você usa cada tamanho. Como em qualquer download, o site vê o seu endereço IP e o que foi baixado; ele não
recebe nada do vídeo. Depois disso, o programa funciona com a internet desligada.

Vídeo de celular costuma guardar o **lugar da gravação**. O `.mp4` legendado sai sem essa informação.

## Limites

- **Erra.** Barulho, música alta, gíria e gente falando junto são o ponto fraco. Assista antes de publicar.
- O tempo de cada palavra é uma estimativa do modelo: pode adiantar ou atrasar um pouco.
- Vídeo HDR (padrão em alguns celulares) sai em 8 bits e a cor pode mudar. Se importar, grave em SDR.
- Só idiomas que separam palavras com espaço. Chinês, japonês e tailandês, por exemplo, não.
- O vídeo é gravado de novo, com qualidade alta (`--qualidade 18`). O som em AAC é copiado como está.
- Leva só a primeira faixa de vídeo e a primeira de som.

## In English

**legenda-palavra** burns word-by-word captions into a video, entirely on your own computer, using
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) and FFmpeg. You get an `.mp4`, an editable `.ass` and
a plain `.srt`; the original file is never touched. Three styles, configurable size, position, colors and font,
with wider safe margins for vertical video. The only network access is the one-time model download.

```bash
python -m pip install https://github.com/luclopes/legenda-palavra/archive/refs/heads/main.zip
legenda-palavra video.mp4 -i en
```

Needs Python 3.10+ and an FFmpeg built with libass (on macOS, `brew install ffmpeg-full`). Messages are in Portuguese.

## Contribuir

Veja o [CONTRIBUTING](CONTRIBUTING.md). A regra número 1: nunca anexe vídeo ou voz de outra pessoa.

## Licença

O código é [MIT](LICENSE). A fonte [Montserrat](https://github.com/JulietaUla/Montserrat) que vem junto tem licença
própria, também livre: a [SIL Open Font License 1.1](src/legenda_palavra/fontes/Montserrat-OFL.txt).
O FFmpeg não vem junto; você instala o seu.

Feito por [Lucas Lopes](https://github.com/luclopes). Se ajudou, dê uma ⭐ para mais gente achar.
