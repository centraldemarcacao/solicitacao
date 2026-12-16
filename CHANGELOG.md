# Histórico de versões

Formato: versão mais recente primeiro. As versões são publicadas em **Releases**
(tag `vX.Y.Z`); o programa instalado se atualiza sozinho a partir delas.

## 3.5.0 — Imagens anexadas
* **Agenda do dia** (item novo no menu): reúne, por horário, os retornos das solicitações e dos contatos ativos. Em "Hoje" os atrasados vêm primeiro; depois "Com horário" e "Sem horário". Setas ◀ ▶ navegam pelos dias e "Hoje" volta ao atual. Cada linha tem o botão **Abrir** (solicitação) ou **Abrir paciente**.
* **Aviso de cadastro duplicado**: ao salvar um Novo registro ou um novo paciente com **CPF ou telefone já cadastrado** (em solicitações vivas ou contatos ativos), o programa avisa e oferece "Salvar mesmo assim" ou "Ver o anterior" (abre o cadastro existente). A comparação ignora máscara e DDI e é feita só neste computador. Registros atendidos já foram anonimizados (sem CPF/contato) e por isso nunca aparecem como duplicados. Pode ser desligado em Configurações > Recursos.
* **Retornos de Contatos ativos no Resumo**: o cartão "Retornos a fazer", o contador do Novo registro e o Painel passam a somar os pacientes com retorno para hoje ou atrasado, e o Resumo do dia lista cada um ("Retornar contato hoje às 14:30") com o botão **Abrir paciente**.
* **Contatos ativos — retorno do contato**: novo campo **Retornar em** (data, hora e atalhos Amanhã/3 dias/7 dias, os mesmos do Novo registro) no cadastro e na edição do paciente. Aparece na ficha ("Hoje às 14:30", vermelho se atrasado) e na lista (coluna Retorno, linha destacada quando é hoje ou está atrasado). No horário marcado abre o aviso **"Retornar contato"** com botão "Abrir paciente". Ao anotar uma ligação ou WhatsApp, o retorno de hoje/atrasado é considerado cumprido e some.
* **Corrigido**: na janela de edição do paciente, ao anexar uma imagem os botões Salvar e Cancelar ficavam cortados. O formulário agora rola e o rodapé fica sempre visível (e o título "Imagens" duplicado foi removido).
* **Urgência com um clique**: clique direito no Histórico > "Marcar / tirar urgente" ou **Ctrl + U** (vale para várias solicitações pendentes de uma vez; atendidas não mudam). O contador "Urgentes pendentes" agora tem a mesma cor vermelha no Resumo, no Painel e no Novo registro.
* **Urgentes**: (1) **alerta de urgente parado** — janela com sinal quando uma urgente continua pendente além do tempo-limite (1, 2, 4, 8, 12 ou 24 h; padrão 2 h) e lembrete repetido no mesmo intervalo; (2) **urgentes no topo do Histórico**, com a linha destacada; (4) **"urgente há 3h20"** no Resumo (com "passou de 2h") e nos detalhes.
* **Configurações > Recursos** (aba nova): chaves liga/desliga para cada funcionalidade opcional — alerta de urgente parado, urgentes no topo, tempo de urgente, alertas de pausa, arrastar-e-soltar de imagens, balões de modelos, máscaras automáticas (CPF, telefone, hora) e procurar atualizações sozinho — e o tempo-limite do alerta. Valores inválidos no arquivo de preferências voltam ao padrão.
* **Contatos ativos**: novos campos **Convênio** (texto livre; a busca também encontra por ele) e **Tipo de consulta** (1ª vez, Tratamento ou Consulta), ambos opcionais, no cadastro, na edição, na ficha e na lista. A ficha do paciente foi reorganizada em blocos (CPF, telefone, convênio, tipo de consulta, observação com quebras de linha alinhadas à esquerda) e o histórico e as imagens passaram a abas, dando mais espaço a cada um. Bancos antigos ganham as colunas sozinhos.
* **Modelos de anotação**: cada modelo agora aceita até 2000 caracteres (antes 300, e o excedente era cortado sem aviso); acima disso o programa avisa. A caixa cresce com o texto, a lista rola e os botões Salvar/Cancelar ficam sempre visíveis.
* **Revisão geral**: rótulo do campo CPF simplificado (sem "opcional"); análise estática (bugbear, erros de sintaxe, imports) e testes sem problemas encontrados.
* **CPF no Novo registro (opcional)**: campo "CPF" ao lado do Contato, também na edição. Máscara 000.000.000-00, validação dos dígitos (aviso no campo se estiver errado) e gravação só com números. Mostra nos detalhes e a busca do Histórico encontra por CPF (com ou sem pontuação). É dado pessoal: **é apagado junto com nome e contato quando a solicitação é atendida** (anonimização), nos backups e no modo de anonimização ligado depois. Não vai para a exportação CSV. O aviso de CPF digitado na descrição continua.
* **Atalhos**: novo **Ctrl+Y (refazer)**, que repete o que o Ctrl+Z desfez (status, exclusão e edição). Dentro de um campo de texto, Ctrl+Z/Ctrl+Y agora desfazem/refazem a **digitação** daquele campo (antes não faziam nada) e **Ctrl+A seleciona tudo** (o Tk no Windows não fazia). Campos de senha (PIN) nunca entram nesse histórico. Anonimizar um registro também apaga dele as pilhas de desfazer/refazer.
* **Balões de Anotações Copiáveis**: o clique agora **copia** o texto do modelo (pronto para colar em outro programa, com aviso "Copiado") em vez de preencher a caixa abaixo. Modelos com `{campos}` perguntam os valores e copiam o texto montado.
* **Alerta de retorno sempre ligado**: o aviso de "Retorno agendado" não depende mais do sino de alertas de pausa (Ctrl+L / sino). Desligar o sino só silencia as pausas.
* Manutenção interna (sem mudança visível): `janela.py` foi dividido (de ~1900 para ~570 linhas) em `mixins/formulario.py`, `historico.py` e `barra_lateral.py`, mais `interface/constantes.py`. Mudanças futuras ficam mais rápidas e seguras de testar.
* **Arrastar e soltar**: arraste arquivos de imagem do Explorador do Windows para a janela do programa (formulário novo, edição, Contatos ativos e "Novo/Editar paciente"). O painel de imagens visível recebe os arquivos; pastas e arquivos que não são imagem geram aviso. Feito sem biblioteca extra (API do Windows via ctypes) e testado no CI com uma soltura simulada.
* **Retornos por horário**: no "Resumo do dia" os retornos de hoje aparecem em ordem de horário ("Retorno hoje às 14:30", com "(já passou)" quando passou; atrasados mostram data e hora). A coluna "Retorno" do Histórico mostra o horário ("Hoje 14:30") e a ordenação por retorno considera a hora.
* **Modelos com campos**: escreva `{nome}`, `{data}` etc. no texto de um modelo; ao clicar no balão o programa pergunta cada campo e copia o texto montado. `{data}` e `{hora}` já vêm preenchidos (editáveis).
* **Backups com limite de tamanho**: como as imagens aumentam os backups, a pasta agora tem limite de 500 MB; passando disso, os backups diários mais antigos são apagados (os 3 mais recentes ficam sempre). A tela de Backups mostra o espaço ocupado e o programa avisa ao abrir quando passa de 80% do limite.
* **Horário do retorno**: ao lado da data de "Retornar em" há um campo hh:mm (digite 1430 e ele vira 14:30), no formulário novo e na edição. No horário marcado o programa abre uma janela "Retorno agendado" (à frente das outras, com sinal sonoro e botão "Abrir solicitação"), no mesmo esquema dos alertas de pausa e independente do sino das pausas. O aviso de retorno agendado fica **sempre ativo** (desligar o sino afeta só as pausas). Só avisa solicitações pendentes; o horário aparece nos detalhes e some junto com a data (ou na anonimização).
* O campo "Descrição da solicitação" agora se chama **Anotações Copiáveis** (formulário, edição e detalhes).
* Anotações Copiáveis: a caixa **cresce conforme o tamanho do texto** (até um limite; a janela sobe junto se estiver no tamanho mínimo e volta ao normal quando o texto diminui).
* Modelos (balões): o editor agora usa caixa de várias linhas e **preserva as quebras de linha**; modelos antigos gravados numa linha só ("Dados:Nome:Data:") voltam a ter um campo por linha ao serem usados.
* Janela pequena/estreita: o aviso de dados pessoais (CPF, telefone etc.) ficava cortado e sobreposto ao título "Descrição da solicitação". Agora aparece em linha própria, abaixo do título, com quebra automática, e some por completo quando não há aviso (formulário novo e edição).
* Personalizar: a imagem escolhida vale só como **logo da barra lateral**. O ícone da janela e da barra de tarefas é sempre o do aplicativo (o `icone_personalizado.ico` de versões anteriores é ignorado e removido).
* Ícone: na captura de tela o programa só fica transparente (não some da barra de tarefas) e todas as janelas filhas usam o mesmo ícone do aplicativo, em vez do ícone azul padrão do CustomTkinter.
* Auditoria geral: preferência corrompida (tema com tipo errado) não trava mais a abertura; imagens com resolução gigante são recusadas antes de decodificar e fotos de celular grandes entram reduzidas (sem estourar a memória); não se anexa imagem a item já apagado.
* Novo `Anotacoes.exe --autoteste` (sem janela): confere módulos, certificados e um banco com imagem. O "Publicar versão" roda esse teste no .exe e não publica se algo faltar no pacote.
* Correção da captura de tela: o grab (modal) da janela escondida podia impedir o seletor de área de receber mouse/teclado; agora o grab é solto antes de esconder e devolvido depois, o seletor assume o mouse/teclado e se cancela sozinho após 90 s. Mensagens de erro passam a mostrar o motivo.
* "Novo paciente" e "Editar paciente" (Contatos ativos) também têm o campo de imagens; elas são gravadas ao clicar em Salvar.
* A janela de detalhes da solicitação mostra as imagens anexadas (clique amplia), sem precisar abrir a edição.
* O botão "Colar (Ctrl+V)" foi escondido; Ctrl+V continua colando imagens.
* Correção: com imagens anexadas em janela baixa a caixa da descrição podia sumir. Miniaturas menores (48 px, "×" sobre o canto), altura mínima da janela remedida a cada imagem e, se nem a tela inteira bastar, as miniaturas são recolhidas (a descrição vem sempre primeiro).
* **Anexar imagens** (várias de uma vez) às solicitações e aos pacientes de "Contatos ativos", de três jeitos:
  **Adicionar imagens** (escolhe vários arquivos), **Colar** (Ctrl+V com um print ou arquivos copiados) e
  **Capturar tela** (o programa some, a tela é fotografada e você arrasta o mouse sobre a área; Esc cancela, Enter usa a tela inteira).
