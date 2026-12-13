# Arquitetura

Aplicativo desktop (Windows) em Python 3.10+ com CustomTkinter e SQLite, distribuído como um
único `.exe` (PyInstaller, gerado e publicado pelo GitHub Actions a cada push em `main`).

## Camadas

```
main.py ──► anotacoes/app.py ──► interface/janela.py (App)
                                     │  mixins: páginas, atalhos, exportação,
                                     │  atualização, identidade
                                     ▼
              nucleo/                    atualizacao/
              (regras, LGPD e            (pasta de rede
               SQLite local)              ou GitHub)
```

| Pasta | Responsabilidade | Depende de |
|-------|------------------|------------|
| `anotacoes/nucleo/` | Banco SQLite (`database.py`), anonimização LGPD (`lgpd.py`), caderno de contatos ativos (`contatos.py`), imagens anexadas (`anexos.py`) e leitura da área de transferência/captura de tela (`area_transferencia.py`), configuração da TI (`configuracao.py`), certificados e diagnóstico, validações e formatação (`util.py`), preferências, exportação CSV/HTML, identidade (nome/logo). **Sem interface.** | biblioteca padrão, Pillow, `theme.py` |
| `anotacoes/atualizacao/` | Verificação, download, conferência SHA-256 e troca do `.exe` (`updater.py`). **Sem interface.** | biblioteca padrão |
| `anotacoes/interface/` | Janela principal (`janela.py`), componentes (`widgets.py`), ícones desenhados com Pillow (`icons.py`) e os *mixins* de cada área em `mixins/`. | todas as anteriores |
| `anotacoes/theme.py` | Marca, versão, repositório de atualização e paleta clara/escura. | — |
| `anotacoes/caminhos.py` | Onde ficam o `.exe`, a pasta `dados` e os recursos. | — |

Regra de ouro: `nucleo` e `atualizacao` **não importam** a interface. Por isso são
testados sem tela (`tests/`).

## Janela principal e mixins
`App` (em `interface/janela.py`) herda de vários *mixins* em `interface/mixins/`, cada um dono de
uma área: `formulario` (Novo registro e painel lateral), `historico` (tabela, filtros, status, detalhes),
`barra_lateral` (menu, marca e relógio), `resumo` (resumo do dia), `paginas` (editar, lixeira, backup),
`atalhos` (atalhos e desfazer), `exportacao` (CSV e impressão), `atualizacao` (atualizador) e
`identidade` (janela Personalizar). `janela.py` ficou só com o ciclo de vida da janela (abrir, tema,
escala, fechar); nomes de páginas e tamanhos ficam em `interface/constantes.py`.

## Dados
Tudo fica em `%LOCALAPPDATA%\AnotacoesHospitalares` (no `.exe`; em desenvolvimento, `dados/` na raiz do
repositório). A pasta é fixa por usuário: mover, baixar de novo ou atualizar o `.exe` não afeta os dados.
Se existir uma pasta `dados` antiga ao lado do `.exe`, ela é copiada para lá na primeira abertura:

| Arquivo | Conteúdo |
|---------|----------|
| `anotacoes_hospitalares.db` | Registros (SQLite em modo WAL; pode haver `-wal` e `-shm` ao lado enquanto o programa está aberto). |
| `backups/` | Cópias automáticas (1 por dia, 14 guardadas) e manuais. |
| `preferencias.json` | Tema, tamanho da janela, filtros e ordenação. |
| `identidade.json`, `logo_personalizado.png` | Nome e logo da barra lateral personalizados (o ícone da janela não muda). |
| `configuracao.json` | (opcional, da TI) pasta de atualização/certificados; pode ficar ao lado do `.exe`. |
| `ca-extra.pem` | Certificados importados pelo diagnóstico. |
| `erros.log` (+ `.1` a `.3`) | Registro de falhas e avisos, com rotação (512 KB por arquivo). Veja `nucleo/registro_log.py`. |

