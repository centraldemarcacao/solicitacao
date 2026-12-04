# LGPD: como funciona a anonimização

## Regra
Ao marcar uma solicitação como **Atendida**, no mesmo instante e sem volta:
* **Nome** → "Paciente anonimizado".
* **Contato** → apagado.
* **Descrição** → modo **limpar** (padrão) remove CPF, CNPJ, telefones, e-mails, números longos (RG, SUS, prontuário),
  datas de nascimento e nomes; modo **apagar** troca o texto todo por "[Descrição removida na anonimização]".
Escolha o modo em **Configurações > Segurança > Privacidade**.

## Garantias técnicas
* A mudança de status e a anonimização acontecem **na mesma transação**; gatilhos do banco servem de reforço.
* Não há "Desfazer" nem edição de registro atendido; reabrir exige confirmação e **não recupera** os dados.
* O banco usa `secure_delete` e é compactado (VACUUM) após anonimizar, para não restar o texto antigo no arquivo.
* Backups da pasta de backups são higienizados; os criptografados (.dbx) após o desbloqueio com o PIN.
* Ao abrir o programa (e ao restaurar backup), todo registro "Atendida" ainda não anonimizado é anonimizado.
* Sem Supabase: nenhum dado sai do computador. Bancos antigos são migrados sozinhos (colunas/tabelas de sincronização removidas).

## Limites (leia)
* A limpeza do texto livre é **automática por padrões** e não garante 100% (ex.: nome todo em maiúsculas que não esteja no
  campo Nome). Para garantia total use o modo **apagar**; sugerimos validar a escolha com o encarregado (DPO).
* Cópias fora da pasta de backups (pen drive, e-mail), arquivos `corrompido-*` e exportações CSV já feitas **não** são alteradas.
* Registros **pendentes** guardam dados pessoais normalmente: proteja o computador (BitLocker, PIN, bloqueio por inatividade).
* O programa não substitui o prontuário.

## Se você usava o Supabase
1. Os dados já enviados **continuam no seu projeto Supabase**. Apague a tabela (ou o projeto) em supabase.com.
2. Gere novas chaves/exclua o projeto: a URL e a chave pública antigas permanecem no histórico do GitHub.
3. Verifique contas de usuários criadas no Supabase e remova-as.
