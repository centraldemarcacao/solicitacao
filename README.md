# Solicitações

Aplicativo desktop para **Windows** que registra solicitações de atendimento (pacientes, clientes…)
de forma rápida: formulário simples, histórico pesquisável, status, lembretes de retorno, lixeira,
backups automáticos e **anonimização LGPD** ao marcar como atendida. Os dados ficam só no computador. Feito em Python com CustomTkinter e SQLite, e
entregue como um único `.exe` que se atualiza sozinho.

## Funcionalidades
* **Registro rápido**: Contato, Nome, Descrição, data de retorno e prioridade *Urgente*.
* **Agenda do dia**: retornos de solicitações e de contatos ativos por horário, com navegação entre os dias.
* **Aviso de duplicidade**: avisa ao salvar CPF ou telefone que já existe (desligável em Configurações > Recursos).
* **Resumo do dia**: retornos de hoje ou atrasados, urgentes e pendências antigas.
* **Histórico**: busca sem diferenciar acentos, filtros (status, retornos, urgentes, período),
  ordenação por coluna, edição, status em lote e detalhes.
* **Exportar e imprimir**: CSV para Excel e página de impressão.
* **Lixeira** (30 dias) e **Backup** automático/manual com restauração.
* **Banco protegido**: modo WAL e checagem de integridade ao abrir; se o arquivo estiver danificado, o programa oferece restaurar o último backup íntegro (o arquivo ruim é guardado, não apagado).
* **Desfazer** (Ctrl+Z) e **Refazer** (Ctrl+Y), atalhos de teclado (F1 mostra todos) e tema claro/escuro.
* **Imagens anexadas** (vários arquivos, Ctrl+V e captura de tela) nas solicitações e nos pacientes; apagadas junto com a anonimização.
* **Contatos ativos**: caderno das ligações e do WhatsApp com os pacientes em acompanhamento (nome, CPF, telefone, convênio, tipo de consulta, observação e histórico).
* **Anonimização (LGPD)**: ao marcar como *Atendida*, nome, contato e dados pessoais da descrição são apagados de forma irreversível (veja `docs/LGPD.md`).
* **Sem nuvem**: nenhum dado sai do computador (sem Supabase nem contas).
* **Alertas de pausa**: avisos às 14:40 (NR 17), 17:00 (lanche) e 18:10 (NR 17); horários editáveis e liga/desliga no sino do menu (Ctrl + L). O aviso de retorno agendado (data + horário) fica sempre ativo.
* **Segurança (opcional)**: PIN/senha, bloqueio por inatividade (Ctrl + B bloqueia na hora) e backups criptografados (AES-256). Veja `docs/personalizar-e-seguranca.md`.
* **Iniciar com o Windows**, minimizado, para os alertas de pausa não dependerem de abrir o programa.
* **Configurações** (engrenagem do menu, Ctrl + ,): segurança e **diagnóstico** (versão, pastas e verificação de certificados e das origens de atualização).
* **Modelos de descrição**: frases prontas para pedidos frequentes, com um clique.
* **Instalador** (na página Releases) com atalhos na Área de Trabalho e no Menu Iniciar, e **assistente de boas-vindas** na primeira abertura.
* **Personalizar**: nome, subtítulo e logo por computador.
* **Atualização automática** por **pasta de rede** (sem internet nem certificado) ou GitHub Releases, com conferência SHA-256.

## Estrutura do repositório

```
.
├── main.py                    # ponto de entrada (python main.py)
├── anotacoes/                 # código do programa
│   ├── app.py                 #   inicialização
│   ├── theme.py               #   marca, versão e paleta de cores
│   ├── caminhos.py            #   pastas do programa, dados e recursos
│   ├── nucleo/                #   regras e dados (sem interface)
│   │   ├── database.py        #     SQLite, lixeira, backups, anonimização
│   │   ├── lgpd.py            #     regras de anonimização
│   │   ├── configuracao.py    #     configuracao.json da instituição
│   │   ├── util.py            #     validações e formatação
│   │   ├── preferencias.py    #     preferências do usuário e regra do assistente de primeiro uso
│   │   ├── pausas.py          #     horários dos alertas de pausa
│   │   ├── modelos.py         #     modelos de descrição
│   │   ├── prazos.py          #     atalhos de "Retornar em" (Amanhã, 3 dias...)
│   │   ├── seguranca.py       #     PIN, bloqueio e criptografia dos backups
│   │   ├── inicializacao.py   #     iniciar com o Windows
│   │   ├── instancia.py       #     uma janela só (mutex)
│   │   ├── diagnostico.py     #     informações e teste de conexão
│   │   ├── certificados.py    #     HTTPS: Windows, certifi, pasta de certificados
│   │   ├── exportar.py        #     CSV e página de impressão
│   │   ├── registro_log.py    #     erros.log com rotação
│   │   └── identidade.py      #     nome, subtítulo, logo e ícone
│   ├── atualizacao/
│   │   └── updater.py         #   atualização automática (GitHub Releases)
│   └── interface/             #   telas (CustomTkinter)
│       ├── janela.py          #     janela principal (ciclo de vida, tema, escala)
│       ├── constantes.py      #     nomes das páginas, tamanhos e filtros
│       ├── widgets.py, icons.py
│       └── mixins/            #     uma área por arquivo (resumo, páginas…)
├── tests/                     # testes (espelha o pacote)
├── assets/                    # ícone e logo
├── installer/anotacoes.iss    # script do instalador (Inno Setup, usado pelo Actions)
├── scripts/                   # build.bat (.exe) e preparar_pacote.py (pacote da equipe / pasta de rede)
├── docs/                      # guias (equipe, LGPD, conexão segura, arquitetura, publicar versão)
├── .github/workflows/         # ci.yml (testes), release.yml (testa, gera o .exe e publica a Release a cada push em main)
├── .github/dependabot.yml     # atualizações das dependências fixadas
├── CHANGELOG.md               # histórico de versões
├── requirements.txt           # dependências de execução
└── requirements-dev.txt       # + PyInstaller
```

