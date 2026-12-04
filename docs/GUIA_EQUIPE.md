# Guia da equipe: instalar, configurar e atualizar

Passo a passo para **disponibilizar o sistema aos colaboradores**. Os dados de cada pessoa ficam
**somente no computador dela** (não existe banco online nem conta de usuário).

## 1. Para quem prepara o pacote (uma vez por versão)
1. No computador de build (Python 3.10+): `python -m pip install -r requirements-dev.txt`.
2. Dê duplo clique em `scripts\build.bat` → gera `dist\Anotacoes.exe`.
   (Alternativa: o GitHub Actions gera `Anotacoes.exe`, `SHA256.txt`, `versao.json` e o instalador na Release.)
3. Dê duplo clique em `scripts\gerar_pacote_equipe.bat` → cria `dist\Pacote_Equipe\` com:
   `Anotacoes.exe`, `SHA256.txt`, `versao.json`, `configuracao.exemplo.json`, `LEIA-ME.txt` e `certificados\`.
4. Envie `Pacote_Equipe` à equipe (pasta de rede, e-mail interno ou pen drive).

## 2. Instalação para o usuário
**Opção A, sem instalar:** copie `Anotacoes.exe` para Documentos (ou Área de Trabalho) e abra.
**Opção B, instalador:** use `Anotacoes-Instalador.exe` (não exige administrador; cria atalhos).
Instalação silenciosa para a TI: `Anotacoes-Instalador.exe /VERYSILENT /SUPPRESSMSGBOXES`.

Na primeira abertura aparece o assistente de boas-vindas. Dados em `%LOCALAPPDATA%\AnotacoesHospitalares`.

## 3. Configuração da instituição (opcional, feita pela TI)
Copie `configuracao.exemplo.json` para `configuracao.json`, **ao lado do `Anotacoes.exe`**, e ajuste:

| Chave | Para que serve |
|-------|----------------|
| `pasta_atualizacao` | Pasta de rede com a versão nova. Atualiza **sem internet e sem certificado**. |
| `pasta_certificados` | Pasta (local ou de rede) com os certificados da rede (.pem/.crt/.cer). |
| `repositorio_github` | `usuario/repositorio`, se usar atualização pelo GitHub. |
| `anonimizacao` | `true` trava a anonimização LIGADA para todos (recomendado); `false` trava desligada; ausente = cada usuário decide (padrão ligada). |
| `atualizacao_github` | `false` = usa só a pasta de rede. |
| `atualizacao_automatica` | `false` = não consulta atualização ao abrir. |

Sem o arquivo, o programa funciona normalmente com os padrões.
Para todos receberem a mesma configuração, use o instalador com `dist\configuracao.json` presente ao
gerá-lo, ou distribua o arquivo por GPO (copiar arquivo).

## 4. Atualizar a equipe (recomendado: pasta de rede)
1. Gere a versão nova (passo 1).
2. `scripts\gerar_pacote_equipe.bat \\servidor\solicitacoes\atualizacao` (copia `Anotacoes.exe`,
   `SHA256.txt` e, por último, `versao.json`).
3. Os computadores verificam ao abrir e a cada 6 horas, conferem o SHA-256 e se atualizam. Os dados são preservados.

## 4b. Instalação silenciosa por GPO e assinatura digital
* Todos recebem o programa e a mesma configuração, sem ninguém clicar: [IMPLANTACAO_GPO.md](IMPLANTACAO_GPO.md).
* Menos bloqueios de antivírus/SmartScreen com o `.exe` assinado: [ASSINATURA.md](ASSINATURA.md).

## 5. Conferir se está tudo certo
No computador do usuário: `Anotacoes.exe --verificar-conexao` (ou **Configurações > Diagnóstico**).
Mostra `[ OK ]`, `[AVISO]` ou `[ERRO]` para certificados, pasta de atualização e GitHub. Código de saída 1 se houver erro
(serve para tarefa agendada). Detalhes em [CONEXAO_SEGURA.md](CONEXAO_SEGURA.md).

## 6. Primeira versão com anonimização
Ao abrir pela primeira vez, **toda solicitação já "Atendida" é anonimizada automaticamente**. Avise a equipe.
Quem usava a nuvem: os dados antigos continuam no seu projeto Supabase; veja [LGPD.md](LGPD.md).
