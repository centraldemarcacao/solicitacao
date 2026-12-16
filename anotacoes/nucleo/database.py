"""
database.py
-----------
Camada de persistência do sistema de anotações.

Usa SQLite (módulo `sqlite3` da biblioteca padrão), portanto não exige
servidor externo nem instalação adicional.

O banco é criado automaticamente na primeira execução, em %LOCALAPPDATA%\\AnotacoesHospitalares
(no .exe) ou em "dados" na raiz do repositório (em desenvolvimento).

Recursos:
  - edição de registros e data de retorno (lembrete);
  - exclusão reversível (lixeira, com limpeza automática após alguns dias);
  - backups consistentes (API de backup do SQLite) com rotação e restauração;
  - anonimização (LGPD) ao marcar "Atendida": veja nucleo/lgpd.py e `anonimizar_atendidas`;
  - migração automática de bancos criados por versões anteriores.

Os dados ficam SOMENTE neste computador: não há envio para nuvem nem servidor.
"""

import logging
import os
import shutil
import sqlite3
import unicodedata
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from anotacoes.caminhos import empacotado, pasta_programa
from anotacoes.nucleo import lgpd, seguranca
from anotacoes.nucleo.anexos import ANEXOS_SQL, AnexosMixin
from anotacoes.nucleo.contatos import COLUNAS_NOVAS_PACIENTES, CONTATOS_SQL, ContatosMixin
from anotacoes.nucleo.cpf import somente_digitos, validar_cpf
from anotacoes.nucleo.pausas import interpretar_horario

log = logging.getLogger(__name__)

# ----------------------------------------------------------------------
# Constantes
# ----------------------------------------------------------------------
STATUS_PENDENTE = "Pendente"
STATUS_ATENDIDA = "Atendida"
PRIORIDADE_NORMAL = "Normal"
PRIORIDADE_URGENTE = "Urgente"
PRIORIDADES_VALIDAS = (PRIORIDADE_NORMAL, PRIORIDADE_URGENTE)

# Limites de tamanho (também validados na interface)
MAX_NOME = 120
MAX_CONTATO = 80
MAX_DESCRICAO = 2000

DIAS_LIXEIRA = 30        # dias que um registro excluído fica na lixeira
BACKUPS_MANTER = 14      # quantidade de backups "backup_*.db" guardados
SEGURANCA_MANTER = 5     # cópias "antes_da_restauracao_*.db" guardadas
BACKUPS_LIMITE_MB = 500   # tamanho total máximo dos backups diários (as imagens pesam)
BACKUPS_MINIMO = 3        # a poda por tamanho nunca deixa menos que isto
PREFIXOS_BACKUP = ("backup_", "antes_da_restauracao_")
EXTENSOES_BACKUP = (".db", seguranca.EXTENSAO_CRIPTOGRAFADO)
FORMATO_DATA = "%Y-%m-%d %H:%M:%S"
NOME_ARQUIVO = "anotacoes_hospitalares.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS solicitacoes (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    data_hora     TEXT    NOT NULL,
    nome_paciente TEXT    NOT NULL,
    contato       TEXT,
    descricao     TEXT    NOT NULL,
    status        TEXT    NOT NULL DEFAULT 'Pendente'
                  CHECK (status IN ('Pendente', 'Atendida')),
    editado_em    TEXT,
    excluido_em   TEXT,
    lembrete      TEXT,
    prioridade    TEXT    NOT NULL DEFAULT 'Normal'
);

CREATE INDEX IF NOT EXISTS idx_solicitacoes_nome
    ON solicitacoes (nome_paciente);
CREATE INDEX IF NOT EXISTS idx_solicitacoes_contato
    ON solicitacoes (contato);
"""

# Colunas acrescentadas depois da versão 1 (migradas em bancos antigos)
COLUNAS_NOVAS = {
    "editado_em": "TEXT",
    "excluido_em": "TEXT",
    "lembrete": "TEXT",
    "cpf": "TEXT",                    # só dígitos (11); apagado na anonimização
    "lembrete_hora": "TEXT",          # horário do retorno ('HH:MM'); NULL = sem horário
    "prioridade": "TEXT NOT NULL DEFAULT 'Normal'",
    # LGPD (v3.0): quando os dados identificáveis foram removidos (NULL = ainda não).
    "anonimizado_em": "TEXT",
}

# Restos da sincronização com a nuvem (removida na v3.0): eliminados dos bancos antigos.
_COLUNAS_LEGADO_NUVEM = ("uuid", "atualizado_em", "sujo")
_LIMPEZA_LEGADO_SQL = """
DROP TRIGGER IF EXISTS trg_sync_inserir;
DROP TRIGGER IF EXISTS trg_sync_alterar;
DROP TRIGGER IF EXISTS trg_sync_apagar;
DROP INDEX IF EXISTS idx_solicitacoes_uuid;
DROP TABLE IF EXISTS remocoes;
DROP TABLE IF EXISTS meta;
"""

# Rede de segurança (LGPD): se QUALQUER caminho marcar um registro como "Atendida" (ou inserir
# um já atendido) sem passar pela anonimização do programa, o próprio banco apaga nome, contato
# e descrição. O caminho normal (`anonimizar_atendidas`) já grava `anonimizado_em`, então estes
# gatilhos só agem quando algo escapa dele.
_TEXTO_APAGADO_SQL = lgpd.TEXTO_DESCRICAO_APAGADA.replace("'", "''")
_NOME_ANONIMO_SQL = lgpd.TEXTO_NOME.replace("'", "''")
REMOVER_LGPD_SQL = """
DROP TRIGGER IF EXISTS trg_lgpd_atendida;
DROP TRIGGER IF EXISTS trg_lgpd_atendida_nova;
"""
LGPD_SQL = f"""
DROP TRIGGER IF EXISTS trg_lgpd_atendida;
DROP TRIGGER IF EXISTS trg_lgpd_atendida_nova;
CREATE TRIGGER trg_lgpd_atendida
AFTER UPDATE OF status ON solicitacoes
WHEN NEW.status = 'Atendida' AND NEW.anonimizado_em IS NULL
BEGIN
    UPDATE solicitacoes
       SET nome_paciente = '{_NOME_ANONIMO_SQL}', contato = '', cpf = NULL,
           descricao = '{_TEXTO_APAGADO_SQL}', lembrete = NULL, lembrete_hora = NULL,
           anonimizado_em = strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime')
     WHERE id = NEW.id;
    DELETE FROM anexos WHERE origem = 'solicitacao' AND origem_id = NEW.id;
END;

CREATE TRIGGER trg_lgpd_atendida_nova
AFTER INSERT ON solicitacoes
WHEN NEW.status = 'Atendida' AND NEW.anonimizado_em IS NULL
BEGIN
    UPDATE solicitacoes
       SET nome_paciente = '{_NOME_ANONIMO_SQL}', contato = '', cpf = NULL,
           descricao = '{_TEXTO_APAGADO_SQL}', lembrete = NULL, lembrete_hora = NULL,
           anonimizado_em = strftime('%Y-%m-%d %H:%M:%S', 'now', 'localtime')
     WHERE id = NEW.id;
    DELETE FROM anexos WHERE origem = 'solicitacao' AND origem_id = NEW.id;
