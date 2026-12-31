# Como contribuir

Obrigado! Defeito, ideia, estilo novo e correção de texto são bem-vindos.

## A regra número 1: nada de gente real

**Nunca** anexe vídeo com rosto, voz ou dado de outra pessoa numa issue, num exemplo ou num teste. Os testes
criam os próprios vídeos com o FFmpeg; para fala, use a voz do sistema ou a sua.

## Mudar o código

```bash
git clone https://github.com/luclopes/legenda-palavra && cd legenda-palavra
python -m venv .venv
.venv\Scripts\activate          # no Mac e no Linux: source .venv/bin/activate
python -m pip install -e .
python -m unittest discover -s tests
```

Os testes não baixam modelo: quem ouve o vídeo é um dublê. Os de vídeo usam o FFmpeg de verdade e medem, nos
pixels, se a legenda ficou dentro da margem. Sem FFmpeg eles são pulados: confira se o resultado não diz `skipped`.

| Arquivo | O que faz |
|---|---|
| `cli.py` | lê o comando e junta as partes |
| `transcritor.py` | a única parte que conhece o faster-whisper; devolve palavras com tempo |
| `fonte.py` | mede a largura do texto com a própria fonte |
| `blocos.py` | arruma os tempos e junta palavras em blocos que cabem |
| `legenda.py` | escreve o `.ass` e o `.srt`; os estilos moram aqui |
| `video.py` | mede o vídeo e grava a legenda com o FFmpeg |

**Estilo novo:** entra em `ESTILOS` e em `_pintar`, no `legenda.py`. As palavras que já estão na tela não podem
pular de lugar enquanto a pessoa lê. Vem com teste e com um quadro no pull request.

## O que não entra

- Mandar o vídeo para um serviço na internet, mesmo como opção.
- Fonte sem licença livre. Fonte nova no repositório vem com o arquivo da licença.
- Substituir o vídeo original.
