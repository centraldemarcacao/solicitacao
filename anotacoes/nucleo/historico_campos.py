"""Desfazer/refazer da digitação em campos de uma linha (sem Tk, testável)."""


class HistoricoDeCampos:
    """Desfazer/refazer da digitação nos campos de uma linha (o Entry do Tk não tem). Guarda
    os valores sucessivos de cada campo; campos de senha (PIN) nunca são registrados."""

    LIMITE = 100

    def __init__(self) -> None:
        self._por_campo: dict = {}

    @staticmethod
    def _senha(campo) -> bool:
        try:
            return bool(str(campo.cget("show")))
        except Exception:
            return False

    def _estado(self, campo) -> dict:
        return self._por_campo.setdefault(str(campo), {"valores": [campo.get()], "i": 0})

    def registrar(self, campo) -> None:
        """Chamado depois de cada tecla/colagem: guarda o valor se mudou."""
        if self._senha(campo):
            return
        est, atual = self._estado(campo), campo.get()
        if atual == est["valores"][est["i"]]:
            return
        del est["valores"][est["i"] + 1:]              # nova digitação descarta o "refazer"
        est["valores"].append(atual)
        del est["valores"][:-self.LIMITE]
        est["i"] = len(est["valores"]) - 1

    def mover(self, campo, passo: int) -> bool:
        """passo -1 = desfazer, +1 = refazer. Devolve True se mexeu no campo."""
        if self._senha(campo):
            return False
        est, atual = self._estado(campo), campo.get()
        if atual != est["valores"][est["i"]]:           # mudou por código (ex.: limpar): recomeça
            est["valores"], est["i"] = [atual], 0
            return False
        novo = est["i"] + passo
        if not 0 <= novo < len(est["valores"]):
            return False
        est["i"] = novo
        campo.delete(0, "end")
        campo.insert(0, est["valores"][novo])
        campo.icursor("end")
        return True

    def esquecer(self, campo) -> None:
        self._por_campo.pop(str(campo), None)