* Até 10 imagens por item. Cada uma é reduzida (máx. 1600 px), regravada em PNG/JPEG e **sem metadados** (EXIF/GPS). Miniaturas com clique para ampliar e "Salvar cópia".
* **LGPD**: ao marcar a solicitação como "Atendida" (anonimização ligada) as imagens dela são **apagadas**, inclusive dos backups; apagar a solicitação ou o paciente apaga as imagens.
  As imagens do caderno de contatos seguem a regra do caderno (sem anonimização).
* Formulários gravam as imagens só ao salvar (cancelar descarta); o caderno grava na hora. Trocar o tema não perde imagens ainda não salvas.

## 3.4.0 — Contatos ativos
* **Nova página "Contatos ativos"**: caderno das ligações e mensagens de WhatsApp com pacientes em acompanhamento.
  Lista (Nome, CPF mascarado, Telefone) à esquerda; à direita, os dados do paciente, a observação geral e o histórico
  (quando, tipo, observação). Busca por nome, CPF ou telefone; "Mostrar CPF" revela o número.
* **Sem anonimização**: o caderno fica em tabelas próprias e não é alterado ao atender solicitações (decisão da instituição).
  Entra nos backups. Excluir um paciente apaga também o histórico dele.

## 3.3.0 — Campos opcionais, avisos de LGPD, implantação por GPO e assinatura
* **Nenhum campo é obrigatório** (basta preencher ao menos um para salvar).
* **Máscara de telefone** no contato (ao sair do campo) e **aviso** quando o contato parece um CPF ou a descrição parece ter dado pessoal.
* **Implantação por GPO**: `scripts/implantar_equipe.ps1` (instalação silenciosa sem administrador, `configuracao.json` e certificados iguais para todos)
  e `CONFIGURACAO_JSON` opcional embutido no instalador (`docs/IMPLANTACAO_GPO.md`).
