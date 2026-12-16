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
_MANTER = object()                      # "não mexa neste campo" em atualizar_contato
COLUNAS_NOVAS_PACIENTES = {
    "retorno": "TEXT",                  # data (AAAA-MM-DD) para ligar de volta; vazio = sem retorno
    "retorno_hora": "TEXT",             # HH:MM (opcional; com ele o programa avisa no horário)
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


def validar_retorno_contato(data, hora) -> tuple:
    """(data ISO ou None, 'HH:MM' ou None). Horário sem data é erro (não há dia para avisar).
    Datas passadas são aceitas aqui (o retorno pode estar atrasado); a tela decide o que permitir."""
    from anotacoes.nucleo.database import validar_hora_lembrete, validar_lembrete
    data = validar_lembrete(data)
    hora = validar_hora_lembrete(hora)
    if hora and not data:
        raise ValueError("Informe a data do retorno para usar o horário.")
    return data, (hora if data else None)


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
                      convenio: str = "", tipo_consulta: str = "", retorno=None,
                      retorno_hora=None) -> int:
        nome, cpf, telefone, observacao, convenio, tipo_consulta = validar_contato(
            nome, cpf, telefone, observacao, convenio, tipo_consulta)
        retorno, retorno_hora = validar_retorno_contato(retorno, retorno_hora)
        cur = self._executar(
            "INSERT INTO contatos_pacientes (criado_em, nome, cpf, telefone, observacao, "
            "convenio, tipo_consulta, retorno, retorno_hora) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (datetime.now().strftime(FORMATO_QUANDO), nome, cpf, telefone, observacao,
             convenio, tipo_consulta, retorno, retorno_hora))
        return cur.lastrowid

    def atualizar_contato(self, contato_id: int, nome: str, cpf: str, telefone: str,
                          observacao: str = "", convenio: str = "", tipo_consulta: str = "",
                          retorno=_MANTER, retorno_hora=_MANTER) -> bool:
        """`retorno`/`retorno_hora` omitidos = mantém; None = remove; data ISO / 'HH:MM' = define."""
        nome, cpf, telefone, observacao, convenio, tipo_consulta = validar_contato(
            nome, cpf, telefone, observacao, convenio, tipo_consulta)
        sql = ("UPDATE contatos_pacientes SET nome = ?, cpf = ?, telefone = ?, observacao = ?, "
               "convenio = ?, tipo_consulta = ?")
        params: list = [nome, cpf, telefone, observacao, convenio, tipo_consulta]
        if retorno is not _MANTER or retorno_hora is not _MANTER:
            atual = self.obter_contato(contato_id)
            if atual is None:
                return False
            nova_data = atual[8] if retorno is _MANTER else retorno
            nova_hora = atual[9] if retorno_hora is _MANTER else retorno_hora
            nova_data, nova_hora = validar_retorno_contato(nova_data, nova_hora)
            sql += ", retorno = ?, retorno_hora = ?"
            params.extend([nova_data, nova_hora])
        cur = self._executar(sql + " WHERE id = ?", (*params, int(contato_id)))
        return cur.rowcount > 0

    def retornos_contatos_com_horario(self, dia: Optional[str] = None) -> list:
        """Contatos com retorno marcado para `dia` (padrão: hoje) COM horário:
        [(id, 'HH:MM', nome, telefone, observacao)], em ordem de horário. Alimenta o alerta."""
        dia = dia or datetime.now().strftime("%Y-%m-%d")
        return self._consultar(
            "SELECT id, retorno_hora, nome, telefone, observacao FROM contatos_pacientes "
            "WHERE retorno = ? AND retorno_hora IS NOT NULL ORDER BY retorno_hora, id", (dia,))

    def listar_retornos_contatos(self) -> list:
        """Contatos com retorno para hoje ou atrasado: [(id, nome, telefone, observacao, retorno,
        retorno_hora)], do mais atrasado ao mais próximo (e por horário)."""
        hoje = datetime.now().strftime("%Y-%m-%d")
        return self._consultar(
            "SELECT id, nome, telefone, observacao, retorno, retorno_hora FROM contatos_pacientes "
            "WHERE retorno IS NOT NULL AND retorno <= ? "
            "ORDER BY retorno, COALESCE(retorno_hora, '99:99'), id", (hoje,))

    def retornos_contatos_da_agenda(self, dia: str, com_atrasados: bool = False) -> list:
        """Para a Agenda: [(id, retorno, hora, nome, telefone, observacao)] do `dia` (e, se pedido,
        dos atrasados antes dele), por data e horário (sem horário ao fim)."""
        return self._consultar(
            "SELECT id, retorno, retorno_hora, nome, telefone, observacao FROM contatos_pacientes "
            "WHERE retorno IS NOT NULL AND (retorno = ? OR (? AND retorno < ?)) "
            "ORDER BY retorno, COALESCE(retorno_hora, '99:99'), id",
            (dia, 1 if com_atrasados else 0, dia))

    def candidatos_duplicidade_contatos(self) -> list:
        """(id, nome, cpf, telefone) dos contatos que têm CPF ou telefone preenchido."""
        return self._consultar(
            "SELECT id, nome, cpf, telefone FROM contatos_pacientes "
            "WHERE cpf <> '' OR telefone <> ''")

    def contar_retornos_contatos(self) -> int:
        """Contatos com retorno para hoje ou atrasado (a fazer)."""
        hoje = datetime.now().strftime("%Y-%m-%d")
        return int(self._consultar(
            "SELECT COUNT(*) FROM contatos_pacientes WHERE retorno IS NOT NULL AND retorno <= ?",
            (hoje,))[0][0])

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
        """(id, criado_em, nome, cpf, telefone, observacao, convenio, tipo_consulta, retorno,
        retorno_hora) ou None."""
        linhas = self._consultar(
            "SELECT id, criado_em, nome, cpf, telefone, observacao, convenio, tipo_consulta, "
            "retorno, retorno_hora FROM contatos_pacientes WHERE id = ?", (int(contato_id),))
        return linhas[0] if linhas else None

    def listar_contatos(self, busca: str = "") -> list:
        """(id, nome, cpf, telefone, observacao, ultimo_contato, total_contatos, convenio,
        tipo_consulta, retorno, retorno_hora). Mais recentes primeiro (último contato, senão a
        criação). A busca ignora acentos e procura no nome, no convênio, no CPF e no telefone (também só pelos dígitos)."""
        sql = (
            "SELECT p.id, p.nome, p.cpf, p.telefone, p.observacao, "
            "       MAX(h.quando) AS ultimo, COUNT(h.id) AS total, p.convenio, p.tipo_consulta, "
            "       p.retorno, p.retorno_hora "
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
        # ligou/mandou mensagem: o retorno de hoje (ou atrasado) foi cumprido; some da lista
        self._executar(
            "UPDATE contatos_pacientes SET retorno = NULL, retorno_hora = NULL "
            "WHERE id = ? AND retorno IS NOT NULL AND retorno <= ?",
            (int(contato_id), datetime.now().strftime("%Y-%m-%d")))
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