## Começando (desenvolvimento)
Requer Python 3.10+ (Windows; a interface usa a fonte Segoe UI). As dependências têm versão fixa
(`requirements.txt`); para gerar o `.exe` use `requirements-dev.txt`.

```
python -m pip install -r requirements.txt
python main.py
```

Em desenvolvimento, os dados ficam em `dados/` na raiz do repositório (ignorada pelo Git).

## Testes
```
python -m unittest discover -s tests -t . -v      # unidade (sem tela, sem internet)
python tests/interface/simulacao_interface.py     # simulação da interface (sem tela)
```
A simulação valida widgets e fluxos, mas não a aparência; confira o visual no Windows.

## Gerar o `.exe`
* **No GitHub (recomendado):** **cada envio para `main` publica uma Release sozinho**: roda os testes e a
  verificação da interface (**todos obrigatórios**) e, só se passarem, gera o `.exe`, o instalador e o
  `SHA256.txt` e os publica em **Releases** (versão `3.0.N`, que sobe a cada envio); os programas
  instalados se atualizam sozinhos. Envios que mudam só documentação (`*.md`, `docs/`) não publicam.
  Pull requests rodam só os testes. Para só baixar um `.exe` de teste, use **Actions > Publicar versão (.exe)
  > Run workflow** (não cria Release). Veja [docs/publicar-versao.md](docs/publicar-versao.md).
* **No seu computador:** duplo clique em `scripts/build.bat` (resultado em `dist/`).

## Instalação e uso
Copie `Anotacoes.exe` para uma pasta com permissão de gravação (Documentos, Área de
Trabalho). Os dados (banco, backups e preferências) ficam em
`%LOCALAPPDATA%\AnotacoesHospitalares`, uma pasta fixa do usuário: não dependem de onde o `.exe`
está. Se já havia uma pasta `dados` ao lado do `.exe`, ela é copiada para lá sozinha. **Copie essa pasta de vez em quando para um pen drive. Não use nuvem pública (LGPD).**

Atalhos principais: `Ctrl+N` novo · `Ctrl+S` salvar · `Ctrl+F` buscar · `F2` editar ·
`Delete` excluir · `Ctrl+Z` desfazer · `Ctrl+Y` refazer · `Ctrl+E` exportar · `Ctrl+P` imprimir · `Ctrl+T` tema ·
`F1` lista de atalhos.

## Documentação
* **[Guia da equipe](docs/GUIA_EQUIPE.md): instalar, configurar e atualizar (comece por aqui).**
* [LGPD](docs/LGPD.md): anonimização, garantias e limites.
* [Conexão segura](docs/CONEXAO_SEGURA.md): certificados e atualização sem parar.
* [Instalação por GPO](docs/IMPLANTACAO_GPO.md) e [assinatura digital](docs/ASSINATURA.md).
* [Arquitetura](docs/arquitetura.md): camadas, dados, convenções.
* [Publicar uma versão](docs/publicar-versao.md): tag, Release e atualização automática.
* [Personalizar nome, logo e ícone](docs/personalizar-e-seguranca.md).
* [Histórico de versões](CHANGELOG.md).

## Segurança e privacidade (LGPD)
Registros podem conter **dados pessoais sensíveis**. Antes de usar em produção:
* obtenha autorização da TI e do responsável pela LGPD da instituição;
* restrinja o acesso à pasta `dados` e use criptografia de disco (BitLocker);
* defina política de backup e retenção conforme as normas da instituição;
* os dados nunca saem do computador; faça backups só em locais aprovados;
* o programa é um bloco de anotações e **não substitui** o prontuário oficial;
* o repositório é público (necessário para a atualização automática): **nunca** envie a pasta
  `dados`, o `configuracao.json` ou `certificados/` (estão no `.gitignore`).

## Problemas comuns
| Sintoma | Solução |
|---------|---------|
| `.exe` abre e fecha na hora | Gere novamente (o build usa `--collect-all customtkinter`); veja `erros.log` na pasta de dados. |
| Antivírus/SmartScreen bloqueia | Falso positivo comum com `--onefile`; peça liberação à TI (o `SHA256.txt` da Release serve de conferência). |
| "Python não encontrado" no `build.bat` | Instale o Python marcando *Add Python to PATH* (não pela Microsoft Store). |
| Aviso de erro inesperado | Veja `erros.log` na pasta de dados (`%LOCALAPPDATA%\AnotacoesHospitalares`; é rotativo, com cópias `.1` a `.3`). |
| Textos pequenos demais | Em telas pequenas a interface reduz de propósito; use uma tela maior ou diminua a escala do Windows. |