* **Assinatura digital** opcional do `.exe` e do instalador (`scripts/assinar.ps1`, segredos `CERT_PFX_BASE64`/`CERT_PFX_SENHA`; `docs/ASSINATURA.md`).

## 3.2.0 — Atualizar de arquivo
* **Atualizar de arquivo** (Configurações > Diagnóstico): atualização manual sem internet nem certificado. Escolha o `Anotacoes.exe`
  baixado pelo navegador (com o `SHA256.txt` da Release na mesma pasta); o programa confere o SHA-256, faz backup e troca a versão.

## 3.1.0 — Chave geral da anonimização
* **Interruptor da anonimização** (Configurações > Segurança > Privacidade): liga/desliga em todo o programa, com confirmação.
  Ligada é o padrão; ao religar, o que ficou sem anonimizar é anonimizado na hora.
* **Trava pela TI**: `"anonimizacao": true/false` no `configuracao.json` fixa a chave para todos.

## 3.0.0 — LGPD, sem nuvem e pronto para a equipe
* **Anonimização (LGPD)** ao marcar como *Atendida*: nome vira "Paciente anonimizado", contato é apagado e a descrição é
  limpa (CPF, telefones, e-mails, números, nascimentos, nomes) ou apagada (modo escolhido em Configurações > Segurança).
  Irreversível: sem Desfazer, sem edição, `secure_delete` + VACUUM, backups higienizados, gatilhos no banco e verificação ao abrir.
