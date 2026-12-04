"""
updater.py
----------
Atualização automática (somente biblioteca padrão), por DUAS origens:

  * PASTA DE REDE (recomendada em hospital): a TI copia `Anotacoes.exe`, `SHA256.txt` e
    `versao.json` para uma pasta compartilhada; nenhum certificado nem internet é preciso.
  * GitHub Releases (HTTPS): exige conexão e, em redes que inspecionam o tráfego, o
    certificado da instituição (veja nucleo/certificados.py).

Fluxo: consulta a última versão -> baixa/copia o novo .exe -> confere o SHA-256 -> troca o
arquivo quando o programa fecha -> reabre já atualizado.
Os dados (pasta "dados") nunca são tocados.
"""

import logging
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlparse

from anotacoes.nucleo.certificados import MENSAGEM_CERTIFICADO, contexto_ssl, erro_de_certificado

log = logging.getLogger(__name__)

NOME_EXE = "Anotacoes.exe"
NOME_EXE_ANTIGO = "AnotacoesHospitalares.exe"   # nome até a v2.11.x; segue publicado, igual
NOME_HASH = "SHA256.txt"
NOME_VERSAO = "versao.json"           # só na pasta de rede: {"versao": "3.0.0", "notas": "..."}
HOSTS_PERMITIDOS = ("github.com", "githubusercontent.com")
LIMITE_TAMANHO = 300 * 1024 * 1024   # recusa arquivos absurdamente grandes


class ErroAtualizacao(Exception):
    """Falha previsível (rede, arquivo inválido...) com mensagem para o usuário."""


@dataclass
class InfoAtualizacao:
    versao: str
    notas: str
    url_exe: str
    url_hash: str
    tamanho: int
    origem: str = "github"      # "github" (URLs https) ou "pasta" (caminhos de arquivo)


def versao_para_tupla(texto: str) -> tuple:
    """'v2.10.1' -> (2, 10, 1). Texto sem números -> ()."""
    return tuple(int(n) for n in re.findall(r"\d+", texto or ""))


def e_mais_nova(remota: str, local: str) -> bool:
    r, l = versao_para_tupla(remota), versao_para_tupla(local)
    return bool(r) and r > l


def _url_segura(url: str) -> bool:
    partes = urlparse(url or "")
    host = (partes.hostname or "").lower()
    return partes.scheme == "https" and any(
        host == h or host.endswith("." + h) for h in HOSTS_PERMITIDOS
    )


def _abrir(url: str, timeout: float):
    if not _url_segura(url):
        raise ErroAtualizacao("Endereço de atualização não confiável.")
    req = urllib.request.Request(url, headers={
        "User-Agent": "AnotacoesHospitalares-Updater",
        "Accept": "application/vnd.github+json, application/octet-stream",
    })
    try:
        resp = urllib.request.urlopen(req, timeout=timeout, context=contexto_ssl())
    except Exception as exc:
        if erro_de_certificado(exc):
            raise ErroAtualizacao(MENSAGEM_CERTIFICADO) from exc
        raise ErroAtualizacao(f"Sem acesso ao servidor de atualizações ({exc}).") from exc
    if not _url_segura(resp.geturl()):
        resp.close()
        raise ErroAtualizacao("Redirecionamento para endereço não confiável.")
    return resp