END;
"""

# Tipo auxiliar: (id, data_hora, nome, contato, descricao, status, lembrete, prioridade)
Registro = Tuple[int, str, str, str, str, str, Optional[str], str]

_MANTER = object()   # 'não altere o lembrete' (diferente de None = remover)


# ----------------------------------------------------------------------
# Funções auxiliares
# ----------------------------------------------------------------------
def agora() -> str:
    return datetime.now().strftime(FORMATO_DATA)


def normalizar(texto) -> str:
    """Minúsculas e sem acentos: 'JOÃO' -> 'joao' (usado na busca)."""
    decomposto = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in decomposto if not unicodedata.combining(c)).casefold()


def _escapar_like(texto: str) -> str:
    """Faz % e _ digitados pelo usuário valerem como texto comum."""
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def validar_campos(nome: str, contato: str, descricao: str) -> dict:
    """Valida os campos de um registro. Retorna {campo: mensagem} (vazio = ok).

    NENHUM campo é obrigatório (só há limite de tamanho). Os campos esperados já devem vir sem
    espaços nas pontas.
    """
    erros = {}
    if len(nome) > MAX_NOME:
        erros["nome"] = f"Use no máximo {MAX_NOME} caracteres."
    if len(contato) > MAX_CONTATO:
        erros["contato"] = f"Use no máximo {MAX_CONTATO} caracteres."
    if len(descricao) > MAX_DESCRICAO:
        erros["descricao"] = f"Use no máximo {MAX_DESCRICAO} caracteres."
    return erros


def validar_lembrete(valor) -> Optional[str]:
    """Aceita None/'' (sem lembrete) ou uma data ISO 'AAAA-MM-DD'. Retorna a data
    normalizada. Lança ValueError se for inválida."""
    valor = (valor or "").strip() if isinstance(valor, str) or valor is None else valor
    if not valor:
        return None
    try:
        return datetime.strptime(valor, "%Y-%m-%d").strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        raise ValueError("Data de retorno inválida.")


def validar_hora_lembrete(valor) -> Optional[str]:
    """Aceita None/'' (sem horário) ou 'HH:MM' (também 14h40, 1440, 9). Retorna 'HH:MM'.
    ValueError se inválido."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    hora = interpretar_horario(valor)
    if hora is None:
        raise ValueError("Horário de retorno inválido. Use o formato 14:30.")
    return hora.strftime("%H:%M")


def validar_prioridade(valor) -> str:
    """Normaliza a prioridade ('Normal' quando vazia). ValueError se desconhecida."""
    if not valor:
        return PRIORIDADE_NORMAL
    if valor not in PRIORIDADES_VALIDAS:
        raise ValueError(f"Prioridade inválida: {valor}")
    return valor


def _pasta_gravavel(pasta: str) -> bool:
    """True se for possível criar a pasta e gravar arquivos nela."""
    try:
        os.makedirs(pasta, exist_ok=True)
        teste = os.path.join(pasta, ".teste_gravacao")
        with open(teste, "w", encoding="utf-8") as arq:
            arq.write("ok")
        os.remove(teste)
        return True
    except OSError:
        return False


def _migrar_dados(origem: str, destino: str) -> bool:
    """Copia a pasta de dados antiga (ao lado do .exe) para a nova. Só copia; a antiga
    fica intacta. O banco vai por último e por arquivo temporário: se algo falhar, o
    destino não fica com um banco pela metade. True se concluiu."""
    banco_origem = os.path.join(origem, NOME_ARQUIVO)
    try:
        for nome in os.listdir(origem):
            caminho = os.path.join(origem, nome)
            if nome == NOME_ARQUIVO or nome.endswith((".tmp", "-journal", "-wal", "-shm")):
                continue
            alvo = os.path.join(destino, nome)
            if os.path.isdir(caminho):
                shutil.copytree(caminho, alvo, dirs_exist_ok=True)
            elif not os.path.exists(alvo):
                shutil.copy2(caminho, alvo)
        provisorio = os.path.join(destino, NOME_ARQUIVO + ".migrando")
        shutil.copy2(banco_origem, provisorio)
        os.replace(provisorio, os.path.join(destino, NOME_ARQUIVO))
    except OSError:
        return False
    try:
        with open(os.path.join(origem, "LEIA-ME.txt"), "w", encoding="utf-8") as arq:
            arq.write("Os dados deste programa foram copiados para %LOCALAPPDATA%\\AnotacoesHospitalares\n"
                      "e passam a ser usados de lá, mesmo se o .exe mudar de pasta.\n"
                      "Esta pasta é só uma cópia antiga: pode ser guardada como backup.\n")
    except OSError:
        log.warning("Falha ignorada em _migrar_dados()", exc_info=True)
    return True


def caminho_banco() -> str:
    """
    Define onde o arquivo .db fica salvo.

    No .exe: %LOCALAPPDATA%\\AnotacoesHospitalares, uma pasta fixa do usuário. Assim os
    dados não dependem de onde o .exe está (mover, baixar de novo, atualizar). Quem já tem
    dados na pasta "dados" ao lado do .exe tem a pasta COPIADA para lá na primeira abertura.

    Em desenvolvimento: "dados" na raiz do repositório.
    Reservas, se a pasta preferida não aceitar gravação: a outra e, por fim, a pasta do usuário.
    """
    ao_lado = os.path.join(pasta_programa(), "dados")
    local = os.environ.get("LOCALAPPDATA")
    fixa = os.path.join(local, "AnotacoesHospitalares") if local else None
    usuario = os.path.join(os.path.expanduser("~"), "AnotacoesHospitalares")

    if empacotado() and fixa:
        candidatas = [fixa, ao_lado, usuario]
    else:
        candidatas = [ao_lado] + ([fixa] if fixa else []) + [usuario]

    for pasta in candidatas:
        if not _pasta_gravavel(pasta):
            continue
        if (empacotado() and pasta == fixa
                and not os.path.exists(os.path.join(pasta, NOME_ARQUIVO))
                and os.path.exists(os.path.join(ao_lado, NOME_ARQUIVO))
                and not _migrar_dados(ao_lado, pasta)):
            continue          # não deu para copiar: segue usando a pasta antiga
        return os.path.join(pasta, NOME_ARQUIVO)
    raise OSError("Nenhuma pasta com permissão de gravação foi encontrada para o banco de dados.")