* **Supabase removido**: nenhum dado sai do computador. Bancos antigos são migrados sozinhos; painel de administração, contas e nuvem saíram.
* **Conexão segura mais resistente**: atualização por **pasta de rede** (sem internet/certificado), pasta de certificados lida a cada
  conexão, certificados de reserva (`certifi`), aviso de validade (30 dias), nova checagem a cada 6 h e `Anotacoes.exe --verificar-conexao`.
* **Equipe**: `configuracao.json` opcional, `scripts/preparar_pacote.py` (pacote e publicação na rede), instalador com pasta `certificados`,
  `versao.json` na Release e guias em `docs/` (`GUIA_EQUIPE`, `LGPD`, `CONEXAO_SEGURA`).

## 2.13.0 — Mais segurança contra perda de dados e publicação mais segura
* **Prazos de retorno configuráveis**: os atalhos do campo "Retornar em" agora são Amanhã, 3 dias e 7 dias (padrão) e
  você escolhe os seus (até 4, de 1 a 365 dias) no lápis ao lado de "Limpar", no formulário e na edição.
* **Janelas sempre centralizadas e livres**: Detalhes, Alertas de pausa, Personalizar e o aviso de pausa abrem no
  centro da janela principal (ou, com ela minimizada, no centro do monitor do mouse) e podem ser arrastados.
* **Modelos de descrição móveis**: arraste um balão para outra posição e a ordem fica salva. Clicar continua
  inserindo o texto. A fileira também deixou uma folga na borda (o último balão aparecia cortado).
* **Alertas de pausa com nome editável**: cada pausa tem nome e horário na janela; o nome vira o título do aviso e a
  mensagem acompanha o nome (sem falar em "NR 17" numa pausa que você renomeou). Textos da janela revisados.
