"""Força da senha.

Em vez de regras de composição ("uma maiúscula, um número..."), que geram senhas
como Senha@123, estima quantas tentativas levaria para adivinhar a senha
(zxcvbn): pega sequências, repetições, teclas vizinhas, datas, senhas comuns e
o próprio nome ou e-mail da pessoa.
"""

from zxcvbn import zxcvbn

# 0 a 4. A partir de 3, a senha resiste bem mesmo a quem tem o hash do banco.
MIN_SCORE = 3

# O dicionário do zxcvbn é em inglês: palavras óbvias por aqui e do próprio app
_LOCAL_WORDS = [
    "senha", "senhas", "minhasenha", "trocar", "mudar", "acesso", "entrar", "admin", "teste",
    "quem", "limpa", "hoje", "limpeza", "faxina", "apartamento", "apto", "republica", "residencia",
    "ufba", "brasil", "bahia", "salvador", "amor", "deus", "jesus", "familia", "futebol",
    "flamengo", "corinthians", "palmeiras", "vitoria", "santos", "gremio", "vasco",
]

_HINTS = {
    "sequence": "sequências como 1234 ou abcd",
    "repeat": "repetições como aaaa ou 1212",
    "spatial": "teclas vizinhas como qwerty",
    "date": "datas e anos",
    "dictionary": "palavras comuns, senhas conhecidas ou o seu nome e e-mail",
}


def password_problem(password: str, name: str = "", email: str = "") -> str | None:
    """Explica por que a senha é fraca, ou None se ela for boa o bastante."""
    personal = [name, *name.split(), email, email.split("@")[0]]
    # zxcvbn fica lento com textos longos; os primeiros 72 caracteres bastam (é o que o bcrypt usa)
    result = zxcvbn(password[:72], user_inputs=[w for w in personal if w] + _LOCAL_WORDS)
    if result["score"] >= MIN_SCORE:
        return None
    patterns = []
    for match in result["sequence"]:
        hint = _HINTS.get(match["pattern"])
        if hint and hint not in patterns:
            patterns.append(hint)
    msg = "Essa senha é fácil de adivinhar"
    if patterns:
        msg += f": evite {', '.join(patterns)}"
    return msg + ". Uma frase curta com três ou quatro palavras costuma ser forte e fácil de lembrar."
