# Instalação silenciosa por GPO (toda a equipe igual)

O instalador grava só na pasta do usuário (`%LOCALAPPDATA%\Programs\Anotacoes`): **não exige administrador**.
O script `implantar_equipe.ps1` instala/atualiza em silêncio e entrega a mesma configuração a todos.

## 1. Monte a pasta de origem (uma vez)
Numa pasta de rede com **leitura** para os usuários, coloque:
* `Anotacoes-Instalador.exe` (da página **Releases** do GitHub);
* `implantar_equipe.ps1` (vem em `dist\Pacote_Equipe` ou em `scripts\`);
* `configuracao.json` (opcional): copie de `configuracao.exemplo.json` e ajuste. Recomendado: `"anonimizacao": true`;
* `certificados\` (opcional): certificados da rede (.pem/.crt/.cer).

## 2. Configuração já embutida no instalador (alternativa)
No GitHub: **Settings > Secrets and variables > Actions > New repository secret**, nome `CONFIGURACAO_JSON`, valor = conteúdo do
`configuracao.json`. A próxima Release gera o instalador já com o arquivo. (Em reinstalação o arquivo existente não é sobrescrito;
para impor mudanças a quem já tem o programa, use o script do passo 3, que sempre copia.)

## 3. GPO: script de logon do usuário
1. Console de Gerenciamento de Política de Grupo > a GPO da OU dos usuários > **Configuração do Usuário > Políticas >
   Configurações do Windows > Scripts (Logon/Logoff) > Logon > aba Scripts do PowerShell > Adicionar**.
2. Nome do script: `\\servidor\solicitacoes\instalacao\implantar_equipe.ps1`; parâmetros: `-Origem \\servidor\solicitacoes\instalacao`.
3. Se a política de execução bloquear, em **Configuração do Computador > Modelos Administrativos > Componentes do Windows >
   Windows PowerShell > Ativar execução de scripts** (permitir scripts locais e remotos assinados ou todos, conforme a política da casa).
4. Teste com um usuário: `gpupdate /force`, saia e entre. Veja `%LOCALAPPDATA%\AnotacoesHospitalares\implantacao.log`.

O script só instala quando o programa não existe ou o instalador da pasta mudou, deixa para o próximo logon se o programa estiver
aberto, não falha o logon e registra tudo no log. Para **atualizar a equipe**, troque o `Anotacoes-Instalador.exe` da pasta de origem.

## Manual (sem GPO)
`powershell -NoProfile -ExecutionPolicy Bypass -File implantar_equipe.ps1 -Origem \\servidor\solicitacoes\instalacao`
ou, só o instalador: `Anotacoes-Instalador.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART`.