* **Sino dos alertas de pausa**: o ícone não aparecia (quadrado vazio). O botão era criado sem imagem e recebia o
  desenho depois; agora a imagem vai na criação, como nos outros botões de ícone. O sino "desligado" ganhou o
  recorte ao redor do traço.
* **Vários monitores**: o menu do botão direito e as janelas centralizadas agora abrem no monitor onde está o
  mouse/janela (antes iam para o monitor principal). A posição salva da janela também vale no segundo monitor.
* **Modelos de descrição mais discretos**: os balões ficaram menores (altura 26, largura conforme o texto), todos do
  mesmo tamanho e com o mesmo estilo; o rótulo "Modelos:" saiu; "Editar modelos" virou um balão "Editar" com lápis no
  fim da fileira. Os balões se reorganizam sozinhos ao ampliar ou encolher a janela (quebram de linha e voltam).
* **Projeto mais enxuto** (sem mudar o comportamento): menos arquivos. A regra do assistente de primeiro uso foi
  para `nucleo/preferencias.py`; o administrador de usuários roda com `python -m anotacoes.nuvem.admin` (o
  `scripts/usuarios_nuvem.py` deixou de existir); os guias de personalização, segurança e `assets/README.md` viraram
  `docs/personalizar-e-seguranca.md`; os testes de certificados, preferências/modelos/pausas e projeto fixo foram
  agrupados por assunto (os mesmos testes, em menos arquivos).
* **Novo registro**: **Contato** passa a ser obrigatório (no cadastro e na edição) e **Nome** passa a ser opcional;
  registros sem nome aparecem como "Sem nome" (histórico, lixeira, resumo, detalhes e exportações). A caixa
  **Descrição da solicitação** nunca mais some ao diminuir a janela: o programa mede a altura que o formulário
  precisa e não deixa a janela ficar mais baixa que isso. Registros antigos sem contato continuam válidos
  (só passam a exigir contato se forem editados).
