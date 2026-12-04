# Conexão segura (certificados) sem dor de cabeça

Só a **atualização** usa conexão segura. O programa **nunca para** por causa de certificado: no pior caso, só não atualiza.

## Camadas de proteção (da mais simples à última)
1. **Pasta de rede de atualização** (recomendado): `pasta_atualizacao` no `configuracao.json`. Sem internet, sem certificado.
2. **Certificados do Windows**: o programa usa o repositório do Windows. A TI pode distribuir o certificado raiz da instituição
   por GPO (Configuração do Computador > Configurações do Windows > Configurações de Segurança > Políticas de Chave Pública >
   Autoridades de Certificação Raiz Confiáveis). Vale para tudo, sem mexer no programa.
3. **Certificados de reserva (`certifi`)** embutidos no programa.
4. **Pasta de certificados**: coloque `.pem/.crt/.cer` em `certificados\` (ao lado do programa, em `dados` ou em
   `%LOCALAPPDATA%\AnotacoesHospitalares`) ou numa pasta de rede (`pasta_certificados`). É lida a cada conexão: trocar o arquivo basta,
   sem reiniciar. Também vale `ca-extra.pem` e **Configurações > Diagnóstico > Importar certificado da rede**.

## Atualização manual por arquivo (sem internet e sem certificado)
Se a rede bloquear tudo, o usuário atualiza sozinho: no navegador (que já confia na rede), baixe da Release do GitHub o
`Anotacoes.exe` **e** o `SHA256.txt`, deixe-os na **mesma pasta** e use **Configurações > Diagnóstico > Atualizar de arquivo**.
O programa confere o SHA-256 (sem o `SHA256.txt` ou com hash diferente, recusa), faz backup e troca a versão. Os dados e o
`configuracao.json` ficam como estão.

## Aviso de validade
O diagnóstico lê os certificados das pastas: **aviso 30 dias antes de vencer** e **erro se vencido**. Assim a TI troca a tempo.

## Rotina sugerida para a TI
* Tarefa Agendada semanal executando `Anotacoes.exe --verificar-conexao` (código 1 = há erro). Linhas: `[ OK ]`, `[AVISO]`, `[ERRO]`, `[ -- ]`.
* Ao receber um certificado novo da rede: copiar para a pasta de certificados. Pronto.
* Se `CERTIFICATE_VERIFY_FAILED` aparecer: confirme se o certificado raiz da instituição está no Windows (GPO) ou na pasta de certificados.
* A verificação nunca é desligada; não existe opção "ignorar certificado" (por segurança).