## Integridade e registro de falhas
* **WAL**: ao abrir, o banco é colocado em modo WAL (`PRAGMA journal_mode=WAL`, `synchronous=NORMAL`), mais
  seguro contra queda de energia. Se a pasta não aceitar WAL (algumas unidades de rede), o SQLite mantém o
  modo antigo e isso fica registrado em `erros.log`. Os backups saem sempre como arquivo único (sem `-wal`).
* **Checagem ao abrir**: `Database` roda `PRAGMA quick_check` antes de qualquer alteração. Se falhar, a janela
  oferece restaurar o backup íntegro mais recente (`restaurar_ultimo_backup_valido`); o arquivo danificado é
  guardado ao lado como `.corrompido-AAAA-MM-DD_HHMMSS`, nunca apagado.
* **Log**: cada módulo usa `log = logging.getLogger(__name__)`; `registro_log.configurar()` liga o arquivo
  rotativo na inicialização. Evite `except: pass` silencioso: registre com `log.warning(..., exc_info=True)`
  (ou `log.debug` para limpezas sem importância).

Exclusão em duas etapas: `excluido_em` (lixeira, restaurável por 30 dias) e remoção definitiva.

## Anonimização (LGPD)
Sem nuvem: tudo é local. `Database.atualizar_status_varios(ids, "Atendida")` grava o status e os campos anonimizados
(`lgpd.py`) **na mesma transação**, marca `anonimizado_em`, compacta o arquivo (`secure_delete` + VACUUM) e higieniza
os backups. Gatilhos `trg_lgpd_atendida*` são a rede de segurança; ao abrir o banco todo "Atendida" é anonimizado
(invariante). Detalhes e limites em [LGPD.md](LGPD.md).

## Atualização automática
`updater.py` consulta primeiro a **pasta de rede** (`versao.json` + `Anotacoes.exe` + `SHA256.txt`, sem TLS) e depois `releases/latest` do repositório (`theme.REPOSITORIO_GITHUB`), baixa
`Anotacoes.exe`, confere o SHA-256 de `SHA256.txt`, renomeia o `.exe` em uso para `.anterior`,
coloca o novo no lugar e reabre o programa (sem script; só se o Windows não permitir a troca entra
um script oculto e com tempo limite de reserva). Só aceita hosts `github.com` e `githubusercontent.com`.

## Convenções
* Português nos nomes de domínio e textos; funções curtas; docstrings no início de cada módulo.
* Cores e textos de marca são lidos **em tempo de uso** (`T.CONSTANTE`), nunca em valores padrão de
  funções: a troca de tema e a personalização dependem disso.
* CustomTkinter: `CTkLabel` não aceita `padx`/`justify`; defina `width` dos botões (o padrão é 140);
  use `height=1` em faixas `CTkFrame`; não destrua um botão dentro do próprio clique (use `after`);
  a ordem do Tab segue a criação dos widgets (use *bindings* explícitos).

## Testes e CI
```
python -m unittest discover -s tests -t . -v      # unidade (sem tela, sem internet)
python tests/interface/simulacao_interface.py     # simulação da interface (sem tela)
```
`tests/` espelha os pacotes. Anonimização em `tests/nucleo/test_lgpd.py`; pacote da equipe em `tests/scripts`. A simulação da
interface valida widgets e fluxos, mas **não** a aparência: o visual deve ser conferido no Windows.

* `.github/workflows/ci.yml`: testes de unidade (Python 3.10, 3.12 e 3.13), simulação da interface e teste de
  fumaça com Tk real, em pull requests (e chamado pelo `release.yml`). **Tudo é obrigatório.**
* `.github/workflows/release.yml`: roda a cada push em `main` (menos os que mudam só `*.md`/`docs/`), em tags
  e manualmente. Chama o `ci.yml` e só então gera o `.exe`, testa se ele abre, gera o instalador e publica a
  Release `v<VERSAO_BASE>.<nº da execução>`. Se algum teste falhar, nada é publicado.
* Dependências com versão fixa em `requirements.txt` / `requirements-dev.txt`; o Dependabot propõe atualizações.