* **Certificados da rede acumulam**: *Importar certificado da rede* agora ACRESCENTA ao `ca-extra.pem` em vez de
  substituir (GitHub e Supabase podem precisar de raízes diferentes), ignora repetidos, aceita arquivos com vários
  certificados e as codificações comuns do Chrome/Windows (CRLF, BOM, UTF-16, binário DER) e explica melhor o erro
  (ex.: arquivo PKCS#7). Mostra quantos certificados há na lista.
* **Menu reorganizado**: *Painel* passa a ser o último item (abaixo de Lixeira); **Backup** e **Nuvem** agora são abas
  dentro de **Configurações**. **Novo usuário** no Painel (Administração): cria a conta já confirmada pelo servidor
  (função `painel_criar_usuario`, só administradores, senha guardada como hash, ação auditada), com *Gerar senha forte*.
* **Painel de controle** (menu *Painel*), com dois acessos: **Meu painel** (todo usuário: só os próprios números,
  cartões, % atendidas e gráfico dos últimos 14 dias, calculados no computador) e **Administração** (só
  administradores: contas da nuvem, ativar/desativar acesso, promover/rebaixar papel, totais por usuário e
  registro das últimas ações). O administrador vê **apenas contagens, nunca nome, contato ou descrição de
  paciente**. O papel é decidido pelo servidor (`supabase/painel.sql`); sem internet ou em caso de erro, a
  administração fica oculta. Primeiro administrador: `python -m anotacoes.nuvem.admin papel EMAIL admin`.
* **Banco em modo WAL** (`journal_mode=WAL`, `synchronous=NORMAL`): mais resistente a queda de energia e
  a travamentos. Os backups continuam sendo um arquivo único. Se a pasta não aceitar WAL, o programa segue
  no modo antigo e registra o aviso.
* **Checagem de integridade ao abrir** (`PRAGMA quick_check`): se o banco estiver danificado, o programa
  pergunta se deve **restaurar o backup íntegro mais recente** (inclusive criptografado, se o PIN já foi
  informado). O arquivo danificado fica guardado ao lado (`.corrompido-AAAA-MM-DD_HHMMSS`).
* **Registro de falhas com rotação**: `erros.log` passa a ter no máximo 512 KB (mais 3 cópias antigas) e
  recebe também as falhas que antes eram ignoradas em silêncio.
* **Menus suspensos redesenhados** (clique direito na tabela e botão Exportar): cartão com borda fina, ícones,
  dica do atalho de teclado à direita (Enter, F2, Del, Ctrl+E, Ctrl+P), cabeçalho com a quantidade de registros
  selecionados, destaque suave ao passar o mouse e **Excluir em vermelho**. Acompanham o tema claro/escuro e
  funcionam pelo teclado (setas, Enter e Esc). Antes era o menu cinza nativo do Windows.
* **Usuários da nuvem sem abrir o painel**: `anotacoes/nuvem/admin.py` cria usuários (já confirmados), lista e
  troca senhas usando a chave **secreta** (variável `SUPABASE_SERVICE_KEY`, nunca no repositório), inclusive com o
  cadastro aberto desligado no Supabase. Senha forte gerada com `--gerar-senha`.
* **Botão "Criar conta" (desligado por padrão)** na página Nuvem (`PERMITIR_CADASTRO` em `projeto.py`), com senha
  mínima de 8 caracteres e mensagens claras quando o cadastro está fechado, o e-mail já existe ou precisa ser confirmado.
* **Projeto Supabase fixo** preenchido em `anotacoes/nuvem/projeto.py` (a página Nuvem pede só e-mail e senha).
* **Release automática a cada push em `main`**: `release.yml` roda os testes (`ci.yml`: Python 3.10, 3.12 e
  3.13, simulação da interface e Tk real), gera o `.exe` e o instalador e publica a Release `2.13.N` sozinho.
  **Nada é publicado se algum teste falhar** (antes, a simulação, o Tk real e o teste "o executável abre" não
  bloqueavam a entrega). Envios só de documentação não publicam; tags manuais continuam valendo.
* **Dependências com versão fixa** e Dependabot para propor atualizações.
* Documentação corrigida (nome real do banco, pasta de dados, troca do `.exe` sem script).

## 2.12.0 — Modelos de descrição, instalador e boas-vindas
* **Modelos de descrição:** botões com frases prontas ("Solicita água.", "Solicita travesseiro."...) no
  formulário Novo registro. Um clique insere o texto (em nova linha, se já houver algo). **Editar modelos**
  permite trocar, adicionar (até 10) e remover; ficam em `preferencias.json`.
* **Instalador:** cada Release traz também `Anotacoes-Instalador.exe`, que instala só para o usuário (sem
  administrador), cria atalhos na **Área de Trabalho** e no **Menu Iniciar** e um desinstalador. Os dados
  ficam fora da pasta do programa e **não são apagados** ao atualizar, reinstalar ou desinstalar. O `.exe`
  solto continua disponível. O instalador não tem assinatura digital: o Windows pode pedir confirmação.
* **Assistente de boas-vindas** (só em instalação nova, uma vez): começar do zero, entrar pela nuvem
  ("já uso em outro computador") ou **restaurar um backup**.
* **Restaurar de um arquivo** (página Backup): restaura um backup `.db`/`.dbx` de qualquer pasta, como
  pendrive ou OneDrive, e não só os da pasta de backups.

## 2.11.1 — Segurança, início com o Windows e diagnóstico
* **Projeto Supabase fixo:** o endereço e a chave pública do projeto passam a ficar no arquivo `anotacoes/nuvem/projeto.py` (preenchidos uma vez). Com os dois preenchidos, a página Nuvem pede **só e-mail e senha**, e o mesmo projeto vale em todos os computadores. Para dar acesso a outra pessoa, basta criar um novo usuário no Supabase.
* **Novo nome do arquivo:** o executável passa a se chamar `Anotacoes.exe` (sem acento, porque o GitHub troca letras acentuadas no nome dos arquivos publicados e isso quebraria a atualização). A Release também traz uma cópia com o nome antigo, `AnotacoesHospitalares.exe`, para que os programas já instalados continuem se atualizando. Quem já usa o programa mantém o arquivo como está; o nome só muda em novas instalações. O nome mostrado na janela continua o que você definir em Personalizar.
* **Dados em pasta fixa:** o programa passa a guardar tudo em `%LOCALAPPDATA%\AnotacoesHospitalares`, e não mais ao lado do `.exe`. Mover o `.exe`, baixá-lo de novo ou atualizá-lo não faz mais os dados "sumirem". Quem já tinha a pasta `dados` ao lado do `.exe` tem o conteúdo **copiado** na primeira abertura (a original fica como backup, com um `LEIA-ME.txt`).
* **Certificado da rede:** novo botão **Importar certificado da rede** (Configurações > Diagnóstico) que valida e instala o certificado raiz fornecido pela TI, sem editar arquivos à mão. O aviso de erro agora quebra em linhas (antes ficava cortado na janela). A verificação continua sempre ligada.
* **Correção antes da publicação:** o atalho Ctrl + , fazia o programa fechar ao abrir ("bad event type or keysym COMMA"). Corrigido e coberto por teste.
* **PIN ou senha** (Configurações > Segurança): o programa pode abrir e **bloquear sozinho** após 1 a 30
  minutos sem uso (**Ctrl + B** bloqueia na hora). Erros repetidos impõem espera crescente.
* **Backups criptografados** (AES-256-GCM, arquivos `.dbx`) com a mesma senha; a restauração pede a senha.
  Os backups antigos podem ser convertidos com um clique. **Guarde a senha**: sem ela o backup não abre.
  O PIN protege o uso do programa; o banco em uso continua legível por quem acessa a pasta (veja
  `docs/personalizar-e-seguranca.md`).
* **Iniciar com o Windows, minimizado**: opção na janela Alertas de pausa; os avisos de pausa funcionam
  sem abrir o programa à mão. Só uma janela do programa abre por vez.
* **Diagnóstico** (Configurações): versão, pastas, estado da proteção e **teste de conexão** com GitHub e
  Supabase, com explicação do problema (certificado, rede, endereço).
* Teste de interface com o Tk real no GitHub Actions (`tests/interface/fumaca_tk_real.py`), inicialmente
  sem bloquear a entrega.
* Nova dependência: `cryptography`.

## 2.10.1 — Correção da atualização automática
* **Fim da tela de comando ao atualizar.** Antes, a troca do `.exe` dependia de um script `.bat` que
  ficava repetindo `ping` (abrindo e fechando janelas de console) enquanto esperava o programa fechar.
  Agora o próprio programa renomeia o `.exe` em uso (o Windows permite), coloca o novo no lugar e o
  reabre: sem script, sem janelas e sem espera.
* Se o Windows ou um antivírus não permitir renomear o programa em uso, entra em ação uma reserva: um
  script **oculto** e com **tempo limite** (não fica em laço), que confere o resultado pelos arquivos,
  restaura a versão anterior se falhar e registra tudo em `atualizacao.log` (ao lado do `.exe`).
* Se uma atualização baixada não puder ser aplicada, o programa avisa ao abrir. O `.exe` da versão
  anterior (`.exe.anterior`) é apagado sozinho na próxima abertura.
* Computadores ainda na v2.9.0 ou v2.10.0 usam o script antigo ao atualizar para esta versão: nesses,
  baixe o `.exe` na página **Releases** e copie por cima do atual (a pasta `dados` não muda).

## 2.10.0 — Alertas de pausa
* Janela de aviso, com sinal sonoro, às **14:40** (Pausa NR 17), **17:00** (Pausa para lanche) e
  **18:10** (Pausa NR 17). Aparece mesmo com o programa minimizado e não bloqueia o trabalho.
* Botão de **sino** no relógio do menu lateral abre a janela **Alertas de pausa**: liga/desliga e
  permite **mudar os três horários** (aceita 14:40, 14h40 ou 1440; restaurar padrão). **Ctrl + L** liga/desliga
  direto. Fica em `preferencias.json` (`alertas_pausa` e `horarios_pausa`).
* **Correção:** "CERTIFICATE_VERIFY_FAILED" ao verificar atualizações (e na nuvem) em redes que inspecionam a
  conexão segura. O programa passa a confiar também nos certificados do Windows e em um `ca-extra.pem`
  opcional na pasta `dados`. A verificação do certificado continua sempre ativa.

## 2.9.0 — Organização do projeto
* Código reorganizado em pacote: `anotacoes/` (`nucleo`, `nuvem`, `atualizacao`, `interface`),
  com `tests/`, `docs/`, `assets/`, `scripts/` e `supabase/` (veja `docs/arquitetura.md`).
* Documentação consolidada em `docs/` e histórico movido para este arquivo.
* Removido o `perfil.json` (substituído pela janela **Personalizar**, desde a 2.8).
* Comportamento do programa e dados: sem alterações.

## 2.8.0 — Personalizar (nome, logo e ícone)
* Botão de **lápis** no rodapé do menu lateral abre a janela **Personalizar**: nome, subtítulo
  e logo (PNG, JPG, BMP, GIF, WEBP ou ICO, até 10 MB). O ícone da janela e da barra de tarefas
  é gerado do logo.
* Salvo na pasta `dados` de cada computador (`identidade.json`, `logo_personalizado.png`,
  `icone_personalizado.ico`). "Restaurar padrão" volta ao de fábrica.
* Botão "Verificar atualizações" passou a se chamar "Atualizações".

## 2.7.0 — Perfis por empresa
* Nome e subtítulo vindos de um `perfil.json` ao lado do `.exe` (recurso substituído na 2.8/2.9).

## 2.6.0 — Nuvem (Supabase)
* Página **Nuvem**: cópia dos registros num projeto Supabase gratuito, sincronizada sozinha
  (ao abrir, a cada poucos minutos e ao fechar). O banco local continua sendo o principal e o
  programa funciona sem internet.
* Em conflito vale a alteração mais recente. Lixeira, restauração e exclusão definitiva também
  sincronizam (a exclusão definitiva apaga o texto do paciente na nuvem).
* Login por e-mail e senha (a senha não é guardada) e regras de acesso por linha (RLS).
  Chaves secretas são recusadas.

## 2.5.2
* Trocar o tema várias vezes seguidas podia deixar a janela vazia: a troca agora é protegida e,
  se algo falhar, volta ao tema claro e avisa (detalhes em `dados/erros.log`).

## 2.5.1
* Menu lateral compacto: os itens ocupavam 200 px cada um e escondiam "Backup" e o rodapé.
* Tab no formulário: Contato, Nome, Descrição, Retornar em (Shift+Tab volta). Vale na edição.

## 2.5.0
* **Prioridade** (caixa "Urgente"), com selo "URG", filtro e ordenação.
* **Resumo do dia**: retornos de hoje/atrasados, urgentes pendentes e pendentes há mais de 7 dias.
* Lembra tamanho/posição da janela, ordenação, filtros e tema (`dados/preferencias.json`).
* Atalhos: Ctrl+N, Ctrl+F, Ctrl+E, Ctrl+P, Ctrl+Z (desfazer), Ctrl+T (tema), F1 (lista).
* **Tema escuro**, com contraste mínimo de 4,5:1.

## 2.4.0
* Formulário: Contato, Nome e Descrição ("Nome do paciente" virou "Nome").
* **Retorno (lembrete)**: campo "Retornar em", filtro **Retornos** e aviso ao abrir.
* Busca também na descrição; ordenação por coluna; filtro por período.
* **Exportar** para Excel (CSV) e **imprimir** a lista.

## 2.2.0
* **Atualização automática** pelo GitHub (confere a assinatura SHA-256, faz backup e reabre).

## 2.1.0
* **Editar** registros (botão, F2 ou clique direito).
* **Lixeira**: excluir envia para a lixeira, com restauração em até 30 dias.
* **Backup** automático (1 por dia, 14 guardados), manual e restauração.

## 2.0.0
* Primeira versão: registro de solicitações, histórico pesquisável, status
  (pendente/atendida), banco SQLite local.