def buscar_ultima(repositorio: str, timeout: float = 8) -> "InfoAtualizacao | None":
    """Dados da última versão publicada, ou None se não houver release utilizável."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repositorio or ""):
        raise ErroAtualizacao("Repositório de atualizações não configurado.")
    with _abrir(f"https://api.github.com/repos/{repositorio}/releases/latest", timeout) as r:
        try:
            dados = json.loads(r.read(2_000_000).decode("utf-8"))
        except ValueError as exc:
            raise ErroAtualizacao("Resposta inválida do servidor.") from exc
    return interpretar_release(dados)


def buscar_atualizacao(pasta: str = "", repositorio: str = "", usar_github: bool = True,
                       timeout: float = 8) -> "InfoAtualizacao | None":
    """Procura a versão mais nova nas origens configuradas: primeiro a PASTA DE REDE (sem
    internet nem certificado), depois o GitHub. Devolve a primeira versão encontrada, None se
    as origens responderam mas não há versão publicada, e levanta ErroAtualizacao (com o
    motivo de cada origem) só se NENHUMA pôde ser consultada."""
    erros = []
    consultou = False
    if pasta:
        try:
            info = buscar_na_pasta(pasta)
            consultou = True
            if info:
                return info
        except ErroAtualizacao as exc:
            erros.append(str(exc))
    if usar_github and repositorio:
        try:
            info = buscar_ultima(repositorio, timeout)
            consultou = True
            if info:
                return info
        except ErroAtualizacao as exc:
            erros.append(str(exc))
    if consultou:
        return None
    raise ErroAtualizacao(" / ".join(erros) or "Nenhuma origem de atualização configurada.")


def interpretar_release(dados: dict) -> "InfoAtualizacao | None":
    assets = {a.get("name"): a for a in dados.get("assets", []) if isinstance(a, dict)}
    exe = assets.get(NOME_EXE) or assets.get(NOME_EXE_ANTIGO)
    hash_ = assets.get(NOME_HASH)
    tag = dados.get("tag_name") or ""
    if not (exe and hash_ and versao_para_tupla(tag)):
        return None  # sem .exe ou sem assinatura: não é seguro atualizar
    return InfoAtualizacao(
        versao=tag.lstrip("vV"),
        notas=(dados.get("body") or "").strip(),
        url_exe=exe.get("browser_download_url", ""),
        url_hash=hash_.get("browser_download_url", ""),
        tamanho=int(exe.get("size") or 0),
    )


def buscar_na_pasta(pasta: str) -> "InfoAtualizacao | None":
    """Versão publicada numa pasta de rede/local, ou None se a pasta não tiver uma versão
    completa (versao.json + Anotacoes.exe + SHA256.txt). ErroAtualizacao se a pasta estiver
    inacessível ou o versao.json for inválido."""
    if not pasta or not os.path.isdir(pasta):
        raise ErroAtualizacao(f"A pasta de atualização não está acessível: {pasta or '(vazia)'}")
    arq_versao = os.path.join(pasta, NOME_VERSAO)
    if not os.path.isfile(arq_versao):
        return None
    try:
        with open(arq_versao, "r", encoding="utf-8-sig") as f:
            dados = json.load(f)
        versao = str(dados["versao"]).strip()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ErroAtualizacao(f"{NOME_VERSAO} inválido na pasta de atualização.") from exc
    exe = next((os.path.join(pasta, n) for n in (NOME_EXE, NOME_EXE_ANTIGO)
                if os.path.isfile(os.path.join(pasta, n))), None)
    arq_hash = os.path.join(pasta, NOME_HASH)
    if not (exe and os.path.isfile(arq_hash) and versao_para_tupla(versao)):
        return None
    return InfoAtualizacao(versao=versao.lstrip("vV"), notas=str(dados.get("notas") or "").strip(),
                           url_exe=exe, url_hash=arq_hash, tamanho=os.path.getsize(exe),
                           origem="pasta")


def _hash_esperado(info: InfoAtualizacao, timeout: float) -> str:
    if info.origem == "pasta":
        try:
            with open(info.url_hash, "rb") as f:
                texto = f.read(4096).decode("utf-8", "ignore")
        except OSError as exc:
            raise ErroAtualizacao(f"Não foi possível ler o {NOME_HASH}: {exc}") from exc
    else:
        with _abrir(info.url_hash, timeout) as r:
            texto = r.read(4096).decode("utf-8", "ignore")
    achado = re.search(r"\b[0-9a-fA-F]{64}\b", texto)
    if not achado:
        raise ErroAtualizacao("Assinatura SHA-256 ausente na publicação.")
    return achado.group(0).lower()


def baixar(info: InfoAtualizacao, pasta: str, progresso=None, cancelar=None,
           timeout: float = 20) -> str:
    """Baixa e confere o novo .exe. Retorna o caminho do arquivo verificado."""
    if info.tamanho > LIMITE_TAMANHO:
        raise ErroAtualizacao("Arquivo de atualização grande demais.")
    esperado = _hash_esperado(info, timeout)
    destino = os.path.join(pasta, "AnotacoesHospitalares.novo.exe")
    parcial = destino + ".part"
    sha = hashlib.sha256()
    baixados = 0
    try:
        if info.origem == "pasta":
            try:
                fonte = open(info.url_exe, "rb")
            except OSError as exc:
                raise ErroAtualizacao(f"Não foi possível ler o arquivo da pasta de rede: {exc}") from exc
        else:
            fonte = _abrir(info.url_exe, timeout)
        with fonte as r, open(parcial, "wb") as f:
            total = int(getattr(r, "headers", {}).get("Content-Length") or info.tamanho or 0)
            while True:
                if cancelar is not None and cancelar.is_set():
                    raise ErroAtualizacao("Atualização cancelada.")
                bloco = r.read(256 * 1024)
                if not bloco:
                    break
                baixados += len(bloco)
                if baixados > LIMITE_TAMANHO:
                    raise ErroAtualizacao("Arquivo de atualização grande demais.")
                sha.update(bloco)
                f.write(bloco)
                if progresso and total:
                    progresso(min(1.0, baixados / total))
        if sha.hexdigest() != esperado:
            raise ErroAtualizacao("O arquivo baixado não confere com a assinatura (SHA-256).")
        with open(parcial, "rb") as f:
            if f.read(2) != b"MZ":
                raise ErroAtualizacao("O arquivo baixado não é um executável do Windows.")
        os.replace(parcial, destino)
        return destino
    except BaseException:
        try:
            os.remove(parcial)
        except OSError:
            log.debug("Falha ignorada em baixar()", exc_info=True)
        raise


def preparar_de_arquivo(caminho: str, pasta: str) -> str:
    """Atualização MANUAL, sem rede nem certificado: confere um Anotacoes.exe baixado (pelo
    navegador, por pen drive...) e o deixa pronto para a troca. O SHA256.txt da mesma Release
    precisa estar na MESMA pasta do .exe. Retorna o caminho do arquivo verificado."""
    if not os.path.isfile(caminho):
        raise ErroAtualizacao("Arquivo não encontrado.")
    tamanho = os.path.getsize(caminho)
    if tamanho > LIMITE_TAMANHO:
        raise ErroAtualizacao("Arquivo grande demais para ser o programa.")
    arq_hash = os.path.join(os.path.dirname(caminho), NOME_HASH)
    if not os.path.isfile(arq_hash):
        raise ErroAtualizacao(
            f"Baixe também o {NOME_HASH} da mesma Release e deixe na mesma pasta do .exe: "
            "ele garante que o arquivo não foi alterado.")
    try:
        with open(arq_hash, "rb") as f:
            texto = f.read(4096).decode("utf-8", "ignore")
    except OSError as exc:
        raise ErroAtualizacao(f"Não foi possível ler o {NOME_HASH}: {exc}") from exc
    achado = re.search(r"\b[0-9a-fA-F]{64}\b", texto)
    if not achado:
        raise ErroAtualizacao(f"{NOME_HASH} inválido (sem a assinatura SHA-256).")
    destino = os.path.join(pasta, "AnotacoesHospitalares.novo.exe")
    parcial = destino + ".part"
    sha = hashlib.sha256()
    try:
        with open(caminho, "rb") as origem, open(parcial, "wb") as f:
            primeiro = origem.read(2)
            if primeiro != b"MZ":
                raise ErroAtualizacao("O arquivo escolhido não é um executável do Windows.")
            sha.update(primeiro)
            f.write(primeiro)
            while True:
                bloco = origem.read(256 * 1024)
                if not bloco:
                    break
                sha.update(bloco)
                f.write(bloco)
        if sha.hexdigest() != achado.group(0).lower():
            raise ErroAtualizacao("O arquivo não confere com o SHA256.txt (pode estar corrompido "
                                  "ou ser de outra versão). Baixe os dois de novo.")
        os.replace(parcial, destino)
        return destino
    except OSError as exc:
        raise ErroAtualizacao(f"Não foi possível preparar a atualização: {exc}") from exc
    finally:
        try:
            os.remove(parcial)
        except OSError:
            pass


def pode_atualizar_sozinho() -> bool:
    """Só no .exe (PyInstaller), no Windows, em pasta com permissão de gravação."""
    return (sys.platform == "win32" and getattr(sys, "frozen", False)
            and os.access(os.path.dirname(sys.executable), os.W_OK))


def _bat(caminho: str) -> str:
    """Caminho seguro dentro de um .bat ('%' precisa ser dobrado)."""
    return caminho.replace("%", "%%")


def gerar_script_troca(novo: str, atual: str, pasta_script: str, pid: "int | None" = None) -> str:
    """Cria o .bat que espera o programa fechar, troca o .exe e o reabre.

    - Espera o processo `pid` terminar (no máximo ~60 s) e só então troca.
    - Tenta renomear o .exe atual por até ~60 s; nunca fica em laço infinito.
    - Confere o resultado olhando os arquivos (não depende de ERRORLEVEL).
    - Se a troca falhar, devolve a versão anterior e reabre o programa.
    - Registra o que aconteceu em `atualizacao.log` (ao lado do .exe).
    Roda sem janela (veja `executar_troca`).
    """
    n, a = _bat(novo), _bat(atual)
    anterior = a + ".anterior"
    log = _bat(os.path.join(pasta_script, "atualizacao.log"))
    linhas = [
        "@echo off",
        "chcp 65001 >nul",
        f'echo [%date% %time%] Atualizacao iniciada > "{log}"',
    ]
    if pid:
        linhas += [
            "set /a espera=0",
            ":esperar",
            "set /a espera+=1",
            f'tasklist /FI "PID eq {int(pid)}" /NH 2>nul | find " {int(pid)} " >nul',
            "if errorlevel 1 goto fechou",
            "if %espera% GEQ 60 goto fechou",
            "ping -n 2 127.0.0.1 >nul",
            "goto esperar",
            ":fechou",
            "ping -n 3 127.0.0.1 >nul",
        ]
    linhas += [
        "set /a t=0",
        ":trocar",
        "set /a t+=1",
        f'if exist "{anterior}" del /f /q "{anterior}" >nul 2>&1',
        f'move /y "{a}" "{anterior}" >nul 2>&1',
        f'if not exist "{a}" goto colocar',
        f'echo [%date% %time%] Tentativa %t%: nao foi possivel renomear o programa atual >> "{log}"',
        "if %t% GEQ 30 goto fim",
        "ping -n 3 127.0.0.1 >nul",
        "goto trocar",
        ":colocar",
        f'move /y "{n}" "{a}" >nul 2>&1',
        f'if exist "{a}" goto pronto',
        f'echo [%date% %time%] Falha ao colocar a nova versao; restaurando a anterior >> "{log}"',
        f'move /y "{anterior}" "{a}" >nul 2>&1',
        "goto fim",
        ":pronto",
        f'echo [%date% %time%] Atualizado com sucesso >> "{log}"',
        ":fim",
        f'start "" "{a}"',
        '(goto) 2>nul & del "%~f0"',
        "",
    ]
    caminho = os.path.join(pasta_script, "atualizar.bat")
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        f.write("\r\n".join(linhas))
    return caminho


CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200


def _opcoes_sem_janela() -> dict:
    """Opções do Popen para rodar o .bat OCULTO. Não usar DETACHED_PROCESS: sem
    console, cada comando do .bat (ex.: ping) abriria uma janela própria."""
    opcoes = {"creationflags": CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP}
    if hasattr(subprocess, "STARTUPINFO"):                 # só no Windows
        info = subprocess.STARTUPINFO()
        info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        info.wShowWindow = 0                               # SW_HIDE
        opcoes["startupinfo"] = info
    return opcoes


def _ambiente_limpo() -> dict:
    """Ambiente para abrir o novo .exe: sem as variáveis do PyInstaller, para que ele
    extraia a própria pasta temporária (e não reutilize a deste processo, que será
    apagada quando este programa fechar)."""
    ambiente = {k: v for k, v in os.environ.items()
                if not k.startswith("_PYI") and k != "_MEIPASS2"}
    ambiente["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return ambiente


def aplicar_atualizacao(novo: str, atual: str) -> None:
    """Troca o .exe SEM script: o Windows não deixa apagar nem sobrescrever um programa
    em uso, mas deixa RENOMEÁ-LO. Então: atual -> atual.anterior, novo -> atual.

    Se algo falhar, devolve tudo como estava e levanta ErroAtualizacao."""
    anterior = atual + ".anterior"
    try:
        if os.path.exists(anterior):
            os.remove(anterior)
        os.replace(atual, anterior)
    except OSError as exc:
        raise ErroAtualizacao(f"Não foi possível substituir o programa em uso ({exc}).") from exc
    try:
        os.replace(novo, atual)
    except OSError as exc:
        try:
            os.replace(anterior, atual)           # volta a versão que funcionava
        except OSError:
            log.warning("Falha ignorada em aplicar_atualizacao()", exc_info=True)
        raise ErroAtualizacao(f"Não foi possível colocar a nova versão ({exc}).") from exc


def reabrir(atual: str) -> None:
    """Abre o programa (já atualizado) e deixa este processo seguir para o fim.
    Sem console: o programa é de janela, e nada aqui abre telas de comando."""
    subprocess.Popen([atual], env=_ambiente_limpo(), close_fds=True,
                     cwd=os.path.dirname(atual), creationflags=CREATE_NEW_PROCESS_GROUP)


def executar_troca(novo: str) -> str:
    """Atualiza o programa em uso. Depois, o programa deve fechar.

    1) Caminho normal ("direta"): renomeia o .exe em uso, coloca o novo e o reabre.
       Sem script e sem janelas.
    2) Reserva ("script"): se o Windows (ou um antivírus) não deixar renomear o
       programa em uso, um .bat OCULTO espera o programa fechar (tempo limitado) e faz a troca.
    Retorna "direta", "script" ou "manual" (atualizado, mas o programa novo não abriu
    sozinho: a pessoa precisa fechar e abrir de novo)."""
    atual = sys.executable
    try:
        aplicar_atualizacao(novo, atual)
    except ErroAtualizacao:
        script = gerar_script_troca(novo, atual, os.path.dirname(atual), pid=os.getpid())
        subprocess.Popen(["cmd", "/c", script], env=_ambiente_limpo(), close_fds=True,
                         **_opcoes_sem_janela())
        return "script"
    try:
        reabrir(atual)
    except OSError:
        return "manual"
    return "direta"


def limpar_restos() -> None:
    """Ao abrir: apaga o .exe da versão anterior (se já não estiver em uso) e downloads
    incompletos. Falhas são ignoradas."""
    if not getattr(sys, "frozen", False):
        return
    atual = sys.executable
    for caminho in (atual + ".anterior", os.path.join(os.path.dirname(atual),
                                                       "AnotacoesHospitalares.novo.exe.part")):
        try:
            os.remove(caminho)
        except OSError:
            log.debug("Falha ignorada em limpar_restos()", exc_info=True)


def ficou_pendente() -> bool:
    """True se há um .exe novo baixado que não foi colocado no lugar (troca falhou)."""
    if not getattr(sys, "frozen", False):
        return False
    return os.path.isfile(os.path.join(os.path.dirname(sys.executable),
                                       "AnotacoesHospitalares.novo.exe"))
