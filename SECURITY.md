# Segurança

Achou uma falha, por exemplo um jeito de o programa mandar dados para fora ou gravar onde não devia?
Não abra issue pública: use **Security → Report a vulnerability** no GitHub.

O programa só abre conexão para baixar o modelo do Hugging Face, e só quando ele ainda não está no
computador. Com `--sem-internet`, nem isso.
