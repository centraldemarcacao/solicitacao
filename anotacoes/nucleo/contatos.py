"""
contatos.py
-----------
Caderno de CONTATOS ATIVOS: pacientes que a equipe está acompanhando por ligação ou WhatsApp.

Cada paciente tem Nome, CPF, Telefone e uma Observação geral; e um histórico de contatos
(ligação ou WhatsApp, com data/hora e observação). Os dados ficam só neste computador, em tabelas
próprias do mesmo banco, e NÃO passam pela anonimização das solicitações (decisão da instituição).
Os backups já incluem estas tabelas, pois copiam o arquivo do banco inteiro.
"""

from datetime import datetime
from typing import Optional


def _escapar_like(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def normalizar(texto: str) -> str:
    import unicodedata
    dec = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in dec if not unicodedata.combining(c)).casefold()

TIPO_LIGACAO = "Ligação"
TIPO_WHATSAPP = "WhatsApp"
TIPOS_CONTATO = (TIPO_LIGACAO, TIPO_WHATSAPP)

MAX_NOME_CONTATO = 120
MAX_CPF = 14
MAX_TELEFONE = 30
MAX_OBSERVACAO = 2000
MAX_CONVENIO = 60
TIPO_PRIMEIRA_VEZ = "1ª vez"
TIPO_TRATAMENTO = "Tratamento"
TIPO_CONSULTA = "Consulta"
TIPOS_CONSULTA = (TIPO_PRIMEIRA_VEZ, TIPO_TRATAMENTO, TIPO_CONSULTA)
# colunas acrescentadas depois da primeira versão (bancos antigos recebem por ALTER TABLE)
COLUNAS_NOVAS_PACIENTES = {
    "convenio": "TEXT NOT NULL DEFAULT ''",
    "tipo_consulta": "TEXT NOT NULL DEFAULT ''",
}
FORMATO_QUANDO = "%Y-%m-%d %H:%M:%S"

CONTATOS_SQL = """
CREATE TABLE IF NOT EXISTS contatos_pacientes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em   TEXT NOT NULL,
    nome        TEXT NOT NULL DEFAULT '',
    cpf         TEXT NOT NULL DEFAULT '',
    telefone    TEXT NOT NULL DEFAULT '',
    observacao  TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS contatos_historico (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    paciente_id INTEGER NOT NULL REFERENCES contatos_pacientes(id) ON DELETE CASCADE,
    quando      TEXT NOT NULL,
    tipo        TEXT NOT NULL CHECK (tipo IN ('Ligação', 'WhatsApp')),
    observacao  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_contatos_hist_paciente
    ON contatos_historico (paciente_id, quando);
"""


def validar_contato(nome: str, cpf: str, telefone: str, observacao: str,
                    convenio: str = "", tipo_consulta: str = "") -> tuple:
    """Limpa e valida os campos de um paciente. Nada é obrigatório, mas ao menos um campo
    (nome, CPF ou telefone) precisa existir. Convênio é texto livre; o tipo de consulta é vazio ou
    um de TIPOS_CONSULTA. Levanta ValueError com a mensagem para o usuário.
    Devolve (nome, cpf, telefone, observacao, convenio, tipo_consulta)."""
    from anotacoes.nucleo.util import formatar_contato, formatar_cpf   # (util importa o banco)
    nome = (nome or "").strip()
    cpf = formatar_cpf((cpf or "").strip())
    telefone = formatar_contato((telefone or "").strip())
    observacao = (observacao or "").strip()
    convenio = " ".join((convenio or "").split())
    tipo_consulta = (tipo_consulta or "").strip()
    if not (nome or cpf or telefone):
        raise ValueError("Informe ao menos o nome, o CPF ou o telefone.")
    if len(nome) > MAX_NOME_CONTATO:
        raise ValueError(f"O nome aceita até {MAX_NOME_CONTATO} caracteres.")
    if len(cpf) > MAX_CPF:
        raise ValueError(f"O CPF aceita até {MAX_CPF} caracteres.")
    if len(telefone) > MAX_TELEFONE:
        raise ValueError(f"O telefone aceita até {MAX_TELEFONE} caracteres.")
    if len(observacao) > MAX_OBSERVACAO:
        raise ValueError(f"A observação aceita até {MAX_OBSERVACAO} caracteres.")
    if len(convenio) > MAX_CONVENIO:
        raise ValueError(f"O convênio aceita até {MAX_CONVENIO} caracteres.")
    if tipo_consulta and tipo_consulta not in TIPOS_CONSULTA:
        raise ValueError("Tipo de consulta inválido: escolha 1ª vez, Tratamento ou Consulta.")
    return nome, cpf, telefone, observacao, convenio, tipo_consulta


def validar_interacao(tipo: str, observacao: str, quando: Optional[str]) -> tuple:
    if tipo not in TIPOS_CONTATO:
        raise ValueError("O tipo do contato deve ser Ligação ou WhatsApp.")
    observacao = (observacao or "").strip()
    if len(observacao) > MAX_OBSERVACAO:
        raise ValueError(f"A observação aceita até {MAX_OBSERVACAO} caracteres.")
    quando = (quando or "").strip() or datetime.now().strftime(FORMATO_QUANDO)
    try:
        datetime.strptime(quando, FORMATO_QUANDO)
    except ValueError:
        raise ValueError("Data e hora inválidas.") from None
    return tipo, observacao, quando


