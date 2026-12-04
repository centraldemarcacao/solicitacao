"""
Monta o pacote para a equipe e/ou publica uma versão na pasta de rede.

Uso (depois de gerar dist\\Anotacoes.exe com scripts\\build.bat):

  python scripts/preparar_pacote.py                      # cria dist/Pacote_Equipe/
  python scripts/preparar_pacote.py --publicar \\\\servidor\\solicitacoes\\atualizacao
                                                         # copia a versão para a pasta de rede

O pacote contém: Anotacoes.exe, SHA256.txt, versao.json, configuracao.exemplo.json,
LEIA-ME.txt e a pasta certificados/. Na publicação o versao.json é copiado POR ÚLTIMO, para
que os computadores nunca vejam uma versão pela metade.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(RAIZ, "dist")
NOME_EXE = "Anotacoes.exe"

EXEMPLO_CONFIG = {
    "_ajuda": "Copie este arquivo para configuracao.json (ao lado do Anotacoes.exe) e ajuste. "
              "Chaves que começam com _ são ignoradas. Veja docs/GUIA_EQUIPE.md.",
    "pasta_atualizacao": "\\\\servidor\\solicitacoes\\atualizacao",
    "pasta_certificados": "\\\\servidor\\solicitacoes\\certificados",
    "anonimizacao": True,
    "atualizacao_github": False,
}

LEIA_ME = """SOLICITAÇÕES - PACOTE DA EQUIPE (versão {versao})

PARA O USUÁRIO
  1. Copie Anotacoes.exe para uma pasta sua (Documentos ou Área de Trabalho) e abra.
  2. Os dados ficam SOMENTE neste computador, em %LOCALAPPDATA%\\AnotacoesHospitalares.
  3. Ao marcar uma solicitação como "Atendida", nome, contato e dados pessoais da descrição
     são anonimizados de forma irreversível (LGPD).

PARA A TI
  * configuracao.exemplo.json: renomeie para configuracao.json e ajuste a pasta de rede.
  * certificados\\: coloque aqui o certificado da rede (.pem/.crt/.cer), se houver inspeção HTTPS.
  * implantar_equipe.ps1: instalação silenciosa por GPO (veja docs\IMPLANTACAO_GPO.md).
  * Teste a conexão sem abrir a tela:  Anotacoes.exe --verificar-conexao
  * Guia completo: docs\\GUIA_EQUIPE.md e docs\\CONEXAO_SEGURA.md no projeto.

Conferência de integridade: o SHA-256 de Anotacoes.exe está em SHA256.txt.
"""


def sha256(caminho: str) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def versao_do_programa() -> str:
    with open(os.path.join(RAIZ, "anotacoes", "theme.py"), encoding="utf-8") as f:
        m = re.search(r'^VERSAO\s*=\s*"([^"]+)"', f.read(), re.M)
    if not m:
        raise SystemExit("Não achei VERSAO em anotacoes/theme.py")
    return m.group(1)


def escrever(caminho: str, texto: str):
    with open(caminho, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(texto)


def montar(exe: str, saida: str, versao: str) -> str:
    """Cria a pasta do pacote e devolve o seu caminho."""
    if not os.path.isfile(exe):
        raise SystemExit(f"{exe} não existe. Gere o .exe antes (scripts\\build.bat).")
    if os.path.isdir(saida):
        shutil.rmtree(saida)
    os.makedirs(os.path.join(saida, "certificados"))
    shutil.copy2(exe, os.path.join(saida, NOME_EXE))
    escrever(os.path.join(saida, "SHA256.txt"), f"{sha256(exe)}  {NOME_EXE}\n")
    escrever(os.path.join(saida, "versao.json"), json.dumps({"versao": versao}) + "\n")
    escrever(os.path.join(saida, "configuracao.exemplo.json"),
             json.dumps(EXEMPLO_CONFIG, indent=2, ensure_ascii=False) + "\n")
    gpo = os.path.join(RAIZ, "scripts", "implantar_equipe.ps1")
    if os.path.isfile(gpo):
        shutil.copy2(gpo, os.path.join(saida, "implantar_equipe.ps1"))
    escrever(os.path.join(saida, "LEIA-ME.txt"), LEIA_ME.format(versao=versao))
    escrever(os.path.join(saida, "certificados", "LEIA-ME.txt"),
             "Coloque aqui os certificados da rede (.pem, .crt ou .cer).\n"
             "O programa os lê a cada conexão; não precisa reiniciar nada.\n")
    return saida


def publicar(pacote: str, destino: str):
    """Copia a versão para a pasta de rede; versao.json por último."""
    if not os.path.isdir(destino):
        raise SystemExit(f"Pasta de destino inacessível: {destino}")
    for nome in (NOME_EXE, "SHA256.txt", "versao.json"):
        tmp = os.path.join(destino, nome + ".tmp")
        shutil.copy2(os.path.join(pacote, nome), tmp)
        os.replace(tmp, os.path.join(destino, nome))
    print(f"Versão publicada em {destino}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    p.add_argument("--exe", default=os.path.join(DIST, NOME_EXE))
    p.add_argument("--saida", default=os.path.join(DIST, "Pacote_Equipe"))
    p.add_argument("--publicar", metavar="PASTA", help="pasta de rede de atualização")
    args = p.parse_args(argv)
    versao = versao_do_programa()
    pacote = montar(args.exe, args.saida, versao)
    print(f"Pacote {versao} criado em {pacote}")
    if args.publicar:
        publicar(pacote, args.publicar)
    return 0


if __name__ == "__main__":
    sys.exit(main())