# ======================================================================
class Database(ContatosMixin, AnexosMixin):
    """Encapsula todas as operações com o banco SQLite."""

    def __init__(self, caminho: Optional[str] = None,
                 modo_descricao: str = lgpd.MODO_LIMPAR,
                 anonimizar: bool = True) -> None:
        self.caminho = caminho or caminho_banco()
        # Chave geral da anonimização (LGPD). Ligada (padrão): tudo o que está descrito neste
        # módulo. Desligada: marcar como "Atendida" só muda o status, sem apagar nada, e o
        # banco não tem os gatilhos de anonimização. Use `definir_anonimizacao` para trocar.
        self.anonimizar = bool(anonimizar)
        # Como a descrição de um registro atendido é anonimizada ("limpar" = tira só o que
        # identifica; "apagar" = troca o texto todo). Veja nucleo/lgpd.py.
        self.modo_descricao = lgpd.modo_valido(modo_descricao)
        # Criptografia dos backups (veja nucleo/seguranca.py). Com `backup_criptografado`
        # ligado, os backups saem como .dbx e dependem de `backup_segredo` (a senha da
        # sessão, informada ao desbloquear); sem ela, backups automáticos são adiados.
        self.backup_criptografado = False
        self.backup_segredo: Optional[str] = None
        # Modo do diário do SQLite ("wal" quando possível) e resultado da checagem de
        # integridade feita ao abrir (veja verificar_integridade / restaurar_ultimo_backup_valido).
        self.modo_journal = "delete"
        self.problema_integridade: Optional[str] = None
        self.banco_ilegivel = False
        self._checar_ao_abrir()
        if not self.banco_ilegivel:
            self._inicializar()

    # ------------------------------------------------------------------
    # Infraestrutura
    # ------------------------------------------------------------------
    def _conectar(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.caminho, timeout=10)
        conn.execute("PRAGMA foreign_keys = ON;")
        # LGPD: o que é apagado ou trocado é sobrescrito com zeros no arquivo (não fica
        # "fantasma" de nome ou CPF dentro do .db depois da anonimização).
        conn.execute("PRAGMA secure_delete = ON;")
        if self.modo_journal == "wal":
            # NORMAL só é seguro com WAL (a durabilidade do último commit é trocada por
            # velocidade, sem risco de corromper o arquivo).
            conn.execute("PRAGMA synchronous = NORMAL;")
        conn.create_function("norm", 1, normalizar)  # busca sem acentos
        conn.create_function("digitos", 1, lambda t: "".join(c for c in str(t or "") if c.isdigit()))
        return conn

    def _checar_ao_abrir(self) -> None:
        """Roda o `quick_check` do SQLite no banco existente. Não altera nada: só registra
        o resultado em `problema_integridade` (a interface oferece restaurar um backup)."""
        try:
            existe = os.path.getsize(self.caminho) > 0
        except OSError:
            existe = False
        if not existe:
            return
        ok, detalhe = self.verificar_integridade()
        if ok:
            return
        self.problema_integridade = detalhe
        # "Ilegível": o SQLite nem consegue abrir o arquivo (não vale tentar migrar).
        self.banco_ilegivel = detalhe.startswith("ilegível")
        log.error("Verificação de integridade falhou ao abrir %s: %s", self.caminho, detalhe)

    def verificar_integridade(self) -> Tuple[bool, str]:
        """(True, 'ok') se o banco passa no `PRAGMA quick_check`; senão (False, detalhe)."""
        try:
            conn = sqlite3.connect(self.caminho, timeout=10)
        except sqlite3.Error as exc:
            return False, f"ilegível: {exc}"
        try:
            linhas = [str(l[0]) for l in conn.execute("PRAGMA quick_check").fetchall()]
        except sqlite3.DatabaseError as exc:
            return False, f"ilegível: {exc}"
        finally:
            conn.close()
        if linhas == ["ok"]:
            return True, "ok"
        return False, "; ".join(linhas[:5])

    def _ativar_wal(self, conn: sqlite3.Connection) -> None:
        """Liga o modo WAL (escritas mais seguras contra queda de energia e leitura sem
        bloquear a escrita). O modo fica gravado no arquivo. Em pastas que não o aceitam
        (ex.: algumas unidades de rede), o SQLite mantém o modo anterior."""
        try:
            modo = str(conn.execute("PRAGMA journal_mode = WAL;").fetchone()[0]).lower()
        except sqlite3.Error:
            log.warning("Não foi possível ativar o modo WAL.", exc_info=True)
            return
        self.modo_journal = modo
        if modo != "wal":
            log.warning("O modo WAL não está disponível em %s (modo: %s).", self.caminho, modo)
        else:
            conn.execute("PRAGMA synchronous = NORMAL;")

    def _inicializar(self) -> None:
        """Cria a tabela (se não existir) e migra bancos de versões anteriores."""
        conn = self._conectar()
        try:
            self._ativar_wal(conn)
            conn.executescript(SCHEMA_SQL)
            conn.executescript(CONTATOS_SQL)
            conn.executescript(ANEXOS_SQL)
            pacientes = {linha[1] for linha in conn.execute("PRAGMA table_info(contatos_pacientes)")}
            for coluna, definicao in COLUNAS_NOVAS_PACIENTES.items():
                if coluna not in pacientes:
                    conn.execute(f"ALTER TABLE contatos_pacientes ADD COLUMN {coluna} {definicao}")
            existentes = {linha[1] for linha in conn.execute("PRAGMA table_info(solicitacoes)")}
            for coluna, definicao in COLUNAS_NOVAS.items():
                if coluna not in existentes:
                    conn.execute(
                        f"ALTER TABLE solicitacoes ADD COLUMN {coluna} {definicao}")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_solicitacoes_excluido "
                "ON solicitacoes (excluido_em)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_solicitacoes_lembrete "
                "ON solicitacoes (lembrete)"
            )
            self._remover_legado_nuvem(conn)
            anonimizados = 0
            if self.anonimizar:
                conn.executescript(LGPD_SQL)
                conn.commit()
                # Invariante LGPD: nenhum registro "Atendida" guarda dados identificáveis. Vale
                # também para bancos antigos e backups restaurados.
                anonimizados = self._anonimizar_na_conexao(conn)
            else:
                conn.executescript(REMOVER_LGPD_SQL)
            conn.commit()
        finally:
            conn.close()
        if anonimizados:
            log.info("%d registro(s) atendido(s) anonimizado(s) ao abrir o banco.", anonimizados)
            self._compactar()

    @staticmethod
    def _remover_legado_nuvem(conn: sqlite3.Connection) -> None:
        """Tira do banco os restos da sincronização com a nuvem (versões até 2.x)."""
        conn.executescript(_LIMPEZA_LEGADO_SQL)
        existentes = {linha[1] for linha in conn.execute("PRAGMA table_info(solicitacoes)")}
        for coluna in _COLUNAS_LEGADO_NUVEM:
            if coluna in existentes:
                try:
                    conn.execute(f"ALTER TABLE solicitacoes DROP COLUMN {coluna}")
                except sqlite3.Error:
                    # SQLite antigo (< 3.35): a coluna fica, sem uso e sem efeito.
                    log.debug("Não foi possível remover a coluna %s.", coluna, exc_info=True)

    def _executar(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        """Executa um comando de escrita, confirma e FECHA a conexão.

        (O `with conn:` do sqlite3 só confirma a transação; não fecha o
        arquivo. No Windows, conexões abertas podem travar o .db.)
        """
        conn = self._conectar()
        try:
            cur = conn.execute(sql, params)
            conn.commit()
            return cur
        finally:
            conn.close()

    def _consultar(self, sql: str, params: tuple = ()) -> list:
        conn = self._conectar()
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    @staticmethod
    def _marcadores(ids: Iterable[int]):
        lista = [int(i) for i in ids]
        return lista, ",".join("?" for _ in lista)

    # ------------------------------------------------------------------
    # Criar, editar e consultar
    # ------------------------------------------------------------------
    @staticmethod
    def _validar(nome: str, contato: str, descricao: str):
        nome = (nome or "").strip()
        contato = (contato or "").strip()
        descricao = (descricao or "").strip()
        erros = validar_campos(nome, contato, descricao)
        if erros:
            raise ValueError(next(iter(erros.values())))
        return nome, contato, descricao

    def inserir(self, nome_paciente: str, contato: str, descricao: str,
                lembrete: Optional[str] = None,
                prioridade: str = PRIORIDADE_NORMAL,
                lembrete_hora: Optional[str] = None,
                cpf: Optional[str] = None) -> int:
        """Insere uma nova solicitação (status inicial: Pendente).

        A data/hora é gerada automaticamente. Retorna o id criado.
        Lança ValueError se algum campo for inválido.
        """
        nome, contato, descricao = self._validar(nome_paciente, contato, descricao)
        lembrete = validar_lembrete(lembrete)
        hora = validar_hora_lembrete(lembrete_hora) if lembrete else None
        prioridade = validar_prioridade(prioridade)
        cpf = validar_cpf(cpf)
        cur = self._executar(
            """
            INSERT INTO solicitacoes
                (data_hora, nome_paciente, contato, descricao, status, lembrete,
                 prioridade, lembrete_hora, cpf)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (agora(), nome, contato, descricao, STATUS_PENDENTE, lembrete, prioridade, hora, cpf),
        )
        return int(cur.lastrowid)

    def atualizar(self, registro_id: int, nome_paciente: str, contato: str,
                  descricao: str, lembrete=_MANTER, prioridade=_MANTER,
                  lembrete_hora=_MANTER, cpf=_MANTER) -> bool:
        """Edita nome, contato, descrição e (opcionalmente) a data de retorno.

        `lembrete`: omitido = mantém; None = remove; 'AAAA-MM-DD' = define.
        `prioridade`: omitida = mantém; 'Normal' ou 'Urgente' = define.
        Retorna False se o registro não existir, estiver na lixeira ou já estiver "Atendida"
        (anonimizado: não pode receber dados pessoais de novo).
        Lança ValueError se algum campo for inválido."""
        nome, contato, descricao = self._validar(nome_paciente, contato, descricao)
        # Registro atendido já foi anonimizado: não aceita dados novos (voltaria a identificar
        # o paciente). Para reaproveitá-lo, marque-o como pendente antes.
        sql = ("UPDATE solicitacoes SET nome_paciente = ?, contato = ?, "
               "descricao = ?, editado_em = ?, anonimizado_em = NULL")
        params: list = [nome, contato, descricao, agora()]
        if lembrete is not _MANTER:
            data = validar_lembrete(lembrete)
            sql += ", lembrete = ?"
            params.append(data)
            if not data:                      # sem data, o horário não faz sentido
                sql += ", lembrete_hora = NULL"
            elif lembrete_hora is not _MANTER:
                sql += ", lembrete_hora = ?"
                params.append(validar_hora_lembrete(lembrete_hora))
        elif lembrete_hora is not _MANTER:
            sql += ", lembrete_hora = ?"
            params.append(validar_hora_lembrete(lembrete_hora))
        if prioridade is not _MANTER:
            sql += ", prioridade = ?"
            params.append(validar_prioridade(prioridade))
        if cpf is not _MANTER:
            sql += ", cpf = ?"
            params.append(validar_cpf(cpf))
        # Edita pendentes e atendidos que NÃO foram anonimizados (só existem com a chave desligada)
        sql += (" WHERE id = ? AND excluido_em IS NULL "
                "AND (status = ? OR anonimizado_em IS NULL)")
        params.extend([int(registro_id), STATUS_PENDENTE])
        return self._executar(sql, tuple(params)).rowcount > 0

    def definir_prioridade(self, ids: Iterable[int], prioridade: str) -> int:
        """Marca ("Urgente") ou desmarca ("Normal") a urgência de várias solicitações de uma vez.
        Só mexe nas PENDENTES que não estão na lixeira (as atendidas são anonimizadas e ficam
        como estão). Retorna quantas foram alteradas (só conta as que realmente mudaram)."""
        prioridade = validar_prioridade(prioridade)
        ids = [int(i) for i in ids]
        if not ids:
            return 0
        marcadores = ",".join("?" * len(ids))
        return self._executar(
            f"UPDATE solicitacoes SET prioridade = ?, editado_em = ? WHERE excluido_em IS NULL "
            f"AND status = ? AND prioridade != ? AND id IN ({marcadores})",
            (prioridade, agora(), STATUS_PENDENTE, prioridade, *ids)).rowcount

    def listar(
        self,
        filtro: str = "",
        status: Optional[str] = None,
        limite: Optional[int] = None,
        desde: Optional[str] = None,
        so_retornos: bool = False,
        ate: Optional[str] = None,
        so_urgentes: bool = False,
    ) -> List[Registro]:
        """Lista registros (fora da lixeira), do mais recente ao mais antigo.

        `filtro` busca no nome, no contato e na descrição, sem diferenciar
        maiúsculas nem acentos.
        `status` (opcional) restringe a "Pendente" ou "Atendida".
        `limite` (opcional) devolve apenas os N registros mais recentes.
        `desde` (opcional, 'AAAA-MM-DD') mantém só registros criados a partir do dia.
        `ate` (opcional, 'AAAA-MM-DD') mantém só registros criados até o dia (inclusive).
        `so_retornos` mantém só pendentes com retorno para hoje ou atrasado.
        `so_urgentes` mantém só os marcados como urgentes.
        Consulta parametrizada: protegida contra SQL injection.
        """
        filtro = (filtro or "").strip()
        condicoes: list = ["excluido_em IS NULL"]
        params: list = []

        if filtro:
            condicoes.append(
                "(norm(nome_paciente) LIKE ? ESCAPE '\\' "
                "OR norm(contato) LIKE ? ESCAPE '\\' "
                "OR norm(descricao) LIKE ? ESCAPE '\\' "
                "OR (cpf IS NOT NULL AND cpf LIKE ?))"
            )
            termo = f"%{_escapar_like(normalizar(filtro))}%"
            digitos = somente_digitos(filtro)          # busca por CPF, com ou sem pontuação
            params.extend([termo, termo, termo, f"%{digitos}%" if len(digitos) >= 3 else "\0"])
        if desde:
            condicoes.append("substr(data_hora, 1, 10) >= ?")
            params.append(validar_lembrete(desde))
        if ate:
            condicoes.append("substr(data_hora, 1, 10) <= ?")
            params.append(validar_lembrete(ate))
        if so_urgentes:
            condicoes.append("prioridade = ?")
            params.append(PRIORIDADE_URGENTE)
        if so_retornos:
            condicoes.append("status = ? AND lembrete IS NOT NULL AND lembrete <= ?")
            params.extend([STATUS_PENDENTE, datetime.now().strftime("%Y-%m-%d")])
        if status:
            if status not in (STATUS_PENDENTE, STATUS_ATENDIDA):
                raise ValueError(f"Status inválido: {status}")
            condicoes.append("status = ?")
            params.append(status)

        sql = (
            "SELECT id, data_hora, nome_paciente, contato, descricao, status, lembrete, "
            "prioridade "
            "FROM solicitacoes WHERE " + " AND ".join(condicoes) +
            " ORDER BY data_hora DESC, id DESC"
        )
        if limite is not None:
            sql += " LIMIT ?"
            params.append(int(limite))
        return self._consultar(sql, tuple(params))

    def obter(self, registro_id: int) -> Optional[Registro]:
        """Retorna um registro (fora da lixeira) pelo id, ou None."""
        linhas = self._consultar(
            "SELECT id, data_hora, nome_paciente, contato, descricao, status, lembrete, "
            "prioridade "
            "FROM solicitacoes WHERE id = ? AND excluido_em IS NULL",
            (int(registro_id),),
        )
        return linhas[0] if linhas else None

    def obter_detalhado(self, registro_id: int, incluir_excluidos: bool = False) -> Optional[dict]:
        """Como `obter`, mas devolve um dicionário com todas as colunas
        (inclusive `editado_em` e `excluido_em`)."""
        sql = (
            "SELECT id, data_hora, nome_paciente, contato, descricao, status, "
            "editado_em, excluido_em, lembrete, prioridade, anonimizado_em, lembrete_hora, cpf "
            "FROM solicitacoes WHERE id = ?"
        )
        if not incluir_excluidos:
            sql += " AND excluido_em IS NULL"
        linhas = self._consultar(sql, (int(registro_id),))
        if not linhas:
            return None
        chaves = ("id", "data_hora", "nome", "contato", "descricao", "status",
                  "editado_em", "excluido_em", "lembrete", "prioridade", "anonimizado_em",
                  "lembrete_hora", "cpf")
        return dict(zip(chaves, linhas[0]))

    def atualizar_status(self, registro_id: int, novo_status: str) -> None:
        """Altera o status de uma solicitação (Pendente / Atendida).

        Ao marcar como "Atendida", os dados que identificam o paciente são ANONIMIZADOS de
        forma irreversível (veja `anonimizar_atendidas`)."""
        self.atualizar_status_varios([registro_id], novo_status)

    def atualizar_status_varios(self, ids: Iterable[int], novo_status: str) -> int:
        """Altera o status de vários registros de uma vez. Retorna quantos foram alterados.

        "Atendida": a mudança de status e a anonimização acontecem na MESMA transação (não
        existe estado intermediário com o paciente identificado e o registro atendido)."""
        if novo_status not in (STATUS_PENDENTE, STATUS_ATENDIDA):
            raise ValueError(f"Status inválido: {novo_status}")
        lista, marcadores = self._marcadores(ids)
        if not lista:
            return 0
        conn = self._conectar()
        try:
            if novo_status == STATUS_ATENDIDA and not self.anonimizar:
                alterados = conn.execute(
                    "UPDATE solicitacoes SET status = ?, lembrete = NULL, lembrete_hora = NULL WHERE excluido_em IS NULL "
                    f"AND status != ? AND id IN ({marcadores})",
                    (STATUS_ATENDIDA, STATUS_ATENDIDA, *lista)).rowcount
            elif novo_status == STATUS_ATENDIDA:
                # lê ANTES de marcar: o gatilho de segurança apagaria o nome de que a
                # limpeza do texto precisa
                linhas = conn.execute(
                    "SELECT id, nome_paciente, contato, descricao FROM solicitacoes "
                    f"WHERE excluido_em IS NULL AND status != ? AND id IN ({marcadores})",
                    (STATUS_ATENDIDA, *lista)).fetchall()
                carimbo = agora()
                for rid, nome, contato, descricao in linhas:
                    conn.execute(
                        "UPDATE solicitacoes SET status = ?, nome_paciente = ?, contato = '', cpf = NULL, "
                        "descricao = ?, lembrete = NULL, lembrete_hora = NULL, anonimizado_em = ? WHERE id = ?",
                        (STATUS_ATENDIDA, lgpd.TEXTO_NOME,
                         lgpd.descricao_anonimizada(descricao, nome, contato, self.modo_descricao),
                         carimbo, rid))
                    self._apagar_anexos_da_solicitacao(conn, rid)
                alterados = len(linhas)
            else:
                alterados = conn.execute(
                    "UPDATE solicitacoes SET status = ? WHERE excluido_em IS NULL "
                    f"AND status != ? AND id IN ({marcadores})",
                    (STATUS_PENDENTE, STATUS_PENDENTE, *lista)).rowcount
            conn.commit()
        finally:
            conn.close()
        if novo_status == STATUS_ATENDIDA and alterados and self.anonimizar:
            self._compactar()
            self.sanitizar_backups()
        return alterados

    def contar_por_status(self) -> dict:
        """Retorna {'Pendente': n, 'Atendida': m} (sem contar a lixeira)."""
        resultado = {STATUS_PENDENTE: 0, STATUS_ATENDIDA: 0}
        for status, total in self._consultar(
            "SELECT status, COUNT(*) FROM solicitacoes "
            "WHERE excluido_em IS NULL GROUP BY status"
        ):
            resultado[status] = total
        return resultado

    def contar_retornos(self) -> int:
        """Pendentes com retorno marcado para hoje ou já atrasado."""
        hoje = datetime.now().strftime("%Y-%m-%d")
        return int(self._consultar(
            "SELECT COUNT(*) FROM solicitacoes WHERE excluido_em IS NULL "
            "AND status = ? AND lembrete IS NOT NULL AND lembrete <= ?",
            (STATUS_PENDENTE, hoje),
        )[0][0])

    def horas_de_retorno(self) -> dict:
        """{id: 'HH:MM'} das solicitações ativas com horário de retorno (uma consulta só,
        para o Histórico e o Resumo)."""
        return {int(i): h for i, h in self._consultar(
            "SELECT id, lembrete_hora FROM solicitacoes "
            "WHERE excluido_em IS NULL AND lembrete_hora IS NOT NULL")}

    def retornos_com_horario(self, dia: Optional[str] = None) -> list:
        """Pendentes com retorno marcado para `dia` (padrão: hoje) COM horário:
        [(id, 'HH:MM', nome, contato, descricao)], em ordem de horário. Alimenta o alerta."""
        dia = validar_lembrete(dia) if dia else datetime.now().strftime("%Y-%m-%d")
        return self._consultar(
            "SELECT id, lembrete_hora, nome_paciente, contato, descricao FROM solicitacoes "
            "WHERE excluido_em IS NULL AND status = ? AND lembrete = ? "
            "AND lembrete_hora IS NOT NULL ORDER BY lembrete_hora, id",
            (STATUS_PENDENTE, dia),
        )

    def retornos_da_agenda(self, dia: str, com_atrasados: bool = False) -> list:
        """Para a Agenda: pendentes [(id, lembrete, hora, nome, contato, descricao)] com retorno
        no `dia` (e, se pedido, atrasados antes dele), por data e horário (sem horário ao fim)."""
        dia = validar_lembrete(dia)
        return self._consultar(
            "SELECT id, lembrete, lembrete_hora, nome_paciente, contato, descricao FROM solicitacoes "
            "WHERE excluido_em IS NULL AND status = ? AND lembrete IS NOT NULL "
            "AND (lembrete = ? OR (? AND lembrete < ?)) "
            "ORDER BY lembrete, COALESCE(lembrete_hora, '99:99'), id",
            (STATUS_PENDENTE, dia, 1 if com_atrasados else 0, dia))

    def candidatos_duplicidade_solicitacoes(self) -> list:
        """(id, nome, contato, cpf, status) das solicitações vivas com contato ou CPF."""
        return self._consultar(
            "SELECT id, nome_paciente, contato, cpf, status FROM solicitacoes "
            "WHERE excluido_em IS NULL AND (cpf IS NOT NULL OR contato <> '')")

    def contar_urgentes(self) -> int:
        """Pendentes marcados como urgentes."""
        return int(self._consultar(
            "SELECT COUNT(*) FROM solicitacoes WHERE excluido_em IS NULL "
            "AND status = ? AND prioridade = ?",
            (STATUS_PENDENTE, PRIORIDADE_URGENTE),
        )[0][0])

    def contar_hoje(self) -> int:
        """Quantidade de solicitações registradas hoje (sem contar a lixeira)."""
        hoje = datetime.now().strftime("%Y-%m-%d")
        linhas = self._consultar(
            "SELECT COUNT(*) FROM solicitacoes "
            "WHERE excluido_em IS NULL AND substr(data_hora, 1, 10) = ?",
            (hoje,),
        )
        return int(linhas[0][0])

    def indicadores(self, dias: int = 14) -> dict:
        """Números do painel (só contagens, nenhum texto de paciente).

        Retorna: total, pendentes, atendidas, urgentes, retornos, hoje, antigas (pendentes há
        mais de 7 dias) e por_dia (lista de `dias` pares (AAAA-MM-DD, quantidade), do mais
        antigo ao de hoje, com zeros nos dias sem registro).
        """
        dias = max(1, int(dias))
        hoje = datetime.now().date()
        inicio = hoje - timedelta(days=dias - 1)
        limite_antigas = (hoje - timedelta(days=7)).strftime("%Y-%m-%d")
        por_status = self.contar_por_status()
        antigas = int(self._consultar(
            "SELECT COUNT(*) FROM solicitacoes WHERE excluido_em IS NULL "
            "AND status = ? AND substr(data_hora, 1, 10) < ?",
            (STATUS_PENDENTE, limite_antigas))[0][0])
        contagem = dict(self._consultar(
            "SELECT substr(data_hora, 1, 10), COUNT(*) FROM solicitacoes "
            "WHERE excluido_em IS NULL AND substr(data_hora, 1, 10) >= ? "
            "GROUP BY 1", (inicio.strftime("%Y-%m-%d"),)))
        por_dia = []
        for i in range(dias):
            d = (inicio + timedelta(days=i)).strftime("%Y-%m-%d")
            por_dia.append((d, int(contagem.get(d, 0))))
        pend, aten = por_status[STATUS_PENDENTE], por_status[STATUS_ATENDIDA]
        return {
            "total": sum(por_status.values()), "pendentes": pend, "atendidas": aten,
            "urgentes": self.contar_urgentes(),
            "retornos": self.contar_retornos() + self.contar_retornos_contatos(),
            "hoje": self.contar_hoje(), "antigas": antigas, "por_dia": por_dia,
        }

    def total_registros(self) -> int:
        """Total de linhas na tabela, inclusive a lixeira."""
        return int(self._consultar("SELECT COUNT(*) FROM solicitacoes")[0][0])

    # ------------------------------------------------------------------
    # Lixeira (exclusão reversível)
    # ------------------------------------------------------------------
    def excluir(self, registro_id: int) -> bool:
        """Move um registro para a lixeira. True se ele foi movido."""
        return self.excluir_varios([registro_id]) > 0

    def excluir_varios(self, ids: Iterable[int]) -> int:
        """Move vários registros para a lixeira. Retorna quantos foram movidos."""
        lista, marcadores = self._marcadores(ids)
        if not lista:
            return 0
        cur = self._executar(
            "UPDATE solicitacoes SET excluido_em = ? "
            f"WHERE excluido_em IS NULL AND id IN ({marcadores})",
            (agora(), *lista),
        )
        return cur.rowcount

    def listar_lixeira(self) -> list:
        """Registros na lixeira (mais recentemente excluídos primeiro):
        (id, data_hora, nome, contato, descricao, status, excluido_em)."""
        return self._consultar(
            "SELECT id, data_hora, nome_paciente, contato, descricao, status, excluido_em "
            "FROM solicitacoes WHERE excluido_em IS NOT NULL "
            "ORDER BY excluido_em DESC, id DESC"
        )

    def contar_lixeira(self) -> int:
        return int(self._consultar(
            "SELECT COUNT(*) FROM solicitacoes WHERE excluido_em IS NOT NULL"
        )[0][0])

    def restaurar(self, ids: Iterable[int]) -> int:
        """Tira registros da lixeira. Retorna quantos foram restaurados."""
        lista, marcadores = self._marcadores(ids)
        if not lista:
            return 0
        cur = self._executar(
            "UPDATE solicitacoes SET excluido_em = NULL "
            f"WHERE excluido_em IS NOT NULL AND id IN ({marcadores})",
            tuple(lista),
        )
        return cur.rowcount

    def apagar_definitivamente(self, ids: Iterable[int]) -> int:
        """Apaga de vez registros que JÁ estão na lixeira (nunca os demais)."""
        lista, marcadores = self._marcadores(ids)
        if not lista:
            return 0
        cur = self._executar(
            "DELETE FROM solicitacoes "
            f"WHERE excluido_em IS NOT NULL AND id IN ({marcadores})",
            tuple(lista),
        )
        return cur.rowcount

    def esvaziar_lixeira(self) -> int:
        cur = self._executar("DELETE FROM solicitacoes WHERE excluido_em IS NOT NULL")
        return cur.rowcount

    def limpar_lixeira_antiga(self, dias: int = DIAS_LIXEIRA) -> int:
        """Apaga da lixeira o que foi excluído há mais de `dias` dias."""
        limite = (datetime.now() - timedelta(days=dias)).strftime(FORMATO_DATA)
        cur = self._executar(
            "DELETE FROM solicitacoes WHERE excluido_em IS NOT NULL AND excluido_em < ?",
            (limite,),
        )
        return cur.rowcount

    # ------------------------------------------------------------------
    # LGPD: anonimização dos registros atendidos
    # ------------------------------------------------------------------
    def _anonimizar_na_conexao(self, conn: sqlite3.Connection,
                               alvos: Optional[set] = None) -> int:
        """Anonimiza, na conexão dada, todo registro "Atendida" que ainda guarda dados do
        paciente (inclusive os da lixeira). Não confirma a transação. Retorna quantos.

        `alvos` (só para backups): conjunto de (id, data_hora) de registros que JÁ foram
        anonimizados no banco em uso. Na cópia antiga eles podem ainda estar "Pendente",
        mas seus dados também precisam sair dela."""
        linhas = conn.execute(
            "SELECT id, data_hora, nome_paciente, contato, descricao, status FROM solicitacoes "
            "WHERE anonimizado_em IS NULL").fetchall()
        carimbo = agora()
        total = 0
        for rid, data_hora, nome, contato, descricao, status in linhas:
            if status != STATUS_ATENDIDA and (rid, data_hora) not in (alvos or ()):
                continue
            conn.execute(
                "UPDATE solicitacoes SET status = ?, nome_paciente = ?, contato = '', cpf = NULL, "
                "descricao = ?, lembrete = NULL, lembrete_hora = NULL, anonimizado_em = ? WHERE id = ?",
                (STATUS_ATENDIDA, lgpd.TEXTO_NOME,
                 lgpd.descricao_anonimizada(descricao, nome, contato, self.modo_descricao),
                 carimbo, rid))
            self._apagar_anexos_da_solicitacao(conn, rid)
            total += 1
        return total

    @staticmethod
    def _apagar_anexos_da_solicitacao(conn: sqlite3.Connection, registro_id: int) -> None:
        """As imagens podem mostrar dados do paciente: saem junto com a anonimização.
        (Backups antigos podem não ter a tabela de anexos.)"""
        try:
            conn.execute("DELETE FROM anexos WHERE origem = 'solicitacao' AND origem_id = ?",
                         (registro_id,))
        except sqlite3.OperationalError:
            pass

    def anonimizar_atendidas(self) -> int:
        """Garante que nenhum registro atendido guarde dados do paciente (também apaga os
        restos no arquivo e nos backups). Retorna quantos registros foram anonimizados.
        Com a anonimização desligada não faz nada (retorna 0)."""
        if not self.anonimizar:
            return 0
        conn = self._conectar()
        try:
            total = self._anonimizar_na_conexao(conn)
            conn.commit()
        finally:
            conn.close()
        if total:
            self._compactar()
        self.sanitizar_backups()
        return total

    def definir_anonimizacao(self, ativa: bool) -> int:
        """Liga ou desliga a anonimização em todo o programa (gatilhos do banco incluídos).

        Ligar: anonimiza AGORA todo registro "Atendida" que ainda guarda dados (e limpa os
        backups); retorna quantos. Desligar: tira os gatilhos; os registros já anonimizados
        continuam anonimizados (não há como recuperá-los) e os próximos atendidos mantêm os dados."""
        ativa = bool(ativa)
        conn = self._conectar()
        try:
            conn.executescript(LGPD_SQL if ativa else REMOVER_LGPD_SQL)
            conn.commit()
        finally:
            conn.close()
        if ativa == self.anonimizar:
            return 0
        self.anonimizar = ativa
        log.warning("Anonimização (LGPD) %s.", "LIGADA" if ativa else "DESLIGADA")
        return self.anonimizar_atendidas() if ativa else 0

    def contar_atendidos_identificaveis(self) -> int:
        """Quantos registros atendidos ainda guardam dados do paciente."""
        return int(self._consultar(
            "SELECT COUNT(*) FROM solicitacoes "
            "WHERE status = 'Atendida' AND anonimizado_em IS NULL")[0][0])

    def contar_anonimizados(self) -> int:
        """Quantos registros já tiveram os dados do paciente removidos."""
        return int(self._consultar(
            "SELECT COUNT(*) FROM solicitacoes WHERE anonimizado_em IS NOT NULL")[0][0])

    def _compactar(self) -> None:
        """Reescreve o arquivo do banco para que não sobre, em páginas livres ou no arquivo
        -wal, nenhum resto dos dados anonimizados. Falhas só são registradas: a anonimização
        em si (UPDATE) já foi confirmada."""
        try:
            conn = self._conectar()
            try:
                if self.modo_journal == "wal":
                    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                conn.execute("VACUUM")
                if self.modo_journal == "wal":
                    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                conn.close()
        except sqlite3.Error:
            log.warning("Não foi possível compactar o banco após a anonimização.", exc_info=True)

    def _alvos_de_anonimizacao(self) -> set:
        """(id, data_hora) dos registros que já foram anonimizados neste banco."""
        return {(r[0], r[1]) for r in self._consultar(
            "SELECT id, data_hora FROM solicitacoes WHERE anonimizado_em IS NOT NULL")}

    def _sanitizar_arquivo(self, caminho: str, alvos: Optional[set] = None) -> int:
        """Anonimiza os registros atendidos de um arquivo de backup (.db, sem criptografia).
        Devolve quantos registros foram alterados (0 se o arquivo já estava limpo)."""
        conn = sqlite3.connect(caminho, timeout=10)
        try:
            conn.execute("PRAGMA secure_delete = ON;")
            colunas = {l[1] for l in conn.execute("PRAGMA table_info(solicitacoes)")}
            if not {"status", "nome_paciente", "contato", "descricao"} <= colunas:
                return 0
            for coluna, definicao in COLUNAS_NOVAS.items():     # backups de versões antigas
                if coluna not in colunas:
                    conn.execute(f"ALTER TABLE solicitacoes ADD COLUMN {coluna} {definicao}")
            alterados = self._anonimizar_na_conexao(conn, alvos)
            conn.commit()
            if alterados:
                conn.execute("VACUUM")
            return alterados
        finally:
            conn.close()

    def _sanitizar_cifrado(self, caminho: str, alvos: Optional[set] = None) -> int:
        temporario = os.path.join(self.pasta_backups(), f"sanear_{uuid.uuid4().hex}.tmp")
        try:
            seguranca.descriptografar_arquivo(caminho, temporario, self.backup_segredo)
            alterados = self._sanitizar_arquivo(temporario, alvos)
            if alterados:
                seguranca.criptografar_arquivo(temporario, caminho, self.backup_segredo)
            return alterados
        finally:
            self._remover_se_existe(temporario)

    def sanitizar_backups(self) -> int:
        """Remove os dados dos pacientes atendidos também dos BACKUPS desta pasta: sem isso,
        as cópias antigas continuariam guardando nome e contato. Backups criptografados só
        podem ser tratados com o PIN informado (depois de desbloquear). Retorna quantos
        arquivos foram alterados. Cópias fora desta pasta (pen drive, e-mail) não são tocadas."""
        if not self.anonimizar:
            return 0
        try:
            nomes = sorted(os.listdir(self.pasta_backups()))
        except OSError:
            return 0
        alterados = 0
        alvos = self._alvos_de_anonimizacao()
        for nome in nomes:
            if not nome.startswith(PREFIXOS_BACKUP) or not nome.endswith(EXTENSOES_BACKUP):
                continue
            caminho = os.path.join(self.pasta_backups(), nome)
            try:
                if nome.endswith(seguranca.EXTENSAO_CRIPTOGRAFADO):
                    if self.backup_segredo and seguranca.criptografia_disponivel():
                        alterados += bool(self._sanitizar_cifrado(caminho, alvos))
                else:
                    alterados += bool(self._sanitizar_arquivo(caminho, alvos))
            except (OSError, ValueError, sqlite3.Error):
                log.warning("Não foi possível anonimizar o backup %s.", nome, exc_info=True)
        return alterados

    # ------------------------------------------------------------------
    # Backups
    # ------------------------------------------------------------------
    def pasta_backups(self) -> str:
        """Pasta dos backups (fica dentro da pasta dos dados). É criada se preciso."""
        pasta = os.path.join(os.path.dirname(self.caminho), "backups")
        os.makedirs(pasta, exist_ok=True)
        return pasta

    def _extensao_backup(self) -> str:
        return seguranca.EXTENSAO_CRIPTOGRAFADO if self.backup_criptografado else ".db"

    def backup_bloqueado(self) -> bool:
        """True se os backups devem ser criptografados mas a senha ainda não foi informada."""
        return self.backup_criptografado and not self.backup_segredo

    def _copiar_para(self, destino: str) -> None:
        """Copia o banco de forma consistente (API de backup do SQLite) e
        troca o arquivo de destino só no fim, para nunca deixar meia-cópia.
        Destino .dbx: o arquivo é gravado criptografado (a cópia limpa é temporária)."""
        cifrar = destino.endswith(seguranca.EXTENSAO_CRIPTOGRAFADO)
        provisorio = destino + (".plain.tmp" if cifrar else ".tmp")
        if os.path.exists(provisorio):
            os.remove(provisorio)
        origem = self._conectar()
        copia = sqlite3.connect(provisorio)
        try:
            origem.backup(copia)
            # O backup é um arquivo único e autônomo (sem -wal/-shm ao lado).
            copia.execute("PRAGMA journal_mode = DELETE;").fetchone()
        except BaseException:
            copia.close()
            origem.close()
            self._remover_se_existe(provisorio)
            raise
        copia.close()
        origem.close()
        if not cifrar:
            os.replace(provisorio, destino)
            return
        try:
            seguranca.criptografar_arquivo(provisorio, destino, self.backup_segredo)
        finally:
            self._remover_se_existe(provisorio)

    @staticmethod
    def _remover_se_existe(caminho: str) -> None:
        try:
            os.remove(caminho)
        except OSError:
            log.debug("Falha ignorada em _remover_se_existe()", exc_info=True)

    def fazer_backup(self, nome: Optional[str] = None) -> str:
        """Cria um backup agora e aplica a rotação. Retorna o caminho do arquivo."""
        if self.backup_bloqueado():
            raise RuntimeError("Os backups são criptografados: desbloqueie o programa "
                               "(informe o PIN) para criar backups.")
        nome = nome or f"backup_{datetime.now():%Y-%m-%d_%H%M%S}{self._extensao_backup()}"
        destino = os.path.join(self.pasta_backups(), nome)
        self._copiar_para(destino)
        self._aplicar_rotacao()
        return destino

    def backup_automatico(self, sobrescrever: bool = False) -> Optional[str]:
        """Backup diário (um arquivo por dia: backup_AAAA-MM-DD.db, ou .dbx se criptografado).

        Sem `sobrescrever`, só cria se ainda não houver o de hoje (uso ao abrir).
        Com `sobrescrever`, atualiza o de hoje (uso ao fechar) — mas nunca troca
        uma cópia que tem dados por uma cópia de banco vazio.
        Com a criptografia ligada e o programa ainda bloqueado, nada é feito (None).
        Retorna o caminho criado, ou None se nada foi feito.
        """
        if self.backup_bloqueado():
            return None
        base = f"backup_{datetime.now():%Y-%m-%d}"
        pasta = self.pasta_backups()
        existentes = [os.path.join(pasta, base + e)
                      for e in (".db", seguranca.EXTENSAO_CRIPTOGRAFADO)
                      if os.path.exists(os.path.join(pasta, base + e))]
        if existentes and (not sobrescrever or self.total_registros() == 0):
            return None
        criado = self.fazer_backup(base + self._extensao_backup())
        for antigo in existentes:           # nunca deixa a cópia do dia nos dois formatos
            if os.path.abspath(antigo) != os.path.abspath(criado):
                self._remover_se_existe(antigo)
        return criado

    def criptografar_backups_existentes(self) -> int:
        """Converte os backups .db (texto aberto) para .dbx criptografados e apaga os
        originais. Retorna quantos foram convertidos. Exige `backup_segredo`."""
        if not self.backup_segredo:
            raise RuntimeError("Informe o PIN antes de criptografar os backups.")
        pasta = self.pasta_backups()
        convertidos = 0
        for nome in sorted(os.listdir(pasta)):
            if not nome.endswith(".db") or not nome.startswith(PREFIXOS_BACKUP):
                continue
            origem = os.path.join(pasta, nome)
            destino = origem[:-3] + seguranca.EXTENSAO_CRIPTOGRAFADO
            seguranca.criptografar_arquivo(origem, destino, self.backup_segredo)
            os.remove(origem)       # só depois de gravar o criptografado sem erro
            convertidos += 1
        return convertidos

    def _aplicar_rotacao(self) -> None:
        """Mantém só os backups mais recentes de cada tipo."""
        pasta = self.pasta_backups()
        for prefixo, manter in (("backup_", BACKUPS_MANTER),
                                ("antes_da_restauracao_", SEGURANCA_MANTER)):
            arquivos = []
            for nome in os.listdir(pasta):
                if nome.startswith(prefixo) and nome.endswith(EXTENSOES_BACKUP):
                    caminho = os.path.join(pasta, nome)
                    try:
                        arquivos.append((os.path.getmtime(caminho), nome, caminho))
                    except OSError:
                        continue
            arquivos.sort(reverse=True)
            for _mtime, _nome, caminho in arquivos[manter:]:
                try:
                    os.remove(caminho)
                except OSError:
                    log.debug("Falha ignorada em _aplicar_rotacao()", exc_info=True)
        self._aplicar_limite_de_tamanho()

    limite_backups_bytes = BACKUPS_LIMITE_MB * 1024 * 1024

    def tamanho_backups(self) -> int:
        """Bytes ocupados por todos os backups da pasta."""
        total = 0
        for nome in os.listdir(self.pasta_backups()):
            if nome.startswith(PREFIXOS_BACKUP) and nome.endswith(EXTENSOES_BACKUP):
                try:
                    total += os.path.getsize(os.path.join(self.pasta_backups(), nome))
                except OSError:
                    continue
        return total

    def _aplicar_limite_de_tamanho(self) -> int:
        """Com imagens anexadas, 14 cópias podem ocupar muito disco: apaga os backups diários
        mais antigos até caber no limite, mas sempre mantém os `BACKUPS_MINIMO` mais recentes.
        Retorna quantos apagou."""
        pasta = self.pasta_backups()
        diarios = []
        for nome in os.listdir(pasta):
            if nome.startswith("backup_") and nome.endswith(EXTENSOES_BACKUP):
                caminho = os.path.join(pasta, nome)
                try:
                    diarios.append((os.path.getmtime(caminho), nome, caminho,
                                    os.path.getsize(caminho)))
                except OSError:
                    continue
        diarios.sort(reverse=True)                        # mais recentes primeiro
        total = self.tamanho_backups()
        apagados = 0
        while len(diarios) > BACKUPS_MINIMO and total > self.limite_backups_bytes:
            _m, _n, caminho, tamanho = diarios.pop()      # o mais antigo
            try:
                os.remove(caminho)
            except OSError:
                log.debug("Falha ignorada em _aplicar_limite_de_tamanho()", exc_info=True)
                break
            total -= tamanho
            apagados += 1
        if apagados:
            log.info("Backups antigos apagados para respeitar o limite de %d MB: %d.",
                     self.limite_backups_bytes // (1024 * 1024), apagados)
        return apagados

    @staticmethod
    def _abrir_somente_leitura(caminho: str) -> sqlite3.Connection:
        return sqlite3.connect(Path(caminho).resolve().as_uri() + "?mode=ro", uri=True)

    def _contar_em(self, caminho: str) -> Optional[int]:
        """Quantos registros (fora da lixeira) existem em um arquivo de backup."""
        try:
            conn = self._abrir_somente_leitura(caminho)
        except sqlite3.Error:
            return None
        try:
            try:
                return int(conn.execute(
                    "SELECT COUNT(*) FROM solicitacoes WHERE excluido_em IS NULL"
                ).fetchone()[0])
            except sqlite3.Error:  # backup de versão antiga (sem a coluna)
                return int(conn.execute("SELECT COUNT(*) FROM solicitacoes").fetchone()[0])
        except sqlite3.Error:
            return None
        finally:
            conn.close()

    def listar_backups(self) -> list:
        """Backups existentes, do mais recente ao mais antigo. Cada item:
        {'caminho', 'nome', 'data', 'tamanho', 'registros', 'criptografado'}."""
        pasta = self.pasta_backups()
        itens = []
        for nome in os.listdir(pasta):
            if not nome.endswith(EXTENSOES_BACKUP) or not nome.startswith(PREFIXOS_BACKUP):
                continue
            caminho = os.path.join(pasta, nome)
            try:
                info = os.stat(caminho)
            except OSError:
                continue
            cifrado = nome.endswith(seguranca.EXTENSAO_CRIPTOGRAFADO)
            itens.append({
                "caminho": caminho,
                "nome": nome,
                "data": datetime.fromtimestamp(info.st_mtime),
                "tamanho": info.st_size,
                "criptografado": cifrado,
                # backup criptografado: só dá para contar depois de abrir com a senha
                "registros": None if cifrado else self._contar_em(caminho),
            })
        itens.sort(key=lambda i: (i["data"], i["nome"]), reverse=True)
        return itens

    def _validar_backup(self, caminho: str) -> None:
        """Garante que o arquivo é um banco íntegro com a tabela esperada."""
        if not os.path.isfile(caminho):
            raise ValueError("O arquivo de backup não foi encontrado.")
        try:
            conn = self._abrir_somente_leitura(caminho)
        except sqlite3.Error:
            raise ValueError("O arquivo selecionado não é um backup válido.")
        try:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("O backup está danificado e não pode ser restaurado.")
            colunas = {l[1] for l in conn.execute("PRAGMA table_info(solicitacoes)")}
            if not {"data_hora", "nome_paciente", "descricao", "status"} <= colunas:
                raise ValueError("O arquivo selecionado não é um backup válido.")
        except sqlite3.Error:
            raise ValueError("O arquivo selecionado não é um backup válido.")
        finally:
            conn.close()

    def restaurar_backup(self, caminho: str, segredo: Optional[str] = None) -> str:
        """Substitui os dados atuais pelo conteúdo de um backup.

        Antes, guarda uma cópia de segurança do estado atual (retornada).
        Backup criptografado (.dbx): usa `segredo` ou, se omitido, a senha da sessão;
        senha errada levanta seguranca.SenhaIncorreta (nada é alterado).
        Lança ValueError se o arquivo não for um backup válido (nada é alterado).
        """
        caminho = os.path.abspath(caminho)
        if not seguranca.arquivo_criptografado(caminho):
            return self._restaurar_de(caminho)
        senha = segredo or self.backup_segredo
        if not senha:
            raise seguranca.SenhaIncorreta("Informe a senha deste backup.")
        if not seguranca.criptografia_disponivel():
            raise ValueError("Este computador não consegue abrir backups criptografados "
                             "(componente de criptografia ausente).")
        temporario = os.path.join(self.pasta_backups(),
                                  f"restauracao_{uuid.uuid4().hex}.tmp")
        try:
            seguranca.descriptografar_arquivo(caminho, temporario, senha)
            return self._restaurar_de(temporario)
        finally:
            self._remover_se_existe(temporario)      # nunca deixa a cópia limpa para trás

    def _restaurar_de(self, caminho: str) -> str:
        self._validar_backup(caminho)
        seguranca_copia = self.fazer_backup(
            f"antes_da_restauracao_{datetime.now():%Y-%m-%d_%H%M%S}{self._extensao_backup()}"
        )
        self._copiar_conteudo_de(caminho)
        return seguranca_copia

    def _copiar_conteudo_de(self, caminho: str) -> None:
        """Substitui o conteúdo do banco atual pelo do arquivo `caminho` (já validado)."""
        origem = self._abrir_somente_leitura(caminho)
        destino = self._conectar()
        try:
            origem.backup(destino)
        finally:
            origem.close()
            destino.close()
        self._inicializar()  # backups antigos podem não ter as colunas novas
        self.sanitizar_backups()

    def restaurar_ultimo_backup_valido(self, segredo: Optional[str] = None) -> str:
        """Usado quando a checagem de integridade falha: guarda o arquivo danificado ao lado
        (`<banco>.corrompido-AAAA-MM-DD_HHMMSS`) e restaura o backup mais recente que abre e
        está íntegro. Backups criptografados entram se a senha (`segredo` ou a da sessão)
        servir. Retorna o nome do backup usado. Lança ValueError se nenhum serve."""
        senha = segredo or self.backup_segredo
        for item in self.listar_backups():
            if item["nome"].startswith("antes_da_restauracao_"):
                continue            # cópias de segurança de um estado que pode já estar ruim
            temporario = None
            caminho = item["caminho"]
            try:
                if item["criptografado"]:
                    if not senha or not seguranca.criptografia_disponivel():
                        continue
                    temporario = os.path.join(self.pasta_backups(),
                                              f"restauracao_{uuid.uuid4().hex}.tmp")
                    seguranca.descriptografar_arquivo(caminho, temporario, senha)
                    caminho = temporario
                self._validar_backup(caminho)
                self._guardar_banco_danificado()
                self._copiar_conteudo_de(caminho)
            except (ValueError, OSError, sqlite3.Error):
                log.warning("Backup %s não serve para a restauração automática.",
                            item["nome"], exc_info=True)
                continue
            finally:
                if temporario:
                    self._remover_se_existe(temporario)
            self.problema_integridade = None
            self.banco_ilegivel = False
            log.warning("Banco restaurado automaticamente a partir de %s.", item["nome"])
            return item["nome"]
        raise ValueError("Nenhum backup íntegro foi encontrado para restaurar.")

    def _guardar_banco_danificado(self) -> None:
        """Move o banco (e os arquivos -wal/-shm) para o lado, para a restauração começar
        de um arquivo novo sem perder o original para análise."""
        carimbo = f"{datetime.now():%Y-%m-%d_%H%M%S}"
        for sufixo in ("", "-wal", "-shm", "-journal"):
            origem = self.caminho + sufixo
            if os.path.exists(origem):
                os.replace(origem, f"{self.caminho}.corrompido-{carimbo}{sufixo}")