class ContatosMixin:
    """Métodos de banco do caderno de contatos (misturado em `Database`).
    Requer: self._executar, self._consultar, self._conectar."""

    # --- Pacientes ----------------------------------------------------
    def criar_contato(self, nome: str, cpf: str, telefone: str, observacao: str = "",
                      convenio: str = "", tipo_consulta: str = "") -> int:
        nome, cpf, telefone, observacao, convenio, tipo_consulta = validar_contato(
            nome, cpf, telefone, observacao, convenio, tipo_consulta)
        cur = self._executar(
            "INSERT INTO contatos_pacientes (criado_em, nome, cpf, telefone, observacao, "
            "convenio, tipo_consulta) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (datetime.now().strftime(FORMATO_QUANDO), nome, cpf, telefone, observacao,
             convenio, tipo_consulta))
        return cur.lastrowid

    def atualizar_contato(self, contato_id: int, nome: str, cpf: str, telefone: str,
                          observacao: str = "", convenio: str = "", tipo_consulta: str = "") -> bool:
        nome, cpf, telefone, observacao, convenio, tipo_consulta = validar_contato(
            nome, cpf, telefone, observacao, convenio, tipo_consulta)
        cur = self._executar(
            "UPDATE contatos_pacientes SET nome = ?, cpf = ?, telefone = ?, observacao = ?, "
            "convenio = ?, tipo_consulta = ? WHERE id = ?",
            (nome, cpf, telefone, observacao, convenio, tipo_consulta, int(contato_id)))
        return cur.rowcount > 0

    def excluir_contato(self, contato_id: int) -> bool:
        """Apaga o paciente e todo o histórico dele (definitivo; o arquivo é sobrescrito)."""
        conn = self._conectar()
        try:
            conn.execute("DELETE FROM contatos_historico WHERE paciente_id = ?", (int(contato_id),))
            cur = conn.execute("DELETE FROM contatos_pacientes WHERE id = ?", (int(contato_id),))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    def obter_contato(self, contato_id: int):
        """(id, criado_em, nome, cpf, telefone, observacao, convenio, tipo_consulta) ou None."""
        linhas = self._consultar(
            "SELECT id, criado_em, nome, cpf, telefone, observacao, convenio, tipo_consulta "
            "FROM contatos_pacientes WHERE id = ?", (int(contato_id),))
        return linhas[0] if linhas else None

    def listar_contatos(self, busca: str = "") -> list:
        """(id, nome, cpf, telefone, observacao, ultimo_contato, total_contatos, convenio,
        tipo_consulta). Mais recentes primeiro (último contato, senão a criação). A busca ignora
        acentos e procura no nome, no convênio, no CPF e no telefone (também só pelos dígitos)."""
        sql = (
            "SELECT p.id, p.nome, p.cpf, p.telefone, p.observacao, "
            "       MAX(h.quando) AS ultimo, COUNT(h.id) AS total, p.convenio, p.tipo_consulta "
            "FROM contatos_pacientes p LEFT JOIN contatos_historico h ON h.paciente_id = p.id ")
        params: list = []
        busca = (busca or "").strip()
        if busca:
            digitos = "".join(c for c in busca if c.isdigit())
            termos = ["norm(p.nome) LIKE ? ESCAPE '\\'", "norm(p.convenio) LIKE ? ESCAPE '\\'"]
            params.extend(["%" + _escapar_like(normalizar(busca)) + "%"] * 2)
            if digitos:
                termos.append("digitos(p.cpf) LIKE ? ESCAPE '\\'")
                termos.append("digitos(p.telefone) LIKE ? ESCAPE '\\'")
                params.extend(["%" + digitos + "%"] * 2)
            sql += "WHERE " + " OR ".join(termos) + " "
        sql += "GROUP BY p.id ORDER BY COALESCE(MAX(h.quando), p.criado_em) DESC, p.id DESC"
        return self._consultar(sql, tuple(params))

    # --- Histórico de contatos ---------------------------------------
    def registrar_interacao(self, contato_id: int, tipo: str, observacao: str = "",
                            quando: Optional[str] = None) -> int:
        tipo, observacao, quando = validar_interacao(tipo, observacao, quando)
        if self.obter_contato(contato_id) is None:
            raise ValueError("O paciente não existe mais.")
        cur = self._executar(
            "INSERT INTO contatos_historico (paciente_id, quando, tipo, observacao) "
            "VALUES (?, ?, ?, ?)", (int(contato_id), quando, tipo, observacao))
        return cur.lastrowid

    def atualizar_interacao(self, interacao_id: int, tipo: str, observacao: str,
                            quando: str) -> bool:
        tipo, observacao, quando = validar_interacao(tipo, observacao, quando)
        cur = self._executar(
            "UPDATE contatos_historico SET tipo = ?, observacao = ?, quando = ? WHERE id = ?",
            (tipo, observacao, quando, int(interacao_id)))
        return cur.rowcount > 0

    def excluir_interacao(self, interacao_id: int) -> bool:
        return self._executar("DELETE FROM contatos_historico WHERE id = ?",
                              (int(interacao_id),)).rowcount > 0

    def listar_interacoes(self, contato_id: int) -> list:
        """(id, quando, tipo, observacao), da mais recente para a mais antiga."""
        return self._consultar(
            "SELECT id, quando, tipo, observacao FROM contatos_historico "
            "WHERE paciente_id = ? ORDER BY quando DESC, id DESC", (int(contato_id),))

    def obter_interacao(self, interacao_id: int):
        linhas = self._consultar(
            "SELECT id, quando, tipo, observacao, paciente_id FROM contatos_historico "
            "WHERE id = ?", (int(interacao_id),))
        return linhas[0] if linhas else None
