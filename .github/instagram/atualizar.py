"""Traz os posts novos do feed dos perfis da aba Social Media para social/posts.json.

Regras: só imagens (vídeos e Reels ficam de fora); em post com várias imagens entra a
primeira; collab fica só no perfil principal; no máximo 6 posts por perfil.
Roda sozinho pelo GitHub Actions (.github/workflows/instagram.yml).
"""
import json
import re
import subprocess
import sys
from pathlib import Path

PERFIS = ['copamartinsofc_', 'bluefootgg_', 'faith_efootball', 'birkensmensfc', 'ufem_oficial']
# Posts que não devem aparecer no site: o código é o que vem depois de /p/ no link
BLOQUEADOS = {
    'DfIHaEMT5rd',  # Faith: resultados da rodada 19
    'DhOtGYHqOfb', 'DhEpJ78KZFQ',  # UFEM: tabelas das quartas de final
    'DhWzuswhQx5',  # UFEM: Feliz Natal da HP Vendas
}
MAXIMO = 6

PASTA = Path(__file__).resolve().parents[2] / 'social'
ARQUIVO = PASTA / 'posts.json'


def baixar(url):
    return subprocess.run(
        ['curl', '-sS', '-f', '--proto', '=https', '-m', '40', '--retry', '2', '--max-filesize', '8000000', url],
        capture_output=True, check=True,
    ).stdout


def feed(usuario):
    """Os 6 posts mais recentes que o Instagram mostra na versão pública do perfil."""
    pagina = baixar(f'https://www.instagram.com/{usuario}/embed/').decode('utf-8', 'replace')
    achado = re.search(r'"contextJSON":"((?:[^"\\]|\\.)*)"', pagina)
    if not achado:
        raise ValueError('o Instagram não mostrou os posts')
    dados = json.loads(json.loads(f'"{achado.group(1)}"'))
    dados = dados.get('context', dados)
    midias = dados.get('graphql_media')
    if not midias:
        raise ValueError('lista de posts vazia')
    return [m.get('shortcode_media', m) for m in midias]


def serve(post, usuario):
    codigo = post.get('shortcode') or ''
    colaboradores = [c.get('username') for c in post.get('coauthor_producers') or []]
    return (
        re.fullmatch(r'[\w-]{5,40}', codigo) is not None
        and codigo not in BLOQUEADOS
        and not post.get('is_video')
        and post.get('__typename') != 'GraphVideo'
        and usuario not in colaboradores
    )


def main():
    posts = json.loads(ARQUIVO.read_text('utf-8'))
    falhas = []
    for usuario in PERFIS:
        atuais = posts.get(usuario, [])
        conhecidos = {p['codigo'] for p in atuais}
        try:
            recentes = sorted(feed(usuario), key=lambda p: p.get('taken_at_timestamp') or 0, reverse=True)
            novos = []
            # Para no primeiro post que já está no site: os mais antigos já foram avaliados
            for post in recentes:
                if post.get('shortcode') in conhecidos:
                    break
                if not serve(post, usuario):
                    continue
                imagem = baixar(post['display_url'])
                if not imagem.startswith(b'\xff\xd8'):
                    raise ValueError('a imagem não veio em JPG')
                nome = f"{usuario}-{post['shortcode']}.jpg"
                (PASTA / nome).write_bytes(imagem)
                medidas = post['dimensions']
                novos.append({'codigo': post['shortcode'], 'imagem': nome, 'largura': int(medidas['width']), 'altura': int(medidas['height'])})
        except (subprocess.CalledProcessError, ValueError, KeyError, TypeError) as erro:
            print(f'{usuario}: não atualizado ({erro})')
            falhas.append(usuario)
            continue
        posts[usuario] = (novos + atuais)[:MAXIMO]
        print(f'{usuario}: {len(novos)} post(s) novo(s)')

    ARQUIVO.write_text(json.dumps(posts, ensure_ascii=False, indent=1), 'utf-8')
    usadas = {p['imagem'] for lista in posts.values() for p in lista}
    for arquivo in PASTA.iterdir():
        if arquivo.suffix in ('.jpg', '.webp') and arquivo.name not in usadas:
            arquivo.unlink()
    # Falha visível só quando nenhum perfil respondeu; o site continua com os posts que já tinha
    return 1 if len(falhas) == len(PERFIS) else 0


if __name__ == '__main__':
    sys.exit(main())
